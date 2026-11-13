"""Aplicacion del simulador: ``uvicorn --factory simulador.principal:crear_app --port 9000``."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from starlette.types import Receive, Scope, Send

from simulador import comprobantes, control, pasarela
from simulador.almacen import Almacen
from simulador.avisos import Avisos
from simulador.config import Config
from simulador.errores import ErrorSim
from simulador.fallas import MiddlewareFallas, guardar_transporte

registro = logging.getLogger("simulador")


class AppSimulador(FastAPI):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            guardar_transporte(scope, send)
        await super().__call__(scope, receive, send)


async def _bucle(app: FastAPI) -> None:
    """Resuelve los cargos ``pendiente`` y envia los avisos vencidos."""
    estado: Any = app.state
    while True:
        try:
            await estado.pasarela.resolver_pendientes()
            await estado.avisos.ciclo()
        except Exception:
            registro.exception("ciclo del simulador fallo")
        await asyncio.sleep(estado.config.tiempos.ciclo_s)


def crear_app(
    config: Config | None = None,
    *,
    redis: Redis | None = None,
    cliente_avisos: httpx.AsyncClient | None = None,
    con_bucle: bool = True,
) -> FastAPI:
    """``redis`` y ``cliente_avisos`` se inyectan en las pruebas propias del simulador."""
    config = config or Config.desde_entorno()
    redis = redis or Redis.from_url(config.redis_url, decode_responses=True)
    almacen = Almacen(redis)

    @contextlib.asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        async with cliente_avisos or httpx.AsyncClient() as cliente:
            avisos = Avisos(almacen, config, cliente)
            app.state.avisos = avisos
            app.state.pasarela = pasarela.Pasarela(almacen, avisos, config)
            tarea = asyncio.create_task(_bucle(app)) if con_bucle else None
            try:
                yield
            finally:
                if tarea is not None:
                    tarea.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await tarea
                await redis.aclose()

    app = AppSimulador(
        title="Kuntur · simulador", lifespan=ciclo_de_vida, docs_url=None, redoc_url=None
    )
    app.state.config = config
    app.state.almacen = almacen
    app.state.proveedor = comprobantes.Proveedor(almacen, config.token_comprobantes)

    @app.exception_handler(ErrorSim)
    async def _error_sim(_: Request, exc: ErrorSim) -> JSONResponse:
        return JSONResponse(exc.cuerpo(), status_code=exc.estado)

    @app.exception_handler(RequestValidationError)
    async def _validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Solo dice que campo fallo, sin repetir el valor (podria ser un numero de tarjeta).
        campos = [".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()]
        return JSONResponse({"error": "validacion", "detalle": campos}, status_code=422)

    @app.get("/salud")
    async def salud() -> dict[str, str]:
        return {"estado": "ok"}

    app.include_router(pasarela.router)
    app.include_router(comprobantes.router)
    app.include_router(control.router)
    app.add_middleware(MiddlewareFallas, almacen=almacen)
    return app
