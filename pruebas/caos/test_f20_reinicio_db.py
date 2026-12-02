"""Fila F20 de V01 §4.4 (CA-RF-CLI-08-1) y cierre de la prueba 4.4 completa (CA-RNF-FIA-02-1).

F20: `docker compose restart db` durante el pago → estado final correcto, ninguna venta
confirmada se pierde, a lo sumo 1 cargo. Ninguna tarea de G01 lo asignaba (duda 32): queda
aquí, fuera de `make probar-aceptacion`, porque reinicia la base de todo el entorno.

Para controlar el instante, el pago se demora con un punto de falla `demorar` de E09 §5.6 (el
mismo que usa F16) y la base se reinicia dentro de esa demora:
- **después de cobrar**: el cargo ya existe en la pasarela y el resultado aún no se registró;
- **antes de cobrar**: el intento quedó registrado y la pasarela aún no se llamó.

"La prueba 4.4 completa" (V01 §4.4) = las filas F01 a F19 y F21 de
`aceptacion/test_fase3_fallas.py` (más F14 en `test_fase3_pagos.py`) y este archivo; cada
archivo reinicia el escenario y exige el cuadre tras cada fila. El orden propio está en
`avance/verificadora.md` (sesión de la fase 8).
"""

from __future__ import annotations

import subprocess
import time
from typing import Any

import httpx
import pytest

from kc import config
from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import (completada, cuadre_correcto, en_segundo_plano, esperar_estado_compra, esperar_listo, fallas,
                        invariantes_de_pago, nueva, obtener, pagar)
from kc.http import hasta
from kc.simulador import Simulador

pytestmark = [pytest.mark.fase8, pytest.mark.lento]


def _reiniciar_db() -> float:
    """`docker compose restart db`; devuelve cuánto tardó en volver a estar sana."""
    t = time.monotonic()
    r = subprocess.run(["docker", "compose", "restart", "db"], cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr
    return time.monotonic() - t


def _pago_tolerante(u: Any, compra_id: str) -> httpx.Response | Exception:
    try:
        return pagar(u, compra_id, "tarjeta", timeout=90)[0]
    except httpx.HTTPError as e:
        return e


@pytest.fixture(scope="module")
def confirmadas(base: Apoyo) -> list[tuple[Any, dict[str, Any]]]:
    """Ventas confirmadas **antes** de los reinicios: deben seguir ahí (V01 §4.4 F20)."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    salida = []
    for fila in "AB":
        (u,) = con_pase(base, fid, prefijo="f20-antes")
        salida.append((u, completada(base, u, fid, [f"{fila}-1", f"{fila}-2"])))
    return salida


@pytest.mark.parametrize("punto", ["despues_de_cobrar", "antes_de_cobrar"])
def test_CA_RF_CLI_08_1_F20_reinicio_de_db_durante_el_pago(base: Apoyo, sim: Simulador, punto: str,
                                                          confirmadas: list[tuple[Any, dict[str, Any]]]) -> None:
    u, c, _ = nueva(base, ("C-1", "C-2") if punto == "despues_de_cobrar" else ("D-1", "D-2"))
    fallas(base, {punto: "demorar:8000"})
    resultado = en_segundo_plano(lambda: _pago_tolerante(u, c["id"]))
    if punto == "despues_de_cobrar":
        hasta(lambda: sim.cargos_de(c["codigo"]), 15, mensaje="cargo creado (el registro esta demorado)")
    else:
        time.sleep(2)  # el intento ya se registro y la llamada a la pasarela espera 8 s
    duracion = _reiniciar_db()
    respuesta = resultado(120)
    base.http.delete("/fallas")
    esperar_listo(maximo_s=60)

    final = esperar_estado_compra(base, u, c["id"], ("completada", "reembolsada", "fallida", "expirada"),
                                  maximo_s=120, forzar_conciliacion=True)
    cargos = sim.cargos_de(c["codigo"])
    assert len(cargos) <= 1, f"F20 ({punto}): mas de un cargo: {cargos}"
    if final["estado"] == "completada":
        assert cargos and len(final["entradas"]) == 2, final
    elif cargos:
        assert final["estado"] == "reembolsada", f"cargo sin entradas ni reembolso: {final}"
    cuadre_correcto(base)
    invariantes_de_pago(base)
    for v, compra in confirmadas:
        assert obtener(v, compra["id"])["estado"] == "completada", f"se perdio una venta confirmada: {compra['id']}"
    print(f"F20 {punto}: db volvio en {duracion:.1f} s; respuesta del pago: "
          f"{getattr(respuesta, 'status_code', type(respuesta).__name__)}; final {final['estado']}")


def test_F20_despues_del_reinicio_se_puede_comprar(base: Apoyo) -> None:
    """El conjunto de conexiones de la aplicación se repone solo tras el reinicio de `db`."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="f20-despues")
    inicio = time.monotonic()
    while True:
        try:
            c = completada(base, u, fid, ["G-1", "G-2"])
            break
        except AssertionError:
            if time.monotonic() - inicio > 30:
                raise
            time.sleep(2)
    assert c["estado"] == "completada"


def test_CA_RNF_FIA_02_1_cuadre_final_sin_cobros_sin_destino(base: Apoyo) -> None:
    """Criterio global de V01 §4.4 al final del conjunto: 0 cobros sin entrada ni reembolso."""
    cuadre_correcto(base)
    invariantes_de_pago(base)
    inv = base.invariantes()
    assert inv.get("ok") is True, f"invariantes: {inv}"
