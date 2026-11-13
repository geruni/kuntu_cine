"""SQL de ``inventario``. Hoy solo crea las filas de ``asiento_funcion`` (T-011)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

LOTE = 50_000


async def insertar_libres(
    sesion: AsyncSession, funciones: Sequence[UUID], asientos: Sequence[UUID], ahora: datetime
) -> None:
    for i in range(0, len(funciones), LOTE):
        await sesion.execute(
            text(
                "INSERT INTO asiento_funcion (funcion_id, asiento_id, estado, actualizado_en) "
                "SELECT f, a, 'libre', :ahora FROM unnest(CAST(:f AS uuid[]), "
                "CAST(:a AS uuid[])) AS x(f, a)"
            ),
            {"f": list(funciones[i : i + LOTE]), "a": list(asientos[i : i + LOTE]), "ahora": ahora},
        )


async def conteos(sesion: AsyncSession, funcion_ids: list[UUID]) -> list[Row[Any]]:
    """Por funcion: total de asientos, ocupados (apartados o vendidos) y bloqueados."""
    filas = await sesion.execute(
        text(
            "SELECT funcion_id, count(*) AS total, "
            "count(*) FILTER (WHERE estado IN ('apartado','vendido')) AS ocupados, "
            "count(*) FILTER (WHERE estado = 'bloqueado') AS bloqueados "
            "FROM asiento_funcion WHERE funcion_id = ANY(:ids) GROUP BY funcion_id"
        ),
        {"ids": funcion_ids},
    )
    return list(filas)
