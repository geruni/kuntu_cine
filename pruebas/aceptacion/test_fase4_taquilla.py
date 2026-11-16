"""Fase 4, T-030: venta en taquilla con el canal `taquilla`.

Criterios: CA-RF-TAQ-01-1 a 01-4 (CB-08, CB-19, RN-06); CA-RF-TAQ-02-1, 02-2
(RN-22); CA-RF-TAQ-03-1; CA-RF-TAQ-06-1 (RN-26); RN-17 de V02 §11
(regularizacion de tarifa, E09 §17.3); permisos por sede (E07 §1 "(sede)":
la sede se lee del recurso, no de la peticion).

`fn_normal` (dia D, 17:00) tiene adulto 18,00 y nino 12,50 (V03 §3.4). Cada
prueba usa su propia fila de asientos. La prueba que mueve el reloj y la que
reinicia el escenario van al final.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar, con_pase, ids, mapa, por_etiqueta
from kc.caja import Caja, soles
from kc.compras import _compra, completada, forzar, nueva
from kc.flujos import ahora_prueba, fecha
from kc.qr import llaves_actuales
from kc.http import (
    Usuario,
    codigo,
    describir,
    esperar_error,
    esperar_estado,
    hasta,
    items,
)
from kc.ingreso import Lector
from kc.qr import carga, firma_valida

pytestmark = pytest.mark.fase4


@pytest.fixture(scope="module")
def cajero_lol(base: Apoyo) -> Iterator[Caja]:
    c = Caja(base, "LOL")
    c.turno_nuevo("500.00")
    yield c
    c.cerrar_si_hay()


@pytest.fixture
def caja(cajero_lol: Caja) -> Iterator[Caja]:
    """El cajero de LOL con turno abierto (lo abre si una prueba anterior lo cerro)."""
    if cajero_lol.actual().status_code != 200:
        cajero_lol.abrir_ok("500.00")
    yield cajero_lol
    cajero_lol.liberar_apartados()


@pytest.fixture(scope="module")
def llaves() -> dict[str, str]:
    cuerpo = {"llaves": llaves_actuales(Usuario())}
    return {ll["kid"]: ll["clave_publica"] for ll in cuerpo["llaves"]}


def _fn(apoyo: Apoyo, alias: str = "fn_normal") -> str:
    return apoyo.funcion_id(alias)


def _ids(caja: Caja, fid: str, etiquetas: list[str]) -> list[str]:
    return ids(mapa(caja.u, fid), etiquetas)


def _web(apoyo: Apoyo, fid: str) -> Usuario:
    (u,) = con_pase(apoyo, fid, prefijo="web")
    return u


# --- CA-RF-TAQ-01-1 --------------------------------------------------------------------
def test_CA_RF_TAQ_01_1_el_cajero_ve_el_mismo_mapa_y_precios_que_la_web(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    web = _web(base, fid)
    m_web, m_caja = mapa(web, fid), mapa(caja.u, fid)
    assert m_caja["precios"] == m_web["precios"], (m_caja["precios"], m_web["precios"])
    assert m_web["precios"]["regular"]["adulto"] == "18.00"
    estados_web = {a["etiqueta"]: a["estado"] for a in m_web["asientos"]}
    estados_caja = {a["etiqueta"]: a["estado"] for a in m_caja["asientos"]}
    assert estados_caja == estados_web


# --- CA-RF-TAQ-01-2 (CB-08) ---------------------------------------------------------------
def test_CA_RF_TAQ_01_2_asiento_apartado_en_la_web_no_lo_aparta_el_cajero(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    web = _web(base, fid)
    asientos = _ids(caja, fid, ["H-1", "H-2"])
    esperar_estado(apartar(web, fid, asientos), 201)
    p = por_etiqueta(mapa(caja.u, fid))
    assert p["H-1"]["estado"] == p["H-2"]["estado"] == "apartado"
    esperar_error(caja.apartar(fid, asientos), "ASIENTO_NO_DISPONIBLE")


def test_CA_RF_TAQ_01_2_asiento_apartado_por_el_cajero_no_lo_aparta_la_web(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    asientos = _ids(caja, fid, ["H-14", "H-15"])
    caja.apartar_ok(fid, asientos)
    web = _web(base, fid)
    esperar_error(apartar(web, fid, asientos), "ASIENTO_NO_DISPONIBLE")


# --- CA-RF-TAQ-01-3 ------------------------------------------------------------------------
def test_CA_RF_TAQ_01_3_asiento_aislado_igual_que_la_web(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    asientos = _ids(caja, fid, ["F-2", "F-3", "F-4"])  # deja F-1 solo junto al pasillo (E09 §3.1)
    r_web = apartar(_web(base, fid), fid, asientos)
    r_caja = caja.apartar(fid, asientos)
    esperar_error(r_web, "ASIENTO_AISLADO")
    esperar_error(r_caja, "ASIENTO_AISLADO")


def test_CA_RF_TAQ_01_3_limite_de_asientos_igual_que_la_web(base: Apoyo, caja: Caja) -> None:
    """Duda 16: con 11 asientos podria responderse `VALIDACION` por el esquema
    (`asiento_ids: [1..10]`). El criterio pide `LIMITE_ASIENTOS` en los dos canales."""
    fid = _fn(base)
    asientos = _ids(caja, fid, [f"G-{n}" for n in range(1, 12)])
    r_web = apartar(_web(base, fid), fid, asientos)
    r_caja = caja.apartar(fid, asientos)
    assert codigo(r_caja) == codigo(r_web), (describir(r_web), describir(r_caja))
    esperar_error(r_caja, "LIMITE_ASIENTOS")


# --- CA-RF-TAQ-01-4 (CB-19, RN-06) ---------------------------------------------------------
def test_CA_RF_TAQ_01_4_fn_empezada_la_web_no_vende_y_el_cajero_si(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base, "fn_empezada")
    asientos = _ids(caja, fid, ["A-1", "A-2"])
    esperar_error(apartar(_web(base, fid), fid, asientos), "VENTA_CERRADA")
    c = caja.vender(fid, asientos, medio="efectivo")
    assert c["estado"] == "completada" and c["canal"] == "taquilla", c
    assert len(c["entradas"]) == 2


def test_CA_RF_TAQ_01_4_fn_tardia_el_cajero_recibe_VENTA_CERRADA(base: Apoyo) -> None:
    cus = Caja(base, "CUS")
    cus.turno_nuevo("100.00")
    try:
        fid = base.funcion_id("fn_tardia")
        esperar_error(cus.apartar(fid, ids(mapa(cus.u, fid), ["A-1", "A-2"])), "VENTA_CERRADA")
    finally:
        cus.cerrar_si_hay()


# --- permisos por sede (E07 §1, E10 §4) -------------------------------------------------------
def test_E10_4_cajero_de_LOL_no_vende_una_funcion_de_CUS(base: Apoyo, caja: Caja) -> None:
    """La sede se lee de la funcion (del recurso), no de la peticion."""
    fid = base.funcion_id("fn_cusco")
    esperar_error(caja.u.get(f"/funciones/{fid}/mapa"), "SIN_PERMISO")
    # Ids reales de asientos de CUS, tomados por el cajero de esa sede.
    cus = Caja(base, "CUS")
    asientos = ids(mapa(cus.u, fid), ["B-1", "B-2"])
    esperar_error(caja.apartar(fid, asientos), "SIN_PERMISO")


def test_E10_4_cajero_de_LOL_no_busca_ni_regulariza_entradas_de_CUS(base: Apoyo, caja: Caja) -> None:
    fid = base.funcion_id("fn_cusco")
    (cli,) = con_pase(base, fid, prefijo="cus")
    c = completada(base, cli, fid, ["C-1"], ["nino"])
    esperar_error(caja.buscar(c["codigo"]), "SIN_PERMISO")
    esperar_error(caja.regularizar(c["entradas"][0]["id"]), "SIN_PERMISO")


# --- CA-RF-TAQ-02-1 ------------------------------------------------------------------------
def test_CA_RF_TAQ_02_1_efectivo_con_vuelto_y_movimiento_de_caja(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    antes = caja.actual_ok()
    ap = caja.apartar_ok(fid, _ids(caja, fid, ["A-1", "A-2"]))
    c = caja.crear(ap)
    assert c["total"] == "36.00", c
    r = caja.pagar_efectivo(c["id"], "50.00")
    pagada = _compra(esperar_estado(r, 200))
    assert pagada["estado"] == "completada", pagada
    assert pagada.get("vuelto") == "14.00", describir(r)
    assert pagada["pago"]["medio"] == "efectivo" and pagada["pago"]["estado"] == "aprobado", pagada["pago"]
    despues = caja.actual_ok()
    assert soles(despues["ventas"]["efectivo"]) - soles(antes["ventas"]["efectivo"]) == Decimal("36.00"), despues
    assert soles(despues["efectivo_esperado"]) - soles(antes["efectivo_esperado"]) == Decimal("36.00"), despues


# --- CA-RF-TAQ-02-2 (RN-22) ------------------------------------------------------------------
def test_CA_RF_TAQ_02_2_un_cliente_web_no_paga_en_efectivo(base: Apoyo) -> None:
    import uuid

    u, c, _ = nueva(base, ("E-1", "E-2"))
    r = u.post(
        f"/compras/{c['id']}/pagos",
        json={"medio": "efectivo", "monto_recibido": "100.00"},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )
    esperar_error(r, "VALIDACION")
    assert _compra(esperar_estado(u.get(f"/compras/{c['id']}"), 200))["estado"] == "iniciada"


def test_CA_RF_TAQ_02_2_monto_recibido_menor_al_total_da_VALIDACION(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    antes = caja.actual_ok()
    ap = caja.apartar_ok(fid, _ids(caja, fid, ["B-1", "B-2"]))
    c = caja.crear(ap)
    esperar_error(caja.pagar_efectivo(c["id"], "35.99"), "VALIDACION")
    assert _compra(esperar_estado(caja.u.get(f"/compras/{c['id']}"), 200))["estado"] == "iniciada"
    assert caja.actual_ok()["efectivo_esperado"] == antes["efectivo_esperado"]
    pagada = _compra(esperar_estado(caja.pagar_efectivo(c["id"], "36.00"), 200))
    assert pagada["estado"] == "completada" and pagada.get("vuelto") == "0.00", pagada
    caja.apartados.remove(ap["id"])


# --- CA-RF-TAQ-03-1 ------------------------------------------------------------------------
def test_CA_RF_TAQ_03_1_entradas_con_qr_y_busqueda_por_codigo(
    base: Apoyo, caja: Caja, llaves: dict[str, str]
) -> None:
    fid = _fn(base)
    c = caja.vender(fid, _ids(caja, fid, ["C-1", "C-2", "C-3", "C-4"]), tipos=["adulto", "nino", "adulto", "nino"])
    assert len(c["entradas"]) == 4
    for e in c["entradas"]:
        assert e["estado"] == "vigente" and e["token_qr"], e
        kid = e["token_qr"].split(".")[1]
        assert firma_valida(e["token_qr"], llaves[kid]), e["token_qr"][:40]
    encontrada = _compra(esperar_estado(caja.buscar(c["codigo"]), 200))
    assert encontrada["id"] == c["id"]
    assert {e["id"]: e["token_qr"] for e in encontrada["entradas"]} == {e["id"]: e["token_qr"] for e in c["entradas"]}
    una = esperar_estado(caja.u.get(f"/entradas/{c['entradas'][0]['id']}"), 200)
    assert una["token_qr"] == c["entradas"][0]["token_qr"]
    esperar_error(caja.buscar("KC-ZZZZZZZZ"), "NO_ENCONTRADO")


# --- CA-RF-TAQ-06-1 (RN-26) ------------------------------------------------------------------
def test_CA_RF_TAQ_06_1_venta_anonima_valida_en_puerta(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base, "fn_ingreso")  # ventana de ingreso abierta (V03 §3.6)
    c = caja.vender(fid, _ids(caja, fid, ["A-1", "A-2"]), medio="efectivo")
    assert c.get("cuenta_id") is None, f"la venta anonima no debe tener cuenta: {c.get('cuenta_id')}"
    assert c["canal"] == "taquilla", c
    lector = Lector(base)
    lector.registrar_ok()
    res = lector.validar_ok(c["entradas"][0]["token_qr"], [fid])
    assert res["resultado"] == "aceptada", res


# --- RN-17: regularizacion de tarifa (E09 §17.3) ------------------------------------------------
def _entrada(caja: Caja, entrada_id: str) -> dict[str, Any]:
    return esperar_estado(caja.u.get(f"/entradas/{entrada_id}"), 200)


def test_RN_17_regularizar_nino_paga_5_50_y_la_entrada_pasa_a_adulto(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    venta = caja.vender(fid, _ids(caja, fid, ["I-1"]), tipos=["nino"])
    ent = venta["entradas"][0]
    assert ent["precio"] == "12.50" and ent["requiere_documento"] is True, ent
    assert carga(ent["token_qr"])[0]["d"] & 1 == 1, "una entrada nino exige documento en su QR (E09 §9.1)"
    antes = caja.actual_ok()

    reg = _compra(esperar_estado(caja.regularizar(ent["id"]), 201))
    assert reg["origen"] == "regularizacion" and reg["canal"] == "taquilla", reg
    assert reg["total"] == "5.50" and reg["estado"] == "iniciada", reg
    pagada = _compra(esperar_estado(caja.pagar_efectivo(reg["id"], "5.50"), 200))
    assert pagada["estado"] == "completada", pagada

    actual = _entrada(caja, ent["id"])
    assert actual["tipo_entrada"] == "adulto", actual
    assert actual["requiere_documento"] is False, actual
    assert actual["precio"] == "12.50", "el precio de la entrada no cambia (E09 §17.3)"
    assert actual["estado"] == "vigente" and actual["token_qr"], actual
    assert carga(actual["token_qr"])[0]["d"] & 1 == 0, "tras regularizar, el QR ya no pide documento"

    despues = caja.actual_ok()
    assert soles(despues["efectivo_esperado"]) - soles(antes["efectivo_esperado"]) == Decimal("5.50"), despues
    # E07 §11 no fija donde "muestra" el turno el movimiento `diferencia_tarifa` (duda 47).
    texto_turno = json.dumps(esperar_estado(caja.actual(), 200))
    assert "diferencia_tarifa" in texto_turno and "5.50" in texto_turno, f"turno sin el movimiento diferencia_tarifa: {despues}"

    # Boleta de 5,50 (la emite el suscriptor de `compra.completada`). La lee finanzas
    # (`reporte.exportar`): la compra de taquilla no tiene cuenta duena.
    finanzas = base.personal("finanzas@prueba.kuntur")

    def boleta() -> list[dict[str, Any]]:
        forzar(base, "despachar_outbox")
        forzar(base, "emitir_comprobantes")
        r = finanzas.get(f"/compras/{reg['id']}/comprobantes")
        return [x for x in items(r.json()) if x["tipo"] == "boleta"] if r.status_code == 200 else []

    (b,) = hasta(boleta, 30, cada_s=1, mensaje="boleta de la regularizacion")
    assert b["total"] == "5.50", b

    esperar_error(caja.regularizar(ent["id"]), "ESTADO_INVALIDO")  # ya es adulto


def test_RN_17_regularizar_una_entrada_adulto_da_ESTADO_INVALIDO(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    venta = caja.vender(fid, _ids(caja, fid, ["I-15"]))
    esperar_error(caja.regularizar(venta["entradas"][0]["id"]), "ESTADO_INVALIDO")


def test_RN_17_regularizar_una_entrada_usada_da_ESTADO_INVALIDO(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base, "fn_ingreso")
    venta = caja.vender(fid, _ids(caja, fid, ["B-1"]), tipos=["nino"])
    lector = Lector(base)
    lector.registrar_ok()
    assert lector.validar_ok(venta["entradas"][0]["token_qr"], [fid])["resultado"] == "aceptada"
    esperar_error(caja.regularizar(venta["entradas"][0]["id"]), "ESTADO_INVALIDO")


def test_RN_17_regularizar_una_cortesia_da_ESTADO_INVALIDO(base: Apoyo, caja: Caja) -> None:
    """Espera T-042 (`POST /admin/cortesias`)."""
    fid = _fn(base)
    ger = base.personal("gerente1@prueba.kuntur")
    r = ger.post(
        "/admin/cortesias",
        json={"motivo": "Invitacion a la prensa local", "items": [{"funcion_id": fid, "asiento_ids": _ids(caja, fid, ["D-15"])}]},
    )
    cortesia = esperar_estado(r, 201)
    esperar_error(caja.regularizar(cortesia["entradas"][0]["id"]), "ESTADO_INVALIDO")


def test_RN_17_regularizar_sin_turno_da_TURNO_CAJA_REQUERIDO(base: Apoyo, caja: Caja) -> None:
    fid = _fn(base)
    venta = caja.vender(fid, _ids(caja, fid, ["D-1"]), tipos=["nino"])
    caja.cerrar_si_hay()
    esperar_error(caja.regularizar(venta["entradas"][0]["id"]), "TURNO_CAJA_REQUERIDO")


# --- con el reloj adelantado (al final del archivo) ----------------------------------------------
def test_RN_17_regularizar_despues_del_cierre_del_ingreso_da_VENTA_CERRADA(base: Apoyo, caja: Caja) -> None:
    """E09 §17.3: `ahora > inicia_en + ingreso_cierra_min_despues` → `VENTA_CERRADA`."""
    fid = _fn(base)
    venta = caja.vender(fid, _ids(caja, fid, ["J-5"]), tipos=["nino"])
    inicia = fecha(esperar_estado(Usuario().get(f"/funciones/{fid}"), 200)["inicia_en"])
    base.avanzar(int((inicia - ahora_prueba(base)).total_seconds()) + 31 * 60)
    caja.u = base.personal("cajero.lol@prueba.kuntur")  # la sesion de personal vence a las 12 h (V03 §2)
    if caja.actual().status_code != 200:
        caja.abrir_ok("10.00")
    esperar_error(caja.regularizar(venta["entradas"][0]["id"]), "VENTA_CERRADA")


def test_RN_17_diferencia_cero_regulariza_sin_compra(base_fresco: Apoyo) -> None:
    """E09 §17.3: si la diferencia es 0 → `200 entrada` ya regularizada, sin compra.
    Se crea un tipo con 0 % de descuento (precio igual al adulto)."""
    ger = base_fresco.personal("gerente1@prueba.kuntur")
    ejemplo = {t["codigo"]: t for t in items(esperar_estado(ger.get("/admin/tipos-entrada"), 200))}["nino"]
    cero: Any = "0.00" if isinstance(ejemplo["descuento_pct"], str) else 0
    tipo = {"codigo": "promo", "abreviatura": "PR", "nombre": "Promocion", "descuento_pct": cero,
            "documento_texto": "Cupon de la promocion"}
    esperar_estado(ger.post("/admin/tipos-entrada", json=tipo), 201)

    caja = Caja(base_fresco, "LOL")
    caja.turno_nuevo("100.00")
    try:
        fid = base_fresco.funcion_id("fn_normal")
        venta = caja.vender(fid, ids(mapa(caja.u, fid), ["A-1"]), tipos=["promo"])
        ent = venta["entradas"][0]
        assert ent["precio"] == "18.00", ent
        antes = caja.actual_ok()
        r = caja.regularizar(ent["id"])
        cuerpo = esperar_estado(r, 200)
        assert cuerpo.get("tipo_entrada") == "adulto" and cuerpo.get("requiere_documento") is False, describir(r)
        assert "origen" not in cuerpo, "con diferencia 0 no se crea compra"
        assert caja.actual_ok()["efectivo_esperado"] == antes["efectivo_esperado"]
    finally:
        caja.cerrar_si_hay()
