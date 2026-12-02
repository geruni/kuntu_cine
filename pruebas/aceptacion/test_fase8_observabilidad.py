"""Fase 8, T-052: observabilidad (E11 §6; CA-RNF-OPE-01-1, 01-2 y la parte medible de OPE-03-1).

Las métricas, trazas y alertas salen por OTLP (E11 §6.1) y no hay ruta de caja negra en la API
para leerlas (duda 26). Estas pruebas leen las APIs estándar de la pila de observabilidad cuando
la persona indica dónde están; si no, **se omiten**:

- `KC_URL_PROMETHEUS` (por ejemplo `http://localhost:9090`): métricas y reglas de alerta.
- `KC_URL_TEMPO` (por ejemplo `http://localhost:3200`): búsqueda de una traza por `X-Traza-Id`.

E11 no fija qué servidor de métricas ni de trazas usa el perfil `obs` (duda 111). Los dos
criterios `OPE-01` son `Manual`: lo automático aquí es una ayuda; la evidencia la deja la
persona siguiendo `pruebas/guiones/observabilidad.md`.
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

import httpx
import pytest

from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids
from kc.compras import crear_ok, esperar_estado_compra, pagar
from kc.http import esperar_estado

pytestmark = [pytest.mark.fase8]

PROM = os.environ.get("KC_URL_PROMETHEUS", "").rstrip("/")
TEMPO = os.environ.get("KC_URL_TEMPO", "").rstrip("/")
sin_prometheus = pytest.mark.skipif(not PROM, reason="defina KC_URL_PROMETHEUS (perfil obs, T-052)")
sin_tempo = pytest.mark.skipif(not TEMPO, reason="defina KC_URL_TEMPO (perfil obs, T-052)")

# E11 §6.2 (nombre base; el exportador puede añadir sufijos como `_bucket` o `_count`).
METRICAS = [
    "kc_http_peticiones_total", "kc_http_duracion_seg", "kc_apartar_total", "kc_apartados_activos",
    "kc_compras_total", "kc_compra_duracion_seg", "kc_pagos_total", "kc_pasarela_duracion_seg",
    "kc_cortacircuitos_estado", "kc_reembolsos_total", "kc_conciliacion_diferencias_total",
    "kc_compras_atascadas", "kc_fila_en_espera", "kc_fila_activos", "kc_fila_admitidos_total",
    "kc_vivo_conexiones", "kc_vivo_mensajes_total", "kc_vivo_resincronizaciones_total",
    "kc_outbox_pendientes", "kc_outbox_retraso_seg", "kc_validaciones_total", "kc_validacion_duracion_seg",
    "kc_avisos_firma_invalida_total", "kc_bloqueos_total", "kc_accesos_denegados_total",
    "kc_bd_conexiones_en_uso", "kc_trabajo_duracion_seg", "kc_trabajo_errores_total",
]
ALERTAS = ["ErroresAltos", "QuemaRapidaSLO1", "ComprasAtascadas", "OutboxRetrasado",
           "PasarelaAbierta", "FirmasInvalidas", "WorkerDetenido"]
# E11 §6.2 "Las etiquetas nunca llevan identificadores de usuario ni de entidad".
ETIQUETAS_PROHIBIDAS = {"cuenta_id", "compra_id", "funcion_id", "entrada_id", "apartado_id", "usuario",
                        "correo", "traza_id", "intento_id", "asiento_id", "sesion"}


def _prom(ruta: str, **params: Any) -> Any:
    r = httpx.get(f"{PROM}/api/v1/{ruta}", params=params, timeout=30)
    cuerpo = esperar_estado(r, 200)
    assert cuerpo.get("status") == "success", cuerpo
    return cuerpo["data"]


def _compra_completa(base: Apoyo) -> tuple[str, str]:
    """Una compra pagada con tarjeta. Devuelve (compra_id, X-Traza-Id del pago)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="obs")
    c = crear_ok(u, apartar_ok(u, fid, ids(fn, ["E-1", "E-2"])))
    r, _ = pagar(u, c["id"], "tarjeta")
    esperar_estado(r, 200, 201, 202)
    esperar_estado_compra(base, u, c["id"], ("completada",), maximo_s=30)
    traza = r.headers.get("X-Traza-Id")
    assert traza, "el pago no trajo X-Traza-Id (E07 §1)"
    return c["id"], traza


@sin_prometheus
def test_E11_6_2_las_metricas_existen(base: Apoyo) -> None:
    _compra_completa(base)
    for trabajo in ("despachar_outbox", "conciliar_pagos", "expirar_apartados"):
        base.trabajo(trabajo)
    time.sleep(25)  # exportación OTLP cada 10 s (E11 §6.1) + raspado: no hay otra forma de esperar
    nombres = set(_prom("label/__name__/values"))
    faltan = [m for m in METRICAS if not any(n == m or n.startswith(m + "_") or n.startswith(m) for n in nombres)]
    assert not faltan, f"metricas de E11 §6.2 que no aparecen en Prometheus: {faltan}"


@sin_prometheus
def test_E11_6_2_ninguna_etiqueta_lleva_identificadores() -> None:
    malas = []
    for m in METRICAS:
        for serie in _prom("series", **{"match[]": f'{{__name__=~"{m}.*"}}'})[:200]:
            malas += [f"{m}{{{k}}}" for k in serie if k in ETIQUETAS_PROHIBIDAS]
    assert not malas, f"etiquetas con identificadores (cardinalidad no acotada): {sorted(set(malas))[:20]}"


@sin_prometheus
def test_E11_6_5_las_alertas_estan_cargadas() -> None:
    reglas = {r["name"] for g in _prom("rules").get("groups", []) for r in g.get("rules", [])}
    faltan = [a for a in ALERTAS if a not in reglas]
    assert not faltan, f"alertas de E11 §6.5 que no estan cargadas: {faltan}"


@sin_tempo
def test_CA_RNF_OPE_01_1_la_traza_de_una_compra_esta_completa(base: Apoyo) -> None:
    """La traza del pago (100 % muestreada, E11 §6.1) tiene la petición, consultas SQL, la
    llamada a la pasarela y el trabajo del `worker` que despachó sus eventos. La búsqueda de
    sus registros en Grafana queda en el guion manual."""
    _, traza = _compra_completa(base)
    base.trabajo("despachar_outbox")
    nombres: set[str] = set()
    limite = time.monotonic() + 60
    while time.monotonic() < limite:
        r = httpx.get(f"{TEMPO}/api/traces/{traza}", timeout=30)
        if r.status_code == 200:
            datos = r.json()
            for lote in datos.get("batches", datos.get("resourceSpans", [])):
                for alcance in lote.get("scopeSpans", lote.get("instrumentationLibrarySpans", [])):
                    nombres |= {s.get("name", "") for s in alcance.get("spans", [])}
            if "outbox.despachar" in nombres:
                break
        time.sleep(3)
    texto = " ".join(sorted(nombres))
    for esperado in ("compra.pagar", "pasarela.crear_cargo", "outbox.despachar"):
        assert esperado in nombres, f"la traza {traza} no tiene el tramo {esperado}: {texto[:600]}"
    assert any(n.split(" ")[0].upper() in ("SELECT", "INSERT", "UPDATE") or "postgres" in n.lower() or "sql" in n.lower()
               for n in nombres), f"la traza no tiene consultas SQL: {texto[:600]}"


@sin_prometheus
@pytest.mark.lento
def test_CA_RNF_OPE_01_2_ErroresAltos_se_dispara_con_mas_de_2_por_ciento_de_5xx(base: Apoyo) -> None:
    """V02: "con el simulador provocando 500 en > 2 % de las peticiones durante 5 min". El
    simulador puede dar 500 en la pasarela (`error_500`), pero un 500 de la pasarela no es un
    `5xx` del sistema (E09 §5.4: se reintenta y se responde 202 o 503). La prueba activa
    `error_500` y además mide si el sistema respondió algún 5xx; si no, la alerta no tiene por
    qué saltar y la prueba lo dice (duda 112). Dura ≈ 7 min."""
    from kc.simulador import Simulador

    sim = Simulador()
    sim.falla("error_500", duracion_seg=420)
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    cinco = 0
    total = 0
    try:
        fin = time.monotonic() + 400
        filas = iter("ABCDEFGHIJKLMNOPQRS")
        while time.monotonic() < fin:
            fila = next(filas, None)
            if fila is None:
                fn = base.funcion()
                fid = str(fn["funcion_id"])
                filas = iter("ABCDEFGHIJKLMNOPQRS")
                continue
            (u,) = con_pase(base, fid, prefijo=f"obs5xx-{uuid.uuid4().hex[:4]}")
            c = crear_ok(u, apartar_ok(u, fid, ids(fn, [f"{fila}-1", f"{fila}-2"])))
            r, _ = pagar(u, c["id"], "tarjeta")
            total += 1
            cinco += r.status_code >= 500
        alertas = [a for a in _prom("alerts").get("alerts", []) if a.get("labels", {}).get("alertname") == "ErroresAltos"]
    finally:
        sim.sin_fallas()
        sim.cerrar()
    if cinco == 0:
        pytest.xfail(f"con error_500 en la pasarela el sistema no respondio ningun 5xx ({total} pagos): "
                     "el criterio no se puede provocar asi (duda 112)")
    assert any(a.get("state") in ("firing", "pending") for a in alertas), f"ErroresAltos no salto: {alertas}"
