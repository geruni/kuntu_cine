"""SQL de ``reclamo`` (E06 §11). La hora siempre llega como ``:ahora`` (nunca ``now()``)."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, numero, codigo_seguimiento_hash, cuenta_id, sede_id, tipo, nombre, doc_tipo, doc_cifrado, "
    "domicilio_cifrado, telefono_cifrado, correo, es_menor, apoderado_nombre, bien_tipo, "
    "monto_reclamado_centimos, descripcion, pedido, compra_id, estado, respuesta, respondido_por, "
    "registrado_en, vence_en, respondido_en"
)
LISTA_MAX = 500


async def candado_numeracion(sesion: AsyncSession, anio: int) -> None:
    """Dos registros a la vez no toman el mismo correlativo (el ``UNIQUE`` lo garantiza igual,
    pero sin el candado uno de los dos fallaria)."""
    await sesion.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:c))"), {"c": f"reclamo_numero:{anio}"}
    )


async def ultimo_correlativo(sesion: AsyncSession, anio: int) -> int:
    prefijo = f"LR-{anio:04d}-"
    valor = (
        await sesion.execute(
            text(
                "SELECT max(CAST(right(numero, 6) AS integer)) FROM reclamo "
                "WHERE numero LIKE :patron"
            ),
            {"patron": f"{prefijo}%"},
        )
    ).scalar_one_or_none()
    return int(valor or 0)


async def insertar(sesion: AsyncSession, fila: Mapping[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO reclamo (id, numero, codigo_seguimiento_hash, cuenta_id, sede_id, tipo, "
            "nombre, doc_tipo, doc_cifrado, domicilio_cifrado, telefono_cifrado, correo, "
            "es_menor, apoderado_nombre, bien_tipo, monto_reclamado_centimos, descripcion, "
            "pedido, compra_id, estado, registrado_en, vence_en) "
            "VALUES (:id, :numero, :codigo_seguimiento_hash, "
            ":cuenta_id, :sede_id, :tipo, :nombre, :doc_tipo, :doc_cifrado, :domicilio_cifrado, "
            ":telefono_cifrado, :correo, :es_menor, :apoderado_nombre, :bien_tipo, "
            ":monto_reclamado_centimos, :descripcion, :pedido, :compra_id, 'registrado', "
            ":registrado_en, :vence_en)"
        ),
        dict(fila),
    )


async def obtener(sesion: AsyncSession, reclamo_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM reclamo WHERE id = :id"),  # noqa: S608
            {"id": reclamo_id},
        )
    ).first()


async def por_numero(sesion: AsyncSession, numero: str) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM reclamo WHERE numero = :n"),  # noqa: S608
            {"n": numero},
        )
    ).first()


async def de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    return list(
        (
            await sesion.execute(
                text(
                    f"SELECT {_COLUMNAS} FROM reclamo WHERE cuenta_id = :c "  # noqa: S608
                    "ORDER BY registrado_en DESC, id DESC LIMIT :limite"
                ),
                {"c": cuenta_id, "limite": LISTA_MAX},
            )
        ).all()
    )


async def listar(sesion: AsyncSession, sede_id: UUID | None, estado: str | None) -> list[Row[Any]]:
    """``sede_id`` nulo: todas las sedes (alcance ``todas``)."""
    return list(
        (
            await sesion.execute(
                text(
                    f"SELECT {_COLUMNAS} FROM reclamo "  # noqa: S608
                    "WHERE (CAST(:sede AS uuid) IS NULL OR sede_id = :sede) "
                    "AND (CAST(:estado AS text) IS NULL OR estado = :estado) "
                    "ORDER BY registrado_en DESC, id DESC LIMIT :limite"
                ),
                {"sede": sede_id, "estado": estado, "limite": LISTA_MAX},
            )
        ).all()
    )


async def atender(sesion: AsyncSession, reclamo_id: UUID) -> bool:
    """``registrado → en_atencion`` (E05: ``UPDATE … WHERE estado = <origen>``)."""
    r = await sesion.execute(
        text("UPDATE reclamo SET estado = 'en_atencion' WHERE id = :id AND estado = 'registrado'"),
        {"id": reclamo_id},
    )
    return bool(r.rowcount)  # type: ignore[attr-defined]


async def responder(
    sesion: AsyncSession, reclamo_id: UUID, respuesta: str, por: UUID, ahora: datetime
) -> bool:
    """``en_atencion → respondido``."""
    r = await sesion.execute(
        text(
            "UPDATE reclamo SET estado = 'respondido', respuesta = :respuesta, "
            "respondido_por = :por, respondido_en = :ahora "
            "WHERE id = :id AND estado = 'en_atencion'"
        ),
        {"id": reclamo_id, "respuesta": respuesta, "por": por, "ahora": ahora},
    )
    return bool(r.rowcount)  # type: ignore[attr-defined]


async def por_vencer(sesion: AsyncSession, antes_de: datetime) -> list[Row[Any]]:
    """Los no respondidos que vencen antes de ``antes_de`` (incluye los ya vencidos: si el
    ``worker`` estuvo dormido, el aviso llega tarde pero llega)."""
    return list(
        (
            await sesion.execute(
                text(
                    "SELECT id, numero, tipo, sede_id, vence_en FROM reclamo "
                    "WHERE estado <> 'respondido' AND vence_en < :antes "
                    "ORDER BY vence_en, id"
                ),
                {"antes": antes_de},
            )
        ).all()
    )


async def todos_de_cuenta(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    """Todos los reclamos ligados a la cuenta, sin tope (``GET /yo/datos``, T-048)."""
    return list(
        (
            await sesion.execute(
                text(
                    f"SELECT {_COLUMNAS} FROM reclamo WHERE cuenta_id = :c "  # noqa: S608
                    "ORDER BY registrado_en, id"
                ),
                {"c": cuenta_id},
            )
        ).all()
    )
