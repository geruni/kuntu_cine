"""App de prueba para ``vivo`` entre procesos: acceso permisivo y una ruta que publica.

Se levanta con ``uvicorn --factory pruebas.integracion.plataforma.app_vivo:crear``. La sesion es la
cabecera ``X-Prueba-Sesion``: solo existe en estas pruebas, nunca en la app real.
"""

from typing import Any

from fastapi import FastAPI, Request

from kuntur.plataforma.vivo import IdentidadVivo, Vivo
from kuntur.principal import crear_app


def crear() -> FastAPI:
    app = crear_app()
    vivo: Vivo = app.state.vivo

    async def identificar(request: Request) -> IdentidadVivo:
        return IdentidadVivo(sesion_id=request.headers.get("x-prueba-sesion", "s"))

    async def permitir(_: IdentidadVivo, __: str) -> None:
        return None

    vivo.configurar_acceso(identificar, {"funcion": permitir, "compra": permitir})

    @app.post("/api/v1/prueba-vivo")
    async def publicar(cuerpo: dict[str, Any]) -> dict[str, str]:
        await vivo.publicar(cuerpo["canal"], cuerpo["tipo"], cuerpo["datos"])
        return {"estado": "ok"}

    return app
