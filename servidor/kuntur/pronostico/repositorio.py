"""SQL de las tablas de ``pronostico`` (E06 §12). Solo este modulo las lee o escribe."""

import json
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.pronostico import dominio

COLUMNAS_HISTORIAL_FUNCION = (
    "fecha",
    "hora_inicio",
    "sede_id",
    "sala_tipo",
    "formato",
    "pelicula_ref",
    "genero",
    "semanas_desde_estreno",
    "popularidad",
    "es_feriado",
    "precio_centimos",
    "capacidad",
    "entradas_vendidas",
)
COLUMNAS_HISTORIAL_DULCERIA = ("fecha", "sede_id", "producto_id", "unidades", "asistentes")


async def _asyncpg(sesion: AsyncSession) -> Any:
    """La conexion de asyncpg de la transaccion en curso: ``COPY`` y lecturas grandes sin el costo
    de armar una fila de SQLAlchemy por registro."""
    conexion = await sesion.connection()
    return (await conexion.get_raw_connection()).driver_connection


# --- historial -----------------------------------------------------------------------------------


async def cargar_historial(
    sesion: AsyncSession,
    productos: Sequence[tuple[UUID, str, str]],
    funciones: Sequence[tuple[Any, ...]],
    dulceria: Sequence[tuple[Any, ...]],
) -> None:
    crudo = await _asyncpg(sesion)
    await crudo.copy_records_to_table(
        "producto_dulceria", records=productos, columns=("id", "nombre", "unidad")
    )
    await crudo.copy_records_to_table(
        "historial_funcion", records=funciones, columns=COLUMNAS_HISTORIAL_FUNCION
    )
    await crudo.copy_records_to_table(
        "historial_dulceria", records=dulceria, columns=COLUMNAS_HISTORIAL_DULCERIA
    )


async def historial_funcion(sesion: AsyncSession) -> list[tuple[Any, ...]]:
    """En el orden de ``dominio.Datos.historial``."""
    crudo = await _asyncpg(sesion)
    filas = await crudo.fetch(
        "SELECT fecha, hora_inicio, sede_id, sala_tipo, formato, genero, semanas_desde_estreno, "
        "popularidad, es_feriado, precio_centimos, capacidad, entradas_vendidas "
        "FROM historial_funcion ORDER BY id"
    )
    return [tuple(f) for f in filas]


async def historial_dulceria(sesion: AsyncSession) -> list[tuple[Any, ...]]:
    crudo = await _asyncpg(sesion)
    filas = await crudo.fetch(
        "SELECT fecha, sede_id, producto_id, unidades, asistentes FROM historial_dulceria "
        "ORDER BY fecha, sede_id, producto_id"
    )
    return [tuple(f) for f in filas]


async def productos(sesion: AsyncSession) -> list[UUID]:
    filas = await sesion.execute(text("SELECT id FROM producto_dulceria ORDER BY nombre"))
    return list(filas.scalars())


async def sedes_con_dulceria(sesion: AsyncSession) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT DISTINCT sede_id FROM historial_dulceria ORDER BY sede_id")
    )
    return list(filas.scalars())


async def hay_historial(sesion: AsyncSession) -> bool:
    return bool(
        (await sesion.execute(text("SELECT EXISTS (SELECT 1 FROM historial_funcion)"))).scalar()
    )


# --- corridas ------------------------------------------------------------------------------------

_CORRIDA = "id, semana_inicio, ejecutada_en, estado, modelo, metricas, supera_linea_base"


async def insertar_pendiente(
    sesion: AsyncSession, corrida_id: UUID, semana_inicio: date, ahora: datetime
) -> None:
    await sesion.execute(
        text(
            "INSERT INTO corrida_pronostico "
            "(id, semana_inicio, ejecutada_en, estado, modelo, metricas, supera_linea_base) "
            "VALUES (:id, :semana, :ahora, 'pendiente', :modelo, '{}'::jsonb, false)"
        ),
        {"id": corrida_id, "semana": semana_inicio, "ahora": ahora, "modelo": dominio.MODELO},
    )


async def pendiente_de_semana(sesion: AsyncSession, semana_inicio: date) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_CORRIDA} FROM corrida_pronostico "  # noqa: S608
                "WHERE estado = 'pendiente' AND semana_inicio = :s ORDER BY ejecutada_en LIMIT 1"
            ),
            {"s": semana_inicio},
        )
    ).first()


async def siguiente_pendiente(sesion: AsyncSession) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_CORRIDA} FROM corrida_pronostico WHERE estado = 'pendiente' "  # noqa: S608
                "ORDER BY ejecutada_en, id LIMIT 1"
            )
        )
    ).first()


async def corrida(sesion: AsyncSession, corrida_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_CORRIDA} FROM corrida_pronostico WHERE id = :id"),  # noqa: S608
            {"id": corrida_id},
        )
    ).first()


async def corridas(sesion: AsyncSession, limite: int) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_CORRIDA} FROM corrida_pronostico "  # noqa: S608
            "ORDER BY ejecutada_en DESC, id DESC LIMIT :n"
        ),
        {"n": limite},
    )
    return list(filas)


async def ultima_completada(sesion: AsyncSession, semana_inicio: date) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(
                f"SELECT {_CORRIDA} FROM corrida_pronostico "  # noqa: S608
                "WHERE semana_inicio = :s AND estado = 'completada' "
                "ORDER BY ejecutada_en DESC, id DESC LIMIT 1"
            ),
            {"s": semana_inicio},
        )
    ).first()


async def terminar(
    sesion: AsyncSession,
    corrida_id: UUID,
    estado: str,
    ahora: datetime,
    metricas: dict[str, Any],
    supera: bool,
) -> bool:
    """``pendiente → completada | fallida`` (duda 333). ``False`` si ya no estaba pendiente."""
    fila = await sesion.execute(
        text(
            "UPDATE corrida_pronostico SET estado = :e, ejecutada_en = :ahora, "
            "metricas = CAST(:m AS jsonb), supera_linea_base = :s "
            "WHERE id = :id AND estado = 'pendiente' RETURNING id"
        ),
        {"e": estado, "ahora": ahora, "m": json.dumps(metricas), "s": supera, "id": corrida_id},
    )
    return fila.first() is not None


async def insertar_pronosticos(
    sesion: AsyncSession,
    corrida_id: UUID,
    funciones: Sequence[tuple[UUID, Decimal, Decimal]],
    dulceria: Sequence[tuple[UUID, UUID, date, Decimal]],
) -> None:
    if funciones:
        await sesion.execute(
            text(
                "INSERT INTO pronostico_funcion "
                "(corrida_id, funcion_id, ocupacion_esperada, entradas_esperadas) "
                "SELECT :c, f, o, e FROM unnest(CAST(:f AS uuid[]), CAST(:o AS numeric[]), "
                "CAST(:e AS numeric[])) AS t(f, o, e)"
            ),
            {
                "c": corrida_id,
                "f": [x[0] for x in funciones],
                "o": [x[1] for x in funciones],
                "e": [x[2] for x in funciones],
            },
        )
    if dulceria:
        await sesion.execute(
            text(
                "INSERT INTO pronostico_dulceria "
                "(corrida_id, sede_id, producto_id, fecha, unidades_esperadas) "
                "SELECT :c, s, p, d, u FROM unnest(CAST(:s AS uuid[]), CAST(:p AS uuid[]), "
                "CAST(:d AS date[]), CAST(:u AS numeric[])) AS t(s, p, d, u)"
            ),
            {
                "c": corrida_id,
                "s": [x[0] for x in dulceria],
                "p": [x[1] for x in dulceria],
                "d": [x[2] for x in dulceria],
                "u": [x[3] for x in dulceria],
            },
        )


async def quitar_funciones(
    sesion: AsyncSession, corrida_id: UUID, funcion_ids: Sequence[UUID]
) -> None:
    await sesion.execute(
        text(
            "DELETE FROM pronostico_funcion "
            "WHERE corrida_id = :c AND funcion_id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"c": corrida_id, "ids": list(funcion_ids)},
    )


# --- lecturas ------------------------------------------------------------------------------------


async def filas_funcion(sesion: AsyncSession, corrida_id: UUID) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT funcion_id, entradas_esperadas, ocupacion_esperada FROM pronostico_funcion "
            "WHERE corrida_id = :c"
        ),
        {"c": corrida_id},
    )
    return list(filas)


async def filas_dulceria(
    sesion: AsyncSession, corrida_id: UUID, sede_id: UUID | None
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT d.sede_id, d.fecha, p.nombre AS producto, d.unidades_esperadas "
            "FROM pronostico_dulceria d JOIN producto_dulceria p ON p.id = d.producto_id "
            "WHERE d.corrida_id = :c AND (CAST(:s AS uuid) IS NULL OR d.sede_id = :s) "
            "ORDER BY d.sede_id, d.fecha, p.nombre"
        ),
        {"c": corrida_id, "s": sede_id},
    )
    return list(filas)


async def esperados(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> list[Row[Any]]:
    """Por funcion, la fila de la corrida mas reciente que la pronostico, si esa corrida se completo
    y supero la linea base (E09 §15.3 paso 4: las reglas de precio siguen con la ultima corrida
    disponible; una que no supera la linea base no la reemplaza)."""
    if not funcion_ids:
        return []
    filas = await sesion.execute(
        text(
            "SELECT DISTINCT ON (pf.funcion_id) pf.funcion_id, pf.ocupacion_esperada, "
            "pf.entradas_esperadas "
            "FROM pronostico_funcion pf JOIN corrida_pronostico c ON c.id = pf.corrida_id "
            "WHERE pf.funcion_id = ANY(CAST(:ids AS uuid[])) AND c.estado = 'completada' "
            "AND c.supera_linea_base "
            "ORDER BY pf.funcion_id, c.ejecutada_en DESC, c.id DESC"
        ),
        {"ids": list(funcion_ids)},
    )
    return list(filas)


async def ultimas_de_su_semana(sesion: AsyncSession, funcion_ids: Sequence[UUID]) -> list[Row[Any]]:
    """Por funcion, su fila en la ultima corrida ``completada`` de la semana de cine de esa
    corrida, la supere o no la linea base (la misma que muestra ``GET /admin/pronosticos/
    funciones``). Una funcion que esa corrida no pronostico no aparece."""
    if not funcion_ids:
        return []
    filas = await sesion.execute(
        text(
            "WITH ultima AS (SELECT DISTINCT ON (semana_inicio) id, semana_inicio, ejecutada_en, "
            "estado, modelo, supera_linea_base FROM corrida_pronostico WHERE estado = 'completada' "
            "ORDER BY semana_inicio, ejecutada_en DESC, id DESC) "
            "SELECT pf.funcion_id, pf.entradas_esperadas, pf.ocupacion_esperada, "
            "u.id, u.semana_inicio, u.ejecutada_en, u.estado, u.modelo, u.supera_linea_base "
            "FROM pronostico_funcion pf JOIN ultima u ON u.id = pf.corrida_id "
            "WHERE pf.funcion_id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": list(funcion_ids)},
    )
    return list(filas)
