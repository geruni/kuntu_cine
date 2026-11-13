"""Crea la aplicacion FastAPI y conecta los routers de cada modulo (E04 §1)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from starlette.types import ASGIApp, Receive, Scope, Send

from kuntur.plataforma import errores, registros, salud, telemetria, vivo
from kuntur.plataforma import redis as kc_redis
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import Config, obtener_config
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import Reloj

PREFIJO_API = "/api/v1"  # E07 §1

_registro = structlog.get_logger("kuntur.principal")


class MiddlewareReloj:
    """Refresca el desfase del reloj de prueba al empezar cada peticion (E03 §7.4)."""

    def __init__(self, app: ASGIApp, reloj: Reloj) -> None:
        self.app = app
        self.reloj = reloj

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            try:
                await self.reloj.sincronizar()
            except Exception:
                # Sin Redis se sigue con el ultimo desfase conocido; /salud/listo ya avisa la caida.
                _registro.warning("reloj_sin_sincronizar")
        await self.app(scope, receive, send)


def crear_app(config: Config | None = None) -> FastAPI:
    config = config or obtener_config()
    registros.configurar(proceso=config.proceso, entorno=config.entorno)
    telemetria.configurar(config.otel_endpoint, servicio="kuntur-api")

    # Crear el motor y el cliente no abre conexiones: eso ocurre en la primera consulta.
    bd = BaseDatos(config.bd_url.get_secret_value())
    cliente_redis = kc_redis.crear_cliente(config.redis_url)
    reloj = Reloj(con_desfase=config.es_entorno_de_prueba, lector=cliente_redis)
    fallas = PuntosDeFalla(
        habilitado=config.es_entorno_de_prueba, variable=config.fallas, almacen=cliente_redis
    )

    canal_vivo = vivo.Vivo(cliente_redis)

    @asynccontextmanager
    async def ciclo_de_vida(_: FastAPI) -> AsyncIterator[None]:
        await canal_vivo.repartidor.iniciar()
        yield
        # Cierra las conexiones SSE: los clientes reconectan a otra replica (E08 §3.4).
        await canal_vivo.repartidor.detener()
        await bd.cerrar()
        await cliente_redis.aclose()

    app = FastAPI(
        title="Kuntur Cines",
        version="0.1.0",
        openapi_url=f"{PREFIJO_API}/openapi.json",
        docs_url=f"{PREFIJO_API}/docs",
        redoc_url=None,
        lifespan=ciclo_de_vida,
    )
    app.state.config = config
    app.state.bd = bd
    app.state.redis = cliente_redis
    app.state.reloj = reloj
    app.state.fallas = fallas
    app.state.vivo = canal_vivo

    errores.instalar(app)
    # El ultimo agregado es el mas externo: la traza envuelve todo, incluso al reloj.
    if config.es_entorno_de_prueba:
        app.add_middleware(MiddlewareReloj, reloj=reloj)
    app.add_middleware(telemetria.MiddlewareTraza)

    app.include_router(salud.router, prefix=PREFIJO_API)
    app.include_router(vivo.router, prefix=PREFIJO_API)
    if config.es_entorno_de_prueba:
        # V03 §2, CS-35: en demo estas rutas no existen (responden 404).
        from kuntur.soporte_pruebas.router import router as router_pruebas

        app.include_router(router_pruebas)
    return app
