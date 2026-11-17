"""SQL de ``antifraude`` (E06 §11). Unico lugar que toca ``bloqueo`` y ``alerta_antifraude``.

Toda hora llega como ``:ahora`` del ``Reloj`` (E03 §7.4).
"""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

_ALERTA = "id, regla, cuenta_id, compra_id, detalle, estado, creado_en"


async def candado(sesion: AsyncSession, nombre: str) -> None:
    """Serializa la evaluacion de una regla para un sujeto hasta el fin de la transaccion: dos
    rechazos o dos compras a la vez no crean dos bloqueos ni dos alertas. Es un candado consultivo
    (no toca filas), asi que no altera el orden de bloqueo de E09 §4."""
    await sesion.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:n, 0))"), {"n": f"antifraude:{nombre}"}
    )


# --- bloqueo ---------------------------------------------------------------------------------


async def bloqueo_vigente(
    sesion: AsyncSession, tipo: str, sujeto: str, ahora: datetime
) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT id, hasta, creado_en FROM bloqueo "
                "WHERE tipo = :tipo AND sujeto = :sujeto AND hasta > :ahora "
                "ORDER BY hasta DESC LIMIT 1"
            ),
            {"tipo": tipo, "sujeto": sujeto, "ahora": ahora},
        )
    ).one_or_none()


async def ultimo_bloqueo_creado(sesion: AsyncSession, tipo: str, sujeto: str) -> datetime | None:
    valor = (
        await sesion.execute(
            text("SELECT max(creado_en) FROM bloqueo WHERE tipo = :tipo AND sujeto = :sujeto"),
            {"tipo": tipo, "sujeto": sujeto},
        )
    ).scalar_one()
    return valor  # type: ignore[no-any-return]


async def insertar_bloqueo(
    sesion: AsyncSession,
    *,
    bloqueo_id: UUID,
    tipo: str,
    sujeto: str,
    motivo: str,
    hasta: datetime,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO bloqueo (id, tipo, sujeto, motivo, hasta, creado_en) "
            "VALUES (:id, :tipo, :sujeto, :motivo, :hasta, :ahora)"
        ),
        {
            "id": bloqueo_id,
            "tipo": tipo,
            "sujeto": sujeto,
            "motivo": motivo,
            "hasta": hasta,
            "ahora": ahora,
        },
    )


# --- alerta_antifraude -----------------------------------------------------------------------


async def alerta_reciente(
    sesion: AsyncSession,
    *,
    regla: str,
    cuenta_id: UUID,
    desde: datetime | None,
    funcion_id: str | None = None,
) -> bool:
    """¿Hay ya una alerta de esa regla y cuenta (y funcion, en R4) creada desde ``desde``?"""
    r = await sesion.execute(
        text(
            "SELECT 1 FROM alerta_antifraude WHERE regla = :regla AND cuenta_id = :c "
            "AND (CAST(:desde AS timestamptz) IS NULL OR creado_en > :desde) "
            "AND (CAST(:f AS text) IS NULL OR detalle->>'funcion_id' = :f) LIMIT 1"
        ),
        {"regla": regla, "c": cuenta_id, "desde": desde, "f": funcion_id},
    )
    return r.first() is not None


async def insertar_alerta(
    sesion: AsyncSession,
    *,
    alerta_id: UUID,
    regla: str,
    cuenta_id: UUID,
    compra_id: UUID | None,
    detalle: dict[str, Any],
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO alerta_antifraude (id, regla, cuenta_id, compra_id, detalle, creado_en) "
            "VALUES (:id, :regla, :c, :compra, CAST(:detalle AS jsonb), :ahora)"
        ),
        {
            "id": alerta_id,
            "regla": regla,
            "c": cuenta_id,
            "compra": compra_id,
            "detalle": json.dumps(detalle),
            "ahora": ahora,
        },
    )


async def listar_alertas(
    sesion: AsyncSession, estado: str | None, limite: int, cursor: tuple[datetime, UUID] | None
) -> list[Row[Any]]:
    """La mas nueva primero; el cursor es (creado_en, id) de la ultima entregada."""
    c_en, c_id = cursor if cursor is not None else (None, None)
    return list(
        (
            await sesion.execute(
                text(
                    f"SELECT {_ALERTA} FROM alerta_antifraude "  # noqa: S608
                    "WHERE (CAST(:estado AS text) IS NULL OR estado = :estado) "
                    "AND (CAST(:c_en AS timestamptz) IS NULL OR (creado_en, id) < (:c_en, :c_id)) "
                    "ORDER BY creado_en DESC, id DESC LIMIT :limite"
                ),
                {"estado": estado, "c_en": c_en, "c_id": c_id, "limite": limite},
            )
        ).all()
    )


async def alerta(sesion: AsyncSession, alerta_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_ALERTA} FROM alerta_antifraude WHERE id = :id"),  # noqa: S608
            {"id": alerta_id},
        )
    ).one_or_none()


async def revisar_alerta(sesion: AsyncSession, alerta_id: UUID) -> None:
    await sesion.execute(
        text(
            "UPDATE alerta_antifraude SET estado = 'revisada' WHERE id = :id AND estado = 'abierta'"
        ),
        {"id": alerta_id},
    )
