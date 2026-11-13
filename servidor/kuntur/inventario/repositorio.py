"""SQL de ``inventario``. Hoy solo crea las filas de ``asiento_funcion`` (T-011)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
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
