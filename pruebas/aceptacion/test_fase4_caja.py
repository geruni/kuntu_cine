"""Fase 4, T-030: turnos de caja, arqueo y reembolso en efectivo.

Criterios: CA-RF-TAQ-04-1, 04-2 (RN-46), 04-3 (CB-65); reembolso en efectivo
de una compra de taquilla (RN-27, CB-30); MFA del personal y permisos de
`caja.operar` (E10 §2.2, §4).

Precios: `fn_normal` es el dia D a las 17:00 (V03 §3.6), con adulto a 18,00.
Hay un solo cajero en LOL (V03 §3.5) y un turno abierto por cajero: cada
prueba empieza sin turno y lo cierra al terminar (accesorio `caja`).
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal

import pytest

from kc.apoyo import Apoyo
from kc.asientos import ids, mapa
from kc.caja import Caja, soles
from kc.compras import forzar, obtener
from kc.flujos import ingresar_personal_sin_mfa
from kc.http import Usuario, esperar_error, esperar_estado, hasta, items

pytestmark = pytest.mark.fase4


@pytest.fixture(scope="module")
def cajero_lol(base: Apoyo) -> Iterator[Caja]:
    c = Caja(base, "LOL")
    yield c
    c.cerrar_si_hay()
    c.cerrar_sesion()


@pytest.fixture
def caja(cajero_lol: Caja) -> Iterator[Caja]:
    """El cajero de LOL sin turno al empezar y sin turno al terminar."""
    cajero_lol.cerrar_si_hay()
    yield cajero_lol
    cajero_lol.cerrar_si_hay()


def _asientos(apoyo: Apoyo, caja: Caja, etiquetas: list[str]) -> tuple[str, list[str]]:
    fid = apoyo.funcion_id("fn_normal")
    return fid, ids(mapa(caja.u, fid), etiquetas)


# --- CA-RF-TAQ-04-1 ------------------------------------------------------------------
def test_CA_RF_TAQ_04_1_sin_turno_apartar_da_TURNO_CAJA_REQUERIDO(base: Apoyo, caja: Caja) -> None:
    fid, asientos = _asientos(base, caja, ["A-1"])
    esperar_error(caja.apartar(fid, asientos), "TURNO_CAJA_REQUERIDO")
    esperar_error(caja.actual(), "TURNO_CAJA_REQUERIDO")


def test_CA_RF_TAQ_04_1_un_segundo_turno_da_ESTADO_INVALIDO(caja: Caja) -> None:
    turno = caja.abrir_ok("200.00")
    assert turno["estado"] == "abierto" and turno["fondo_inicial"] == "200.00", turno
    assert turno["efectivo_esperado"] == "200.00", turno
    esperar_error(caja.abrir("50.00"), "ESTADO_INVALIDO")
    assert caja.actual_ok()["id"] == turno["id"]


def test_CA_RF_TAQ_04_1_con_turno_apartar_funciona(base: Apoyo, caja: Caja) -> None:
    caja.abrir_ok()
    fid, asientos = _asientos(base, caja, ["A-1"])
    ap = caja.apartar_ok(fid, asientos)
    assert ap["estado"] == "activo", ap


# --- CA-RF-TAQ-04-2 (RN-46) -----------------------------------------------------------
def test_CA_RF_TAQ_04_2_arqueo_con_ventas_yape_y_reembolso_en_efectivo(base: Apoyo, caja: Caja) -> None:
    caja.abrir_ok("200.00")
    fid = base.funcion_id("fn_normal")
    m = mapa(caja.u, fid)
    efectivo_36 = caja.vender(fid, ids(m, ["B-1", "B-2"]), medio="efectivo")
    efectivo_18 = caja.vender(fid, ids(m, ["C-1"]), medio="efectivo")
    yape_36 = caja.vender(fid, ids(m, ["D-1", "D-2"]), medio="yape")
    assert (efectivo_36["total"], efectivo_18["total"], yape_36["total"]) == ("36.00", "18.00", "36.00")

    # Reembolso en efectivo (RN-27, CB-30): la cancelacion lo deja `pendiente_en_taquilla`.
    esperar_estado(caja.cancelar(efectivo_18["id"]), 200)
    reembolso = caja.reembolso_pendiente_en_taquilla(efectivo_18["id"])
    assert reembolso["monto"] == "18.00" and reembolso["medio"] == "efectivo", reembolso
    pagado = esperar_estado(caja.pagar_reembolso(reembolso["id"]), 200)
    assert pagado["estado"] == "completado", pagado

    turno = caja.actual_ok()
    assert turno["ventas"]["efectivo"] == "54.00", turno
    assert turno["ventas"]["yape"] == "36.00", turno
    assert turno["reembolsos_efectivo"] == "18.00", turno
    assert turno["efectivo_esperado"] == "236.00", turno
    assert soles(turno["efectivo_esperado"]) == (
        soles(turno["fondo_inicial"]) + soles(turno["ventas"]["efectivo"]) - soles(turno["reembolsos_efectivo"])
    )


def test_RN_27_reembolso_en_efectivo_se_paga_una_sola_vez(base: Apoyo, caja: Caja) -> None:
    caja.abrir_ok("100.00")
    fid = base.funcion_id("fn_normal")
    c = caja.vender(fid, ids(mapa(caja.u, fid), ["C-15"]), medio="efectivo")
    esperar_estado(caja.cancelar(c["id"]), 200)
    reembolso = caja.reembolso_pendiente_en_taquilla(c["id"])
    esperar_estado(caja.pagar_reembolso(reembolso["id"]), 200)
    esperar_error(caja.pagar_reembolso(reembolso["id"]), "ESTADO_INVALIDO")
    assert caja.actual_ok()["reembolsos_efectivo"] == "18.00"

    def reembolsada() -> bool:
        forzar(base, "despachar_outbox")
        return obtener(caja.u, c["id"])["estado"] == "reembolsada"

    hasta(reembolsada, 30, cada_s=1, mensaje="la compra en efectivo queda reembolsada (E09 §5.8)")


# --- CA-RF-TAQ-04-3 (CB-65) ------------------------------------------------------------
def test_CA_RF_TAQ_04_3_cierre_con_diferencia_exige_motivo_y_avisa_a_finanzas(base: Apoyo, caja: Caja) -> None:
    turno = caja.abrir_ok("236.00")
    esperar_error(caja.cerrar("230.00"), "VALIDACION")
    assert caja.actual_ok()["estado"] == "abierto", "un cierre rechazado no debe cerrar el turno"

    cerrado = esperar_estado(caja.cerrar("230.00", "Faltante de 6 soles en el conteo"), 200)
    assert cerrado["estado"] == "cerrado", cerrado
    assert cerrado["diferencia"] == "-6.00", cerrado
    assert cerrado["efectivo_contado"] == "230.00" and cerrado["motivo_diferencia"], cerrado
    esperar_error(caja.actual(), "TURNO_CAJA_REQUERIDO")

    # Notificacion a finanzas (E08 §1.2 `caja.diferencia_registrada`, §2).
    finanzas = base.personal("finanzas@prueba.kuntur")

    def notificada() -> bool:
        forzar(base, "despachar_outbox")
        r = finanzas.get("/yo/notificaciones")
        return r.status_code == 200 and any(
            "caja" in str(n.get("tipo", "")) for n in items(r.json())
        )

    hasta(notificada, 30, cada_s=1, mensaje="notificacion de diferencia de caja a finanzas")

    # Auditoria (E09 §17.2 `caja.turno_cerrado`). Espera T-046 (`GET /admin/auditoria`).
    r = finanzas.get("/admin/auditoria", params={"accion": "caja.turno_cerrado", "limite": 200})
    registros = items(esperar_estado(r, 200))
    assert any(str(x.get("entidad_id")) == str(turno["id"]) for x in registros), registros


def test_CA_RF_TAQ_04_3_cierre_sin_diferencia_no_exige_motivo(caja: Caja) -> None:
    caja.abrir_ok("150.00")
    cerrado = esperar_estado(caja.cerrar("150.00"), 200)
    assert cerrado["estado"] == "cerrado" and cerrado["diferencia"] == "0.00", cerrado


def test_CB_65_cierre_con_un_apartado_activo_da_ESTADO_INVALIDO(base: Apoyo, caja: Caja) -> None:
    caja.abrir_ok("200.00")
    fid = base.funcion_id("fn_normal")
    caja.apartar_ok(fid, ids(mapa(caja.u, fid), ["E-1"]))
    esperar_error(caja.cerrar("200.00"), "ESTADO_INVALIDO")
    assert caja.actual_ok()["estado"] == "abierto"
    caja.liberar_apartados()
    assert esperar_estado(caja.cerrar("200.00"), 200)["estado"] == "cerrado"


def test_CA_RF_TAQ_04_3_diferencia_positiva(caja: Caja) -> None:
    caja.abrir_ok("100.00")
    esperar_error(caja.cerrar("101.50"), "VALIDACION")
    cerrado = esperar_estado(caja.cerrar("101.50", "Sobrante sin explicar"), 200)
    assert soles(cerrado["diferencia"]) == Decimal("1.50"), cerrado


# --- MFA y permisos (E10 §2.2, §4) -----------------------------------------------------
def test_E10_2_2_cajero_sin_segundo_factor_recibe_MFA_REQUERIDO(caja: Caja) -> None:
    sin_mfa, _ = ingresar_personal_sin_mfa("cajero.lol@prueba.kuntur")
    try:
        esperar_error(sin_mfa.post("/taquilla/turnos", json={"fondo_inicial": "10.00"}), "MFA_REQUERIDO")
        esperar_error(sin_mfa.get("/taquilla/turnos/actual"), "MFA_REQUERIDO")
    finally:
        sin_mfa.cerrar()
    esperar_error(caja.actual(), "TURNO_CAJA_REQUERIDO")  # no abrio ningun turno


@pytest.mark.parametrize("quien", ["cliente", "ingreso.lol@prueba.kuntur", "supervisor.lol@prueba.kuntur"])
def test_E10_4_sin_caja_operar_no_abre_turno(base: Apoyo, quien: str) -> None:
    u: Usuario = base.cliente_nuevo("caja") if quien == "cliente" else base.personal(quien)
    esperar_error(u.post("/taquilla/turnos", json={"fondo_inicial": "10.00"}), "SIN_PERMISO")
    esperar_error(u.get("/taquilla/turnos/actual"), "SIN_PERMISO")
    esperar_error(u.post("/taquilla/turnos/actual/cierre", json={"efectivo_contado": "10.00"}), "SIN_PERMISO")
