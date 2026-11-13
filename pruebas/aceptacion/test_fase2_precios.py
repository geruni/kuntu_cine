"""Fase 2, T-017 (y T-016 por la API): precios, versiones, aprobaciones, tipos
de entrada; sede nueva sin precios.

Criterios: CA-RF-GER-01-1; 02-1 a 3; 03-1 a 3; 04-1, 2; 05-1; 06-1, 2; 07-1;
08-1 a 3; 15-1, 2 (parte de precios); CA-RF-OPE-01-5.

Toda prueba que publica una version cambia los precios de todo el sistema:
usa `base_fresco` (su propio reinicio). Los precios "de ahora" se leen del
mapa, que no tiene cache; `GET /funciones/{id}` tiene cache de 10 s y se
consulta hasta ver el cambio (E07 §4).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from kc import precios as pr
from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids, mapa
from kc.flujos import LIMA, ahora_prueba, dia_lima_a_las, fecha, iso
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, hasta, items

pytestmark = pytest.mark.fase2

LIMA_SEDES = pr.SEDES_LIMA


def _ger(apoyo: Apoyo, correo: str = pr.GERENTE1) -> Usuario:
    return apoyo.personal(correo)


def _adulto_ahora(apoyo: Apoyo, fid: str, clase: str = "regular") -> str:
    (u,) = con_pase(apoyo, fid, prefijo="mira")
    return str(mapa(u, fid)["precios"][clase]["adulto"])


def _apartado_nuevo(apoyo: Apoyo, fid: str, etiqueta: str) -> dict[str, Any]:
    (u,) = con_pase(apoyo, fid, prefijo="precio")
    ap = apartar_ok(u, fid, ids(mapa(u, fid), [etiqueta]))
    ap["_usuario"] = u
    return ap


def _precios_apartado(ap: dict[str, Any]) -> dict[str, str]:
    return dict(ap["asientos"][0]["precios_por_tipo"])


# --- CA-RF-GER-02-1: los precios de la semilla ----------------------------------
CASOS_SEMILLA = [
    # alias, clase, adulto, reducido (nino = adulto_mayor = discapacidad, 30 %)
    ("fn_normal", "regular", "18.00", "12.50"),
    ("fn_lunes", "regular", "12.50", "9.00"),
    ("fn_sabado_noche", "regular", "20.50", "14.50"),
    ("fn_3d", "regular", "22.00", "15.50"),
    ("fn_prime", "prime", "35.00", "24.50"),
    ("fn_cusco", "regular", "15.00", "10.50"),
]


@pytest.mark.parametrize(("alias", "clase", "adulto", "reducido"), CASOS_SEMILLA)
def test_CA_RF_GER_02_1_precios_de_la_semilla(base: Apoyo, alias: str, clase: str, adulto: str, reducido: str) -> None:
    detalle = esperar_estado(Usuario().get(f"/funciones/{base.funcion_id(alias)}"), 200)
    p = detalle["precios"][clase]
    assert p["adulto"] == adulto, (alias, p)
    for tipo in ("nino", "adulto_mayor", "discapacidad"):
        assert p[tipo] == reducido, (alias, tipo, p)


def test_CA_RF_GER_02_2_sabado_noche_con_80_por_ciento_ocupado_es_23(base_fresco: Apoyo) -> None:
    from kc.asientos import ocupar_filas

    fid = base_fresco.funcion_id("fn_sabado_noche")
    (u,) = con_pase(base_fresco, fid)
    fn = {"funcion_id": fid, **mapa(u, fid)}
    ocupar_filas(base_fresco, fn, "ABCDEFGH")  # 8 × 15 = 120 de 150 = 80 %
    pr.esperar_precio(fid, "adulto", "23.00")
    assert pr.precios_publicos(fid)["nino"] == "16.00"
    assert _adulto_ahora(base_fresco, fid) == "23.00"


# --- CA-RF-GER-01-1, 02-3, 04: publicar y ver el efecto -------------------------
def test_CA_RF_GER_01_1_publicar_lima_2d_a_20(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, monto="20.00")
    pub = pr.publicar_vigente(base_fresco, ger, v)
    assert pub.get("estado", "aprobada") == "aprobada", pub  # +11 %: sin aprobacion
    fid = base_fresco.funcion_id("fn_normal")
    pr.esperar_precio(fid, "adulto", "20.00")
    assert _adulto_ahora(base_fresco, fid) == "20.00"


def test_CA_RF_GER_02_3_piso_15_gana_al_descuento_de_lunes(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, piso="15.00")
    pr.publicar_vigente(base_fresco, ger, v)
    fid = base_fresco.funcion_id("fn_lunes")
    pr.esperar_precio(fid, "adulto", "15.00")  # 18 × 0,7 = 12,60 → piso 15,00


def test_CA_RF_GER_02_3_techo_20_gana_al_recargo_de_50(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, techo="20.00")
    v["reglas"].append(pr.regla("Recargo de prueba", "50.00"))
    pr.publicar_vigente(base_fresco, ger, v)  # regla nueva de +50: la aprueba gerente2
    fid = base_fresco.funcion_id("fn_normal")
    pr.esperar_precio(fid, "adulto", "20.00")  # 18 × 1,5 = 27 → techo 20


def _dos_descuentos_en_lunes(apoyo: Apoyo, tope: str | None) -> str:
    """Regla de lunes (−30 %) + una nueva de −40 % los lunes. El piso baja a
    5,00 para que se vea el tope: con piso 9,00 (semilla) el piso solo ya
    daria 9,00 y la prueba no distinguiria tope de piso."""
    ger = _ger(apoyo)
    v = pr.borrador(ger)
    pr.fijar_base(apoyo, v, LIMA_SEDES, piso="5.00")
    v["reglas"].append(pr.regla("Lunes extra", "-40.00", dias_semana=[1]))
    if tope is not None:
        v["tope_descuento_pct"] = tope
    pr.publicar_vigente(apoyo, ger, v)
    return apoyo.funcion_id("fn_lunes")


def test_CA_RF_GER_04_1_tope_50_deja_9_y_no_7_50(base_fresco: Apoyo) -> None:
    fid = _dos_descuentos_en_lunes(base_fresco, None)
    pr.esperar_precio(fid, "adulto", "9.00")  # 0,7 × 0,6 = 0,42 → tope 0,50


def test_CA_RF_GER_04_2_tope_30_deja_12_50(base_fresco: Apoyo) -> None:
    fid = _dos_descuentos_en_lunes(base_fresco, "30.00")
    pr.esperar_precio(fid, "adulto", "12.50")  # factor minimo 0,70 → 12,60 → 12,50


# --- CA-RF-GER-03: validacion al guardar ------------------------------------------
@pytest.mark.parametrize(
    ("campo", "valor", "esperado"),
    [
        ("monto", "18.5", "VALIDACION"),
        ("monto", "18.505", "VALIDACION"),
        ("monto", "18.30", "PRECIO_INVALIDO"),
        ("piso", "0.00", "PRECIO_INVALIDO"),
        ("piso", "19.00", "PRECIO_INVALIDO"),
    ],
)
def test_CA_RF_GER_03_1_montos_invalidos(base: Apoyo, campo: str, valor: str, esperado: str) -> None:
    ger = _ger(base)
    v = pr.borrador(ger)
    pr.fijar_base(base, v, ("LOL",), **{campo: valor})
    r = pr.guardar(ger, v)
    esperar_error(r, esperado)
    if esperado == "PRECIO_INVALIDO":
        assert pr.precio_errores(r), f"PRECIO_INVALIDO sin datos.errores{describir(r)}"


def test_CA_RF_GER_03_2_piso_050_con_tipo_de_80_por_ciento(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    tipo = {
        "codigo": "promo_grande",
        "abreviatura": "PG",
        "nombre": "Promocion grande",
        "descuento_pct": _pct(ger, "80"),
        "documento_texto": "Cupon de la promocion",
    }
    esperar_estado(ger.post("/admin/tipos-entrada", json=tipo), 201)
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, ("LOL",), piso="0.50")
    r = pr.guardar(ger, v)
    if r.status_code == 200:  # E09 §2.5 valida al guardar y al publicar
        r = pr.publicar(ger, v["id"], pr.en(base_fresco))
    esperar_error(r, "PRECIO_INVALIDO")  # 0,50 × 0,2 = 0,10 → 0,00


@pytest.mark.parametrize("ajuste", ["-100.00", "-150.00"])
def test_CA_RF_GER_03_3_ajuste_de_menos_100_o_menos(base: Apoyo, ajuste: str) -> None:
    ger = _ger(base)
    v = pr.borrador(ger)
    v["reglas"].append(pr.regla("Regla imposible", ajuste))
    esperar_error(pr.guardar(ger, v), "PRECIO_INVALIDO")


# --- CA-RF-GER-05-1: simulacion ---------------------------------------------------
def _jueves_de_la_semana(fid: str) -> str:
    """Semana de cine: jueves a miercoles (E09 §15.3, E06 §12)."""
    inicio = fecha(esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["inicia_en"]).astimezone(LIMA).date()
    return (inicio - timedelta(days=(inicio.isoweekday() - 4) % 7)).isoformat()


def test_CA_RF_GER_05_1_simular_no_cambia_lo_vigente(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    fid = base_fresco.funcion_id("fn_normal")
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, monto="20.00")
    pr.guardar_ok(ger, v)
    sim = esperar_estado(
        ger.post(f"/admin/versiones-precios/{v['id']}/simulacion", json={"semana_inicio": _jueves_de_la_semana(fid)}),
        200,
    )
    filas = [d for d in sim["detalle"] if str(d["funcion_id"]) == fid]
    assert filas, f"fn_normal no esta en la simulacion de su semana ({sim.get('funciones_evaluadas')} evaluadas)"
    d = filas[0]
    for campo in ("precio_adulto_actual", "precio_adulto_nuevo", "reglas_aplicadas", "tope_aplicado", "limite_aplicado"):
        assert campo in d, (campo, d)
    assert (d["precio_adulto_actual"], d["precio_adulto_nuevo"]) == ("18.00", "20.00"), d
    assert d["reglas_aplicadas"] == [] and d["tope_aplicado"] is False and d["limite_aplicado"] is None, d

    assert pr.obtener(ger, v["id"])["estado"] == "borrador"
    assert _adulto_ahora(base_fresco, fid) == "18.00"
    assert pr.precios_publicos(fid)["adulto"] == "18.00"


# --- CA-RF-GER-06: vigencia y volver atras -------------------------------------------
def test_CA_RF_GER_06_1_rige_desde_su_fecha(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    fid = base_fresco.funcion_id("fn_normal")
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, monto="20.00")
    pr.guardar_ok(ger, v)
    esperar_estado(pr.publicar(ger, v["id"], pr.en(base_fresco, 3600)), 200)
    assert _adulto_ahora(base_fresco, fid) == "18.00"

    base_fresco.avanzar(3600)
    hasta(lambda: _adulto_ahora(base_fresco, fid) == "20.00", 20, cada_s=1, mensaje="adulto 20,00 tras 1 h")
    pr.esperar_precio(fid, "adulto", "20.00")


def _version_1(apoyo: Apoyo, ger: Usuario) -> str:
    vid = apoyo.semilla().get("version_precios_id")
    if vid:
        return str(vid)
    return str(esperar_estado(ger.get("/admin/versiones-precios"), 200)["vigente_id"])


def test_CA_RF_GER_06_2_volver_a_la_version_1(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    fid = base_fresco.funcion_id("fn_normal")
    v1 = _version_1(base_fresco, ger)
    v2 = pr.borrador(ger)
    pr.fijar_base(base_fresco, v2, LIMA_SEDES, monto="20.00")
    pr.publicar_vigente(base_fresco, ger, v2)
    pr.esperar_precio(fid, "adulto", "20.00")

    v3 = pr.borrador(ger, basada_en_id=v1, nota="Volver a la version 1")
    assert str(v3["basada_en_id"]) == v1, v3
    pr.publicar_vigente(base_fresco, ger, v3)
    pr.esperar_precio(fid, "adulto", "18.00")

    intermedia = pr.obtener(ger, v2["id"])
    lol = base_fresco.sede_id("LOL")
    montos = {pb["monto"] for pb in intermedia["precios_base"] if str(pb["sede_id"]) == lol and pb["formato"] == "2D" and pb["clase_precio"] == "regular"}
    assert montos == {"20.00"}, intermedia
    lista = esperar_estado(ger.get("/admin/versiones-precios"), 200)
    assert {v1, v2["id"], v3["id"]} <= {str(x["id"]) for x in items(lista)}, lista
    assert str(lista["vigente_id"]) == v3["id"], lista


# --- CA-RF-GER-07-1: el precio se congela al apartar -------------------------------
def _apartado_y_version_25(apoyo: Apoyo) -> tuple[str, dict[str, Any]]:
    fid = apoyo.funcion_id("fn_normal")
    ap = _apartado_nuevo(apoyo, fid, "C-15")
    assert _precios_apartado(ap)["adulto"] == "18.00", ap
    ger = _ger(apoyo)
    v = pr.borrador(ger)
    pr.fijar_base(apoyo, v, LIMA_SEDES, monto="25.00")
    pr.publicar_vigente(apoyo, ger, v)  # +38,9 %: la aprueba gerente2
    hasta(lambda: _adulto_ahora(apoyo, fid) == "25.00", 20, cada_s=1, mensaje="rige 25,00")
    return fid, ap


def test_CA_RF_GER_07_1_el_apartado_conserva_18_y_uno_nuevo_trae_25(base_fresco: Apoyo) -> None:
    fid, ap = _apartado_y_version_25(base_fresco)
    u: Usuario = ap["_usuario"]
    actual = esperar_estado(u.get(f"/apartados/{ap['id']}"), 200)
    actual = actual.get("apartado", actual)
    assert _precios_apartado(actual)["adulto"] == "18.00", actual
    nuevo = _apartado_nuevo(base_fresco, fid, "D-15")
    assert _precios_apartado(nuevo)["adulto"] == "25.00", nuevo


def test_CA_RF_GER_07_1_la_compra_del_apartado_cobra_18(base_fresco: Apoyo) -> None:
    """Espera T-023 (`POST /compras`)."""
    _fid, ap = _apartado_y_version_25(base_fresco)
    u: Usuario = ap["_usuario"]
    r = u.post(
        "/compras",
        json={
            "apartado_id": ap["id"],
            "items": [{"asiento_id": ap["asientos"][0]["asiento_id"], "tipo_entrada": "adulto"}],
            "comprobante": {"tipo": "boleta", "dni": None},
            "correo_entrega": None,
        },
    )
    compra = esperar_estado(r, 201)
    compra = compra.get("compra", compra)
    assert compra["total"] == "18.00", compra
    assert compra["items"][0]["precio"] == "18.00", compra


# --- CA-RF-GER-08: cambios grandes y aprobaciones -----------------------------------
def _pedir_24(apoyo: Apoyo) -> tuple[Usuario, dict[str, Any], dict[str, Any]]:
    ger = _ger(apoyo)
    v = pr.borrador(ger)
    pr.fijar_base(apoyo, v, LIMA_SEDES, monto="24.00")
    pr.guardar_ok(ger, v)
    r = pr.publicar(ger, v["id"], pr.en(apoyo))
    assert r.status_code == 202 and codigo(r) == "REQUIERE_APROBACION", describir(r)
    return ger, v, r.json()


def test_CA_RF_GER_08_1_mas_de_30_por_ciento_requiere_aprobacion(base_fresco: Apoyo) -> None:
    ger, v, solicitud = _pedir_24(base_fresco)
    assert solicitud.get("solicitud_aprobacion_id"), solicitud
    assert pr.obtener(ger, v["id"])["estado"] == "pendiente_aprobacion"
    fid = base_fresco.funcion_id("fn_normal")
    assert _adulto_ahora(base_fresco, fid) == "18.00"
    pendientes = items(esperar_estado(_ger(base_fresco, pr.GERENTE2).get("/admin/aprobaciones", params={"estado": "pendiente"}), 200))
    assert str(solicitud["solicitud_aprobacion_id"]) in {str(p["id"]) for p in pendientes}, pendientes


def test_CA_RF_GER_08_1_gerente2_recibe_la_notificacion(base_fresco: Apoyo) -> None:
    """Espera T-027 (bandeja de notificaciones, E08 §2 `aprobacion_pendiente`)."""
    _ger1, _v, solicitud = _pedir_24(base_fresco)
    g2 = _ger(base_fresco, pr.GERENTE2)

    def llego() -> bool:
        r = g2.get("/yo/notificaciones")
        if r.status_code != 200:
            return False
        texto = r.text
        return "aprobacion" in texto or str(solicitud["solicitud_aprobacion_id"]) in texto

    hasta(llego, 15, cada_s=1, mensaje="notificacion de aprobacion pendiente para gerente2")


def test_CA_RF_GER_08_2_nadie_aprueba_lo_suyo_y_otro_gerente_si(base_fresco: Apoyo) -> None:
    ger1, v, solicitud = _pedir_24(base_fresco)
    sid = str(solicitud["solicitud_aprobacion_id"])
    esperar_error(pr.aprobar(base_fresco, sid, pr.GERENTE1), "AUTOAPROBACION_PROHIBIDA")
    assert pr.obtener(ger1, v["id"])["estado"] == "pendiente_aprobacion"

    esperar_estado(pr.aprobar(base_fresco, sid, pr.GERENTE2), 200)
    assert pr.obtener(ger1, v["id"])["estado"] == "aprobada"
    pr.esperar_precio(base_fresco.funcion_id("fn_normal"), "adulto", "24.00")
    # CB-63: resolverla otra vez ya no es posible.
    esperar_error(pr.aprobar(base_fresco, sid, pr.GERENTE2), "ESTADO_INVALIDO")


def test_CA_RF_GER_08_2_quedan_en_auditoria_la_solicitud_y_la_aprobacion(base_fresco: Apoyo) -> None:
    """Espera T-046 (`GET /admin/auditoria`). E02 §15 no tiene una accion de
    "solicitud": se exigen dos registros sobre la version o la solicitud, uno de
    ellos `precio.version_aprobada` (ver duda en avance/verificadora.md)."""
    _ger1, v, solicitud = _pedir_24(base_fresco)
    sid = str(solicitud["solicitud_aprobacion_id"])
    esperar_estado(pr.aprobar(base_fresco, sid, pr.GERENTE2), 200)
    finanzas = base_fresco.personal("finanzas@prueba.kuntur")
    registros = items(esperar_estado(finanzas.get("/admin/auditoria", params={"limite": 200}), 200))
    propios = [x for x in registros if str(x.get("entidad_id")) in (v["id"], sid)]
    acciones = [x["accion"] for x in propios]
    assert len(propios) >= 2 and "precio.version_aprobada" in acciones, acciones


def test_CA_RF_GER_08_3_umbral_de_30_por_ciento(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    # 18 → 23 (+27,8 %): se publica directo.
    v = pr.borrador(ger)
    pr.fijar_base(base_fresco, v, LIMA_SEDES, monto="23.00")
    pr.guardar_ok(ger, v)
    esperar_estado(pr.publicar(ger, v["id"], pr.en(base_fresco)), 200)
    pr.esperar_precio(base_fresco.funcion_id("fn_normal"), "adulto", "23.00")

    # Regla nueva de −35 %: cambio de 35 puntos contra 0 → aprobacion.
    v = pr.borrador(ger)
    v["reglas"].append(pr.regla("Descuento grande", "-35.00", dias_semana=[7]))
    pr.guardar_ok(ger, v)
    r = pr.publicar(ger, v["id"], pr.en(base_fresco))
    assert r.status_code == 202 and codigo(r) == "REQUIERE_APROBACION", describir(r)

    # Regla nueva de −25 %: no.
    v = pr.borrador(ger)
    v["reglas"].append(pr.regla("Descuento chico", "-25.00", dias_semana=[7]))
    pr.guardar_ok(ger, v)
    esperar_estado(pr.publicar(ger, v["id"], pr.en(base_fresco)), 200)


# --- CA-RF-GER-15: tipos de entrada --------------------------------------------------
def _tipos(ger: Usuario) -> dict[str, dict[str, Any]]:
    return {t["codigo"]: t for t in items(esperar_estado(ger.get("/admin/tipos-entrada"), 200))}


def _pct(ger: Usuario, valor: str) -> Any:
    """E07 no fija si `descuento_pct` es texto o numero: se imita lo que da el GET."""
    ejemplo = _tipos(ger)["nino"]["descuento_pct"]
    if isinstance(ejemplo, str):
        return f"{Decimal(valor):.2f}"
    return int(valor) if Decimal(valor) == int(Decimal(valor)) else float(valor)


def _cuerpo_put(t: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    campos = ("nombre", "descuento_pct", "requiere_documento", "documento_texto", "activo")
    return {**{c: t[c] for c in campos}, **cambios}


def test_CA_RF_GER_15_1_nino_al_40_por_ciento(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    nino = _tipos(ger)["nino"]
    esperar_estado(ger.put("/admin/tipos-entrada/nino", json=_cuerpo_put(nino, descuento_pct=_pct(ger, "40"))), 200)
    fid = base_fresco.funcion_id("fn_normal")
    ap = _apartado_nuevo(base_fresco, fid, "B-15")
    assert _precios_apartado(ap)["nino"] == "11.00", ap  # 18 × 0,6 = 10,80 → 11,00


def test_CA_RF_GER_15_1_adulto_no_se_descuenta_ni_se_desactiva(base: Apoyo) -> None:
    ger = _ger(base)
    adulto = _tipos(ger)["adulto"]
    esperar_error(ger.put("/admin/tipos-entrada/adulto", json=_cuerpo_put(adulto, descuento_pct=_pct(ger, "10"), requiere_documento=True, documento_texto="DNI")), "VALIDACION")
    esperar_error(ger.put("/admin/tipos-entrada/adulto", json=_cuerpo_put(adulto, activo=False)), "VALIDACION")
    assert _tipos(ger)["adulto"]["activo"] is True


def _estudiante(ger: Usuario, **cambios: Any) -> dict[str, Any]:
    return {
        "codigo": "estudiante",
        "abreviatura": "ES",
        "nombre": "Estudiante",
        "descuento_pct": _pct(ger, "20"),
        "documento_texto": "Carné universitario vigente",
        **cambios,
    }


def test_CA_RF_GER_15_2_tipo_estudiante_nuevo(base_fresco: Apoyo) -> None:
    ger = _ger(base_fresco)
    esperar_estado(ger.post("/admin/tipos-entrada", json=_estudiante(ger)), 201)
    creado = _tipos(ger)["estudiante"]
    assert creado.get("revendible") in (None, False), creado  # un tipo nuevo nunca es revendible
    fid = base_fresco.funcion_id("fn_normal")
    ap = _apartado_nuevo(base_fresco, fid, "B-1")
    assert _precios_apartado(ap).get("estudiante") == "14.50", ap  # 18 × 0,8 = 14,40 → 14,50


@pytest.mark.parametrize(
    "caso",
    ["descuento_sin_documento", "abreviatura_CO", "codigo_repetido"],
)
def test_CA_RF_GER_15_2_tipos_invalidos(base_fresco: Apoyo, caso: str) -> None:
    ger = _ger(base_fresco)
    if caso == "descuento_sin_documento":
        cuerpo = _estudiante(ger, codigo="docente", abreviatura="DO", documento_texto=None)
    elif caso == "abreviatura_CO":
        cuerpo = _estudiante(ger, codigo="colegio", abreviatura="CO")
    else:
        esperar_estado(ger.post("/admin/tipos-entrada", json=_estudiante(ger)), 201)
        cuerpo = _estudiante(ger, abreviatura="EX")
    esperar_error(ger.post("/admin/tipos-entrada", json=cuerpo), "VALIDACION")


# --- CA-RF-OPE-01-5: sede nueva sin precios ------------------------------------------
def test_CA_RF_OPE_01_5_sede_piu_no_vende_hasta_tener_precios(base_fresco: Apoyo) -> None:
    ope_lol = base_fresco.personal("operaciones.lol@prueba.kuntur")
    sede = esperar_estado(
        ope_lol.post(
            "/admin/sedes",
            json={"codigo": "PIU", "nombre": "Piura", "ciudad": "Piura", "zona_precio": "provincia", "direccion": "Av. Grau 123"},
        ),
        201,
    )
    piu = str(sede.get("sede", sede)["id"])

    # La sala la crea operaciones de esa sede (`catalogo.administrar` es por sede):
    # el admin pasa a operaciones.cus a PIU y se pide una sesion nueva (RF-ADM-01).
    admin = base_fresco.personal("admin@prueba.kuntur")
    ope_cus_id = base_fresco.cuenta_id("operaciones.cus@prueba.kuntur")
    esperar_estado(admin.patch(f"/admin/personal/{ope_cus_id}", json={"sede_id": piu}), 200, 204)
    ope = base_fresco.personal("operaciones.cus@prueba.kuntur")
    sala = esperar_estado(ope.post("/admin/salas", json={"sede_id": piu, "numero": 1, "tipo": "regular"}), 201)
    sala_id = str(sala.get("sala", sala)["id"])
    asientos = [{"fila": f, "numero": n, "columna": n, "tipo": "regular"} for f in "AB" for n in range(1, 9)]
    r = ope.put(f"/admin/salas/{sala_id}/asientos", json={"asientos": asientos})
    assert r.status_code in (200, 204), describir(r)

    inicia = dia_lima_a_las(ahora_prueba(base_fresco), 25, 15)
    funcion = {
        "pelicula_id": base_fresco.pelicula_id("andes"),
        "sala_id": sala_id,
        "inicia_en": iso(inicia),
        "formato": "2D",
        "idioma": "doblada",
    }
    esperar_error(ope.post("/admin/funciones", json=funcion), "VALIDACION")

    ger = _ger(base_fresco)
    v = pr.borrador(ger)
    v["precios_base"].append({"sede_id": piu, "formato": "2D", "clase_precio": "regular", "monto": "15.00", "piso": "7.50", "techo": "22.50"})
    pr.publicar_vigente(base_fresco, ger, v)

    def crear() -> bool:
        r = ope.post("/admin/funciones", json=funcion)
        assert r.status_code in (201, 422), describir(r)
        return r.status_code == 201

    hasta(crear, 20, cada_s=1, mensaje="crear la funcion en PIU tras publicar sus precios")


def test_CA_RF_OPE_01_5_codigo_repetido_y_cajero(base: Apoyo) -> None:
    ope = base.personal("operaciones.lol@prueba.kuntur")
    cuerpo = {"codigo": "LOL", "nombre": "Otra", "ciudad": "Lima", "zona_precio": "lima", "direccion": "Calle 1"}
    esperar_error(ope.post("/admin/sedes", json=cuerpo), "VALIDACION")
    cajero = base.personal("cajero.lol@prueba.kuntur")
    esperar_error(cajero.post("/admin/sedes", json={**cuerpo, "codigo": "QQQ"}), "SIN_PERMISO")
