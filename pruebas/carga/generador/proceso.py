"""Un proceso del generador: lanza sus usuarios a su hora de llegada.

Cada proceso tiene su propio bucle de eventos (uvloop) y escribe sus CSV. El
proceso principal reparte las llegadas por turno (llegada i -> proceso i % N),
asi todos los procesos siguen el mismo modelo de llegadas.
"""

from __future__ import annotations

import asyncio
import random
import time
from pathlib import Path
from typing import Any

from generador import config
from generador.registro import Registro
from generador.usuario import Estado, Usuario


async def _muestrear(reg: Registro, estado: Estado, parar: asyncio.Event) -> None:
    while not parar.is_set():
        reg.muestras.writerow([f"{time.time():.3f}", estado.sse_abiertas, estado.usuarios_activos])
        try:
            await asyncio.wait_for(parar.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            pass


async def _principal(
    proceso: int,
    llegadas: list[tuple[float, int, str, dict[str, Any]]],
    t0: float,
    carpeta: Path,
    escala: float,
    tiempo_max_recorrido: float,
    fila: bool,
    opciones: dict[str, Any] | None = None,
) -> None:
    random.seed(1000 + proceso)
    reg = Registro(carpeta, proceso)
    estado = Estado(fila=fila)
    tls = config.contexto_tls()
    parar = asyncio.Event()
    muestreo = asyncio.create_task(_muestrear(reg, estado, parar))
    tareas: list[asyncio.Task[None]] = []

    async def uno(u: Usuario, llegada: float, fase: str) -> None:
        try:
            await asyncio.wait_for(u.recorrido(llegada, fase), timeout=tiempo_max_recorrido)
        except asyncio.TimeoutError:
            pass  # `recorrido` ya registro "cancelado"

    for desfase, numero, fase, sesion in llegadas:
        espera = t0 + desfase - time.time()
        if espera > 0:
            await asyncio.sleep(espera)
        u = Usuario(numero, sesion, reg, estado, tls, escala, **(opciones or {}))
        tareas.append(asyncio.create_task(uno(u, time.time(), fase)))
    if tareas:
        await asyncio.gather(*tareas, return_exceptions=True)
    parar.set()
    await muestreo
    reg.cerrar()


def ejecutar(
    proceso: int,
    llegadas: list[tuple[float, int, str, dict[str, Any]]],
    t0: float,
    carpeta: str,
    escala: float,
    tiempo_max_recorrido: float,
    fila: bool,
    opciones: dict[str, Any] | None = None,
) -> None:
    """Punto de entrada del proceso hijo. `opciones` va a cada `Usuario` (4.2: ambito y funciones)."""
    import uvloop

    uvloop.run(_principal(proceso, llegadas, t0, Path(carpeta), escala, tiempo_max_recorrido, fila, opciones))
