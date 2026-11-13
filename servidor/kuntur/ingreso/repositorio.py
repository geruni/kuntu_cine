"""SQL de ``ingreso``. Hoy solo crea las filas de ``aforo_funcion`` (T-011)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def insertar_aforos(
    sesion: AsyncSession,
    funciones: Sequence[UUID],
    sedes: Sequence[UUID],
    capacidades: Sequence[int],
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO aforo_funcion (funcion_id, sede_id, capacidad) "
            "SELECT * FROM unnest(CAST(:f AS uuid[]), CAST(:s AS uuid[]), CAST(:c AS int[]))"
        ),
        {"f": list(funciones), "s": list(sedes), "c": list(capacidades)},
    )
