"""Modos de falla globales (E08 §5.4) y el corte de conexion.

Una falla vale para un ``alcance`` (``pasarela`` o ``comprobantes``) hasta el siguiente
``POST /control/fallas`` de ese alcance o hasta que vence su ``duracion_seg``.
"""

import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any, Literal

from starlette.types import ASGIApp, Receive, Scope, Send

from simulador.almacen import Almacen
from simulador.errores import ConexionCortada

Alcance = Literal["pasarela", "comprobantes"]
Modo = Literal[
    "ninguna",
    "caida",
    "lenta",
    "error_500",
    "sin_avisos",
    "avisos_duplicados",
    "avisos_firma_invalida",
]
CLAVE_TRANSPORTE = "sim.transporte"


@dataclass(frozen=True)
class Falla:
    modo: Modo
    demora_ms: int = 0
    hasta: float | None = None  # segundos epoch; None = hasta el siguiente POST

    def vigente(self, ahora: float) -> bool:
        return self.hasta is None or ahora < self.hasta

    def a_dict(self) -> dict[str, Any]:
        return {"modo": self.modo, "demora_ms": self.demora_ms, "hasta": self.hasta}


async def falla_activa(
    almacen: Almacen, alcance: Alcance, ahora: float | None = None
) -> Falla | None:
    datos = (await almacen.fallas()).get(alcance)
    if datos is None:
        return None
    falla = Falla(modo=datos["modo"], demora_ms=int(datos["demora_ms"]), hasta=datos["hasta"])
    return falla if falla.vigente(time.time() if ahora is None else ahora) else None


def alcance_de(ruta: str) -> Alcance | None:
    if ruta.startswith("/pasarela/"):
        return "pasarela"
    if ruta.startswith("/comprobantes/"):
        return "comprobantes"
    return None


async def cortar(scope: Scope) -> None:
    """Corta la conexion TCP sin responder (tarjeta ``…0135`` y modo ``caida``).

    Con Uvicorn el transporte se toma del ``send`` original (lo guarda ``guardar_transporte``). Sin
    transporte (cliente ASGI en memoria de las pruebas) se lanza ``ConexionCortada`` y quien
    llama la ve como un error de conexion.
    """
    transporte = scope.get(CLAVE_TRANSPORTE)
    if transporte is not None:
        transporte.abort()
        # Deja que el bucle registre la desconexion: asi Uvicorn no intenta responder un 500.
        await asyncio.sleep(0)
        await asyncio.sleep(0)
    raise ConexionCortada


def guardar_transporte(scope: Scope, send: Send) -> None:
    """Toma el transporte del ``send`` de Uvicorn, antes de que Starlette lo envuelva."""
    ciclo = getattr(send, "__self__", None)
    scope[CLAVE_TRANSPORTE] = getattr(ciclo, "transport", None)


class MiddlewareFallas:
    """Aplica la falla global del alcance y absorbe los cortes de conexion."""

    def __init__(self, app: ASGIApp, almacen: Almacen) -> None:
        self.app = app
        self.almacen = almacen

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        transporte = scope.get(CLAVE_TRANSPORTE)
        try:
            alcance = alcance_de(scope["path"])
            falla = None if alcance is None else await falla_activa(self.almacen, alcance)
            if falla is not None and falla.modo == "caida":
                await cortar(scope)
            if falla is not None and falla.modo == "lenta":
                await asyncio.sleep(falla.demora_ms / 1000)
            if falla is not None and falla.modo == "error_500":
                await _responder_500(send)
                return
            await self.app(scope, receive, send)
        except ConexionCortada:
            if transporte is None:
                raise
            # La conexion ya no existe: no hay a quien responder.


async def _responder_500(send: Send) -> None:
    cuerpo = json.dumps({"error": "error_interno", "detalle": "Falla simulada"}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 500,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", b"%d" % len(cuerpo)),
            ],
        }
    )
    await send({"type": "http.response.body", "body": cuerpo})
