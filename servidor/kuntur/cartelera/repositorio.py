"""Consultas de la cartelera. Solo ``SELECT`` sobre tablas de ``catalogo`` e ``inventario``
(excepcion de E04 §4 regla 2: la cartelera es una lectura publica que cruza modulos)."""

from datetime import datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cartelera.dominio import UMBRAL_SIMILITUD

_FUNCION = """
SELECT f.id, f.formato, f.idioma, f.inicia_en, f.termina_en, f.estado, f.capacidad,
       f.preventa_id,
       p.id AS pelicula_id, p.titulo, p.clasificacion, p.duracion_min, p.poster_url,
       d.id AS sede_id, d.codigo AS sede_codigo, d.nombre AS sede_nombre, d.zona_precio,
       s.id AS sala_id, s.numero AS sala_numero, s.tipo AS sala_tipo,
       c.libres, c.ocupados, c.bloqueados
  FROM funcion f
  JOIN pelicula p ON p.id = f.pelicula_id
  JOIN sede d ON d.id = f.sede_id
  JOIN sala s ON s.id = f.sala_id
  -- Una sola pasada por los asientos de cada funcion (antes, tres subconsultas recorrian las
  -- mismas filas: 3 veces los buffers; medido en T-053).
  CROSS JOIN LATERAL (
    SELECT count(*) FILTER (WHERE af.estado = 'libre') AS libres,
           count(*) FILTER (WHERE af.estado IN ('apartado','vendido')) AS ocupados,
           count(*) FILTER (WHERE af.estado = 'bloqueado') AS bloqueados
      FROM asiento_funcion af WHERE af.funcion_id = f.id
  ) c
"""

# Puntaje de busqueda: el titulo completo o la parte que mejor coincide ("avdes" → "andes").
_PUNTAJE = (
    "GREATEST(similarity(p.titulo_busqueda, CAST(:q AS text)), "
    "word_similarity(CAST(:q AS text), p.titulo_busqueda))"
)


async def sedes(sesion: AsyncSession) -> list[Row[Any]]:
    filas = await sesion.execute(
        text("SELECT id, codigo, nombre, ciudad, direccion FROM sede WHERE activa ORDER BY codigo")
    )
    return list(filas)


async def funciones_en_venta(
    sesion: AsyncSession,
    *,
    ahora: datetime,
    sede_id: UUID | None = None,
    pelicula_id: UUID | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    hora_desde: time | None = None,
    hora_hasta: time | None = None,
    formato: str | None = None,
    idioma: str | None = None,
    q: str | None = None,
    despues_de: tuple[datetime, UUID] | None = None,
    limite: int | None = None,
) -> list[Row[Any]]:
    """Funciones con venta web abierta (``en_venta``/``en_preventa`` y aun sin empezar).

    Solo se escriben los filtros que llegan, en lugar de ``(:x IS NULL OR col = :x)``: asyncpg
    prepara la sentencia y, tras 5 ejecuciones, PostgreSQL puede pasar a un plan generico que no
    sabe si ``:sede`` es nulo, asi que no puede usar ``funcion_cartelera_idx (sede_id, inicia_en)``
    (Q3 de E06 §13; medido en T-053). Cada combinacion de filtros es una sentencia distinta con su
    propio plan. Los fragmentos son fijos; los valores siempre van como parametros.
    """
    condiciones = ["f.estado IN ('en_venta','en_preventa')", "f.inicia_en > :ahora", "p.activa"]
    valores: dict[str, Any] = {"ahora": ahora, "limite": limite}
    opcionales: list[tuple[object, str, dict[str, Any]]] = [
        (sede_id, "f.sede_id = :sede", {"sede": sede_id}),
        (pelicula_id, "f.pelicula_id = :pelicula", {"pelicula": pelicula_id}),
        (desde, "f.inicia_en >= :desde", {"desde": desde}),
        (hasta, "f.inicia_en < :hasta", {"hasta": hasta}),
        (
            hora_desde,
            "(f.inicia_en AT TIME ZONE 'America/Lima')::time >= :hdesde",
            {"hdesde": hora_desde},
        ),
        (
            hora_hasta,
            "(f.inicia_en AT TIME ZONE 'America/Lima')::time <= :hhasta",
            {"hhasta": hora_hasta},
        ),
        (formato, "f.formato = :formato", {"formato": formato}),
        (idioma, "f.idioma = :idioma", {"idioma": idioma}),
        (q, f"{_PUNTAJE} >= :umbral", {"q": q, "umbral": UMBRAL_SIMILITUD}),
    ]
    if despues_de is not None:
        opcionales.append(
            (
                despues_de,
                "(f.inicia_en, f.id) > (:c_inicio, :c_id)",
                {"c_inicio": despues_de[0], "c_id": despues_de[1]},
            )
        )
    for valor, condicion, parametros in opcionales:
        if valor is not None:
            condiciones.append(condicion)
            valores.update(parametros)
    sql = (
        _FUNCION
        + " WHERE "
        + "\n   AND ".join(condiciones)
        + "\n ORDER BY f.inicia_en, f.id\n LIMIT :limite"
    )
    filas = await sesion.execute(text(sql), valores)
    return list(filas)


async def funcion(sesion: AsyncSession, funcion_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(text(_FUNCION + " WHERE f.id = :id"), {"id": funcion_id})
    ).one_or_none()


_PELICULA = (
    "p.id, p.titulo, p.sinopsis, p.duracion_min, p.clasificacion, p.generos, p.poster_url, "
    "p.estreno_en"
)


async def peliculas(sesion: AsyncSession, q: str | None) -> list[Row[Any]]:
    if q is None:
        filas = await sesion.execute(
            text(f"SELECT {_PELICULA} FROM pelicula p WHERE p.activa ORDER BY p.titulo")  # noqa: S608
        )
        return list(filas)
    filas = await sesion.execute(
        text(
            f"SELECT {_PELICULA}, {_PUNTAJE} AS puntaje FROM pelicula p "  # noqa: S608
            f"WHERE p.activa AND {_PUNTAJE} >= :umbral ORDER BY puntaje DESC, p.titulo"
        ),
        {"q": q, "umbral": UMBRAL_SIMILITUD},
    )
    return list(filas)


async def pelicula(sesion: AsyncSession, pelicula_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_PELICULA} FROM pelicula p WHERE p.id = :id AND p.activa"),  # noqa: S608
            {"id": pelicula_id},
        )
    ).one_or_none()
