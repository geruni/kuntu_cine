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
       (SELECT count(*) FROM asiento_funcion af
         WHERE af.funcion_id = f.id AND af.estado = 'libre') AS libres,
       (SELECT count(*) FROM asiento_funcion af
         WHERE af.funcion_id = f.id AND af.estado IN ('apartado','vendido')) AS ocupados,
       (SELECT count(*) FROM asiento_funcion af
         WHERE af.funcion_id = f.id AND af.estado = 'bloqueado') AS bloqueados
  FROM funcion f
  JOIN pelicula p ON p.id = f.pelicula_id
  JOIN sede d ON d.id = f.sede_id
  JOIN sala s ON s.id = f.sala_id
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
    """Funciones con venta web abierta (``en_venta``/``en_preventa`` y aun sin empezar)."""
    sql = (
        _FUNCION
        + """
 WHERE f.estado IN ('en_venta','en_preventa') AND f.inicia_en > :ahora
   AND p.activa
   AND (CAST(:sede AS uuid) IS NULL OR f.sede_id = :sede)
   AND (CAST(:pelicula AS uuid) IS NULL OR f.pelicula_id = :pelicula)
   AND (CAST(:desde AS timestamptz) IS NULL OR f.inicia_en >= :desde)
   AND (CAST(:hasta AS timestamptz) IS NULL OR f.inicia_en < :hasta)
   AND (CAST(:hdesde AS time) IS NULL
        OR (f.inicia_en AT TIME ZONE 'America/Lima')::time >= :hdesde)
   AND (CAST(:hhasta AS time) IS NULL
        OR (f.inicia_en AT TIME ZONE 'America/Lima')::time <= :hhasta)
   AND (CAST(:formato AS text) IS NULL OR f.formato = :formato)
   AND (CAST(:idioma AS text) IS NULL OR f.idioma = :idioma)
   AND (CAST(:q AS text) IS NULL OR """
        + _PUNTAJE
        + """ >= :umbral)
   AND (CAST(:c_inicio AS timestamptz) IS NULL OR (f.inicia_en, f.id) > (:c_inicio, :c_id))
 ORDER BY f.inicia_en, f.id
 LIMIT :limite
"""
    )
    filas = await sesion.execute(
        text(sql),
        {
            "ahora": ahora,
            "sede": sede_id,
            "pelicula": pelicula_id,
            "desde": desde,
            "hasta": hasta,
            "hdesde": hora_desde,
            "hhasta": hora_hasta,
            "formato": formato,
            "idioma": idioma,
            "q": q,
            "umbral": UMBRAL_SIMILITUD,
            "c_inicio": None if despues_de is None else despues_de[0],
            "c_id": None if despues_de is None else despues_de[1],
            "limite": limite,
        },
    )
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
