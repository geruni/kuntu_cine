"""SQL de ``comprobante`` y ``serie_comprobante`` (E06 §9). Solo este modulo las toca."""

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, tipo, serie, numero, compra_id, cortesia_id, reembolso_id, comprobante_afectado_id, "
    "receptor_doc_tipo, receptor_doc_cifrado, receptor_nombre, total_centimos, "
    "base_imponible_centimos, igv_centimos, es_gratuita, detalle, estado, clave_idempotencia, "
    "referencia_proveedor, intentos, proximo_intento_en, creado_en, emitido_en"
)


async def insertar(sesion: AsyncSession, fila: dict[str, Any]) -> UUID | None:
    """``ON CONFLICT DO NOTHING`` por ``clave_idempotencia``: devuelve ``None`` si ya existia."""
    datos = {
        "cortesia_id": None,
        **fila,
        "detalle": json.dumps(fila["detalle"], ensure_ascii=False),
    }
    return (
        await sesion.execute(
            text(
                "INSERT INTO comprobante (id, tipo, compra_id, cortesia_id, reembolso_id, "
                "comprobante_afectado_id, receptor_doc_tipo, receptor_doc_cifrado, "
                "receptor_nombre, total_centimos, base_imponible_centimos, igv_centimos, "
                "es_gratuita, detalle, clave_idempotencia, proximo_intento_en, creado_en) "
                "VALUES (:id, :tipo, :compra_id, :cortesia_id, :reembolso_id, "
                ":comprobante_afectado_id, "
                ":receptor_doc_tipo, :receptor_doc_cifrado, :receptor_nombre, :total_centimos, "
                ":base_imponible_centimos, :igv_centimos, :es_gratuita, CAST(:detalle AS jsonb), "
                ":clave_idempotencia, :proximo_intento_en, :creado_en) "
                "ON CONFLICT (clave_idempotencia) DO NOTHING RETURNING id"
            ),
            datos,
        )
    ).scalar_one_or_none()


async def obtener(sesion: AsyncSession, comprobante_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM comprobante WHERE id = :id"),  # noqa: S608
            {"id": comprobante_id},
        )
    ).one_or_none()


async def por_clave(sesion: AsyncSession, clave: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM comprobante WHERE clave_idempotencia = :c"),  # noqa: S608
            {"c": clave},
        )
    ).one_or_none()


async def varios(sesion: AsyncSession, ids: Sequence[UUID]) -> dict[UUID, Row[Any]]:
    if not ids:
        return {}
    filas = await sesion.execute(
        text(f"SELECT {_COLUMNAS} FROM comprobante WHERE id = ANY(:ids)"),  # noqa: S608
        {"ids": list(ids)},
    )
    return {f.id: f for f in filas}


async def de_compra(sesion: AsyncSession, compra_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM comprobante WHERE compra_id = :c "  # noqa: S608
            "ORDER BY creado_en, id"
        ),
        {"c": compra_id},
    )
    return list(filas)


async def pendientes(sesion: AsyncSession, ahora: datetime, n: int) -> list[Row[Any]]:
    """E09 §17.1: los que tocan, con ``SKIP LOCKED`` (dos ``worker`` no toman el mismo)."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM comprobante "  # noqa: S608
            "WHERE estado = 'pendiente' AND proximo_intento_en <= :ahora "
            "ORDER BY proximo_intento_en LIMIT :n FOR UPDATE SKIP LOCKED"
        ),
        {"ahora": ahora, "n": n},
    )
    return list(filas)


async def siguiente_numero(sesion: AsyncSession, serie: str, tipo: str) -> int:
    """Numeracion sin huecos (CA-RNF-LEG-02-1): la fila de la serie queda bloqueada hasta el
    ``COMMIT``, y el numero se guarda en el comprobante en la misma transaccion."""
    return int(
        (
            await sesion.execute(
                text(
                    "INSERT INTO serie_comprobante (serie, tipo, ultimo_numero) "
                    "VALUES (:s, :t, 1) ON CONFLICT (serie) DO UPDATE "
                    "SET ultimo_numero = serie_comprobante.ultimo_numero + 1 "
                    "RETURNING ultimo_numero"
                ),
                {"s": serie, "t": tipo},
            )
        ).scalar_one()
    )


async def numerar(sesion: AsyncSession, comprobante_id: UUID, serie: str, numero: int) -> None:
    await sesion.execute(
        text(
            "UPDATE comprobante SET serie = :s, numero = :n "
            "WHERE id = :id AND numero IS NULL AND estado = 'pendiente'"
        ),
        {"id": comprobante_id, "s": serie, "n": numero},
    )


async def posponer(sesion: AsyncSession, comprobante_id: UUID, hasta: datetime) -> None:
    """Sin sumar intento: reserva el comprobante mientras se envia, o espera al afectado."""
    await sesion.execute(
        text(
            "UPDATE comprobante SET proximo_intento_en = :hasta "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": comprobante_id, "hasta": hasta},
    )


async def fallo(sesion: AsyncSession, comprobante_id: UUID, hasta: datetime) -> None:
    await sesion.execute(
        text(
            "UPDATE comprobante SET intentos = intentos + 1, proximo_intento_en = :hasta "
            "WHERE id = :id AND estado = 'pendiente'"
        ),
        {"id": comprobante_id, "hasta": hasta},
    )


async def resolver(
    sesion: AsyncSession,
    comprobante_id: UUID,
    estado: str,
    referencia: str | None,
    respuesta: dict[str, Any],
    ahora: datetime,
) -> Row[Any] | None:
    """``pendiente → emitido | rechazado``. ``None`` si ya estaba resuelto."""
    return (
        await sesion.execute(
            text(
                "UPDATE comprobante SET estado = :estado, referencia_proveedor = :ref, "
                "respuesta_proveedor = CAST(:resp AS jsonb), "
                "emitido_en = CASE WHEN :estado = 'emitido' THEN CAST(:ahora AS timestamptz) END "
                "WHERE id = :id AND estado = 'pendiente' "
                "RETURNING id, tipo, serie, numero, compra_id, reembolso_id"
            ),
            {
                "id": comprobante_id,
                "estado": estado,
                "ref": referencia,
                "resp": json.dumps(respuesta),
                "ahora": ahora,
            },
        )
    ).one_or_none()
