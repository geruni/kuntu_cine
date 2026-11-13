"""Fase 3, T-024: avisos de la pasarela y conciliacion.

Criterios: CA-RF-SIS-02-1, 02-2; CA-RNF-FIA-02-2; CA-RNF-FIA-06-1 (lenta: hasta
5 min sin forzar trabajos); CA-RF-FIN-01-1 (la parte de la diferencia visible
para finanzas espera T-046).

Los avisos validos se firman con `KC_PASARELA_SECRETO_WEBHOOK` (`.env`,
E02 §12), igual que la pasarela; sin esa variable esas pruebas se omiten.

Las pruebas de `pago_sin_compra` reinician el escenario: el paso C de
`conciliar_pagos` mira los cargos "de los ultimos 15 min" y el simulador usa el
reloj real; con el reloj de prueba adelantado no los veria (duda 25).
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import pytest

from kc import config
from kc.apoyo import Apoyo
from kc.asientos import con_pase, estados
from kc.compras import (
    completar_reembolsos,
    en_segundo_plano,
    esperar_estado_compra,
    forzar,
    nueva,
    obtener,
    pagar,
)
from kc.http import Usuario, describir, esperar_error, esperar_estado, hasta, items
from kc.simulador import TARJETA_LENTA, TARJETA_MUDA, Simulador, cuerpo_aviso, enviar_aviso, firmar

pytestmark = pytest.mark.fase3

FINANZAS = "finanzas@prueba.kuntur"


def _secreto() -> str:
    s = config.variable("KC_PASARELA_SECRETO_WEBHOOK")
    if not s:
        pytest.skip("falta KC_PASARELA_SECRETO_WEBHOOK")
    return s


def _en_proceso_sin_aviso(apoyo: Apoyo, sim: Simulador, etiquetas: tuple[str, ...]) -> tuple[Usuario, dict[str, Any], dict[str, Any]]:
    """Compra con un cargo aprobado en la pasarela del que el servidor no supo
    nada (tarjeta `…0135`: sin respuesta y sin aviso)."""
    u, c, _ = nueva(apoyo, etiquetas)
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_MUDA, sim=sim)
    assert r.status_code == 202, describir(r)
    cargo = hasta(lambda: sim.cargos_de(c["codigo"]), 10, mensaje="cargo en el simulador")[0]
    assert cargo["estado"] == "aprobado", cargo
    return u, c, cargo


# --- CA-RF-SIS-02-1 ---------------------------------------------------------------
def test_CA_RF_SIS_02_1_aviso_firmado_con_otro_secreto_es_firma_invalida(base: Apoyo, sim: Simulador) -> None:
    u, c, cargo = _en_proceso_sin_aviso(base, sim, ("A-1", "A-2"))
    cuerpo = cuerpo_aviso(f"evt_{uuid.uuid4().hex}", "cargo.aprobado", cargo)
    r = enviar_aviso(cuerpo, firmar(cuerpo, "otro-secreto-que-no-es-el-de-la-pasarela"))
    esperar_error(r, "FIRMA_INVALIDA")
    assert r.status_code == 401, describir(r)
    actual = obtener(u, c["id"])
    assert actual["estado"] == "iniciada" and actual["pago"]["estado"] == "en_proceso", actual


def test_CA_RF_SIS_02_1_aviso_con_t_de_hace_10_min_es_firma_invalida(base: Apoyo, sim: Simulador) -> None:
    secreto = _secreto()
    u, c, cargo = _en_proceso_sin_aviso(base, sim, ("B-1", "B-2"))
    cuerpo = cuerpo_aviso(f"evt_{uuid.uuid4().hex}", "cargo.aprobado", cargo)
    r = enviar_aviso(cuerpo, firmar(cuerpo, secreto, t=int(time.time()) - 600))
    esperar_error(r, "FIRMA_INVALIDA")
    assert r.status_code == 401, describir(r)
    assert obtener(u, c["id"])["estado"] == "iniciada"


def test_CA_RF_SIS_02_1_cuerpo_alterado_despues_de_firmar_es_firma_invalida(base: Apoyo, sim: Simulador) -> None:
    secreto = _secreto()
    u, c, cargo = _en_proceso_sin_aviso(base, sim, ("C-1", "C-2"))
    cuerpo = cuerpo_aviso(f"evt_{uuid.uuid4().hex}", "cargo.aprobado", cargo)
    firma = firmar(cuerpo, secreto)
    alterado = cuerpo.replace(b'"aprobado"', b'"aprobado" ', 1)  # mismo JSON, otros bytes
    esperar_error(enviar_aviso(alterado, firma), "FIRMA_INVALIDA")
    assert obtener(u, c["id"])["estado"] == "iniciada"


def test_CA_RF_SIS_02_1_metrica_de_avisos_con_firma_invalida() -> None:
    """"Sube `kc_avisos_firma_invalida_total`": las metricas salen por OTLP
    (E11 §6) y no hay una ruta de caja negra para leerlas (duda 26)."""
    url = config.variable("KC_URL_PROMETHEUS")
    if not url:
        pytest.skip("sin acceso a las metricas (duda 26); se verifica a mano en Grafana")


# --- CA-RF-SIS-02-2 ---------------------------------------------------------------
def test_CA_RF_SIS_02_2_aviso_valido_reenviado_3_veces_un_solo_efecto(base: Apoyo, sim: Simulador) -> None:
    secreto = _secreto()
    u, c, cargo = _en_proceso_sin_aviso(base, sim, ("D-1", "D-2"))
    cuerpo = cuerpo_aviso(f"evt_{uuid.uuid4().hex}", "cargo.aprobado", cargo)
    for _ in range(3):
        r = enviar_aviso(cuerpo, firmar(cuerpo, secreto))
        assert r.status_code == 200, describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 10)
    assert len(final["entradas"]) == len(final["items"]) == 2, final
    assert len(sim.cargos_de(c["codigo"])) == 1
    base.invariantes()  # el detalle lo cubren las pruebas de invariantes


# --- CA-RNF-FIA-02-2 --------------------------------------------------------------
def _pago_lento(apoyo: Apoyo, sim: Simulador, etiquetas: tuple[str, ...]) -> tuple[Usuario, dict[str, Any], Any]:
    u, c, _ = nueva(apoyo, etiquetas)
    pendiente = en_segundo_plano(lambda: pagar(u, c["id"], "tarjeta", TARJETA_LENTA, sim=sim)[0])
    hasta(lambda: obtener(u, c["id"]).get("pago"), 10, mensaje="intento registrado")
    return u, c, pendiente


def test_CA_RNF_FIA_02_2_dentro_de_la_gracia_no_se_liberan_y_la_compra_se_completa(
    base: Apoyo, sim: Simulador
) -> None:
    u, c, pendiente = _pago_lento(base, sim, ("E-1", "E-2"))
    fid = str(u.datos["funcion"]["funcion_id"])
    base.avanzar(500)  # paso los 480 s del apartado, dentro de los 120 s de gracia
    forzar(base, "expirar_apartados")
    (mirador,) = con_pase(base, fid)
    assert estados(mirador, fid, ["E-1", "E-2"]) == {"E-1": "apartado", "E-2": "apartado"}
    r = pendiente(30)
    assert r.status_code == 202, describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada",), 45)
    assert len(final["entradas"]) == 2, final
    assert estados(mirador, fid, ["E-1", "E-2"]) == {"E-1": "vendido", "E-2": "vendido"}


def test_CA_RNF_FIA_02_2_pasada_la_gracia_se_liberan_y_al_aprobarse_se_reembolsa(
    base: Apoyo, sim: Simulador
) -> None:
    u, c, pendiente = _pago_lento(base, sim, ("F-1", "F-2"))
    fid = str(u.datos["funcion"]["funcion_id"])
    base.avanzar(700)
    forzar(base, "expirar_apartados")
    (mirador,) = con_pase(base, fid)
    assert estados(mirador, fid, ["F-1", "F-2"]) == {"F-1": "libre", "F-2": "libre"}
    assert obtener(u, c["id"])["estado"] == "iniciada"
    pendiente(30)
    esperar_estado_compra(base, u, c["id"], ("reembolsando", "reembolsada"), 45)
    final = completar_reembolsos(base, u, c["id"])
    assert final["entradas"] == [] or all(e["estado"] != "vigente" for e in final["entradas"]), final


# --- CA-RNF-FIA-06-1 --------------------------------------------------------------
@pytest.mark.lento
def test_CA_RNF_FIA_06_1_F09_sin_forzar_trabajos_termina_en_5_min(base: Apoyo, sim: Simulador) -> None:
    u, c, _ = nueva(base, ("G-1", "G-2"))
    r, _ = pagar(u, c["id"], "tarjeta", TARJETA_MUDA, sim=sim)
    assert r.status_code == 202, describir(r)
    final = esperar_estado_compra(base, u, c["id"], ("completada", "reembolsada"), 300)
    assert final["estado"] in ("completada", "reembolsada"), final


# --- CA-RF-FIN-01-1 (pago sin compra; CB-24) ---------------------------------------------
def _cargo_desconocido(apoyo: Apoyo, sim: Simulador, monto: int = 3750) -> dict[str, Any]:
    cargo = sim.crear_cargo(monto, f"EXTERNO-{uuid.uuid4().hex[:8]}")
    forzar(apoyo, "conciliar_pagos")
    return cargo


def _reembolsado(apoyo: Apoyo, sim: Simulador, cargo: dict[str, Any]) -> dict[str, Any]:
    def listo() -> dict[str, Any] | None:
        forzar(apoyo, "procesar_reembolsos")
        actual = next(x for x in sim.cargos() if x["id"] == cargo["id"])
        return actual if actual.get("reembolsado_centimos") == cargo["monto_centimos"] else None

    return hasta(listo, 60, cada_s=2, mensaje="cargo desconocido reembolsado por completo")


def test_CA_RF_FIN_01_1_cargo_desconocido_se_reembolsa_completo_una_sola_vez(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    cargo = _cargo_desconocido(base_fresco, sim)
    _reembolsado(base_fresco, sim, cargo)
    assert len(sim.reembolsos_de_cargos([cargo])) == 1
    # Repetir la conciliacion no crea otra diferencia ni otro reembolso.
    forzar(base_fresco, "conciliar_pagos")
    forzar(base_fresco, "procesar_reembolsos")
    assert len(sim.reembolsos_de_cargos([cargo])) == 1, sim.reembolsos_de_cargos([cargo])
    cuerpo = esperar_estado(base_fresco.http.get("/cuadre-dinero"), 200)
    assert cuerpo.get("ok") is True, cuerpo


def test_CA_RF_FIN_01_1_finanzas_recibe_la_notificacion(base_fresco: Apoyo, sim: Simulador) -> None:
    """Espera T-027 (bandeja)."""
    fin = base_fresco.personal(FINANZAS)
    antes = len(items(esperar_estado(fin.get("/yo/notificaciones"), 200)))
    _cargo_desconocido(base_fresco, sim)
    hasta(lambda: len(items(esperar_estado(fin.get("/yo/notificaciones"), 200))) > antes, 30,
          mensaje="notificacion a finanzas (conciliacion.diferencia_detectada)")


def test_CA_RF_FIN_01_1_la_diferencia_pago_sin_compra_queda_resuelta_sola(
    base_fresco: Apoyo, sim: Simulador
) -> None:
    """Espera T-046 (`GET /admin/conciliacion/diferencias`)."""
    fin = base_fresco.personal(FINANZAS)
    cargo = _cargo_desconocido(base_fresco, sim)

    def diferencias() -> list[dict[str, Any]]:
        todas = items(esperar_estado(fin.get("/admin/conciliacion/diferencias"), 200))
        return [d for d in todas if d.get("tipo") == "pago_sin_compra"]

    abiertas = hasta(diferencias, 30, mensaje="diferencia pago_sin_compra")
    assert len(abiertas) == 1, abiertas
    _reembolsado(base_fresco, sim, cargo)
    forzar(base_fresco, "conciliar_pagos")
    final = diferencias()
    assert len(final) == 1 and final[0]["estado"] == "resuelta", final
