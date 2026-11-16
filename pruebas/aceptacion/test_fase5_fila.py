"""Fase 5, T-036 y T-037: fila virtual (E07 §5; E09 §6; E14 CB-32 a CB-34).

Reloj: la fila admite con el `tick` real (trabajo `admitir_fila`, cada 1 s) y
toma `ahora_ms` del reloj de negocio (E09 §6). Las pruebas que miden ritmos o
cambios de estado NO mueven el reloj: con desfase fijo, el reloj de negocio
avanza a la velocidad real. Las que lo mueven (pase vencido, apertura de
`fn_preventa_futura`) van al final del archivo, despues de la que reinicia el
escenario (cupo general reducido).

El estado publico (`GET …/estado`) tiene cache de 1 s en el `proxy` (E07 §5,
E11 §8): las esperas lo toleran.
"""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Iterator
from types import SimpleNamespace

import pytest

from kc import fila, preventas
from kc.apoyo import Apoyo
from kc.asientos import ambito, apartar, mapa
from kc.flujos import ahora_prueba, fecha
from kc.http import esperar_error, esperar_estado

pytestmark = pytest.mark.fase5

CACHE_PARAMETROS_SEG = 11  # duda 4: cache de parametros de `api` de hasta 10 s


@pytest.fixture(scope="module")
def prev(base: Apoyo) -> SimpleNamespace:
    """`fn_preventa` de la semilla: preventa abierta, ritmo 60/min, max. 6 por cuenta (V03 §3.6)."""
    fid = base.funcion_id("fn_preventa")
    amb = ambito(fid)
    assert amb.startswith("preventa-"), f"fn_preventa debe estar en un ambito de preventa (E09 §6.1): {amb}"
    return SimpleNamespace(fid=fid, ambito=amb)


# --- CA-RF-CLI-06-1 (RN-40) ---------------------------------------------------------------------
def test_CA_RF_CLI_06_1_ordinales_crecientes_y_la_posicion_baja(base: Apoyo, prev: SimpleNamespace) -> None:
    """Primera del archivo: la fila de fn_preventa recien reiniciada."""
    usuarios = fila.clientes(base, 30)
    turnos = fila.pedir_turnos(usuarios, prev.ambito)
    ordinales = [t["ordinal"] for t in turnos]
    assert all(isinstance(o, int) for o in ordinales), f"fila abierta: todo turno trae ordinal: {turnos[:3]}"
    assert all(a < b for a, b in zip(ordinales, ordinales[1:])), f"ordinales no crecientes: {ordinales}"
    for t in turnos:
        assert t["ambito"] == prev.ambito, t
        assert t["estado_turno"] in ("en_espera", "admitido"), t

    # La posicion del ultimo baja con el tiempo (ritmo 60/min ≈ 1 por segundo).
    ultimo = ordinales[-1]
    posiciones = []
    limite = time.monotonic() + 25
    while time.monotonic() < limite:
        est = fila.estado_ok(prev.ambito)
        posiciones.append(fila.posicion(ultimo, est))
        if len(posiciones) >= 3:
            break
        time.sleep(float(est["sondeo_seg"]))  # regla 2 del cliente (E07 §5)
    assert posiciones[0] > 0, f"el ultimo de 30 debia esperar (ritmo 60/min): {posiciones}"
    assert all(a >= b for a, b in zip(posiciones, posiciones[1:])), f"la posicion subio: {posiciones}"
    assert posiciones[-1] < posiciones[0], f"la posicion no bajo: {posiciones}"


# --- CA-RF-CLI-06-3 (CB-33, RN-41) ---------------------------------------------------------------
@pytest.fixture(params=["general", "fn_preventa"])
def ambito_06(request: pytest.FixtureRequest, base: Apoyo) -> str:
    """CA-RF-CLI-06-3 no nombra la funcion: se prueba en `general` (T-036) y en la
    preventa de la semilla (necesita T-037)."""
    if request.param == "general":
        return "general"
    return str(request.getfixturevalue("prev").ambito)


def test_CA_RF_CLI_06_3_repetir_o_desde_otra_sesion_da_el_mismo_ordinal(base: Apoyo, ambito_06: str) -> None:
    prev = SimpleNamespace(ambito=ambito_06)
    u = base.cliente_nuevo("fila-repite")
    primero = fila.turno_ok(u, prev.ambito)
    assert primero["ordinal"] is not None, primero
    repetido = fila.turno_ok(u, prev.ambito)
    otra = fila.otra_sesion(base, u)
    assert otra.cookies["kc_sesion"] != u.cookies["kc_sesion"], "debe ser otra sesion"
    desde_otra = fila.turno_ok(otra, prev.ambito)
    consulta = fila.mio_ok(otra, prev.ambito)
    assert {repetido["ordinal"], desde_otra["ordinal"], consulta["ordinal"]} == {primero["ordinal"]}, (
        primero, repetido, desde_otra, consulta,
    )


# --- CA-RNF-ESP-01-1 (S-16), primera parte ------------------------------------------------------
def test_CA_RNF_ESP_01_1_general_admite_de_inmediato(base: Apoyo) -> None:
    fn = base.funcion()  # sin preventa: ambito general (E09 §6.1)
    fid = str(fn["funcion_id"])
    assert ambito(fid) == "general"
    u = base.cliente_nuevo("fila-general")
    t = fila.turno_ok(u, "general")
    assert t["estado_turno"] == "admitido", f"sin congestion, general admite de inmediato: {t}"
    assert t["ordinal"] is not None and t["pase_vence_en"], t
    mapa(u, fid)  # con ese pase el mapa responde 200

    r = fila.estado("general")
    est = esperar_estado(r, 200)
    assert est["estado"] == "abierta", f"general siempre abierta (E07 §5 regla 6): {est}"
    assert r.headers.get("cache-control", "").replace(" ", "") == "public,max-age=1", r.headers


def test_E07_5_ambito_inexistente_da_NO_ENCONTRADO(base: Apoyo) -> None:
    esperar_estado(fila.estado("general"), 200)  # la ruta existe: el 404 de abajo es del ambito
    amb = f"preventa-{uuid.uuid4()}"
    esperar_error(fila.estado(amb), "NO_ENCONTRADO")
    esperar_error(fila.pedir_turno(base.cliente_nuevo("fila-nada"), amb), "NO_ENCONTRADO")


def test_E07_5_sin_turno_mio_da_NO_ENCONTRADO(base: Apoyo, prev: SimpleNamespace) -> None:
    esperar_error(fila.mio(base.cliente_nuevo("fila-sinturno"), prev.ambito), "NO_ENCONTRADO")


# --- CA-RNF-ESP-03-1 -------------------------------------------------------------------------------
def test_CA_RNF_ESP_03_1_el_estado_cambia_al_menos_cada_2_s_mientras_se_admite(base: Apoyo) -> None:
    """Preventa propia (ritmo 60/min) con 40 en espera: admite ≈ 1 por segundo durante
    unos 30 s. Se consulta el estado cada 0,25 s durante 12 s (lectura de medicion, no
    la de un cliente: el criterio pide la frecuencia de cambio del recurso)."""
    fn = preventas.funcion_con_preventa(base, "quipu", ritmo=60)
    amb = fn["ambito_fila"]
    preventas.esperar_abierta(fn)
    fila.pedir_turnos(fila.clientes(base, 40), amb)

    cambios_hasta: list[float] = []
    cambios_generado: list[float] = []
    previo = fila.estado_ok(amb)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 12:
        time.sleep(0.25)
        est = fila.estado_ok(amb)
        assert int(est["sondeo_seg"]) <= fila.SONDEO_MAX_SEG, est
        ahora = time.monotonic() - t0
        if est["admitidos_hasta"] != previo["admitidos_hasta"]:
            cambios_hasta.append(ahora)
        if est["generado_en"] != previo["generado_en"]:
            cambios_generado.append(ahora)
        previo = est
    assert fila.numero(fila.interno(base, amb)["en_espera"]) > 0, (
        "la medicion debe terminar con gente aun esperando"
    )

    def mayor_hueco(marcas: list[float]) -> float:
        puntos = [0.0, *marcas, 12.0]
        return max(b - a for a, b in zip(puntos, puntos[1:]))

    # 2 s del criterio + 0,25 s de granularidad de la consulta.
    assert mayor_hueco(cambios_hasta) <= 2.25, f"admitidos_hasta cambio en {cambios_hasta}"
    assert mayor_hueco(cambios_generado) <= 2.25, f"generado_en cambio en {cambios_generado}"


# --- CA-RNF-ESP-01-1, segunda parte (cambia un parametro: reinicia el escenario) ---------------------
@pytest.fixture
def cupo_general_5(base_fresco: Apoyo) -> Iterator[Apoyo]:
    ger = base_fresco.personal(preventas.GERENTE)
    params = esperar_estado(ger.get("/admin/parametros"), 200)
    original = next(p["valor"] for p in params["items"] if p["clave"] == "fila_max_activos")
    esperar_estado(ger.put("/admin/parametros/fila_max_activos", json={"valor": 5}), 200)
    time.sleep(CACHE_PARAMETROS_SEG)  # tiempo real: cache de parametros (duda 4)
    try:
        yield base_fresco
    finally:
        esperar_estado(base_fresco.personal(preventas.GERENTE).put(
            "/admin/parametros/fila_max_activos", json={"valor": original}), 200)
        time.sleep(CACHE_PARAMETROS_SEG)


def test_CA_RNF_ESP_01_1_con_el_cupo_general_lleno_el_sexto_espera(cupo_general_5: Apoyo) -> None:
    """`fila_max_activos` = 5 (E02 §10; el cupo de `general` es ese parametro, E09 §6.1).
    Tras el reinicio nadie tiene pase en ningun ambito."""
    usuarios = fila.clientes(cupo_general_5, 6)
    turnos = fila.pedir_turnos(usuarios, "general")
    assert [t["estado_turno"] for t in turnos[:5]] == ["admitido"] * 5, turnos
    assert turnos[5]["estado_turno"] == "en_espera", f"el sexto debe esperar con el cupo lleno: {turnos[5]}"


# --- CA-RF-CLI-06-4 (CB-34). Mueve el reloj 601 s ---------------------------------------------------
@pytest.fixture(params=["general", "fn_preventa"])
def funcion_06_4(request: pytest.FixtureRequest, apoyo: Apoyo) -> SimpleNamespace:
    """El criterio no nombra la funcion: `general` (T-036) y `fn_preventa` (T-037)."""
    if request.param == "general":
        fid = str(apoyo.funcion()["funcion_id"])
        return SimpleNamespace(fid=fid, ambito="general")
    # Se relee la semilla: `cupo_general_5` (antes en el archivo) reinicia el escenario y la
    # preventa de la fixture de modulo `prev` ya no existe (duda 216 de la implementadora).
    fid = apoyo.funcion_id("fn_preventa")
    return SimpleNamespace(fid=fid, ambito=ambito(fid))


def test_CA_RF_CLI_06_4_pase_vencido_da_PASE_REQUERIDO_y_un_turno_nuevo_al_final(
    apoyo: Apoyo, funcion_06_4: SimpleNamespace
) -> None:
    prev = funcion_06_4
    u = apoyo.cliente_nuevo("fila-vence")
    t = fila.esperar_admision(u, prev.ambito, maximo_s=120)
    m = mapa(u, prev.fid)  # control: con pase vigente, 200
    libre = next(a for a in m["asientos"] if a["etiqueta"] == "A-1")

    apoyo.avanzar(601)  # pase_duracion_seg = 600 (E02 §10)
    esperar_error(u.get(f"/funciones/{prev.fid}/mapa"), "PASE_REQUERIDO")
    esperar_error(apartar(u, prev.fid, [str(libre["id"])]), "PASE_REQUERIDO")

    entregados = int(fila.interno(apoyo, prev.ambito)["seq"])
    nuevo = fila.turno_ok(u, prev.ambito)
    assert nuevo["ordinal"] > t["ordinal"] and nuevo["ordinal"] > entregados, (
        f"turno nuevo al final: antes {t['ordinal']}, ultimo entregado {entregados}, nuevo {nuevo}"
    )


# --- CA-RF-CLI-06-2 (CB-32, RN-40). Mueve el reloj hasta la apertura de fn_preventa_futura -----------
def test_CA_RF_CLI_06_2_antes_de_abrir_sala_previa_y_al_abrir_orden_aleatorio(apoyo: Apoyo) -> None:
    fid = apoyo.funcion_id("fn_preventa_futura")
    amb = ambito(fid)
    est = fila.estado_ok(amb)
    assert est["estado"] == "programada", f"fn_preventa_futura abre en 1 h (V03 §3.6): {est}"

    usuarios = fila.clientes(apoyo, 200)
    turnos = fila.pedir_turnos(usuarios, amb)  # orden de llegada = orden de la lista
    assert all(t["estado_turno"] == "antes_de_apertura" and t["ordinal"] is None for t in turnos), [
        t for t in turnos if t["estado_turno"] != "antes_de_apertura" or t["ordinal"] is not None
    ][:3]
    assert fila.numero(fila.interno(apoyo, amb)["previa"]) == 200

    # El reloj llega a abre_en + 1 s; nadie fuerza ningun trabajo.
    falta = (fecha(est["abre_en"]) - ahora_prueba(apoyo)).total_seconds()
    apoyo.avanzar(max(1, math.ceil(falta)) + 1)
    tarde = fila.turno_ok(apoyo.cliente_nuevo("fila-tarde"), amb)
    assert tarde["ordinal"] is not None and tarde["ordinal"] > 200, f"quien llega tras abrir no entra al sorteo: {tarde}"

    ordinales = [fila.mio_ok(u, amb)["ordinal"] for u in usuarios]  # regla 4 del cliente
    assert sorted(ordinales) == list(range(1, 201)), f"al abrir reciben 1 a 200: {sorted(ordinales)[:5]}…"
    assert ordinales != list(range(1, 201)), "el orden es identico al de llegada"
    rho = fila.spearman(list(range(1, 201)), ordinales)
    assert abs(rho) < 0.3, f"|rho| = {abs(rho):.3f}: el orden no parece aleatorio"
