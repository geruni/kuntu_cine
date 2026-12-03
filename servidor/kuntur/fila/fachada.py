"""Fila: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.fila import repositorio
from kuntur.fila.preventas import (
    Limites,
    PreventaNueva,
    insertar,
    limites_de_preventa,
    preventa_de_pelicula,
)
from kuntur.fila.servicio import (
    GENERAL,
    ambito_de,
    ambito_de_preventa,
    exigir_pase,
    extender_cupo,
    interno,
    liberar_cupo,
    medidas,
    otorgar_pases,
    sembrar,
    tiene_pase,
)
from kuntur.fila.trabajos import admitir_fila

__all__ = [
    "GENERAL",
    "Limites",
    "PreventaNueva",
    "admitir_fila",
    "ambito_de",
    "ambito_de_preventa",
    "crear_preventa",
    "exigir_pase",
    "extender_cupo",
    "interno",
    "liberar_cupo",
    "limites_de_preventa",
    "medidas",
    "otorgar_pases",
    "preventa_de_pelicula",
    "sembrar",
    "sembrar_vivas",
    "tiene_pase",
]


async def crear_preventa(
    sesion: AsyncSession, nueva: PreventaNueva, creado_por: Any, ahora: datetime
) -> Any:
    """Para la semilla y el soporte de pruebas (V03 §2, §3.6, §3.7): valida, inserta y asigna las
    funciones, sin auditoria (no la crea una persona). Su estado en Redis lo pone
    ``sembrar_vivas`` despues del ``COMMIT`` (o el primer uso, o ``admitir_fila``)."""
    return await insertar(sesion, nueva, creado_por, ahora)


async def sembrar_vivas(sesion: AsyncSession, redis: Any, ahora: datetime) -> None:
    """Copia a Redis el estado de toda preventa viva (despues de reiniciar Redis o el escenario).
    Lee en ``sesion``; llamar con la transaccion ya confirmada o de solo lectura."""
    for p in await repositorio.vivas(sesion):
        await sembrar(redis, p, ahora)
