"""SQL de ``inventario``. Hoy solo crea las filas de ``asiento_funcion`` (T-011)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

LOTE = 50_000


async def insertar_libres(
    sesion: AsyncSession, funciones: Sequence[UUID], asientos: Sequence[UUID], ahora: datetime
) -> None:
    for i in range(0, len(funciones), LOTE):
        await sesion.execute(
            text(
                "INSERT INTO asiento_funcion (funcion_id, asiento_id, estado, actualizado_en) "
                "SELECT f, a, 'libre', :ahora FROM unnest(CAST(:f AS uuid[]), "
                "CAST(:a AS uuid[])) AS x(f, a)"
            ),
            {"f": list(funciones[i : i + LOTE]), "a": list(asientos[i : i + LOTE]), "ahora": ahora},
        )


async def conteos(sesion: AsyncSession, funcion_ids: list[UUID]) -> list[Row[Any]]:
    """Por funcion: total de asientos, ocupados (apartados o vendidos) y bloqueados."""
    filas = await sesion.execute(
        text(
            "SELECT funcion_id, count(*) AS total, "
            "count(*) FILTER (WHERE estado IN ('apartado','vendido')) AS ocupados, "
            "count(*) FILTER (WHERE estado = 'bloqueado') AS bloqueados "
            "FROM asiento_funcion WHERE funcion_id = ANY(:ids) GROUP BY funcion_id"
        ),
        {"ids": funcion_ids},
    )
    return list(filas)


async def libres_y_apartados(sesion: AsyncSession, funcion_ids: list[UUID]) -> Row[Any]:
    """Entre todas las funciones: asientos ``libre`` y ``apartado`` (E09 §6.5)."""
    return (
        await sesion.execute(
            text(
                "SELECT count(*) FILTER (WHERE estado = 'libre') AS libres, "
                "count(*) FILTER (WHERE estado = 'apartado') AS apartados "
                "FROM asiento_funcion WHERE funcion_id = ANY(CAST(:ids AS uuid[]))"
            ),
            {"ids": funcion_ids},
        )
    ).one()


async def apartados_de_cuenta(
    sesion: AsyncSession, cuenta_id: UUID, funcion_ids: list[UUID]
) -> int:
    """Asientos que siguen ``apartado`` por apartados de la cuenta (activos, o convertidos en una
    compra que aun no emite sus entradas)."""
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM asiento_funcion af JOIN apartado ap "
                    "ON ap.id = af.apartado_id WHERE af.estado = 'apartado' "
                    "AND ap.cuenta_id = :c AND af.funcion_id = ANY(CAST(:ids AS uuid[]))"
                ),
                {"c": cuenta_id, "ids": funcion_ids},
            )
        ).scalar_one()
    )


# --- apartados (E06 §5, E09 §4) -----------------------------------------------------------


async def estados(sesion: AsyncSession, funcion_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT asiento_id, estado, version, apartado_id FROM asiento_funcion "
            "WHERE funcion_id = :f"
        ),
        {"f": funcion_id},
    )
    return list(filas)


async def bloquear_libres(
    sesion: AsyncSession, funcion_id: UUID, asiento_ids: Sequence[UUID]
) -> list[UUID]:
    """Q2 de E09 §4.1: ``SKIP LOCKED`` hace que quien llega segundo no espere; ``ORDER BY``
    evita interbloqueos entre selecciones solapadas."""
    filas = await sesion.execute(
        text(
            "SELECT asiento_id FROM asiento_funcion "
            "WHERE funcion_id = :f AND asiento_id = ANY(CAST(:ids AS uuid[])) AND estado = 'libre' "
            "ORDER BY asiento_id FOR UPDATE SKIP LOCKED"
        ),
        {"f": funcion_id, "ids": list(asiento_ids)},
    )
    return list(filas.scalars())


async def insertar_apartado(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO apartado (id, funcion_id, canal, cuenta_id, turno_caja_id, estado, "
            "ambito_fila, version_precios_id, creado_en, vence_en) VALUES (:id, :funcion_id, "
            ":canal, :cuenta_id, :turno_caja_id, 'activo', :ambito_fila, :version_precios_id, "
            ":creado_en, :vence_en)"
        ),
        datos,
    )


async def insertar_asientos_apartado(sesion: AsyncSession, filas: list[dict[str, Any]]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO apartado_asiento (apartado_id, asiento_id, precio_adulto_centimos, "
            "precios_por_tipo, detalle_precio) VALUES (:apartado_id, :asiento_id, "
            ":precio_adulto_centimos, CAST(:precios_por_tipo AS jsonb), "
            "CAST(:detalle_precio AS jsonb))"
        ),
        filas,
    )


async def marcar_apartados(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    apartado_id: UUID,
    ahora: datetime,
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET estado = 'apartado', apartado_id = :a, "
            "version = version + 1, actualizado_en = :ahora "
            "WHERE funcion_id = :f AND asiento_id = ANY(CAST(:ids AS uuid[])) AND estado = 'libre' "
            "RETURNING asiento_id, version"
        ),
        {"f": funcion_id, "ids": list(asiento_ids), "a": apartado_id, "ahora": ahora},
    )
    return list(filas)


_APARTADO = (
    "id, funcion_id, canal, cuenta_id, turno_caja_id, estado, ambito_fila, version_precios_id, "
    "creado_en, vence_en, cerrado_en"
)


async def apartado(
    sesion: AsyncSession, apartado_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_APARTADO} FROM apartado WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": apartado_id},
        )
    ).one_or_none()


async def apartado_activo_de(
    sesion: AsyncSession, funcion_id: UUID, cuenta_id: UUID
) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_APARTADO} FROM apartado WHERE funcion_id = :f AND cuenta_id = :c "  # noqa: S608
                "AND estado = 'activo' AND canal = 'web'"
            ),
            {"f": funcion_id, "c": cuenta_id},
        )
    ).first()


async def activos_de_turno(sesion: AsyncSession, turno_caja_id: UUID) -> int:
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM apartado WHERE turno_caja_id = :t AND estado = 'activo'"
                ),
                {"t": turno_caja_id},
            )
        ).scalar_one()
    )


async def asientos_de_apartado(sesion: AsyncSession, apartado_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT asiento_id, precio_adulto_centimos, precios_por_tipo, detalle_precio "
            "FROM apartado_asiento WHERE apartado_id = :a ORDER BY asiento_id"
        ),
        {"a": apartado_id},
    )
    return list(filas)


async def cerrar_apartado(
    sesion: AsyncSession, apartado_id: UUID, destino: str, ahora: datetime
) -> bool:
    r = await sesion.execute(
        text(
            "UPDATE apartado SET estado = :d, cerrado_en = :ahora "
            "WHERE id = :id AND estado = 'activo'"
        ),
        {"id": apartado_id, "d": destino, "ahora": ahora},
    )
    return bool(getattr(r, "rowcount", 0))


async def liberar_asientos(
    sesion: AsyncSession, apartado_id: UUID, ahora: datetime
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET estado = 'libre', apartado_id = NULL, "
            "version = version + 1, actualizado_en = :ahora "
            "WHERE apartado_id = :a AND estado = 'apartado' RETURNING asiento_id, version"
        ),
        {"a": apartado_id, "ahora": ahora},
    )
    return list(filas)


async def vencidos(sesion: AsyncSession, ahora: datetime, limite: int) -> list[UUID]:
    """Q4 de E09 §4.3, sin bloqueo."""
    filas = await sesion.execute(
        text(
            "SELECT id FROM apartado WHERE estado = 'activo' AND vence_en <= :ahora "
            "ORDER BY vence_en LIMIT :n"
        ),
        {"ahora": ahora, "n": limite},
    )
    return list(filas.scalars())


async def contar_activos(sesion: AsyncSession, ahora: datetime) -> int:
    """``kc_apartados_activos`` (E11 §6.2): apartados que aun retienen asientos."""
    return int(
        (
            await sesion.execute(
                text("SELECT count(*) FROM apartado WHERE estado = 'activo' AND vence_en > :ahora"),
                {"ahora": ahora},
            )
        ).scalar_one()
    )


async def activos_de_funcion(sesion: AsyncSession, funcion_id: UUID) -> list[UUID]:
    """Para la cancelacion de una funcion (E09 §8 (a)), sin bloqueo."""
    filas = await sesion.execute(
        text("SELECT id FROM apartado WHERE funcion_id = :f AND estado = 'activo' ORDER BY id"),
        {"f": funcion_id},
    )
    return list(filas.scalars())


# --- venta (E09 §5.3, T3) -----------------------------------------------------------------


async def bloquear_asientos_de_apartado(sesion: AsyncSession, apartado_id: UUID) -> list[UUID]:
    """Los asientos que el apartado aun tiene, bloqueados en orden de ``asiento_id`` (orden de
    bloqueo de E03 §7.1: compra → apartado → asiento_funcion → entrada)."""
    filas = await sesion.execute(
        text(
            "SELECT asiento_id FROM asiento_funcion "
            "WHERE apartado_id = :a AND estado = 'apartado' ORDER BY asiento_id FOR UPDATE"
        ),
        {"a": apartado_id},
    )
    return list(filas.scalars())


async def marcar_vendidos(
    sesion: AsyncSession,
    apartado_id: UUID,
    asiento_ids: Sequence[UUID],
    entrada_ids: Sequence[UUID],
    ahora: datetime,
) -> list[Row[Any]]:
    """``apartado → vendido`` con su ``entrada_id``. El CHECK de E06 §5 exige ``apartado_id`` nulo
    en un asiento vendido."""
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion af SET estado = 'vendido', apartado_id = NULL, "
            "entrada_id = x.e, version = af.version + 1, actualizado_en = :ahora "
            "FROM unnest(CAST(:a AS uuid[]), CAST(:e AS uuid[])) AS x(a, e) "
            "WHERE af.apartado_id = :ap AND af.asiento_id = x.a AND af.estado = 'apartado' "
            "RETURNING af.asiento_id, af.version"
        ),
        {"ap": apartado_id, "a": list(asiento_ids), "e": list(entrada_ids), "ahora": ahora},
    )
    return list(filas)


async def bloquear_vendidos(
    sesion: AsyncSession, funcion_id: UUID, entrada_ids: Sequence[UUID]
) -> list[UUID]:
    """Bloquea, en orden de ``asiento_id``, los asientos vendidos a esas entradas."""
    filas = await sesion.execute(
        text(
            "SELECT asiento_id FROM asiento_funcion WHERE funcion_id = :f "
            "AND entrada_id = ANY(CAST(:e AS uuid[])) AND estado = 'vendido' "
            "ORDER BY asiento_id FOR UPDATE"
        ),
        {"f": funcion_id, "e": list(entrada_ids)},
    )
    return [f.asiento_id for f in filas]


async def reasignar_entrada(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_id: UUID,
    entrada_anterior_id: UUID,
    entrada_nueva_id: UUID,
    ahora: datetime,
) -> bool:
    """El asiento sigue ``vendido``; solo cambia a que entrada apunta (INV-02, E09 §11.3)."""
    r = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET entrada_id = :nueva, actualizado_en = :ahora "
            "WHERE funcion_id = :f AND asiento_id = :a AND entrada_id = :anterior "
            "AND estado = 'vendido'"
        ),
        {
            "f": funcion_id,
            "a": asiento_id,
            "anterior": entrada_anterior_id,
            "nueva": entrada_nueva_id,
            "ahora": ahora,
        },
    )
    return bool(getattr(r, "rowcount", 0))


async def liberar_vendidos(
    sesion: AsyncSession, funcion_id: UUID, entrada_ids: Sequence[UUID], ahora: datetime
) -> list[Row[Any]]:
    """``vendido → libre`` y limpia ``entrada_id`` (E05 §2.1, RN-30)."""
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET estado = 'libre', entrada_id = NULL, "
            "version = version + 1, actualizado_en = :ahora WHERE funcion_id = :f "
            "AND entrada_id = ANY(CAST(:e AS uuid[])) AND estado = 'vendido' "
            "RETURNING asiento_id, version"
        ),
        {"f": funcion_id, "e": list(entrada_ids), "ahora": ahora},
    )
    return list(filas)


async def bloquear_vendidos_sin_espera(
    sesion: AsyncSession, asientos: Sequence[tuple[UUID, UUID, UUID]]
) -> list[Row[Any]]:
    """Como ``bloquear_vendidos``, pero de varias funciones y con ``SKIP LOCKED``: lo usa un
    trabajo de fondo, que no debe esperar a una devolucion en curso. ``asientos``: ternas
    (funcion, asiento, entrada); se busca por la clave primaria y se exige que siga vendido a
    esa entrada."""
    filas = await sesion.execute(
        text(
            "SELECT af.funcion_id, af.asiento_id, af.entrada_id FROM asiento_funcion af "
            "JOIN unnest(CAST(:f AS uuid[]), CAST(:a AS uuid[]), CAST(:e AS uuid[])) "
            "AS x(f, a, e) ON af.funcion_id = x.f AND af.asiento_id = x.a "
            "WHERE af.entrada_id = x.e AND af.estado = 'vendido' "
            "ORDER BY af.asiento_id, af.funcion_id FOR UPDATE OF af SKIP LOCKED"
        ),
        {
            "f": [t[0] for t in asientos],
            "a": [t[1] for t in asientos],
            "e": [t[2] for t in asientos],
        },
    )
    return list(filas)


async def liberar_vendidos_de(
    sesion: AsyncSession, asientos: Sequence[tuple[UUID, UUID, UUID]], ahora: datetime
) -> int:
    """``vendido → libre`` de esas ternas (funcion, asiento, entrada), ya bloqueadas."""
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion af SET estado = 'libre', entrada_id = NULL, "
            "version = af.version + 1, actualizado_en = :ahora "
            "FROM unnest(CAST(:f AS uuid[]), CAST(:a AS uuid[]), CAST(:e AS uuid[])) "
            "AS x(f, a, e) WHERE af.funcion_id = x.f AND af.asiento_id = x.a "
            "AND af.entrada_id = x.e AND af.estado = 'vendido' RETURNING af.asiento_id"
        ),
        {
            "f": [t[0] for t in asientos],
            "a": [t[1] for t in asientos],
            "e": [t[2] for t in asientos],
            "ahora": ahora,
        },
    )
    return len(list(filas))


# --- bloqueos (E05 §2.1, RF-OPE-03, S-25) ------------------------------------------------------


async def bloquear_asientos(
    sesion: AsyncSession,
    funcion_id: UUID,
    asiento_ids: Sequence[UUID],
    motivo: str,
    ahora: datetime,
) -> list[Row[Any]]:
    """``libre → bloqueado`` con su ``motivo_bloqueo``. Quien llama ya los tomo con
    ``bloquear_libres``: el ``WHERE estado = 'libre'`` es la defensa final."""
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET estado = 'bloqueado', motivo_bloqueo = :m, "
            "version = version + 1, actualizado_en = :ahora "
            "WHERE funcion_id = :f AND asiento_id = ANY(CAST(:ids AS uuid[])) AND estado = 'libre' "
            "RETURNING asiento_id, version"
        ),
        {"f": funcion_id, "ids": list(asiento_ids), "m": motivo, "ahora": ahora},
    )
    return list(filas)


async def tomar_bloqueados(
    sesion: AsyncSession, funcion_id: UUID, asiento_ids: Sequence[UUID]
) -> list[Row[Any]]:
    """Los ``bloqueado`` de esa lista, con ``FOR UPDATE`` en orden de ``asiento_id`` (orden de
    bloqueo). Espera (no salta): desbloquear a la vez que otro termina debe ver su resultado."""
    filas = await sesion.execute(
        text(
            "SELECT asiento_id, motivo_bloqueo FROM asiento_funcion "
            "WHERE funcion_id = :f AND asiento_id = ANY(CAST(:ids AS uuid[])) "
            "AND estado = 'bloqueado' ORDER BY asiento_id FOR UPDATE"
        ),
        {"f": funcion_id, "ids": list(asiento_ids)},
    )
    return list(filas)


async def desbloquear_asientos(
    sesion: AsyncSession, funcion_id: UUID, asiento_ids: Sequence[UUID], ahora: datetime
) -> list[Row[Any]]:
    """``bloqueado → libre``. Quien llama ya los tomo con ``tomar_bloqueados``."""
    filas = await sesion.execute(
        text(
            "UPDATE asiento_funcion SET estado = 'libre', motivo_bloqueo = NULL, "
            "version = version + 1, actualizado_en = :ahora "
            "WHERE funcion_id = :f AND asiento_id = ANY(CAST(:ids AS uuid[])) "
            "AND estado = 'bloqueado' RETURNING asiento_id, version"
        ),
        {"f": funcion_id, "ids": list(asiento_ids), "ahora": ahora},
    )
    return list(filas)


async def vendidos(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT funcion_id, count(*) AS vendidos FROM asiento_funcion "
            "WHERE estado = 'vendido' AND funcion_id = ANY(CAST(:ids AS uuid[])) "
            "GROUP BY funcion_id"
        ),
        {"ids": list(funcion_ids)},
    )
    return list(filas)
