"""Fase 4, T-032: aforo en vivo y alerta al 90 %.

Criterios: CA-RF-SUP-01-1 (RN-38, INV-16), 01-2 (RN-38), 01-3 (CB-72, RN-47);
canal `aforo:<sede_id>` de E08 §3 (`aforo.actualizado`, `aforo.alerta`).

CA-RF-SUP-01-2 pide una funcion Prime (60 butacas). La unica de la semilla es
`fn_prime` (dia D): se compran 55 entradas y se adelanta el reloj hasta su
ventana de ingreso, asi que esa prueba va al final.
"""

from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from kc.apoyo import Apoyo
from kc.compras import forzar
from kc.flujos import ahora_prueba, fecha
from kc.http import Usuario, esperar_error, esperar_estado, hasta, items
from kc.ingreso import SUPERVISOR, Almacen, Lector, aforo, aforo_de, entradas
from kc.sse import Canal

pytestmark = pytest.mark.fase4

VIVO_S = 2  # V03 §6: un cambio visible por SSE en 2 s


@pytest.fixture(scope="module")
def sala(base: Apoyo) -> SimpleNamespace:
    t = SimpleNamespace()
    t.ingreso = base.funcion_id("fn_ingreso")
    t.prime = base.funcion_id("fn_prime")
    t.lol = base.sede_id("LOL")
    t.adultos = Almacen(base, t.ingreso, "AB")  # antes de que cierre la venta web
    t.lector = Lector(base)
    t.lector.registrar_ok()
    t.sup = base.personal(SUPERVISOR["LOL"])
    return t


def _abrir(u: Usuario, canal: str) -> Canal:
    c = Canal(u, canal)
    assert c.estado_http == 200, f"SSE {canal} respondio {c.estado_http} {c.codigo_error}"
    c.esperar(lambda n, _d: n == "resincronizar", 10)
    return c


# --- CA-RF-SUP-01-3 (CB-72, RN-47) ------------------------------------------------------------------
def test_CA_RF_SUP_01_3_supervisor_de_CUS_no_ve_el_aforo_de_LOL(base: Apoyo, sala: SimpleNamespace) -> None:
    cus = base.personal(SUPERVISOR["CUS"])
    esperar_error(cus.get(f"/sedes/{sala.lol}/aforo"), "SIN_PERMISO")
    esperar_error(cus.get(f"/sedes/{sala.lol}/lectores"), "SIN_PERMISO")
    canal = Canal(cus, f"aforo:{sala.lol}")
    try:
        assert canal.estado_http == 403 and canal.codigo_error == "SIN_PERMISO", (canal.estado_http, canal.codigo_error)
    finally:
        canal.cerrar()


@pytest.mark.parametrize(
    ("correo", "permitido"),
    [
        ("operaciones.lol@prueba.kuntur", True),
        ("operaciones.cus@prueba.kuntur", False),
        ("gerente1@prueba.kuntur", True),
        ("ingreso.lol@prueba.kuntur", False),
        ("cajero.lol@prueba.kuntur", False),
    ],
)
def test_E10_4_quien_puede_ver_el_aforo_de_LOL(base: Apoyo, sala: SimpleNamespace, correo: str, permitido: bool) -> None:
    """`aforo.ver`: supervisor y operaciones de la sede; gerencia en todas (E10 §4)."""
    r = base.personal(correo).get(f"/sedes/{sala.lol}/aforo")
    if permitido:
        esperar_estado(r, 200)
    else:
        esperar_error(r, "SIN_PERMISO")


# --- CA-RF-SUP-01-1 (RN-38, INV-16) ---------------------------------------------------------------------
def test_CA_RF_SUP_01_1_tres_ingresos_llegan_en_vivo_y_en_el_aforo(base: Apoyo, sala: SimpleNamespace) -> None:
    canal = _abrir(sala.sup, f"aforo:{sala.lol}")
    try:
        for _ in range(3):
            e = sala.adultos.tomar_entrada()
            assert sala.lector.validar_ok(e["token_qr"], [sala.ingreso])["resultado"] == "aceptada"
        vistos = []
        limite = time.monotonic() + VIVO_S + 3
        while len(vistos) < 3 and time.monotonic() < limite:
            ev = canal.siguiente(max(0.05, limite - time.monotonic()))
            if ev and ev[1] == "aforo.actualizado" and str(ev[2].get("funcion_id")) == sala.ingreso:
                vistos.append(ev[2])
        assert [v["dentro"] for v in vistos] == [1, 2, 3], vistos
        assert all(v["capacidad"] == 150 for v in vistos), vistos
    finally:
        canal.cerrar()
    f = aforo_de(sala.sup, sala.lol, sala.ingreso)
    assert f and f["dentro"] == 3 and f["capacidad"] == 150 and f["en_alerta"] is False, f
    assert f["sala_numero"] == 5, f
    cuerpo = base.invariantes()
    assert not [v for v in cuerpo.get("violaciones", []) if v.get("id") == "INV-16"], cuerpo


def test_E10_4_aforo_lista_solo_funciones_de_la_sede(sala: SimpleNamespace, base: Apoyo) -> None:
    cusco = base.funcion_id("fn_cusco")
    ids_ = {str(f["funcion_id"]) for f in items(aforo(sala.sup, sala.lol))}
    assert sala.ingreso in ids_ and cusco not in ids_, ids_


# --- CA-RF-SUP-01-2 (RN-38): con el reloj adelantado, al final -----------------------------------------------
def test_CA_RF_SUP_01_2_alerta_al_90_por_ciento_en_sala_prime(base: Apoyo, sala: SimpleNamespace) -> None:
    # 55 entradas de fn_prime (V03 §3.2: filas A a F de 10, segmentos 1-5 y 6-10; F-1 y F-2 son de silla).
    tokens: list[str] = []
    for fila in "ABCDE":
        for grupo in (range(1, 6), range(6, 11)):
            tokens += [e["token_qr"] for e in entradas(base, sala.prime, [f"{fila}-{n}" for n in grupo])[2]]
    tokens += [e["token_qr"] for e in entradas(base, sala.prime, [f"F-{n}" for n in range(6, 11)])[2]]
    assert len(tokens) == 55

    inicia = fecha(esperar_estado(Usuario().get(f"/funciones/{sala.prime}"), 200)["inicia_en"])
    base.avanzar(int((inicia - ahora_prueba(base)).total_seconds()) - 10 * 60)
    sala.lector.renovar_sesion()  # las sesiones de personal vencen a las 12 h (V03 §2)
    sup = base.personal(SUPERVISOR["LOL"])

    canal = _abrir(sup, f"aforo:{sala.lol}")
    try:
        for t in tokens[:53]:
            assert sala.lector.validar_ok(t, [sala.prime])["resultado"] == "aceptada"
        alertas = []

        def alerta_en(segundos: float) -> None:
            limite = time.monotonic() + segundos
            while time.monotonic() < limite:
                ev = canal.siguiente(max(0.05, limite - time.monotonic()))
                if ev and ev[1] == "aforo.alerta" and str(ev[2].get("funcion_id")) == sala.prime:
                    alertas.append(ev[2])

        alerta_en(1)
        assert alertas == [], f"alerta antes del 90 %: {alertas}"
        assert sala.lector.validar_ok(tokens[53], [sala.prime])["resultado"] == "aceptada"  # ingreso 54
        forzar(base, "despachar_outbox")  # la alerta sale por el outbox (E08 §1.2 aforo.umbral_alcanzado)
        alerta_en(VIVO_S + 8)
        assert len(alertas) == 1, alertas
        assert alertas[0]["dentro"] == 54 and alertas[0]["capacidad"] == 60 and alertas[0]["sala_numero"] == 9, alertas

        assert sala.lector.validar_ok(tokens[54], [sala.prime])["resultado"] == "aceptada"  # ingreso 55
        forzar(base, "despachar_outbox")
        alerta_en(4)
        assert len(alertas) == 1, f"el ingreso 55 genero otra alerta: {alertas}"
    finally:
        canal.cerrar()

    f = aforo_de(sup, sala.lol, sala.prime)
    assert f and f["dentro"] == 55 and f["capacidad"] == 60 and f["en_alerta"] is True, f

    def notificado() -> list:
        r = sup.get("/yo/notificaciones")
        return [n for n in items(r.json()) if "aforo" in str(n.get("tipo", ""))] if r.status_code == 200 else []

    avisos = hasta(notificado, 30, cada_s=1, mensaje="notificacion de aforo al supervisor (E08 §2)")
    assert len(avisos) == 1, f"una sola notificacion de aforo: {avisos}"
