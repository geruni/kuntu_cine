"""Rutas de salud (E07 §15). Ambas son publicas.

``/salud/listo`` responde ``503`` si PostgreSQL o Redis no responden; ``proxy`` la usa para sacar
la replica de la rotacion. No es un error de negocio, por eso no usa el formato de E07 §2: el cuerpo
dice que dependencia fallo, sin detalles internos.
"""

import asyncio
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kuntur.plataforma import redis as kc_redis
from kuntur.plataforma.bd import BaseDatos

router = APIRouter(prefix="/salud", tags=["salud"])


class EstadoVivo(BaseModel):
    estado: Literal["ok"]


class EstadoListo(BaseModel):
    estado: Literal["ok", "no_listo"]
    bd: bool
    redis: bool


@router.get(
    "/vivo",
    response_model=EstadoVivo,
    summary="El proceso responde (publica)",
    openapi_extra={"x-kc-acceso": "publico"},
)
async def vivo() -> EstadoVivo:
    return EstadoVivo(estado="ok")


@router.get(
    "/listo",
    response_model=EstadoListo,
    summary="PostgreSQL y Redis responden (publica)",
    responses={503: {"model": EstadoListo, "description": "Alguna dependencia no responde"}},
    openapi_extra={"x-kc-acceso": "publico"},
)
async def listo(request: Request) -> JSONResponse:
    base: BaseDatos = request.app.state.bd
    bd_ok, redis_ok = await asyncio.gather(
        base.responde(), kc_redis.responde(request.app.state.redis)
    )
    ok = bd_ok and redis_ok
    cuerpo = EstadoListo(estado="ok" if ok else "no_listo", bd=bd_ok, redis=redis_ok)
    return JSONResponse(cuerpo.model_dump(), status_code=200 if ok else 503)
