"""SQL de ``ingreso``: ``dispositivo``, ``validacion`` y ``aforo_funcion`` (E06 §8). Solo tablas
propias: la entrada se pide a ``entradas`` y la funcion a ``catalogo``."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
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


# --- dispositivo ----------------------------------------------------------------------------

_DISPOSITIVO = (
    "id, sede_id, nombre, registrado_por, ultimo_latido_en, ultima_sincronizacion_en, "
    "pendientes_reportados, funciones_activas, creado_en"
)


async def insertar_dispositivo(
    sesion: AsyncSession,
    dispositivo_id: UUID,
    sede_id: UUID,
    nombre: str,
    registrado_por: UUID,
    ahora: datetime,
) -> None:
    """Repetir el registro no duplica: el ``id`` lo genera el lector (E07 §8)."""
    await sesion.execute(
        text(
            "INSERT INTO dispositivo (id, sede_id, nombre, registrado_por, creado_en) "
            "VALUES (:id, :sede, :nombre, :por, :ahora) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": dispositivo_id, "sede": sede_id, "nombre": nombre, "por": registrado_por,
         "ahora": ahora},
    )  # fmt: skip


async def dispositivo(sesion: AsyncSession, dispositivo_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_DISPOSITIVO} FROM dispositivo WHERE id = :id"),  # noqa: S608
            {"id": dispositivo_id},
        )
    ).one_or_none()


async def dispositivos_de_sede(sesion: AsyncSession, sede_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_DISPOSITIVO} FROM dispositivo WHERE sede_id = :s "  # noqa: S608
            "ORDER BY nombre, id"
        ),
        {"s": sede_id},
    )
    return list(filas)


# --- validacion -----------------------------------------------------------------------------


async def validacion(sesion: AsyncSession, validacion_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                "SELECT id, entrada_id, funcion_id, dispositivo_id, tipo, modo, resultado, "
                "motivo_rechazo FROM validacion WHERE id = :id"
            ),
            {"id": validacion_id},
        )
    ).one_or_none()


async def insertar_validacion(sesion: AsyncSession, fila: dict[str, Any]) -> bool:
    """Falso si ya existia ese ``id`` (otra peticion con el mismo ``id`` gano)."""
    r = await sesion.execute(
        text(
            "INSERT INTO validacion (id, entrada_id, funcion_id, dispositivo_id, personal_id, "
            "tipo, modo, resultado, motivo_rechazo, ocurrida_en, hlc, recibida_en) VALUES "
            "(:id, :entrada_id, :funcion_id, :dispositivo_id, :personal_id, :tipo, :modo, "
            ":resultado, :motivo_rechazo, :ocurrida_en, :hlc, :recibida_en) "
            "ON CONFLICT (id) DO NOTHING"
        ),
        fila,
    )
    return bool(getattr(r, "rowcount", 0))


# --- aforo_funcion --------------------------------------------------------------------------


async def mover_aforo(
    sesion: AsyncSession, funcion_id: UUID, ingresos: int, salidas: int, reingresos: int
) -> Row[Any] | None:
    """Suma los contadores y recalcula ``dentro`` (nunca negativo, INV-16). Bloquea la fila hasta
    el ``COMMIT``: va despues de la entrada en el orden de bloqueo."""
    return (
        await sesion.execute(
            text(
                "UPDATE aforo_funcion SET ingresos = ingresos + :i, salidas = salidas + :s, "
                "reingresos = reingresos + :r, "
                "dentro = GREATEST(ingresos + :i + reingresos + :r - salidas - :s, 0) "
                "WHERE funcion_id = :f RETURNING funcion_id, sede_id, dentro, capacidad"
            ),
            {"f": funcion_id, "i": ingresos, "s": salidas, "r": reingresos},
        )
    ).one_or_none()


async def marcar_alerta(sesion: AsyncSession, funcion_id: UUID, pct: int, ahora: datetime) -> bool:
    """RN-38: la primera vez que ``dentro / capacidad >= pct %``. Verdadero solo esa vez."""
    r = await sesion.execute(
        text(
            "UPDATE aforo_funcion SET alerta_emitida_en = :ahora WHERE funcion_id = :f "
            "AND alerta_emitida_en IS NULL AND dentro * 100 >= capacidad * :pct"
        ),
        {"f": funcion_id, "pct": pct, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def aforos(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> dict[UUID, Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT funcion_id, sede_id, capacidad, ingresos, salidas, reingresos, dentro, "
            "alerta_emitida_en FROM aforo_funcion WHERE funcion_id = ANY(:f)"
        ),
        {"f": list(funcion_ids)},
    )
    return {f.funcion_id: f for f in filas}
