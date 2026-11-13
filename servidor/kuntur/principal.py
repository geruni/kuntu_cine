"""Crea la aplicacion FastAPI y conecta los routers de cada modulo (E04 §1)."""

from fastapi import FastAPI

from kuntur.plataforma import salud

PREFIJO_API = "/api/v1"  # E07 §1


def crear_app() -> FastAPI:
    app = FastAPI(
        title="Kuntur Cines",
        version="0.1.0",
        openapi_url=f"{PREFIJO_API}/openapi.json",
        docs_url=f"{PREFIJO_API}/docs",
        redoc_url=None,
    )
    app.include_router(salud.router, prefix=PREFIJO_API)
    return app


app = crear_app()
