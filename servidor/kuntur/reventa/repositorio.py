"""SQL de ``oferta_reventa`` (E06 §9). Solo la tabla propia.

Las transiciones de E05 §2.5 se escriben como ``UPDATE … WHERE estado = 'publicada'``: si dos
caminos llegan a la vez (finalizador, retirar, expirar), solo uno cambia la fila.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_COLUMNAS = (
    "id, entrada_id, funcion_id, vendedor_cuenta_id, precio_centimos, comision_centimos, "
    "neto_centimos, estado, reserva_compra_id, reserva_vence_en, compra_id, entrada_nueva_id, "
    "motivo_cierre, publicada_en, cerrada_en"
)


class YaPublicada(Exception):
    """``oferta_publicada_uq``: la entrada ya tiene una oferta ``publicada``."""


async def insertar(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    try:
        async with sesion.begin_nested():
            await sesion.execute(
                text(
                    "INSERT INTO oferta_reventa (id, entrada_id, funcion_id, vendedor_cuenta_id, "
                    "precio_centimos, comision_centimos, neto_centimos, estado, publicada_en) "
                    "VALUES (:id, :entrada_id, :funcion_id, :vendedor_cuenta_id, "
                    ":precio_centimos, :comision_centimos, :neto_centimos, 'publicada', "
                    ":publicada_en)"
                ),
                datos,
            )
    except IntegrityError as exc:
        if "oferta_publicada_uq" in str(exc.orig):
            raise YaPublicada from exc
        raise


async def obtener(
    sesion: AsyncSession, oferta_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM oferta_reventa WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": oferta_id},
        )
    ).one_or_none()


async def publicadas_de_vendedor_en_funcion(
    sesion: AsyncSession, cuenta_id: UUID, funcion_id: UUID
) -> int:
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM oferta_reventa WHERE vendedor_cuenta_id = :c "
                    "AND funcion_id = :f AND estado = 'publicada'"
                ),
                {"c": cuenta_id, "f": funcion_id},
            )
        ).scalar_one()
    )


async def candado_vendedor_funcion(sesion: AsyncSession, cuenta_id: UUID, funcion_id: UUID) -> None:
    """Dos ``POST /reventas`` a la vez de la misma persona en la misma funcion no pasan los dos
    el tope de RN-34 (cuentan antes de que el otro inserte)."""
    await sesion.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:c))"),
        {"c": f"reventa:{cuenta_id}:{funcion_id}"},
    )


async def reservar(
    sesion: AsyncSession, oferta_id: UUID, compra_id: UUID, vence_en: datetime, ahora: datetime
) -> bool:
    """E09 §11.2: el ``UPDATE`` condicional. Dos compradores a la vez: el segundo espera el
    bloqueo de la fila, vuelve a evaluar el ``WHERE`` con la reserva del primero y no cambia
    nada."""
    r = await sesion.execute(
        text(
            "UPDATE oferta_reventa SET reserva_compra_id = :c, reserva_vence_en = :vence "
            "WHERE id = :o AND estado = 'publicada' "
            "AND (reserva_vence_en IS NULL OR reserva_vence_en <= :ahora)"
        ),
        {"o": oferta_id, "c": compra_id, "vence": vence_en, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def vender(
    sesion: AsyncSession,
    oferta_id: UUID,
    compra_id: UUID,
    entrada_nueva_id: UUID,
    ahora: datetime,
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE oferta_reventa SET estado = 'vendida', compra_id = :c, "
            "entrada_nueva_id = :e, motivo_cierre = 'vendida', cerrada_en = :ahora "
            "WHERE id = :o AND estado = 'publicada' AND reserva_compra_id = :c"
        ),
        {"o": oferta_id, "c": compra_id, "e": entrada_nueva_id, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def cerrar(
    sesion: AsyncSession,
    oferta_id: UUID,
    destino: str,
    motivo: str,
    ahora: datetime,
    *,
    sin_reserva_vigente: bool,
) -> bool:
    """``publicada → retirada | expirada``. Con ``sin_reserva_vigente``, solo si nadie la esta
    pagando (E09 §11.4); la cancelacion de la funcion (T-041) la cierra igual."""
    condicion = (
        " AND (reserva_vence_en IS NULL OR reserva_vence_en <= :ahora)"
        if sin_reserva_vigente
        else ""
    )
    r = await sesion.execute(
        text(
            "UPDATE oferta_reventa SET estado = :destino, motivo_cierre = :motivo, "  # noqa: S608
            f"cerrada_en = :ahora WHERE id = :o AND estado = 'publicada'{condicion}"
        ),
        {"o": oferta_id, "destino": destino, "motivo": motivo, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def publicadas_desde(sesion: AsyncSession, cuenta_id: UUID, desde: datetime) -> int:
    """Ofertas publicadas por la cuenta despues de ``desde``, sigan publicadas o no (R6)."""
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM oferta_reventa "
                    "WHERE vendedor_cuenta_id = :c AND publicada_en > :desde"
                ),
                {"c": cuenta_id, "desde": desde},
            )
        ).scalar_one()
    )


async def de_vendedor(sesion: AsyncSession, cuenta_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM oferta_reventa WHERE vendedor_cuenta_id = :c "  # noqa: S608
            "ORDER BY publicada_en DESC, id"
        ),
        {"c": cuenta_id},
    )
    return list(filas)


async def disponibles_de_funcion(
    sesion: AsyncSession, funcion_id: UUID, ahora: datetime
) -> list[Row[Any]]:
    """``publicada`` y sin reserva vigente (E07 §9), las mas baratas primero."""
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM oferta_reventa WHERE funcion_id = :f "  # noqa: S608
            "AND estado = 'publicada' "
            "AND (reserva_vence_en IS NULL OR reserva_vence_en <= :ahora) "
            "ORDER BY precio_centimos, publicada_en, id"
        ),
        {"f": funcion_id, "ahora": ahora},
    )
    return list(filas)


async def publicadas_de_entradas(
    sesion: AsyncSession, entrada_ids: Sequence[UUID]
) -> dict[UUID, UUID]:
    filas = await sesion.execute(
        text(
            "SELECT entrada_id, id FROM oferta_reventa "
            "WHERE entrada_id = ANY(CAST(:e AS uuid[])) AND estado = 'publicada'"
        ),
        {"e": list(entrada_ids)},
    )
    return {f.entrada_id: f.id for f in filas}


async def por_expirar(
    sesion: AsyncSession, funcion_ids: Sequence[UUID], ahora: datetime, n: int
) -> list[UUID]:
    """Ofertas ``publicada`` de esas funciones (ya iniciadas) y sin reserva vigente (E09 §11.4)."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM oferta_reventa WHERE estado = 'publicada' "
            "AND funcion_id = ANY(CAST(:f AS uuid[])) "
            "AND (reserva_vence_en IS NULL OR reserva_vence_en <= :ahora) "
            "ORDER BY id LIMIT :n"
        ),
        {"f": list(funcion_ids), "ahora": ahora, "n": n},
    )
    return list(filas.scalars())


async def funciones_con_publicadas(sesion: AsyncSession) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT DISTINCT funcion_id FROM oferta_reventa WHERE estado = 'publicada'")
    )
    return list(filas.scalars())


async def publicadas_de_funcion(
    sesion: AsyncSession, funcion_id: UUID, entrada_ids: Sequence[UUID] | None = None
) -> list[UUID]:
    """Para la cancelacion de una funcion (T-041): todas, con o sin reserva; con ``entrada_ids``,
    solo las de esas entradas."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM oferta_reventa WHERE funcion_id = :f AND estado = 'publicada' "
            "AND (CAST(:todas AS boolean) OR entrada_id = ANY(:entradas)) ORDER BY id"
        ),
        {"f": funcion_id, "todas": entrada_ids is None, "entradas": list(entrada_ids or [])},
    )
    return list(filas.scalars())
