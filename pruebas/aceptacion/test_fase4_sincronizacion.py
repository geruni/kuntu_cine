"""Fase 4, T-033: sincronizacion de validaciones hechas sin conexion, latidos y
`conteo_completo`.

Criterios: CA-RF-ING-02-1, 02-2 (CB-45), 02-3 (CB-04, RN-39, S-31), 02-4
(CB-43); CA-RF-SUP-02-1 (CB-49). Regla de G01 para T-032/T-033: lo que un
lector ya acepto sin conexion nunca se rechaza al sincronizar; se registra con
`conflicto` (E09 §10.3).

A nivel de API, "dos lectores sin conexion" = dos `POST /ingreso/sincronizaciones`
con la misma entrada y distinto `dispositivo_id` (V03 §4).
"""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

import pytest

from kc.apoyo import Apoyo
from kc.http import esperar_error, esperar_estado
from kc.ingreso import (
    INGRESO,
    SUPERVISOR,
    Almacen,
    Lector,
    dentro,
    en_manifiesto,
    entrada_actual,
    entradas,
    lector_en,
    lectores,
)

pytestmark = pytest.mark.fase4


@pytest.fixture(scope="module")
def sinc(base: Apoyo) -> SimpleNamespace:
    t = SimpleNamespace()
    t.ingreso = base.funcion_id("fn_ingreso")
    t.normal = base.funcion_id("fn_normal")
    t.lol = base.sede_id("LOL")
    t.adultos = Almacen(base, t.ingreso, "ABC")  # antes de que cierre la venta web (10 min)
    t.uno = Lector(base, INGRESO["LOL"], "Puerta A")
    t.dos = Lector(base, INGRESO["LOL2"], "Puerta B")
    t.uno.registrar_ok()
    t.dos.registrar_ok()
    t.sup = base.personal(SUPERVISOR["LOL"])
    return t


def _por_tomar(t: SimpleNamespace, n: int) -> list[tuple[Any, dict[str, Any], dict[str, Any]]]:
    return [t.adultos.tomar() for _ in range(n)]


# --- CA-RF-ING-02-1 ---------------------------------------------------------------------------
def test_CA_RF_ING_02_1_tres_aceptadas_sin_conexion_quedan_registradas(sinc: SimpleNamespace) -> None:
    tomadas = _por_tomar(sinc, 3)
    sinc.uno.manifiesto_ok(sinc.ingreso)  # lo que el lector descargo antes de perder la red
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    vals = [sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso) for (_, _, e) in tomadas]
    res = sinc.uno.sincronizar_ok(vals)
    for v in vals:
        assert res[v["id"]]["estado"] == "registrada" and res[v["id"]]["conflicto"] == "ninguno", res[v["id"]]
    for cliente, compra, e in tomadas:
        assert entrada_actual(cliente, compra["id"], e["id"])["estado"] == "usada"
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes + 3


# --- CA-RF-ING-02-2 (CB-45) -----------------------------------------------------------------------
def test_CA_RF_ING_02_2_reenviar_la_misma_sincronizacion_no_duplica(sinc: SimpleNamespace) -> None:
    vals = [sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso) for (_, _, e) in _por_tomar(sinc, 3)]
    primera = sinc.uno.sincronizar_ok(vals)
    assert all(r["estado"] == "registrada" for r in primera.values()), primera
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    segunda = sinc.uno.sincronizar_ok(vals)
    assert [segunda[v["id"]]["estado"] for v in vals] == ["ya_registrada"] * 3, segunda
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes


def test_CB_45_sincronizacion_cortada_a_la_mitad_y_reenviada(sinc: SimpleNamespace) -> None:
    vals = [sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso) for (_, _, e) in _por_tomar(sinc, 3)]
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    sinc.uno.sincronizar_ok(vals[:2])
    res = sinc.uno.sincronizar_ok(vals)
    assert [res[v["id"]]["estado"] for v in vals] == ["ya_registrada", "ya_registrada", "registrada"], res
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes + 3


# --- CA-RF-ING-02-3 (CB-04, RN-39, S-31) ----------------------------------------------------------
def test_CA_RF_ING_02_3_dos_lectores_con_la_misma_entrada(sinc: SimpleNamespace) -> None:
    ((_, _, e),) = _por_tomar(sinc, 1)
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    v1 = sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso)
    v2 = sinc.dos.hecha_sin_conexion(e["id"], sinc.ingreso)
    r1 = sinc.uno.sincronizar_ok([v1])[v1["id"]]
    r2 = sinc.dos.sincronizar_ok([v2])[v2["id"]]
    assert (r1["estado"], r1["conflicto"]) == ("registrada", "ninguno"), r1
    assert (r2["estado"], r2["conflicto"]) == ("registrada", "duplicada"), r2
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes + 2, "entraron dos personas (S-31)"


def test_RN_39_aceptada_sin_conexion_de_una_entrada_ya_usada_en_linea_no_se_rechaza(sinc: SimpleNamespace) -> None:
    ((_, _, e),) = _por_tomar(sinc, 1)
    assert sinc.uno.validar_ok(e["token_qr"], [sinc.ingreso])["resultado"] == "aceptada"
    v = sinc.dos.hecha_sin_conexion(e["id"], sinc.ingreso)
    r = sinc.dos.sincronizar_ok([v])[v["id"]]
    assert (r["estado"], r["conflicto"]) == ("registrada", "duplicada"), r


# --- CA-RF-ING-02-4 (CB-43) --------------------------------------------------------------------------
def test_CA_RF_ING_02_4_entrada_anulada_despues_del_manifiesto(base: Apoyo, sinc: SimpleNamespace) -> None:
    cliente, compra, (e,) = entradas(base, sinc.normal, ["C-1"])
    m = sinc.uno.manifiesto_ok(sinc.normal)
    assert en_manifiesto(m, e["id"])["estado"] == "vigente"
    esperar_estado(cliente.post(f"/compras/{compra['id']}/cancelacion"), 200)  # fn_normal: dentro del plazo
    assert entrada_actual(cliente, compra["id"], e["id"])["estado"] == "anulada"
    v = sinc.uno.hecha_sin_conexion(e["id"], sinc.normal)
    r = sinc.uno.sincronizar_ok([v])[v["id"]]
    assert (r["estado"], r["conflicto"]) == ("registrada", "entrada_no_vigente"), r
    assert entrada_actual(cliente, compra["id"], e["id"])["estado"] == "anulada"


# --- otras reglas de E09 §10.3 -------------------------------------------------------------------------
def test_E09_10_3_una_rechazada_sin_conexion_solo_queda_registrada(sinc: SimpleNamespace) -> None:
    cliente, compra, e = sinc.adultos.tomar()
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    v = sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso, resultado="rechazada", motivo_rechazo="FUERA_DE_HORARIO")
    r = sinc.uno.sincronizar_ok([v])[v["id"]]
    assert r["estado"] == "registrada", r
    assert entrada_actual(cliente, compra["id"], e["id"])["estado"] == "vigente"
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes


def test_E09_10_3_salida_y_reingreso_sin_conexion_mueven_el_aforo(sinc: SimpleNamespace) -> None:
    ((_, _, e),) = _por_tomar(sinc, 1)
    antes = dentro(sinc.sup, sinc.lol, sinc.ingreso)
    vals = [sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso, tipo=tipo) for tipo in ("ingreso", "salida")]
    sinc.uno.sincronizar_ok(vals)
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes  # entro y salio
    v = sinc.uno.hecha_sin_conexion(e["id"], sinc.ingreso, tipo="reingreso")
    sinc.uno.sincronizar_ok([v])
    assert dentro(sinc.sup, sinc.lol, sinc.ingreso) == antes + 1


def test_E10_4_sin_ingreso_validar_no_sincroniza(base: Apoyo, sinc: SimpleNamespace) -> None:
    cajero = base.personal("cajero.lol@prueba.kuntur")
    v = sinc.uno.hecha_sin_conexion(sinc.adultos.disponibles[-1][2]["id"], sinc.ingreso)
    r = cajero.post("/ingreso/sincronizaciones", json={"dispositivo_id": sinc.uno.dispositivo_id, "validaciones": [v]})
    esperar_error(r, "SIN_PERMISO")
    esperar_error(cajero.post("/ingreso/latidos", json={"dispositivo_id": sinc.uno.dispositivo_id, "pendientes": 0,
                                                        "funciones_activas": []}), "SIN_PERMISO")


def test_INV_16_aforo_cuadra_tras_las_sincronizaciones(base: Apoyo) -> None:
    cuerpo = base.invariantes()
    assert not [v for v in cuerpo.get("violaciones", []) if v.get("id") == "INV-16"], cuerpo


# --- CA-RF-SUP-02-1 (CB-49): reinicia el escenario, va al final --------------------------------------------
def test_CA_RF_SUP_02_1_latidos_pendientes_y_conteo_completo(base_fresco: Apoyo) -> None:
    """Escenario propio: `conteo_completo` mira todos los lectores de la sede.

    Duda 48: E07 §8 no dice si los 60 s de `en_linea` corren con el reloj de
    negocio o con el real. Se adelanta el reloj 61 s; si con eso no basta, se
    espera hasta 61 s reales desde el ultimo latido. El criterio se exige igual."""
    apoyo = base_fresco
    fid = apoyo.funcion_id("fn_ingreso")
    lol = apoyo.sede_id("LOL")
    _, _, (e,) = entradas(apoyo, fid, ["A-1"])
    lector = Lector(apoyo, INGRESO["LOL"], "Puerta con pendientes")
    lector.registrar_ok()
    sup = apoyo.personal(SUPERVISOR["LOL"])

    esperar_estado(lector.latido(14, [fid]), 204)
    cuerpo = lectores(sup, lol)
    yo = lector_en(cuerpo, lector.dispositivo_id)
    assert yo and yo["pendientes_reportados"] == 14 and yo["en_linea"] is True, cuerpo
    assert cuerpo["conteo_completo"] is False, cuerpo
    assert esperar_estado(sup.get(f"/sedes/{lol}/aforo"), 200)["conteo_completo"] is False

    v = lector.hecha_sin_conexion(e["id"], fid)
    lector.sincronizar_ok([v])
    esperar_estado(lector.latido(0, [fid]), 204)
    ultimo_latido = time.monotonic()
    cuerpo = lectores(sup, lol)
    yo = lector_en(cuerpo, lector.dispositivo_id)
    assert yo["pendientes_reportados"] == 0 and yo["ultima_sincronizacion_en"], yo
    assert cuerpo["conteo_completo"] is True, cuerpo
    assert esperar_estado(sup.get(f"/sedes/{lol}/aforo"), 200)["conteo_completo"] is True

    apoyo.avanzar(61)
    cuerpo = lectores(sup, lol)
    if lector_en(cuerpo, lector.dispositivo_id)["en_linea"] is True:
        time.sleep(max(0.0, 61 - (time.monotonic() - ultimo_latido)))
        cuerpo = lectores(sup, lol)
    assert lector_en(cuerpo, lector.dispositivo_id)["en_linea"] is False, cuerpo
    assert cuerpo["conteo_completo"] is False, cuerpo
