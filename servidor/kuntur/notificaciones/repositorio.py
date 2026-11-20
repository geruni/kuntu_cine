"""SQL de ``notificacion`` y ``correo_saliente`` (E06 §11). Solo este modulo las toca."""

import json
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

# --- bandeja ---------------------------------------------------------------------------------


async def insertar_notificacion(sesion: AsyncSession, fila: dict[str, Any]) -> bool:
    """``ON CONFLICT DO NOTHING`` por ``clave_idempotencia``: falso si ya existia (F19)."""
    r = await sesion.execute(
        text(
            "INSERT INTO notificacion (id, cuenta_id, tipo, titulo, cuerpo, datos, "
            "clave_idempotencia, creado_en) VALUES (:id, :cuenta_id, :tipo, :titulo, :cuerpo, "
            "CAST(:datos AS jsonb), :clave, :creado_en) "
            "ON CONFLICT (clave_idempotencia) DO NOTHING RETURNING id"
        ),
        {**fila, "datos": json.dumps(fila["datos"])},
    )
    return r.scalar_one_or_none() is not None


async def de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, limite: int, cursor: tuple[datetime, UUID] | None
) -> list[Row[Any]]:
    """La mas reciente primero, paginado por ``(creado_en, id)``."""
    filtro = "" if cursor is None else " AND (creado_en, id) < (:c_en, :c_id)"
    filas = await sesion.execute(
        text(
            "SELECT id, tipo, titulo, cuerpo, datos, leida_en, creado_en FROM notificacion "  # noqa: S608
            f"WHERE cuenta_id = :cuenta{filtro} ORDER BY creado_en DESC, id DESC LIMIT :n"
        ),
        {
            "cuenta": cuenta_id,
            "n": limite,
            "c_en": None if cursor is None else cursor[0],
            "c_id": None if cursor is None else cursor[1],
        },
    )
    return list(filas)


async def no_leidas(sesion: AsyncSession, cuenta_id: UUID) -> int:
    return int(
        (
            await sesion.execute(
                text("SELECT count(*) FROM notificacion WHERE cuenta_id = :c AND leida_en IS NULL"),
                {"c": cuenta_id},
            )
        ).scalar_one()
    )


async def marcar_leida(
    sesion: AsyncSession, cuenta_id: UUID, notificacion_id: UUID, ahora: datetime
) -> bool:
    """Falso si no existe o es de otra cuenta. Repetir no cambia la primera hora de lectura."""
    r = await sesion.execute(
        text(
            "UPDATE notificacion SET leida_en = COALESCE(leida_en, :ahora) "
            "WHERE id = :id AND cuenta_id = :c RETURNING id"
        ),
        {"id": notificacion_id, "c": cuenta_id, "ahora": ahora},
    )
    return r.scalar_one_or_none() is not None


# --- correo saliente -------------------------------------------------------------------------


async def insertar_correo(sesion: AsyncSession, fila: dict[str, Any]) -> bool:
    r = await sesion.execute(
        text(
            "INSERT INTO correo_saliente (id, cuenta_id, destino_cifrado, plantilla, datos, "
            "clave_idempotencia, proximo_intento_en, creado_en) VALUES (:id, :cuenta_id, "
            ":destino_cifrado, :plantilla, CAST(:datos AS jsonb), :clave, :ahora, :ahora) "
            "ON CONFLICT (clave_idempotencia) DO NOTHING RETURNING id"
        ),
        {**fila, "datos": json.dumps(fila["datos"])},
    )
    return r.scalar_one_or_none() is not None


async def correos_pendientes(sesion: AsyncSession, ahora: datetime, n: int) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, cuenta_id, destino_cifrado, plantilla, datos, clave_idempotencia, "
            "intentos FROM correo_saliente "
            "WHERE estado = 'pendiente' AND proximo_intento_en <= :ahora "
            "ORDER BY proximo_intento_en LIMIT :n FOR UPDATE SKIP LOCKED"
        ),
        {"ahora": ahora, "n": n},
    )
    return list(filas)


async def reservar_correo(sesion: AsyncSession, correo_id: UUID, hasta: datetime) -> None:
    await sesion.execute(
        text(
            "UPDATE correo_saliente SET proximo_intento_en = :hasta "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": correo_id, "hasta": hasta},
    )


async def correo_enviado(sesion: AsyncSession, correo_id: UUID, ahora: datetime) -> None:
    await sesion.execute(
        text(
            "UPDATE correo_saliente SET estado = 'enviado', enviado_en = :ahora "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": correo_id, "ahora": ahora},
    )


async def correo_fallo(
    sesion: AsyncSession, correo_id: UUID, hasta: datetime, maximo: int, definitivo: bool
) -> None:
    """Suma un intento; ``fallido`` al llegar a ``maximo`` o si reintentar no sirve."""
    await sesion.execute(
        text(
            "UPDATE correo_saliente SET intentos = intentos + 1, proximo_intento_en = :hasta, "
            "estado = CASE WHEN :definitivo OR intentos + 1 >= :maximo THEN 'fallido' "
            "ELSE 'pendiente' END WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": correo_id, "hasta": hasta, "maximo": maximo, "definitivo": definitivo},
    )


async def correos_intentos(sesion: AsyncSession, correo_id: UUID) -> int | None:
    valor = (
        await sesion.execute(
            text("SELECT intentos FROM correo_saliente WHERE id = :id"), {"id": correo_id}
        )
    ).scalar_one_or_none()
    return None if valor is None else int(valor)


# --- cuenta eliminada (T-048, E10 §7.2, E08 §1.2) --------------------------------------------


async def borrar_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> tuple[int, int]:
    """Borra la bandeja de la cuenta y sus correos aun ``pendiente``. Repetirlo no hace nada."""
    avisos = await sesion.execute(
        text("DELETE FROM notificacion WHERE cuenta_id = :c"), {"c": cuenta_id}
    )
    correos = await sesion.execute(
        text("DELETE FROM correo_saliente WHERE cuenta_id = :c AND estado = 'pendiente'"),
        {"c": cuenta_id},
    )
    return int(getattr(avisos, "rowcount", 0) or 0), int(getattr(correos, "rowcount", 0) or 0)
