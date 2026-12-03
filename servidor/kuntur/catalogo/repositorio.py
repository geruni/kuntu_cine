"""SQL del catalogo (E06 §3). Unico lugar que toca ``sede``, ``sala``, ``asiento``, ``pelicula`` y
``funcion``."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncSession

# --- sede --------------------------------------------------------------------------------

_SEDE = "id, codigo, nombre, ciudad, zona_precio, direccion, activa"


async def sedes(sesion: AsyncSession, *, solo_activas: bool = False) -> list[Row[Any]]:
    filtro = "WHERE activa" if solo_activas else ""
    return list(await sesion.execute(text(f"SELECT {_SEDE} FROM sede {filtro} ORDER BY codigo")))  # noqa: S608


async def sede(sesion: AsyncSession, sede_id: UUID, *, bloquear: bool = False) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_SEDE} FROM sede WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": sede_id},
        )
    ).one_or_none()


async def insertar_sede(sesion: AsyncSession, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO sede (id, codigo, nombre, ciudad, zona_precio, direccion, activa) "
            "VALUES (:id, :codigo, :nombre, :ciudad, :zona_precio, :direccion, :activa)"
        ),
        datos,
    )


async def actualizar_sede(sesion: AsyncSession, sede_id: UUID, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "UPDATE sede SET codigo = :codigo, nombre = :nombre, ciudad = :ciudad, "
            "zona_precio = :zona_precio, direccion = :direccion, activa = :activa WHERE id = :id"
        ),
        {**datos, "id": sede_id},
    )


async def funciones_futuras_de_sede(sesion: AsyncSession, sede_id: UUID, ahora: datetime) -> int:
    return int(
        (
            await sesion.execute(
                text(
                    "SELECT count(*) FROM funcion WHERE sede_id = :s AND estado <> 'cancelada' "
                    "AND inicia_en > :ahora"
                ),
                {"s": sede_id, "ahora": ahora},
            )
        ).scalar_one()
    )


# --- sala y asiento ----------------------------------------------------------------------

_SALA = "id, sede_id, numero, tipo, capacidad, activa"


async def salas(sesion: AsyncSession, sede_id: UUID | None) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_SALA} FROM sala WHERE CAST(:s AS uuid) IS NULL OR sede_id = :s "  # noqa: S608
            "ORDER BY sede_id, numero"
        ),
        {"s": sede_id},
    )
    return list(filas)


async def sala(sesion: AsyncSession, sala_id: UUID, *, bloquear: bool = False) -> Row[Any] | None:
    sufijo = " FOR UPDATE" if bloquear else ""
    return (
        await sesion.execute(
            text(f"SELECT {_SALA} FROM sala WHERE id = :id{sufijo}"),  # noqa: S608
            {"id": sala_id},
        )
    ).one_or_none()


async def insertar_salas(sesion: AsyncSession, filas: Sequence[dict[str, Any]]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO sala (id, sede_id, numero, tipo, capacidad, activa) "
            "SELECT * FROM unnest(CAST(:ids AS uuid[]), CAST(:sedes AS uuid[]), "
            "CAST(:numeros AS int[]), CAST(:tipos AS text[]), CAST(:capacidades AS int[]), "
            "CAST(:activas AS boolean[]))"
        ),
        {
            "ids": [f["id"] for f in filas],
            "sedes": [f["sede_id"] for f in filas],
            "numeros": [f["numero"] for f in filas],
            "tipos": [f["tipo"] for f in filas],
            "capacidades": [f["capacidad"] for f in filas],
            "activas": [f.get("activa", True) for f in filas],
        },
    )


async def actualizar_sala(sesion: AsyncSession, sala_id: UUID, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "UPDATE sala SET numero = :numero, tipo = :tipo, activa = :activa, "
            "capacidad = :capacidad WHERE id = :id"
        ),
        {**datos, "id": sala_id},
    )


async def insertar_asientos(sesion: AsyncSession, filas: Sequence[dict[str, Any]]) -> None:
    """Una sola sentencia: las parejas (FK a la misma tabla) se verifican al final de ella."""
    await sesion.execute(
        text(
            "INSERT INTO asiento (id, sala_id, fila, numero, etiqueta, tipo, clase_precio, "
            "columna, pareja_asiento_id, activo) "
            "SELECT i, s, f, n, e, t, c, col, p, true FROM unnest(CAST(:ids AS uuid[]), "
            "CAST(:salas AS uuid[]), CAST(:filas AS text[]), CAST(:numeros AS int[]), "
            "CAST(:etiquetas AS text[]), CAST(:tipos AS text[]), CAST(:clases AS text[]), "
            "CAST(:columnas AS int[]), CAST(:parejas AS uuid[])) "
            "AS x(i, s, f, n, e, t, c, col, p)"
        ),
        {
            "ids": [f["id"] for f in filas],
            "salas": [f["sala_id"] for f in filas],
            "filas": [f["fila"] for f in filas],
            "numeros": [f["numero"] for f in filas],
            "etiquetas": [f["etiqueta"] for f in filas],
            "tipos": [f["tipo"] for f in filas],
            "clases": [f["clase_precio"] for f in filas],
            "columnas": [f["columna"] for f in filas],
            "parejas": [f["pareja_asiento_id"] for f in filas],
        },
    )


async def asientos(
    sesion: AsyncSession,
    sala_id: UUID,
    *,
    solo_activos: bool = True,
    ids: Sequence[UUID] | None = None,
) -> list[Row[Any]]:
    filtro = "AND activo" if solo_activos else ""
    if ids is not None:
        filtro += " AND id = ANY(CAST(:ids AS uuid[]))"
    filas = await sesion.execute(
        text(
            "SELECT id, fila, numero, etiqueta, tipo, clase_precio, columna, pareja_asiento_id, "  # noqa: S608
            f"activo FROM asiento WHERE sala_id = :s {filtro} ORDER BY fila, numero"
        ),
        {"s": sala_id} if ids is None else {"s": sala_id, "ids": list(ids)},
    )
    return list(filas)


async def asientos_activos(
    sesion: AsyncSession, sala_ids: Sequence[UUID]
) -> dict[UUID, list[UUID]]:
    filas = await sesion.execute(
        text(
            "SELECT sala_id, array_agg(id ORDER BY fila, numero) AS ids FROM asiento "
            "WHERE activo AND sala_id = ANY(CAST(:s AS uuid[])) GROUP BY sala_id"
        ),
        {"s": list(sala_ids)},
    )
    return {f.sala_id: list(f.ids) for f in filas}


async def borrar_asientos(sesion: AsyncSession, sala_id: UUID) -> None:
    await sesion.execute(
        text("UPDATE asiento SET pareja_asiento_id = NULL WHERE sala_id = :s"), {"s": sala_id}
    )
    await sesion.execute(text("DELETE FROM asiento WHERE sala_id = :s"), {"s": sala_id})


async def funciones_de_sala(sesion: AsyncSession, sala_id: UUID) -> int:
    """Cuantas funciones (de cualquier fecha y estado) usan la sala."""
    return int(
        (
            await sesion.execute(
                text("SELECT count(*) FROM funcion WHERE sala_id = :s"), {"s": sala_id}
            )
        ).scalar_one()
    )


# --- pelicula ----------------------------------------------------------------------------

_PELICULA = (
    "id, titulo, sinopsis, duracion_min, clasificacion, generos, poster_url, estreno_en, "
    "popularidad_estimada, activa"
)


async def peliculas(sesion: AsyncSession) -> list[Row[Any]]:
    return list(await sesion.execute(text(f"SELECT {_PELICULA} FROM pelicula ORDER BY titulo")))  # noqa: S608


async def pelicula(sesion: AsyncSession, pelicula_id: UUID) -> Row[Any] | None:
    return (
        await sesion.execute(
            text(f"SELECT {_PELICULA} FROM pelicula WHERE id = :id"),  # noqa: S608
            {"id": pelicula_id},
        )
    ).one_or_none()


async def guardar_pelicula(sesion: AsyncSession, datos: dict[str, Any], *, nueva: bool) -> None:
    if nueva:
        sql = (
            "INSERT INTO pelicula (id, titulo, titulo_busqueda, sinopsis, duracion_min, "
            "clasificacion, generos, poster_url, estreno_en, popularidad_estimada, activa) "
            "VALUES (:id, :titulo, :titulo_busqueda, :sinopsis, :duracion_min, :clasificacion, "
            ":generos, :poster_url, :estreno_en, :popularidad_estimada, :activa)"
        )
    else:
        sql = (
            "UPDATE pelicula SET titulo = :titulo, titulo_busqueda = :titulo_busqueda, "
            "sinopsis = :sinopsis, duracion_min = :duracion_min, clasificacion = :clasificacion, "
            "generos = :generos, poster_url = :poster_url, estreno_en = :estreno_en, "
            "popularidad_estimada = :popularidad_estimada, activa = :activa WHERE id = :id"
        )
    await sesion.execute(text(sql), datos)


# --- funcion -----------------------------------------------------------------------------

_FUNCION = (
    "f.id, f.pelicula_id, f.sala_id, f.sede_id, f.formato, f.idioma, f.inicia_en, f.termina_en, "
    "f.ocupa_sala_hasta, f.venta_desde, f.estado, f.preventa_id, f.capacidad, f.creado_en, "
    "f.reprogramada_desde_id, f.cancelada_en, f.motivo_cancelacion, "
    "p.titulo, s.numero AS sala_numero"
)


async def insertar_funciones(sesion: AsyncSession, filas: Sequence[dict[str, Any]]) -> None:
    await sesion.execute(
        text(
            "INSERT INTO funcion (id, pelicula_id, sala_id, sede_id, formato, idioma, inicia_en, "
            "termina_en, ocupa_sala_hasta, venta_desde, estado, capacidad, creado_en, "
            "reprogramada_desde_id) "
            "SELECT * FROM unnest(CAST(:ids AS uuid[]), CAST(:peliculas AS uuid[]), "
            "CAST(:salas AS uuid[]), CAST(:sedes AS uuid[]), CAST(:formatos AS text[]), "
            "CAST(:idiomas AS text[]), CAST(:inicios AS timestamptz[]), "
            "CAST(:finales AS timestamptz[]), CAST(:ocupas AS timestamptz[]), "
            "CAST(:ventas AS timestamptz[]), CAST(:estados AS text[]), "
            "CAST(:capacidades AS int[]), CAST(:creados AS timestamptz[]), "
            "CAST(:reprogramadas AS uuid[]))"
        ),
        {
            "ids": [f["id"] for f in filas],
            "peliculas": [f["pelicula_id"] for f in filas],
            "salas": [f["sala_id"] for f in filas],
            "sedes": [f["sede_id"] for f in filas],
            "formatos": [f["formato"] for f in filas],
            "idiomas": [f["idioma"] for f in filas],
            "inicios": [f["inicia_en"] for f in filas],
            "finales": [f["termina_en"] for f in filas],
            "ocupas": [f["ocupa_sala_hasta"] for f in filas],
            "ventas": [f["venta_desde"] for f in filas],
            "estados": [f["estado"] for f in filas],
            "capacidades": [f["capacidad"] for f in filas],
            "creados": [f["creado_en"] for f in filas],
            "reprogramadas": [f.get("reprogramada_desde_id") for f in filas],
        },
    )


async def cruce(
    sesion: AsyncSession,
    sala_id: UUID,
    inicia_en: datetime,
    ocupa_sala_hasta: datetime,
    *,
    salvo: UUID | None = None,
) -> UUID | None:
    """La funcion (no cancelada) de la sala que se cruza con ese intervalo (RN-02)."""
    fila = (
        await sesion.execute(
            text(
                "SELECT id FROM funcion WHERE sala_id = :s AND estado <> 'cancelada' "
                "AND tstzrange(inicia_en, ocupa_sala_hasta, '[)') && tstzrange(:i, :o, '[)') "
                "AND (CAST(:salvo AS uuid) IS NULL OR id <> :salvo) ORDER BY inicia_en LIMIT 1"
            ),
            {"s": sala_id, "i": inicia_en, "o": ocupa_sala_hasta, "salvo": salvo},
        )
    ).one_or_none()
    return None if fila is None else fila.id


async def funcion(
    sesion: AsyncSession, funcion_id: UUID, *, bloquear: bool = False
) -> Row[Any] | None:
    sufijo = " FOR UPDATE OF f" if bloquear else ""
    return (
        await sesion.execute(
            text(
                f"SELECT {_FUNCION} FROM funcion f JOIN pelicula p ON p.id = f.pelicula_id "  # noqa: S608
                f"JOIN sala s ON s.id = f.sala_id WHERE f.id = :id{sufijo}"
            ),
            {"id": funcion_id},
        )
    ).one_or_none()


_PARA_ENTRADAS = (
    "f.id, f.sede_id, d.codigo AS sede_codigo, s.numero AS sala_numero, p.clasificacion, "
    "p.titulo AS pelicula_titulo, f.inicia_en, f.termina_en, f.ocupa_sala_hasta, f.capacidad, "
    "f.estado FROM funcion f JOIN pelicula p ON p.id = f.pelicula_id "
    "JOIN sala s ON s.id = f.sala_id JOIN sede d ON d.id = f.sede_id"
)


async def funciones_para_entradas(sesion: AsyncSession, ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(f"SELECT {_PARA_ENTRADAS} WHERE f.id = ANY(:ids)"),
        {"ids": list(ids)},
    )
    return list(filas)


async def funciones_de_sede_por_inicio(
    sesion: AsyncSession, sede_id: UUID, desde: datetime, hasta: datetime
) -> list[Row[Any]]:
    """No canceladas, de la sede, que inician en ``[desde, hasta)``; mismas columnas que
    ``funciones_para_entradas``."""
    filas = await sesion.execute(
        text(
            f"SELECT {_PARA_ENTRADAS} WHERE f.sede_id = :s AND f.estado <> 'cancelada' "
            "AND f.inicia_en >= :desde AND f.inicia_en < :hasta ORDER BY f.inicia_en, s.numero"
        ),
        {"s": sede_id, "desde": desde, "hasta": hasta},
    )
    return list(filas)


async def funciones_de_sede(
    sesion: AsyncSession, sede_id: UUID, desde: datetime, hasta: datetime
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            f"SELECT {_FUNCION} FROM funcion f JOIN pelicula p ON p.id = f.pelicula_id "  # noqa: S608
            "JOIN sala s ON s.id = f.sala_id WHERE f.sede_id = :s AND f.inicia_en >= :desde "
            "AND f.inicia_en < :hasta ORDER BY f.inicia_en, s.numero"
        ),
        {"s": sede_id, "desde": desde, "hasta": hasta},
    )
    return list(filas)


async def actualizar_funcion(sesion: AsyncSession, funcion_id: UUID, datos: dict[str, Any]) -> None:
    await sesion.execute(
        text(
            "UPDATE funcion SET pelicula_id = :pelicula_id, formato = :formato, idioma = :idioma, "
            "inicia_en = :inicia_en, termina_en = :termina_en, "
            "ocupa_sala_hasta = :ocupa_sala_hasta, venta_desde = :venta_desde WHERE id = :id"
        ),
        {**datos, "id": funcion_id},
    )


CANCELABLES = ("programada", "en_venta", "en_preventa")


async def cancelar(sesion: AsyncSession, funcion_id: UUID, motivo: str, ahora: datetime) -> bool:
    """``→ cancelada`` (E05 §2.4) solo desde un estado que aun no empezo. Falso si no cambio."""
    r = await sesion.execute(
        text(
            "UPDATE funcion SET estado = 'cancelada', cancelada_en = :ahora, "
            "motivo_cancelacion = :motivo WHERE id = :id AND estado = ANY(:origenes)"
        ),
        {"id": funcion_id, "ahora": ahora, "motivo": motivo, "origenes": list(CANCELABLES)},
    )
    return bool(getattr(r, "rowcount", 0))


async def avanzar_estados(sesion: AsyncSession, ahora: datetime) -> dict[str, int]:
    """Las transiciones por tiempo de E05 §2.4, en orden: una funcion puede recorrer varias."""
    pasos = {
        "en_venta": (
            "UPDATE funcion SET estado = 'en_venta' WHERE estado = 'programada' "
            "AND preventa_id IS NULL AND venta_desde <= :ahora"
        ),
        "en_curso": (
            "UPDATE funcion SET estado = 'en_curso' WHERE estado IN ('en_venta','en_preventa') "
            "AND inicia_en <= :ahora"
        ),
        "finalizada": (
            "UPDATE funcion SET estado = 'finalizada' WHERE estado = 'en_curso' "
            "AND termina_en <= :ahora"
        ),
    }
    resultado = {}
    for destino, sql in pasos.items():
        r = await sesion.execute(text(sql), {"ahora": ahora})
        resultado[destino] = int(getattr(r, "rowcount", 0))
    return resultado


# --- semilla -----------------------------------------------------------------------------


async def funciones_por_creacion(sesion: AsyncSession, creado_en: datetime) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT f.id, f.inicia_en, s.numero AS sala_numero, d.codigo AS sede_codigo "
            "FROM funcion f JOIN sala s ON s.id = f.sala_id JOIN sede d ON d.id = f.sede_id "
            "WHERE f.creado_en = :c"
        ),
        {"c": creado_en},
    )
    return list(filas)


async def primera_creacion(sesion: AsyncSession) -> datetime | None:
    valor: datetime | None = (
        await sesion.execute(text("SELECT min(creado_en) FROM funcion"))
    ).scalar_one()
    return valor


async def salas_por_codigo(sesion: AsyncSession) -> dict[str, UUID]:
    filas = await sesion.execute(
        text("SELECT d.codigo, s.numero, s.id FROM sala s JOIN sede d ON d.id = s.sede_id")
    )
    return {f"{f.codigo}-{f.numero}": f.id for f in filas}


async def peliculas_por_titulo(sesion: AsyncSession) -> dict[str, UUID]:
    return {f.titulo: f.id for f in await sesion.execute(text("SELECT titulo, id FROM pelicula"))}


# --- para precios ------------------------------------------------------------------------


async def tipos_sala_por_sede(sesion: AsyncSession) -> dict[UUID, set[str]]:
    filas = await sesion.execute(
        text(
            "SELECT s.sede_id, s.tipo FROM sala s JOIN sede d ON d.id = s.sede_id "
            "WHERE s.activa GROUP BY s.sede_id, s.tipo"
        )
    )
    resultado: dict[UUID, set[str]] = {}
    for f in filas:
        resultado.setdefault(f.sede_id, set()).add(f.tipo)
    return resultado


async def sedes_existentes(sesion: AsyncSession, ids: list[UUID]) -> set[UUID]:
    filas = await sesion.execute(text("SELECT id FROM sede WHERE id = ANY(:ids)"), {"ids": ids})
    return set(filas.scalars())


async def funciones_entre(sesion: AsyncSession, desde: datetime, hasta: datetime) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT f.id, f.sede_id, f.formato, f.inicia_en, f.capacidad, s.tipo AS sala_tipo "
            "FROM funcion f JOIN sala s ON s.id = f.sala_id "
            "WHERE f.inicia_en >= :desde AND f.inicia_en < :hasta AND f.estado <> 'cancelada' "
            "ORDER BY f.inicia_en, f.id"
        ),
        {"desde": desde, "hasta": hasta},
    )
    return list(filas)


async def funciones_para_pronostico(
    sesion: AsyncSession, desde: datetime, hasta: datetime
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT f.id, f.sede_id, f.formato, f.inicia_en, f.capacidad, s.tipo AS sala_tipo, "
            "p.generos, p.estreno_en, p.popularidad_estimada "
            "FROM funcion f JOIN sala s ON s.id = f.sala_id "
            "JOIN pelicula p ON p.id = f.pelicula_id "
            "WHERE f.inicia_en >= :desde AND f.inicia_en < :hasta "
            "AND f.estado IN ('programada', 'en_venta', 'en_preventa') "
            "ORDER BY f.inicia_en, f.id"
        ),
        {"desde": desde, "hasta": hasta},
    )
    return list(filas)


# --- preventas (T-037): la fila lee y mueve sus funciones por aqui -------------------------


async def funciones_basicas(sesion: AsyncSession, ids: Sequence[UUID]) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, pelicula_id, estado, preventa_id, inicia_en FROM funcion "
            "WHERE id = ANY(CAST(:ids AS uuid[]))"
        ),
        {"ids": list(ids)},
    )
    return list(filas.all())


async def asignar_preventa(
    sesion: AsyncSession, funcion_ids: Sequence[UUID], preventa_id: UUID
) -> list[UUID]:
    filas = await sesion.execute(
        text(
            "UPDATE funcion SET preventa_id = :p WHERE id = ANY(CAST(:ids AS uuid[])) "
            "AND estado = 'programada' AND (preventa_id IS NULL OR preventa_id = :p) RETURNING id"
        ),
        {"ids": list(funcion_ids), "p": preventa_id},
    )
    return [f.id for f in filas.all()]


async def soltar_preventa(
    sesion: AsyncSession, preventa_id: UUID, conservar: Sequence[UUID]
) -> list[UUID]:
    filas = await sesion.execute(
        text(
            "UPDATE funcion SET preventa_id = NULL WHERE preventa_id = :p "
            "AND estado = 'programada' AND NOT (id = ANY(CAST(:ids AS uuid[]))) RETURNING id"
        ),
        {"ids": list(conservar), "p": preventa_id},
    )
    return [f.id for f in filas.all()]


async def abrir_funciones_de_preventa(sesion: AsyncSession, preventa_id: UUID) -> int:
    resultado = await sesion.execute(
        text(
            "UPDATE funcion SET estado = 'en_preventa' WHERE preventa_id = :p "
            "AND estado = 'programada'"
        ),
        {"p": preventa_id},
    )
    return int(resultado.rowcount)  # type: ignore[attr-defined]


async def funciones_de_preventas(
    sesion: AsyncSession, preventa_ids: Sequence[UUID]
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT id, preventa_id, estado, inicia_en FROM funcion "
            "WHERE preventa_id = ANY(CAST(:ids AS uuid[])) ORDER BY inicia_en, id"
        ),
        {"ids": list(preventa_ids)},
    )
    return list(filas.all())


async def funciones_con_preventa_de_pelicula(sesion: AsyncSession, pelicula_id: UUID) -> list[UUID]:
    filas = await sesion.execute(
        text("SELECT id FROM funcion WHERE pelicula_id = :p AND preventa_id IS NOT NULL"),
        {"p": pelicula_id},
    )
    return [f.id for f in filas.all()]


# --- panel de gerencia (T-050) ---------------------------------------------------------------


async def funciones_para_panel(
    sesion: AsyncSession, desde: datetime | None, hasta: datetime | None, sede_id: UUID | None
) -> list[Row[Any]]:
    filas = await sesion.execute(
        text(
            "SELECT f.id, f.sede_id, d.codigo AS sede_codigo, p.titulo AS pelicula_titulo, "
            "f.inicia_en, f.capacidad FROM funcion f JOIN pelicula p ON p.id = f.pelicula_id "
            "JOIN sede d ON d.id = f.sede_id WHERE f.estado <> 'cancelada' "
            "AND (CAST(:desde AS timestamptz) IS NULL OR f.inicia_en >= :desde) "
            "AND (CAST(:hasta AS timestamptz) IS NULL OR f.inicia_en < :hasta) "
            "AND (CAST(:s AS uuid) IS NULL OR f.sede_id = :s) ORDER BY f.inicia_en, f.id"
        ),
        {"desde": desde, "hasta": hasta, "s": sede_id},
    )
    return list(filas)


async def ids_de_funciones_de_sede(sesion: AsyncSession, sede_id: UUID) -> list[UUID]:
    filas = await sesion.execute(text("SELECT id FROM funcion WHERE sede_id = :s"), {"s": sede_id})
    return [f.id for f in filas]
