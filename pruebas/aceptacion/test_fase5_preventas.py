"""Fase 5, T-037: preventas (E07 §5; E09 §3, §6.3-6.5; E06 §6; E14 CB-36, CB-38, CB-39).

Reloj: las admisiones y el agotado corren con el `tick` real (cada 1 s) y sin mover
el reloj. CA-RF-GER-10-1 mueve el reloj 61 s para llegar al inicio de la preventa
(se puede en cualquier punto: solo adelanta los plazos 1 min). CA-RNF-ESP-04-2 lo
mueve 481 s para vencer un apartado y va al final.

Cada preventa propia usa una pelicula distinta (E06 §6: una preventa viva por
pelicula; `titicaca` ya tiene las de la semilla).
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from kc import fila, preventas
from kc.apoyo import Apoyo
from kc.asientos import ambito, apartar, apartar_ok, ids, mapa
from kc.compras import completada
from kc.flujos import ahora_prueba, iso
from kc.http import esperar_error

pytestmark = pytest.mark.fase5


@pytest.fixture(scope="module")
def prev(base: Apoyo) -> SimpleNamespace:
    fid = base.funcion_id("fn_preventa")
    amb = ambito(fid)
    return SimpleNamespace(fid=fid, ambito=amb, preventa_id=preventas.id_de_ambito(amb))


# --- CA-RF-GER-10-1 (RN-05) ----------------------------------------------------------------------
def test_CA_RF_GER_10_1_gerencia_crea_una_preventa_y_al_iniciar_las_funciones_pasan_a_en_preventa(
    base: Apoyo,
) -> None:
    ger = preventas.gerencia(base)
    f1 = base.funcion(pelicula="quipu", estado="programada")
    f2 = base.funcion(pelicula="quipu", estado="programada")
    funciones = [str(f1["funcion_id"]), str(f2["funcion_id"])]
    inicio = ahora_prueba(base).timestamp() + 60
    cuerpo = preventas.cuerpo_preventa(
        base.pelicula_id("quipu"), funciones, iso(datetime.fromtimestamp(inicio, UTC)), ritmo=90, max_compra=4, max_cuenta=6
    )
    p = preventas.crear_ok(ger, cuerpo)
    assert p["estado"] == "programada", p
    pid = str(p["id"])
    assert any(str(x["id"]) == pid for x in preventas.listar(ger)), "GET /admin/preventas no la lista"

    base.avanzar(61)  # llega el inicio
    for fid in funciones:
        d = preventas.esperar_en_preventa({"funcion_id": fid}, maximo_s=20)
        assert d["ambito_fila"] == f"preventa-{pid}", d
        assert d["limites"] == {"max_asientos_por_compra": 4, "max_asientos_por_cuenta": 6}, d["limites"]
    assert fila.estado_ok(f"preventa-{pid}")["estado"] == "abierta"
    # PATCH solo si `programada` (E07 §5).
    esperar_error(preventas.modificar(ger, pid, ritmo_admision_por_min=120), "ESTADO_INVALIDO")


def test_E07_5_preventa_con_funcion_no_programada_o_pelicula_con_otra_viva_da_ESTADO_INVALIDO(base: Apoyo) -> None:
    ger = preventas.gerencia(base)
    inicio = iso(ahora_prueba(base).replace(microsecond=0))
    en_venta = base.funcion(pelicula="kuntur")  # en_venta, no programada
    esperar_error(
        preventas.crear(ger, preventas.cuerpo_preventa(base.pelicula_id("kuntur"), [str(en_venta["funcion_id"])], inicio)),
        "ESTADO_INVALIDO",
    )
    otra = base.funcion(pelicula="titicaca", estado="programada")  # titicaca ya tiene preventas vivas
    esperar_error(
        preventas.crear(ger, preventas.cuerpo_preventa(base.pelicula_id("titicaca"), [str(otra["funcion_id"])], inicio)),
        "ESTADO_INVALIDO",
    )


def test_E10_4_un_cliente_no_administra_preventas(base: Apoyo, prev: SimpleNamespace) -> None:
    u = base.cliente_nuevo("prev-cli")
    esperar_error(u.get("/admin/preventas"), "SIN_PERMISO")
    esperar_error(u.put(f"/admin/preventas/{prev.preventa_id}/ritmo", json={"ritmo_admision_por_min": 5000}), "SIN_PERMISO")


# --- CA-RF-GER-10-2 (CB-39, RN-10) ----------------------------------------------------------------
def test_CA_RF_GER_10_2_comprar_4_y_luego_3_da_LIMITE_ASIENTOS_con_disponibles_2(
    base: Apoyo, prev: SimpleNamespace
) -> None:
    (u,) = base.sesiones(correos=[f"prev-lim-{time.time_ns()}@prueba.kuntur"])
    cuenta = [str(u.datos["cuenta_id"])]
    base.pases(prev.ambito, cuenta)
    c = completada(base, u, prev.fid, ["E-1", "E-2", "E-3", "E-4"])  # segmento lateral entero
    assert len(c["entradas"]) == 4
    base.pases(prev.ambito, cuenta)  # completar la compra consume el pase (S-40)
    m = mapa(u, prev.fid)
    r = apartar(u, prev.fid, ids(m, ["G-5", "G-6", "G-7"]))
    esperar_error(r, "LIMITE_ASIENTOS")
    assert r.status_code == 422 and r.json().get("datos", {}).get("disponibles") == 2, r.text
    apartar_ok(u, prev.fid, ids(m, ["G-5", "G-6"]))  # control: 2 si se pueden


def test_E09_3_regla_1_el_maximo_por_compra_de_la_preventa(base: Apoyo) -> None:
    fn = preventas.funcion_con_preventa(base, "kuntur", max_compra=4, max_cuenta=10)
    preventas.esperar_abierta(fn)
    (u,) = base.sesiones(correos=[f"prev-max-{time.time_ns()}@prueba.kuntur"])
    base.pases(fn["ambito_fila"], [str(u.datos["cuenta_id"])])
    esperar_error(apartar(u, str(fn["funcion_id"]), ids(fn, ["G-5", "G-6", "G-7", "G-8", "G-9"])), "LIMITE_ASIENTOS")


# --- CA-RNF-ESP-04-1 (CB-36, RN-42) --------------------------------------------------------------
def test_CA_RNF_ESP_04_1_al_vender_el_ultimo_asiento_la_fila_queda_agotada_en_3_s(base: Apoyo) -> None:
    fn = preventas.funcion_prime(base, "robotito", ritmo=60, max_compra=10, max_cuenta=10)
    preventas.esperar_abierta(fn)
    amb = fn["ambito_fila"]
    preventas.vender_filas(base, fn, "ABCDE")
    assert fila.estado_ok(amb)["estado"] == "abierta", "quedan 10 libres: aun no se agota"

    preventas.vender_filas(base, fn, "F")  # el ultimo asiento
    t0 = time.monotonic()
    fila.esperar_estado_fila(amb, lambda e: e["estado"] == "agotada", maximo_s=3)
    print(f"agotada a los {time.monotonic() - t0:.2f} s")
    r = fila.pedir_turno(base.cliente_nuevo("prev-tarde"), amb)
    esperar_error(r, "FILA_AGOTADA")
    assert r.status_code == 409, r.text


# --- CA-RNF-ESP-02-2 (CB-38) ---------------------------------------------------------------------
@pytest.mark.lento
def test_CA_RNF_ESP_02_2_ritmo_60_y_luego_120_por_minuto(base: Apoyo, prev: SimpleNamespace) -> None:
    """fn_preventa (60/min) con 200 en espera. Se cuenta lo que baja `en_espera` en
    60 s reales; tras `PUT …/ritmo` a 120, en los 60 s siguientes. Devuelve el ritmo."""
    ger = preventas.gerencia(base)
    while fila.numero(fila.interno(base, prev.ambito)["en_espera"]) < 200:
        fila.pedir_turnos(fila.clientes(base, 50), prev.ambito)
    try:
        s, por_espera, por_activos, _ = fila.Medicion(base, prev.ambito).durante(60)
        assert 54 <= por_espera <= 66, f"60/min: {por_espera} admitidos en {s:.1f} s (activos +{por_activos})"

        assert fila.numero(fila.interno(base, prev.ambito)["en_espera"]) >= 132, "hacen falta 132 esperando"
        medicion = fila.Medicion(base, prev.ambito)
        p = preventas.cambiar_ritmo(ger, prev.preventa_id, 120)
        assert p["ritmo_admision_por_min"] == 120, p
        fila.esperar_estado_fila(prev.ambito, lambda e: e["ritmo_por_min"] == 120, maximo_s=2 + 1)  # ≤ 2 s + cache
        s, por_espera, por_activos, _ = medicion.durante(60)
        assert 108 <= por_espera <= 132, f"120/min: {por_espera} admitidos en {s:.1f} s (activos +{por_activos})"
    finally:
        preventas.cambiar_ritmo(ger, prev.preventa_id, 60)


# --- CA-RNF-ESP-04-2 (CB-36). Mueve el reloj 481 s: va al final ------------------------------------
def test_CA_RNF_ESP_04_2_sin_libres_con_apartados_la_fila_se_pausa_y_al_vencer_uno_sigue(base: Apoyo) -> None:
    fn = preventas.funcion_prime(base, "selva", ritmo=60, max_compra=10, max_cuenta=10)
    fid, amb = str(fn["funcion_id"]), fn["ambito_fila"]
    preventas.esperar_abierta(fn)
    preventas.vender_filas(base, fn, "ABCDE")
    (x,) = fila.clientes(base, 1)
    base.pases(amb, [str(x.datos["cuenta_id"])])
    apartar_ok(x, fid, ids(fn, preventas.filas_prime("F")))  # 0 libres, 1 apartado sin pagar

    fila.esperar_estado_fila(amb, lambda e: e["en_pausa"] is True, maximo_s=3)
    # Nadie es admitido mientras dura la pausa, ni siquiera el primero con la cola vacia
    # (E09 §6.2 "via rapida" no mira `en_pausa`: duda 63).
    esperando = fila.clientes(base, 3)
    turnos = fila.pedir_turnos(esperando, amb)
    hasta_antes = fila.estado_ok(amb)["admitidos_hasta"]
    time.sleep(5)  # ventana de observacion: 5 ciclos del tick
    assert [t["estado_turno"] for t in turnos] == ["en_espera"] * 3, f"admitidos durante la pausa: {turnos}"
    assert [fila.mio_ok(u, amb)["estado_turno"] for u in esperando] == ["en_espera"] * 3
    est = fila.estado_ok(amb)
    assert est["en_pausa"] is True and est["admitidos_hasta"] == hasta_antes, est

    base.avanzar(481)  # apartado_duracion_seg = 480 (E02 §10)
    base.trabajo("expirar_apartados")
    fila.esperar_estado_fila(amb, lambda e: e["en_pausa"] is False, maximo_s=3)

