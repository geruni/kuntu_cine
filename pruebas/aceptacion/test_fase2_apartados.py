"""Fase 2, T-018: apartar, liberar y expirar; mapa y eventos en vivo.

Criterios: CA-RF-CLI-03-1; CA-RF-CLI-03-2 (parte de API: `resincronizar`
primero); CA-RF-CLI-05-1 a 5; RN-08/S-14, RN-11, RN-12 de V02 §11;
CA-RNF-FIA-01-2 y una version reducida de CA-RNF-FIA-01-1 (la completa es la
prueba de carga 4.3, fase 8).

Cada prueba usa una funcion propia y vacia (`POST /api/prueba/funciones`), asi
los apartados de una no afectan a otra. Los asientos se eligen para no activar
sin querer la regla del asiento aislado (E09 §3.1, V01 §4.3).
"""

from __future__ import annotations

import subprocess
import threading
import time
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar, apartar_ok, con_pase, estados, ids, mapa, ocupar_filas, por_etiqueta
from kc.flujos import fecha
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado
from kc.sse import Canal

pytestmark = pytest.mark.fase2

DURACION_APARTADO_SEG = 480  # E02 §10, apartado_duracion_seg
RAIZ = Path(__file__).resolve().parents[2]


def _apartado(u: Usuario, apartado_id: str) -> dict[str, Any]:
    cuerpo = esperar_estado(u.get(f"/apartados/{apartado_id}"), 200)
    return cuerpo.get("apartado", cuerpo)


# --- CA-RF-CLI-05: apartar -----------------------------------------------------
def test_CA_RF_CLI_05_1_apartar_2_dura_480_s_y_el_mapa_los_muestra_apartados(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["C-1", "C-2"]))

    assert ap["estado"] == "activo", ap
    duracion = fecha(ap["vence_en"]) - fecha(ap["creado_en"])
    assert duracion == timedelta(seconds=DURACION_APARTADO_SEG), f"vence_en − creado_en = {duracion}"
    assert {a["etiqueta"] for a in ap["asientos"]} == {"C-1", "C-2"}, ap
    for a in ap["asientos"]:
        assert "adulto" in a["precios_por_tipo"], a  # E07 §6.1
        assert "adulto" in a["tipos_permitidos"], a

    m = mapa(u, fid)
    assert {e: s["estado"] for e, s in por_etiqueta(m).items() if e in ("C-1", "C-2")} == {
        "C-1": "apartado",
        "C-2": "apartado",
    }
    assert m["mi_apartado"] and m["mi_apartado"]["id"] == ap["id"], m.get("mi_apartado")
    # Otro cliente tambien los ve apartados.
    (otro,) = con_pase(base, fid)
    assert estados(otro, fid, ["C-1", "C-2"]) == {"C-1": "apartado", "C-2": "apartado"}
    assert mapa(otro, fid)["mi_apartado"] is None


def test_CA_RF_CLI_05_2_al_vencer_y_correr_expirar_apartados_quedan_libres(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["D-1", "D-2"]))

    base.avanzar(DURACION_APARTADO_SEG + 1)
    base.trabajo("expirar_apartados")
    # El pase dura 600 s (E02 §10): tras mover el reloj se pide otro para ver el mapa.
    (mirador,) = con_pase(base, fid)
    assert estados(mirador, fid, ["D-1", "D-2"]) == {"D-1": "libre", "D-2": "libre"}
    base.pases("general", [str(u.datos["cuenta_id"])])
    assert _apartado(u, ap["id"])["estado"] == "vencido"
    assert mapa(u, fid)["mi_apartado"] is None


def test_CA_RF_CLI_05_2_con_compra_iniciada_la_compra_queda_expirada(base: Apoyo) -> None:
    """Espera T-023 (`POST /compras`)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["D-12"]))
    compra = esperar_estado(
        u.post(
            "/compras",
            json={
                "apartado_id": ap["id"],
                "items": [{"asiento_id": ap["asientos"][0]["asiento_id"], "tipo_entrada": "adulto"}],
                "comprobante": {"tipo": "boleta", "dni": None},
                "correo_entrega": None,
            },
        ),
        201,
    )
    compra = compra.get("compra", compra)
    assert compra["estado"] == "iniciada", compra

    base.avanzar(DURACION_APARTADO_SEG + 1)
    base.trabajo("expirar_apartados")
    final = esperar_estado(u.get(f"/compras/{compra['id']}"), 200)
    assert final["estado"] == "expirada", final


def test_CA_RF_CLI_05_3_delete_libera_de_inmediato(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    # E-5..E-7: con E-1..E-3 quedaba solo E-4 y el servidor respondia, con razon, ASIENTO_AISLADO.
    ap = apartar_ok(u, fid, ids(fn, ["E-5", "E-6", "E-7"]))

    r = u.delete(f"/apartados/{ap['id']}")
    assert r.status_code == 204, describir(r)
    # "De inmediato": la siguiente lectura del mapa ya los da libres (el mapa no tiene cache).
    assert estados(u, fid, ["E-5", "E-6", "E-7"]) == {"E-5": "libre", "E-6": "libre", "E-7": "libre"}
    assert _apartado(u, ap["id"])["estado"] == "cancelado"
    # Ya puede apartar de nuevo en la misma funcion (RN-12 solo cuenta apartados activos).
    apartar_ok(u, fid, ids(fn, ["E-5"]))


def test_CA_RF_CLI_05_4_repetir_el_apartado_no_lo_extiende(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    pedidos = ids(fn, ["F-12", "F-13"])
    ap = apartar_ok(u, fid, pedidos)

    base.avanzar(60)  # si lo extendiera, el vence_en nuevo seria otro
    base.pases("general", [str(u.datos["cuenta_id"])])
    esperar_error(apartar(u, fid, pedidos), "APARTADO_ACTIVO_EXISTENTE")
    assert _apartado(u, ap["id"])["vence_en"] == ap["vence_en"]


def test_CA_RF_CLI_05_4_CB_11_otros_asientos_en_la_misma_funcion_tambien(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    apartar_ok(u, fid, ids(fn, ["G-1"]))
    esperar_error(apartar(u, fid, ids(fn, ["A-12"])), "APARTADO_ACTIVO_EXISTENTE")
    assert estados(u, fid, ["A-12"]) == {"A-12": "libre"}


def test_CA_RF_CLI_05_5_un_asiento_tomado_no_aparta_ninguno(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    otro, u = con_pase(base, fid, 2)
    apartar_ok(otro, fid, ids(fn, ["B-4"]))  # B-4 es borde de segmento: no aisla a nadie

    pedidos = ids(fn, ["B-2", "B-3", "B-4"])
    r = apartar(u, fid, pedidos)
    esperar_error(r, "ASIENTO_NO_DISPONIBLE")
    fallidos = (r.json().get("datos") or {}).get("asiento_ids")
    assert fallidos == ids(fn, ["B-4"]), f"datos.asiento_ids = {fallidos}{describir(r)}"
    assert estados(u, fid, ["B-2", "B-3"]) == {"B-2": "libre", "B-3": "libre"}
    assert mapa(u, fid)["mi_apartado"] is None


# --- V02 §11: RN-08 / S-14, RN-11, RN-12 ---------------------------------------
def test_RN_08_S_14_acompanante_sin_su_pareja_es_restringido(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    m = por_etiqueta(mapa(u, fid))
    assert m["J-2"]["tipo"] == "acompanante" and m["J-1"]["tipo"] == "silla_ruedas", (m["J-1"], m["J-2"])
    assert str(m["J-2"]["pareja_asiento_id"]) == str(m["J-1"]["id"]), m["J-2"]

    esperar_error(apartar(u, fid, ids(fn, ["J-2"])), "ASIENTO_RESTRINGIDO")
    esperar_error(apartar(u, fid, ids(fn, ["J-14", "J-13"])), "ASIENTO_RESTRINGIDO")
    assert estados(u, fid, ["J-2", "J-13", "J-14"]) == {"J-2": "libre", "J-13": "libre", "J-14": "libre"}


def test_RN_08_S_14_silla_de_ruedas_con_su_acompanante_se_aparta(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    ap = apartar_ok(u, fid, ids(fn, ["J-1", "J-2"]))
    por = {a["etiqueta"]: a for a in ap["asientos"]}
    assert por["J-1"]["tipos_permitidos"] == ["discapacidad"], por["J-1"]  # E07 §6.1
    assert "adulto" in por["J-2"]["tipos_permitidos"], por["J-2"]


def test_RN_08_S_14_la_compra_con_discapacidad_y_adulto_se_completa(base: Apoyo) -> None:
    """Espera T-023 (`compras-completadas` ejecuta el flujo real)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    r = base.http.post(
        "/compras-completadas",
        json={
            "cuenta_id": u.datos["cuenta_id"],
            "funcion_id": fid,
            "etiquetas": ["J-15", "J-14"],
            "tipos": ["discapacidad", "adulto"],
        },
    )
    compra = esperar_estado(r, 200, 201)
    compra = compra.get("compra", compra)
    assert compra["estado"] == "completada", compra
    assert sorted(i["tipo_entrada"] for i in compra["items"]) == ["adulto", "discapacidad"]


def _datos_aislados(r: Any) -> list[str]:
    return list((r.json().get("datos") or {}).get("asientos_aislados") or [])


def test_RN_11_no_se_deja_un_asiento_solo(base: Apoyo) -> None:
    """V02 §11 pide `F-8` vendido. Aqui lo ocupa el apartado de otro cliente:
    para RN-11 "ocupado" es todo asiento que no esta `libre` (E09 §3.1), y asi
    la prueba no depende de la compra (fase 3)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    vecino, u = con_pase(base, fid, 2)
    apartar_ok(vecino, fid, ids(fn, ["F-8"]))

    r = apartar(u, fid, ids(fn, ["F-5", "F-6"]))
    esperar_error(r, "ASIENTO_AISLADO")
    assert "F-7" in _datos_aislados(r), describir(r)

    r = apartar(u, fid, ids(fn, ["F-6", "F-7"]))
    esperar_error(r, "ASIENTO_AISLADO")
    assert "F-5" in _datos_aislados(r), describir(r)

    assert estados(u, fid, ["F-5", "F-6", "F-7"]) == {"F-5": "libre", "F-6": "libre", "F-7": "libre"}
    apartar_ok(u, fid, ids(fn, ["F-5", "F-6", "F-7"]))


def test_RN_11_excepcion_sin_otra_combinacion_se_permite(base: Apoyo) -> None:
    """CB-13 / S-13: el unico tramo libre de la funcion es A-2, A-3, A-4.
    Apartar 2 deja uno solo, pero no hay tramo de 2 ni de 4 o mas: se permite."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    ocupar_filas(base, fn, "BCDEFGHIJ")
    c1, c2, u = con_pase(base, fid, 3)
    apartar_ok(c1, fid, ids(fn, ["A-1", "A-12", "A-13", "A-14", "A-15"]))
    apartar_ok(c2, fid, ids(fn, [f"A-{n}" for n in range(5, 12)]))
    libres = [e for e, a in por_etiqueta(mapa(u, fid)).items() if a["estado"] == "libre"]
    assert sorted(libres) == ["A-2", "A-3", "A-4"], libres

    apartar_ok(u, fid, ids(fn, ["A-2", "A-3"]))


def test_RN_12_con_apartado_en_una_funcion_puede_apartar_en_otra(base: Apoyo) -> None:
    normal, segunda = base.funcion_id("fn_normal"), base.funcion_id("fn_segunda")
    (u,) = con_pase(base, normal)  # fn_normal y fn_segunda son del ambito `general`
    apartar_ok(u, normal, ids(mapa(u, normal), ["E-15"]))
    ap2 = apartar_ok(u, segunda, ids(mapa(u, segunda), ["E-15"]))
    assert ap2["funcion_id"] == segunda


# --- reglas del contrato que no tienen criterio propio --------------------------
def test_E07_6_sin_pase_mapa_y_apartar_responden_pase_requerido(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    u = base.cliente_nuevo("sinpase")
    esperar_error(u.get(f"/funciones/{fid}/mapa"), "PASE_REQUERIDO")
    esperar_error(apartar(u, fid, ids(fn, ["A-1"])), "PASE_REQUERIDO")


def test_E05_2_4_la_web_no_vende_una_funcion_empezada_ni_programada(base: Apoyo) -> None:
    for alias in ("fn_empezada", "fn_programada"):
        fid = base.funcion_id(alias)
        (u,) = con_pase(base, fid)
        r = u.get(f"/funciones/{fid}/mapa")
        if r.status_code == 200:
            asiento = [a["id"] for a in r.json()["asientos"] if a["estado"] == "libre"][:1]
        else:
            # E09 §4.1 revisa la venta antes que los asientos: cualquier id sirve.
            asiento = [str(uuid.uuid4())]
        esperar_error(apartar(u, fid, asiento), "VENTA_CERRADA")


def test_V01_5_apartado_ajeno_no_existe_para_otro_cliente(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    duena, ajena = con_pase(base, fid, 2)
    ap = apartar_ok(duena, fid, ids(fn, ["H-1"]))
    esperar_error(ajena.get(f"/apartados/{ap['id']}"), "NO_ENCONTRADO")
    esperar_error(ajena.delete(f"/apartados/{ap['id']}"), "NO_ENCONTRADO")
    assert estados(duena, fid, ["H-1"]) == {"H-1": "apartado"}


# --- CA-RF-CLI-03: mapa en vivo -------------------------------------------------
def _cambio(canal: Canal, asiento_id: str, estado: str, maximo_s: float) -> float:
    def es(nombre: str, datos: dict[str, Any]) -> bool:
        return nombre == "asientos.cambiados" and any(
            str(c.get("asiento_id")) == asiento_id and c.get("estado") == estado
            for c in datos.get("cambios", [])
        )

    return canal.esperar(es, maximo_s)[0]


def test_CA_RF_CLI_03_2_al_conectar_llega_primero_resincronizar(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid)
    canal = Canal(u, f"funcion:{fid}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        primero = canal.siguiente(10)
        assert primero is not None, "no llego ningun evento en 10 s"
        assert primero[1] == "resincronizar", primero
        assert primero[2].get("canal") == f"funcion:{fid}", primero
        assert primero[2].get("motivo") == "conexion", primero
    finally:
        canal.cerrar()


def test_CA_RF_CLI_03_2_sin_pase_el_canal_responde_pase_requerido(base: Apoyo) -> None:
    fn = base.funcion()
    u = base.cliente_nuevo("sse-sinpase")
    canal = Canal(u, f"funcion:{fn['funcion_id']}")
    try:
        assert canal.estado_http == 403 and canal.codigo_error == "PASE_REQUERIDO", (
            canal.estado_http,
            canal.codigo_error,
        )
    finally:
        canal.cerrar()


def test_CA_RF_CLI_03_1_b_ve_apartado_el_asiento_que_aparta_a_en_2_s(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, 2)
    canal = Canal(b, f"funcion:{fid}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        canal.esperar(lambda n, _d: n == "resincronizar", 10)
        (f7,) = ids(fn, ["F-7"])
        apartar_ok(a, fid, [f7])
        fin_peticion = time.monotonic()
        llegada = _cambio(canal, f7, "apartado", 5)
        assert llegada - fin_peticion <= 2.0, f"llego {llegada - fin_peticion:.2f} s despues"
    finally:
        canal.cerrar()


def test_CA_RF_CLI_03_1_b_ve_vendido_al_completarse_la_compra(base: Apoyo) -> None:
    """Espera T-023 (`compras-completadas`)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, 2)
    canal = Canal(b, f"funcion:{fid}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        canal.esperar(lambda n, _d: n == "resincronizar", 10)
        r = base.http.post(
            "/compras-completadas",
            json={"cuenta_id": a.datos["cuenta_id"], "funcion_id": fid, "etiquetas": ["F-12"]},
        )
        esperar_estado(r, 200, 201)
        fin = time.monotonic()
        llegada = _cambio(canal, ids(fn, ["F-12"])[0], "vendido", 5)
        assert llegada - fin <= 2.0, f"llego {llegada - fin:.2f} s despues"
    finally:
        canal.cerrar()


def test_CA_RF_CLI_03_1_b_ve_bloqueado_al_bloquearlo_operaciones(base: Apoyo) -> None:
    """Espera T-042 (bloqueos, E07 §12)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (b,) = con_pase(base, fid)
    canal = Canal(b, f"funcion:{fid}")
    try:
        assert canal.estado_http == 200, f"SSE respondio {canal.estado_http} {canal.codigo_error}"
        canal.esperar(lambda n, _d: n == "resincronizar", 10)
        ope = base.personal("operaciones.lol@prueba.kuntur")
        (a1,) = ids(fn, ["A-1"])
        r = ope.post(f"/admin/funciones/{fid}/bloqueos", json={"asiento_ids": [a1], "motivo": "Butaca dañada"})
        assert r.status_code in (200, 201, 204), describir(r)
        fin = time.monotonic()
        llegada = _cambio(canal, a1, "bloqueado", 5)
        assert llegada - fin <= 2.0, f"llego {llegada - fin:.2f} s despues"
    finally:
        canal.cerrar()


# --- CA-RNF-FIA-01: concurrencia ------------------------------------------------
def _a_la_vez(usuarios: list[Usuario], tarea: Any) -> list[Any]:
    barrera = threading.Barrier(len(usuarios))
    resultados: list[Any] = [None] * len(usuarios)

    def correr(i: int) -> None:
        barrera.wait()
        try:
            resultados[i] = tarea(i, usuarios[i])
        except Exception as e:  # noqa: BLE001 — se reporta abajo
            resultados[i] = e

    hilos = [threading.Thread(target=correr, args=(i,)) for i in range(len(usuarios))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(120)
    return resultados


def test_CA_RNF_FIA_01_1_version_reducida_50_por_la_misma_butaca_gana_1(base: Apoyo) -> None:
    """La prueba completa (1 000 usuarios, k6) es la 4.3 de V01 (fase 8). Aqui
    50 hilos, con la preparacion de V01 §4.3: primer asiento de un segmento de
    una fila vacia, y cada usuario sin apartado en la funcion."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    usuarios = con_pase(base, fid, 50, prefijo="mismo")
    butaca = ids(fn, ["G-5"])
    resultados = _a_la_vez(usuarios, lambda _i, u: apartar(u, fid, butaca))
    errores = [r for r in resultados if isinstance(r, Exception)]
    assert not errores, errores[:3]
    estados_http = [r.status_code for r in resultados]
    assert estados_http.count(201) == 1, sorted(estados_http)
    perdedores = [r for r in resultados if r.status_code != 201]
    assert all(codigo(r) == "ASIENTO_NO_DISPONIBLE" for r in perdedores), [
        (r.status_code, codigo(r)) for r in perdedores if codigo(r) != "ASIENTO_NO_DISPONIBLE"
    ][:5]
    inv = base.invariantes()
    assert inv.get("ok") is True, inv


def test_CA_RNF_FIA_01_2_200_selecciones_solapadas_nunca_comparten_asiento(base: Apoyo) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    usuarios = con_pase(base, fid, 200, prefijo="solapa")
    # Ventanas de 3 butacas que se solapan en el segmento central de las filas
    # C a H, pedidas en orden directo o inverso segun el usuario.
    ventanas = []
    for fila in "CDEFGH":
        for inicio in range(5, 10):
            ventanas.append([f"{fila}-{n}" for n in range(inicio, inicio + 3)])

    def pedir(i: int, u: Usuario) -> Any:
        etiquetas = ventanas[i % len(ventanas)]
        if i % 2:
            etiquetas = list(reversed(etiquetas))
        return apartar(u, fid, ids(fn, etiquetas))

    inicio_logs = time.strftime("%Y-%m-%dT%H:%M:%S")
    resultados = _a_la_vez(usuarios, pedir)
    errores = [r for r in resultados if isinstance(r, Exception)]
    assert not errores, errores[:3]
    cinco = [(r.status_code, r.text[:200]) for r in resultados if r.status_code >= 500]
    assert not cinco, cinco[:3]

    vistos: dict[str, str] = {}
    for r in resultados:
        if r.status_code != 201:
            continue
        ap = r.json().get("apartado", r.json())
        for a in ap["asientos"]:
            previo = vistos.setdefault(str(a["asiento_id"]), ap["id"])
            assert previo == ap["id"], f"asiento {a['etiqueta']} en dos apartados: {previo} y {ap['id']}"
    assert vistos, "ningun apartado ganó: la prueba no ejercio nada"

    inv = base.invariantes()
    assert inv.get("ok") is True, inv
    logs = subprocess.run(
        ["docker", "compose", "logs", "--since", inicio_logs, "db"],
        cwd=RAIZ, capture_output=True, text=True, timeout=60,
    )
    if logs.returncode == 0:
        assert "deadlock detected" not in logs.stdout + logs.stderr, "PostgreSQL registro un interbloqueo"
