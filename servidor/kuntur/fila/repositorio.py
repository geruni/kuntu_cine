"""``preventa`` (E06 §6): la configuracion durable de cada preventa. La cola vive en Redis."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

VIVAS = ("programada", "abierta", "agotada")  # E09 §6.1: tienen ambito propio

_COLUMNAS = (
    "id, pelicula_id, nombre, inicia_en, ritmo_admision_por_min, max_activos, "
    "max_asientos_por_compra, max_asientos_por_cuenta, estado, creado_por, creado_en, cerrada_en"
)
# Solo estos campos cambian con PATCH (E07 §5); el nombre de la columna viene de aqui, nunca del
# pedido.
CAMPOS_MODIFICABLES = (
    "pelicula_id",
    "nombre",
    "inicia_en",
    "ritmo_admision_por_min",
    "max_asientos_por_compra",
    "max_asientos_por_cuenta",
)


async def insertar(sesion: AsyncSession, datos: Mapping[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO preventa (id, pelicula_id, nombre, inicia_en, ritmo_admision_por_min, "
            "max_activos, max_asientos_por_compra, max_asientos_por_cuenta, estado, creado_por, "
            "creado_en) VALUES (:id, :pelicula_id, :nombre, :inicia_en, :ritmo_admision_por_min, "
            ":max_activos, :max_asientos_por_compra, :max_asientos_por_cuenta, :estado, "
            ":creado_por, :creado_en)"
        ),
        dict(datos),
    )


async def obtener(
    sesion: AsyncSession, preventa_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_COLUMNAS} FROM preventa WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": preventa_id},
        )
    ).one_or_none()


async def estado_de(sesion: AsyncSession, preventa_id: UUID) -> str | None:
    return (
        await sesion.execute(
            text("SELECT estado FROM preventa WHERE id = :id"), {"id": preventa_id}
        )
    ).scalar_one_or_none()


async def listar(sesion: AsyncSession) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(f"SELECT {_COLUMNAS} FROM preventa ORDER BY inicia_en DESC, id")  # noqa: S608
    )
    return list(filas.all())


async def vivas(sesion: AsyncSession) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_COLUMNAS} FROM preventa "  # noqa: S608
            "WHERE estado IN ('programada','abierta','agotada') ORDER BY inicia_en, id"
        )
    )
    return list(filas.all())


async def viva_de_pelicula(sesion: AsyncSession, pelicula_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_COLUMNAS} FROM preventa WHERE pelicula_id = :p "  # noqa: S608
                "AND estado IN ('programada','abierta','agotada') "
                "ORDER BY inicia_en DESC LIMIT 1"
            ),
            {"p": pelicula_id},
        )
    ).one_or_none()


async def otra_viva_de_pelicula(
    sesion: AsyncSession, pelicula_id: UUID, salvo: UUID | None
) -> bool:
    """``preventa_viva_uq`` (``programada`` o ``abierta``), sin contar ``salvo``."""
    return (
        await sesion.execute(
            text(
                "SELECT 1 FROM preventa WHERE pelicula_id = :p "
                "AND estado IN ('programada','abierta') AND id IS DISTINCT FROM :s LIMIT 1"
            ),
            {"p": pelicula_id, "s": salvo},
        )
    ).first() is not None


async def modificar(
    sesion: AsyncSession, preventa_id: UUID, cambios: Mapping[str, Any]
) -> Row[Any] | None:
    """Solo si sigue ``programada`` (E07 §5)."""
    columnas = [c for c in CAMPOS_MODIFICABLES if c in cambios]
    if not columnas:
        return await obtener(sesion, preventa_id)
    asignaciones = ", ".join(f"{c} = :{c}" for c in columnas)
    return (
        await sesion.execute(
            text(
                f"UPDATE preventa SET {asignaciones} WHERE id = :id "  # noqa: S608
                f"AND estado = 'programada' RETURNING {_COLUMNAS}"
            ),
            {**{c: cambios[c] for c in columnas}, "id": preventa_id},
        )
    ).one_or_none()


async def cambiar_ritmo(sesion: AsyncSession, preventa_id: UUID, ritmo: int) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"UPDATE preventa SET ritmo_admision_por_min = :r WHERE id = :id "  # noqa: S608
                f"RETURNING {_COLUMNAS}"
            ),
            {"r": ritmo, "id": preventa_id},
        )
    ).one_or_none()


async def transicion(
    sesion: AsyncSession,
    preventa_id: UUID,
    origenes: Sequence[str],
    destino: str,
    ahora: datetime,
) -> Row[Any] | None:
    """E05 §2.6: ``UPDATE … WHERE estado = <origen>``. ``None`` si no estaba en un origen."""
    return (
        await sesion.execute(
            text(
                "UPDATE preventa SET estado = :d, "  # noqa: S608
                "cerrada_en = CASE WHEN :d = 'cerrada' THEN :ahora ELSE cerrada_en END "
                f"WHERE id = :id AND estado = ANY(CAST(:o AS text[])) RETURNING {_COLUMNAS}"
            ),
            {"d": destino, "ahora": ahora, "id": preventa_id, "o": list(origenes)},
        )
    ).one_or_none()
