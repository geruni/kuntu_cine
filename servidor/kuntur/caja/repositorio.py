"""SQL de ``turno_caja`` y ``movimiento_caja`` (E06 §9).

``turno_caja``: ``abierto → cerrado`` como ``UPDATE … WHERE estado = 'abierto'`` (E05 §3).
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, cajero_id, sede_id, estado, fondo_inicial_centimos, efectivo_esperado_centimos, "
    "efectivo_contado_centimos, diferencia_centimos, motivo_diferencia, abierto_en, cerrado_en"
)


class TurnoYaAbierto(Exception):
    """``turno_caja_abierto_uq``: un turno abierto por cajero."""


async def insertar(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    try:
        async with sesion.begin_nested():
            await sesion.execute(
                text(
                    "INSERT INTO turno_caja (id, cajero_id, sede_id, estado, "
                    "fondo_inicial_centimos, abierto_en) VALUES (:id, :cajero_id, :sede_id, "
                    "'abierto', :fondo_inicial_centimos, :abierto_en)"
                ),
                datos,
            )
    except IntegrityError as exc:
        if "turno_caja_abierto_uq" in str(exc.orig):
            raise TurnoYaAbierto from exc
        raise


async def abierto_de(
    sesion: AsyncSession, cajero_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS} FROM turno_caja WHERE cajero_id = :c "  # noqa: S608
                f"AND estado = 'abierto'{sufijo}"
            ),
            {"c": cajero_id},
        )
    ).one_or_none()


async def obtener(sesion: AsyncSession, turno_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM turno_caja WHERE id = :id"),  # noqa: S608
            {"id": turno_id},
        )
    ).one_or_none()


async def cerrar(
    sesion: AsyncSession,
    turno_id: UUID,
    *,
    esperado: int,
    contado: int,
    diferencia: int,
    motivo: str | None,
    ahora: datetime,
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE turno_caja SET estado = 'cerrado', efectivo_esperado_centimos = :esperado, "
            "efectivo_contado_centimos = :contado, diferencia_centimos = :diferencia, "
            "motivo_diferencia = :motivo, cerrado_en = :ahora "
            "WHERE id = :id AND estado = 'abierto'"
        ),
        {
            "id": turno_id,
            "esperado": esperado,
            "contado": contado,
            "diferencia": diferencia,
            "motivo": motivo,
            "ahora": ahora,
        },
    )
    return bool(getattr(r, "rowcount", 0))


async def insertar_movimiento(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO movimiento_caja (id, turno_caja_id, tipo, medio, monto_centimos, "
            "compra_id, reembolso_id, entrada_id, creado_en) VALUES (:id, :turno_caja_id, :tipo, "
            ":medio, :monto_centimos, :compra_id, :reembolso_id, :entrada_id, :creado_en)"
        ),
        datos,
    )


async def movimientos(sesion: AsyncSession, turno_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, tipo, medio, monto_centimos, compra_id, reembolso_id, entrada_id, "
            "creado_en FROM movimiento_caja WHERE turno_caja_id = :t ORDER BY creado_en, id"
        ),
        {"t": turno_id},
    )
    return list(filas)
