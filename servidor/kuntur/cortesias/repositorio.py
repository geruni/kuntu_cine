"""SQL de ``cortesia`` y ``cortesia_asiento`` (E06 §9). Solo este modulo las toca."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

_CORTESIA = (
    "id, solicitante_id, motivo, cantidad, estado, destinatario_correo::text AS "
    "destinatario_correo, creado_en, emitida_en"
)
VIVAS = ("emitida", "pendiente_aprobacion")  # las que cuentan para el cupo (CB-64, INV-14)


async def candado_funcion(sesion: AsyncSession, funcion_id: UUID) -> None:
    """Dos cortesias a la vez en la misma funcion no pasan las dos el cupo: la segunda cuenta
    despues de que la primera confirme (como el tope de RN-34, duda 236). Quien llama los toma en
    orden de ``funcion_id``."""
    await sesion.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:c))"), {"c": f"cortesia:{funcion_id}"}
    )


async def usados(sesion: AsyncSession, funcion_id: UUID) -> int:
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM cortesia_asiento ca JOIN cortesia c "
                    "ON c.id = ca.cortesia_id WHERE ca.funcion_id = :f "
                    "AND c.estado = ANY(CAST(:vivas AS text[]))"
                ),
                {"f": funcion_id, "vivas": list(VIVAS)},
            )
        ).scalar_one()
    )


async def insertar(
    sesion: AsyncSession,
    *,
    cortesia_id: UUID,
    solicitante_id: UUID,
    motivo: str,
    cantidad: int,
    estado: str,
    destinatario_correo: str | None,
    ahora: datetime,
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO cortesia (id, solicitante_id, motivo, cantidad, estado, "
            "destinatario_correo, creado_en, emitida_en) VALUES (:id, :s, :m, :n, :e, :d, "
            ":ahora, CASE WHEN :e = 'emitida' THEN CAST(:ahora AS timestamptz) END)"
        ),
        {
            "id": cortesia_id,
            "s": solicitante_id,
            "m": motivo,
            "n": cantidad,
            "e": estado,
            "d": destinatario_correo,
            "ahora": ahora,
        },
    )


async def insertar_asientos(
    sesion: AsyncSession, cortesia_id: UUID, pares: Sequence[tuple[UUID, UUID]]
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO cortesia_asiento (cortesia_id, funcion_id, asiento_id) VALUES (:c, :f, :a)"
        ),
        [{"c": cortesia_id, "f": f, "a": a} for f, a in pares],
    )


async def poner_entradas(
    sesion: AsyncSession, cortesia_id: UUID, funcion_id: UUID, entradas: dict[UUID, UUID]
) -> None:
    """``entradas``: asiento → entrada."""
    await sesion.execute(
        text(
            "UPDATE cortesia_asiento SET entrada_id = :e "
            "WHERE cortesia_id = :c AND funcion_id = :f AND asiento_id = :a"
        ),
        [{"c": cortesia_id, "f": funcion_id, "a": a, "e": e} for a, e in entradas.items()],
    )


async def obtener(
    sesion: AsyncSession, cortesia_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_CORTESIA} FROM cortesia WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": cortesia_id},
        )
    ).one_or_none()


async def pasar(
    sesion: AsyncSession, cortesia_id: UUID, origen: str, destino: str, ahora: datetime
) -> bool:
    """Transicion de E05 como ``UPDATE … WHERE estado = <origen>``."""
    r = await sesion.execute(
        text(
            "UPDATE cortesia SET estado = :d, emitida_en = CASE WHEN :d = 'emitida' "
            "THEN CAST(:ahora AS timestamptz) ELSE emitida_en END "
            "WHERE id = :id AND estado = :o"
        ),
        {"id": cortesia_id, "o": origen, "d": destino, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def asientos(sesion: AsyncSession, cortesia_ids: Sequence[UUID]) -> list[Row[Any]]:
    """``cortesia_id, funcion_id, asiento_id, entrada_id`` en orden fijo."""
    if not cortesia_ids:
        return []
    filas = await sesion.execute(
        text(
            "SELECT cortesia_id, funcion_id, asiento_id, entrada_id FROM cortesia_asiento "
            "WHERE cortesia_id = ANY(CAST(:c AS uuid[])) ORDER BY cortesia_id, funcion_id, "
            "asiento_id"
        ),
        {"c": list(cortesia_ids)},
    )
    return list(filas)


async def listar(
    sesion: AsyncSession,
    funcion_id: UUID | None,
    desde: datetime | None,
    hasta: datetime | None,
    limite: int,
) -> list[Row[Any]]:
    """Las mas recientes primero. ``desde``/``hasta`` sobre ``creado_en`` (``hasta`` exclusivo)."""
    filas = await sesion.execute(
        text(
            f"SELECT {_CORTESIA} FROM cortesia c "  # noqa: S608
            "WHERE (CAST(:f AS uuid) IS NULL OR EXISTS (SELECT 1 FROM cortesia_asiento ca "
            "WHERE ca.cortesia_id = c.id AND ca.funcion_id = CAST(:f AS uuid))) "
            "AND (CAST(:desde AS timestamptz) IS NULL OR c.creado_en >= :desde) "
            "AND (CAST(:hasta AS timestamptz) IS NULL OR c.creado_en < :hasta) "
            "ORDER BY c.creado_en DESC, c.id DESC LIMIT :n"
        ),
        {"f": funcion_id, "desde": desde, "hasta": hasta, "n": limite},
    )
    return list(filas)
