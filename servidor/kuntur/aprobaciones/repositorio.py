"""SQL de ``aprobaciones`` (E06 §9). Unico lugar que toca ``solicitud_aprobacion``."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, tipo, referencia_id, solicitante_id, estado, resumen, aprobador_id, comentario, "
    "creado_en, resuelta_en"
)


async def solicitud(
    sesion: AsyncSession, solicitud_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM solicitud_aprobacion WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": solicitud_id},
        )
    ).one_or_none()


async def de_referencia(
    sesion: AsyncSession, tipo: str, referencia_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS} FROM solicitud_aprobacion "  # noqa: S608
                f"WHERE tipo = :tipo AND referencia_id = :ref{sufijo}"
            ),
            {"tipo": tipo, "ref": referencia_id},
        )
    ).one_or_none()


async def insertar(
    sesion: AsyncSession,
    *,
    solicitud_id: UUID,
    tipo: str,
    referencia_id: UUID,
    solicitante_id: UUID,
    resumen: dict[str, Any],
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO solicitud_aprobacion "
            "(id, tipo, referencia_id, solicitante_id, resumen, creado_en) "
            "VALUES (:id, :tipo, :ref, :sol, CAST(:resumen AS jsonb), :ahora)"
        ),
        {
            "id": solicitud_id,
            "tipo": tipo,
            "ref": referencia_id,
            "sol": solicitante_id,
            "resumen": json.dumps(resumen),
            "ahora": ahora,
        },
    )


async def reabrir(
    sesion: AsyncSession,
    *,
    solicitud_id: UUID,
    solicitante_id: UUID,
    resumen: dict[str, Any],
    ahora: datetime,
) -> bool:
    """Vuelve a ``pendiente`` una solicitud resuelta sin aprobarse: (tipo, referencia) es UNIQUE."""
    r = await sesion.execute(
        text(
            "UPDATE solicitud_aprobacion SET estado = 'pendiente', solicitante_id = :sol, "
            "resumen = CAST(:resumen AS jsonb), aprobador_id = NULL, comentario = NULL, "
            "creado_en = :ahora, resuelta_en = NULL "
            "WHERE id = :id AND estado IN ('rechazada','cancelada')"
        ),
        {"id": solicitud_id, "sol": solicitante_id, "resumen": json.dumps(resumen), "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def resolver(
    sesion: AsyncSession,
    *,
    solicitud_id: UUID,
    estado: str,
    aprobador_id: UUID,
    comentario: str | None,
    ahora: datetime,
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE solicitud_aprobacion SET estado = :estado, aprobador_id = :apr, "
            "comentario = :com, resuelta_en = :ahora "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {
            "id": solicitud_id,
            "estado": estado,
            "apr": aprobador_id,
            "com": comentario,
            "ahora": ahora,
        },
    )
    return bool(getattr(r, "rowcount", 0))


async def cancelar(sesion: AsyncSession, solicitud_id: UUID, ahora: datetime) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE solicitud_aprobacion SET estado = 'cancelada', resuelta_en = :ahora "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": solicitud_id, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def listar(sesion: AsyncSession, estado: str | None) -> list[Row[Any]]:
    filtro = "" if estado is None else " WHERE estado = :estado"
    return list(
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS} FROM solicitud_aprobacion{filtro} "  # noqa: S608
                "ORDER BY creado_en DESC, id DESC LIMIT 500"
            ),
            {"estado": estado},
        )
    )
