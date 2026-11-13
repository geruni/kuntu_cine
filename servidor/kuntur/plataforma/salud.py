"""Rutas de salud (E07 §15).

T-001 solo necesita ``/salud/vivo``; ``/salud/listo`` comprueba PostgreSQL y Redis y llega con
``bd`` y ``redis`` en T-002.
"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/salud", tags=["salud"])


class EstadoVivo(BaseModel):
    estado: Literal["ok"]


@router.get("/vivo", response_model=EstadoVivo, summary="El proceso responde (publica)")
async def vivo() -> EstadoVivo:
    return EstadoVivo(estado="ok")
