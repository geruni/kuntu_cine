"""Fase 3, T-021 y T-023: idempotencia del pago, rechazos y cortacircuitos.

Criterios: CA-RF-SIS-01-1, 01-2, 01-3; CA-RF-SIS-03-1, 03-2, 03-3; rechazos de
E07 §6.3 y S-10 (E09 §5.2).

Las pruebas del cortacircuitos reinician el escenario cada una (`base_fresco`):
su estado es global (Redis) y una apertura afectaria a las demas.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx
import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, estados, ids
from kc.compras import a_la_vez, clon, compra_de, crear_ok, esperar_estado_compra, nueva, obtener, pagar
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado
from kc.simulador import TARJETA_APROBADA, TARJETA_FONDOS, YAPE_APROBADO, YAPE_INVALIDO, Simulador

pytestmark = pytest.mark.fase3


# --- CA-RF-SIS-01: idempotencia ---------------------------------------------------
def test_CA_RF_SIS_01_1_diez_pagos_simultaneos_con_la_misma_clave_cobran_una_vez(
    base: Apoyo, sim: Simulador
) -> None:
    u, c, _ = nueva(base, ("A-1", "A-2"))
    token = sim.tokenizar("yape", YAPE_APROBADO)
    clave = str(uuid.uuid4())
    clones = [clon(u) for _ in range(10)]

    def tarea(cl: Usuario) -> Any:
        return lambda: pagar(cl, c["id"], "yape", clave=clave, token=token)[0]

    respuestas = a_la_vez([tarea(cl) for cl in clones])
    for r in respuestas:
        assert isinstance(r, httpx.Response), f"peticion sin respuesta: {r!r}"
        if r.status_code in (200, 202):
            assert compra_de(r)["id"] == c["id"], describir(r)
        else:
            assert codigo(r) == "IDEMPOTENCIA_EN_CURSO", describir(r)
    assert any(r.status_code in (200, 202) for r in respuestas if isinstance(r, httpx.Response))

    final = esperar_estado_compra(base, u, c["id"], ("completada",), maximo_s=10)
    assert len(final["entradas"]) == len(final["items"]) == 2, final
    assert len(sim.cargos_de(c["codigo"])) == 1, sim.cargos_de(c["codigo"])
    assert [x["clave_idempotencia"] for x in sim.cargos_de(c["codigo"])] == [final["pago"]["intento_pago_id"]]


def test_CA_RF_SIS_01_2_la_misma_clave_con_otro_token_es_conflicto(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("B-1",))
    r, clave = pagar(u, c["id"], "yape", YAPE_APROBADO, sim=sim)
    esperar_estado(r, 200)
    otro_token = sim.tokenizar("yape", YAPE_APROBADO)
    r2, _ = pagar(u, c["id"], "yape", clave=clave, token=otro_token)
    esperar_error(r2, "IDEMPOTENCIA_CONFLICTO")
    assert len(sim.cargos_de(c["codigo"])) == 1


def test_CA_RF_SIS_01_2_dos_claves_distintas_a_la_vez_cobran_una_vez(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("C-1",))
    t1, t2 = sim.tokenizar("yape", YAPE_APROBADO), sim.tokenizar("yape", YAPE_APROBADO)
    p1, p2 = clon(u), clon(u)
    r1, r2 = a_la_vez([
        lambda: pagar(p1, c["id"], "yape", token=t1)[0],
        lambda: pagar(p2, c["id"], "yape", token=t2)[0],
    ])
    assert isinstance(r1, httpx.Response) and isinstance(r2, httpx.Response), (r1, r2)
    codigos = sorted([str(r.status_code) if r.status_code < 400 else str(codigo(r)) for r in (r1, r2)])
    assert codigos == ["200", "ESTADO_INVALIDO"], f"{describir(r1)}\n{describir(r2)}"
    assert len(sim.cargos_de(c["codigo"])) == 1
    assert obtener(u, c["id"])["estado"] == "completada"


def test_CA_RF_SIS_01_3_repetir_un_pago_completado_da_la_misma_respuesta_sin_cobrar(
    base: Apoyo, sim: Simulador
) -> None:
    """"La misma respuesta" se compara en lo que identifica el resultado (estado,
    compra, entradas, total, intento): la lista `comprobantes` puede haber cambiado
    entre ambas llamadas si la respuesta se recalcula (duda 23)."""
    u, c, _ = nueva(base, ("D-1",))
    token = sim.tokenizar("yape", YAPE_APROBADO)
    r1, clave = pagar(u, c["id"], "yape", token=token)
    esperar_estado(r1, 200)
    r2, _ = pagar(u, c["id"], "yape", clave=clave, token=token)
    esperar_estado(r2, 200)
    a, b = compra_de(r1), compra_de(r2)
    for campo in ("id", "estado", "total", "codigo"):
        assert a[campo] == b[campo], (campo, a[campo], b[campo])
    assert [e["id"] for e in a["entradas"]] == [e["id"] for e in b["entradas"]]
    assert a["pago"]["intento_pago_id"] == b["pago"]["intento_pago_id"]
    assert len(sim.cargos_de(c["codigo"])) == 1


# --- rechazos (E07 §6.3; E09 §5.2; S-10) ---------------------------------------------
def test_E07_6_3_rechazo_reintentable_deja_la_compra_iniciada_y_otra_clave_paga(
    base: Apoyo, sim: Simulador
) -> None:
    u, c, _ = nueva(base, ("E-1",))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_FONDOS, sim=sim)
    esperar_error(r, "PAGO_RECHAZADO")
    datos = r.json()["datos"]
    assert datos["reintentable"] is True and datos["compra_estado"] == "iniciada", datos
    assert datos["intentos_restantes"] == 2, datos
    assert datos["motivo"] == "fondos_insuficientes", datos
    r2, _ = pagar(u, c["id"], "tarjeta", TARJETA_APROBADA, sim=sim)
    esperar_estado(r2, 200)
    assert compra_de(r2)["estado"] == "completada"


def test_S_10_tres_rechazos_dejan_la_compra_fallida_y_los_asientos_libres(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("F-1", "F-2"))
    fid = str(u.datos["funcion"]["funcion_id"])
    for restantes in (2, 1):
        r, _ = pagar(u, c["id"], "yape", YAPE_INVALIDO, sim=sim)
        esperar_error(r, "PAGO_RECHAZADO")
        assert r.json()["datos"]["intentos_restantes"] == restantes, describir(r)
        assert r.json()["datos"]["compra_estado"] == "iniciada", describir(r)
    r, _ = pagar(u, c["id"], "yape", YAPE_INVALIDO, sim=sim)
    esperar_error(r, "PAGO_RECHAZADO")
    assert r.json()["datos"]["compra_estado"] == "fallida", describir(r)
    assert obtener(u, c["id"])["estado"] == "fallida"
    assert estados(u, fid, ["F-1", "F-2"]) == {"F-1": "libre", "F-2": "libre"}


def test_E07_6_3_pago_con_el_apartado_vencido_es_apartado_vencido(base: Apoyo, sim: Simulador) -> None:
    """E09 §5.1: `ahora ≥ compra.vence_en` → `APARTADO_VENCIDO` (sin correr el trabajo)."""
    u, c, _ = nueva(base, ("G-1",))
    base.avanzar(481)
    r, _ = pagar(u, c["id"], sim=sim)
    esperar_error(r, "APARTADO_VENCIDO")
    assert sim.cargos_de(c["codigo"]) == []


# --- CA-RF-SIS-03: cortacircuitos ------------------------------------------------
def _seis_compras(apoyo: Apoyo) -> list[tuple[Usuario, dict[str, Any], dict[str, Any]]]:
    fn = apoyo.funcion()
    fid = str(fn["funcion_id"])
    usuarios = con_pase(apoyo, fid, 6, prefijo="cc")
    hechas = []
    for u, fila in zip(usuarios, "ABCDEF", strict=True):
        ap = apartar_ok(u, fid, ids(fn, [f"{fila}-1"]))
        hechas.append((u, crear_ok(u, ap), ap))
    return hechas


def _abrir_cortacircuitos(apoyo: Apoyo, sim: Simulador) -> tuple[list[tuple[Usuario, dict[str, Any], dict[str, Any]]], list[httpx.Response]]:
    """Con la pasarela caida, 5 pagos (de 5 compras distintas). Devuelve las 6
    compras y las 5 respuestas. Cada pago responde `202` (sin respuesta) o `503`."""
    compras = _seis_compras(apoyo)
    tokens = [sim.tokenizar("yape", YAPE_APROBADO) for _ in compras]
    sim.falla("caida")
    respuestas = []
    for (u, c, _), t in zip(compras[:5], tokens[:5], strict=True):
        r, _ = pagar(u, c["id"], "yape", token=t)
        respuestas.append(r)
        assert r.status_code in (202, 503), describir(r)  # F14 de V01 §4.4
        if r.status_code == 503:
            assert codigo(r) == "PASARELA_NO_DISPONIBLE", describir(r)
    compras[5][0].datos["token"] = tokens[5]
    return compras, respuestas


def test_CA_RF_SIS_03_1_tras_5_fallas_el_sexto_pago_se_rechaza_al_instante_sin_llamar(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    compras, _ = _abrir_cortacircuitos(base_fresco, sim)
    # La pasarela vuelve: si el sexto pago la llamara, quedaria un cargo registrado.
    sim.falla("ninguna")
    u, c, ap = compras[5]
    obtener(u, c["id"])  # deja abierta la conexion: se mide la ruta, no el saludo TLS
    inicio = time.monotonic()
    r, _ = pagar(u, c["id"], "yape", token=u.datos["token"])
    duracion = time.monotonic() - inicio - u.ultima_espera_s  # sin la pausa del ritmo (kc.http)
    esperar_error(r, "PASARELA_NO_DISPONIBLE")
    assert r.status_code == 503 and r.headers.get("Retry-After"), describir(r)
    assert duracion < 0.1, f"el sexto pago tardo {duracion * 1000:.0f} ms (meta < 100 ms)"
    assert sim.cargos_de(c["codigo"]) == [], "el sexto pago llego a la pasarela"
    apartado = esperar_estado(u.get(f"/apartados/{ap['id']}"), 200)
    assert apartado.get("apartado", apartado)["estado"] == "activo"
    assert obtener(u, c["id"])["estado"] == "iniciada"


def test_CA_RF_SIS_03_2_al_restablecerse_y_pasar_30_s_el_pago_se_procesa(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    """Se esperan 31 s de reloj real: E03 §7.4 no dice si los 30 s del
    cortacircuitos son del reloj de negocio (duda 22)."""
    compras, _ = _abrir_cortacircuitos(base_fresco, sim)
    sim.falla("ninguna")
    time.sleep(31)  # tiempo real del cortacircuitos (E09 §5.4)
    u, c, _ = compras[5]
    r, _ = pagar(u, c["id"], "yape", token=u.datos["token"])
    esperar_estado(r, 200)
    assert compra_de(r)["estado"] == "completada"
    # Cerrado: el siguiente tambien pasa (semiabierto → cerrado).
    otro = base_fresco.funcion()
    v, c2, _ = nueva(base_fresco, ("A-1",), fn=otro)
    r2, _ = pagar(v, c2["id"], sim=sim)
    esperar_estado(r2, 200)


def test_CA_RF_SIS_03_3_un_error_500_pasajero_se_resuelve_con_reintento_y_un_cargo(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    """E08 §5.4 no tiene un modo "una sola vez": se usa `error_500` con
    `duracion_seg: 1`, menor que los reintentos de E09 §5.4 (0,5 s y 1,5 s) (duda 21)."""
    u, c, _ = nueva(base_fresco, ("A-1",))
    token = sim.tokenizar("yape", YAPE_APROBADO)
    sim.falla("error_500", duracion_seg=1)
    r, _ = pagar(u, c["id"], "yape", token=token)
    esperar_estado(r, 200)
    assert compra_de(r)["estado"] == "completada"
    assert len(sim.cargos_de(c["codigo"])) == 1


# --- F14 de V01 §4.4 (va aqui: abre el cortacircuitos) -------------------------------
def test_CA_RF_CLI_08_1_F14_pasarela_caida_termina_sin_cobro(base_fresco: Apoyo, sim: Simulador) -> None:
    """Caida → `202` o `503`; tras 5 fallas, `PASARELA_NO_DISPONIBLE` inmediato
    (CA-RF-SIS-03-1); al vencer el apartado, `fallida` o `expirada`; sin cobro."""
    from kc.compras import cuadre_correcto, forzar, invariantes_de_pago

    compras, _ = _abrir_cortacircuitos(base_fresco, sim)
    u, c, _ = compras[5]
    r, _ = pagar(u, c["id"], "yape", token=u.datos["token"])
    esperar_error(r, "PASARELA_NO_DISPONIBLE")
    sim.falla("ninguna")
    base_fresco.avanzar(601)  # vence el apartado y su gracia; y pasan los 180 s de E09 §5.7 A
    forzar(base_fresco, "expirar_apartados")
    forzar(base_fresco, "conciliar_pagos")
    for v, cc, _ in compras:
        final = esperar_estado_compra(base_fresco, v, cc["id"], ("fallida", "expirada"), maximo_s=30,
                                      forzar_conciliacion=True, avanzar_seg=0)
        assert final["estado"] in ("fallida", "expirada"), final
        assert sim.cargos_de(cc["codigo"]) == [], f"cobro con la pasarela caida: {cc['codigo']}"
    cuadre_correcto(base_fresco)
    invariantes_de_pago(base_fresco)
