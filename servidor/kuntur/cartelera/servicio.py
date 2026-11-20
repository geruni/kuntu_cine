"""Lectura publica de la cartelera (E07 §4). Cada respuesta se guarda en Redis por el tiempo de su
``Cache-Control`` (``kc:cache:<nombre>:<clave>``, E02 §13): la cartelera es la ruta mas leida y
puede mostrar datos de hasta 30 s. Sin Redis se calcula igual."""

import base64
import binascii
import hashlib
import json
from collections.abc import Awaitable, Callable, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.cartelera import dominio, repositorio
from kuntur.catalogo.fachada import dominio as catalogo
from kuntur.fila import fachada as fila
from kuntur.parametros import fachada as parametros
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima
from kuntur.precios import fachada as precios

_registro = structlog.get_logger("kuntur.cartelera")
PREFIJO_CACHE = "kc:cache:"  # E02 §13
LIMITE_POR_OMISION = 50
LIMITE_MAXIMO = 200


async def en_cache(
    redis: Any,
    nombre: str,
    partes: dict[str, Any],
    ttl: int,
    producir: Callable[[], Awaitable[Any]],
) -> Any:
    huella = hashlib.sha256(json.dumps(partes, sort_keys=True, default=str).encode()).hexdigest()
    clave = f"{PREFIJO_CACHE}{nombre}:{huella[:32]}"
    try:
        guardado = await redis.get(clave)
        if guardado is not None:
            return json.loads(guardado)
    except Exception:
        _registro.warning("cache_no_disponible", nombre=nombre)
    valor = await producir()
    try:
        await redis.set(clave, json.dumps(valor), ex=ttl)
    except Exception:
        _registro.warning("cache_no_disponible", nombre=nombre)
    return valor


def dia_de_lima(fecha: date) -> tuple[datetime, datetime]:
    inicio = datetime.combine(fecha, time(0), tzinfo=catalogo.ZONA)
    return inicio, inicio + timedelta(days=1)


# --- vistas ------------------------------------------------------------------------------


def _precios(f: Any, calc: precios.Calculadora) -> dict[str, int] | None:
    """Precios por tipo con la ocupacion de este instante (RF-GER-07); ``None`` sin precio."""
    ocupacion = precios.dominio.ocupacion_actual(
        int(f.ocupados), 0, int(f.libres) + int(f.ocupados) + int(f.bloqueados), int(f.bloqueados)
    )
    funcion = precios.dominio.FuncionPrecio(f.sede_id, f.formato, f.inicia_en, f.id)
    r = calc.intentar(funcion, dominio.clase_de_sala(f.sala_tipo), ocupacion)
    return None if r is None else r.precios


def resumen(f: Any, ahora: datetime, calc: precios.Calculadora) -> dict[str, Any]:
    """``funcion_resumen`` de E07 §4.1. ``precio_desde``: el menor precio de la funcion."""
    tabla = _precios(f, calc)
    return {
        "id": str(f.id),
        "pelicula": {
            "id": str(f.pelicula_id),
            "titulo": f.titulo,
            "clasificacion": f.clasificacion,
            "duracion_min": f.duracion_min,
            "poster_url": f.poster_url,
        },
        "sede": {"id": str(f.sede_id), "codigo": f.sede_codigo, "nombre": f.sede_nombre},
        "sala": {"id": str(f.sala_id), "numero": f.sala_numero, "tipo": f.sala_tipo},
        "formato": f.formato,
        "idioma": f.idioma,
        "inicia_en": en_lima(f.inicia_en),
        "termina_en": en_lima(f.termina_en),
        "estado": f.estado,
        "venta_web_abierta": catalogo.venta_web_abierta(f.estado, f.inicia_en, ahora),
        "precio_desde": a_texto(min(tabla.values())) if tabla else None,
        "disponibilidad": {"libres": int(f.libres), "capacidad": int(f.capacidad)},
    }


def vista_pelicula(p: Any) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "titulo": p.titulo,
        "sinopsis": p.sinopsis,
        "duracion_min": p.duracion_min,
        "clasificacion": p.clasificacion,
        "generos": list(p.generos),
        "poster_url": p.poster_url,
        "estreno_en": p.estreno_en.isoformat(),
    }


# --- casos de uso ------------------------------------------------------------------------


async def sedes(sesion: AsyncSession) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": str(s.id),
                "codigo": s.codigo,
                "nombre": s.nombre,
                "ciudad": s.ciudad,
                "direccion": s.direccion,
            }
            for s in await repositorio.sedes(sesion)
        ]
    }


async def cartelera(
    sesion: AsyncSession, sede_id: UUID, fecha: date, ahora: datetime
) -> dict[str, Any]:
    desde, hasta = dia_de_lima(fecha)
    filas = await repositorio.funciones_en_venta(
        sesion, ahora=ahora, sede_id=sede_id, desde=desde, hasta=hasta
    )
    calc = await precios.calculadora(sesion, ahora, [f.id for f in filas])
    por_pelicula: dict[UUID, dict[str, Any]] = {}
    for f in filas:
        grupo = por_pelicula.setdefault(
            f.pelicula_id,
            {"pelicula": resumen(f, ahora, calc)["pelicula"], "funciones": []},
        )
        grupo["funciones"].append(resumen(f, ahora, calc))
    peliculas = sorted(por_pelicula.values(), key=lambda g: g["pelicula"]["titulo"])
    return {"fecha": fecha.isoformat(), "sede_id": str(sede_id), "peliculas": peliculas}


def _normalizar_q(q: str | None) -> str | None:
    if q is None:
        return None
    normal = catalogo.normalizar_titulo(q)
    return normal or None


async def peliculas(sesion: AsyncSession, q: str | None) -> dict[str, Any]:
    return {
        "items": [vista_pelicula(p) for p in await repositorio.peliculas(sesion, _normalizar_q(q))]
    }


async def ficha(
    sesion: AsyncSession,
    pelicula_id: UUID,
    sede_id: UUID | None,
    fecha: date | None,
    ahora: datetime,
) -> dict[str, Any]:
    p = await repositorio.pelicula(sesion, pelicula_id)
    if p is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa pelicula.")
    desde, hasta = dia_de_lima(fecha) if fecha is not None else (None, None)
    filas = await repositorio.funciones_en_venta(
        sesion, ahora=ahora, pelicula_id=pelicula_id, sede_id=sede_id, desde=desde, hasta=hasta
    )
    calc = await precios.calculadora(sesion, ahora, [f.id for f in filas])
    return {
        "pelicula": vista_pelicula(p),
        "funciones": [resumen(f, ahora, calc) for f in filas],
        "preventa": await fila.preventa_de_pelicula(sesion, pelicula_id),
    }


def _cursor(inicia_en: datetime, funcion_id: UUID) -> str:
    return base64.urlsafe_b64encode(f"{inicia_en.isoformat()}|{funcion_id}".encode()).decode()


def _leer_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        inicio, _, ident = base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
        return datetime.fromisoformat(inicio), UUID(ident)
    except (binascii.Error, ValueError):
        raise ErrorDeNegocio(
            "VALIDACION", "Cursor invalido.", errores=[{"campo": "cursor", "mensaje": "Invalido"}]
        ) from None


async def funciones(
    sesion: AsyncSession, filtros: dict[str, Any], ahora: datetime
) -> dict[str, Any]:
    fecha: date | None = filtros.pop("fecha")
    limite: int = filtros.pop("limite")
    cursor: str | None = filtros.pop("cursor")
    desde, hasta = dia_de_lima(fecha) if fecha is not None else (None, None)
    filas = await repositorio.funciones_en_venta(
        sesion,
        ahora=ahora,
        desde=desde,
        hasta=hasta,
        q=_normalizar_q(filtros.pop("q")),
        despues_de=None if cursor is None else _leer_cursor(cursor),
        limite=limite + 1,
        **filtros,
    )
    siguiente = None
    if len(filas) > limite:
        ultima = filas[limite - 1]
        siguiente = _cursor(ultima.inicia_en, ultima.id)
    calc = await precios.calculadora(sesion, ahora, [f.id for f in filas[:limite]])
    return {
        "items": [resumen(f, ahora, calc) for f in filas[:limite]],
        "cursor_siguiente": siguiente,
    }


async def resumenes(
    sesion: AsyncSession, funcion_ids: Sequence[UUID], ahora: datetime
) -> dict[UUID, dict[str, Any]]:
    """``funcion_resumen`` de cada funcion, en cualquier estado (para la vista de una entrada)."""
    if not funcion_ids:
        return {}
    calc = await precios.calculadora(sesion, ahora, funcion_ids)
    filas = [await repositorio.funcion(sesion, i) for i in funcion_ids]
    return {f.id: resumen(f, ahora, calc) for f in filas if f is not None}


async def detalle(sesion: AsyncSession, funcion_id: UUID, ahora: datetime) -> dict[str, Any]:
    """``funcion_detalle`` de E07 §4.1, en cualquier estado (la ficha siempre existe)."""
    f = await repositorio.funcion(sesion, funcion_id)
    if f is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa funcion.")
    calc = await precios.calculadora(sesion, ahora, [f.id])
    tabla = _precios(f, calc)
    por_clase = (
        {}
        if not tabla
        else {dominio.clase_de_sala(f.sala_tipo): {t: a_texto(c) for t, c in tabla.items()}}
    )
    lim = await fila.limites_de_preventa(sesion, f.preventa_id)
    return {
        **resumen(f, ahora, calc),
        "ambito_fila": await fila.ambito_de(sesion, f.preventa_id),
        "precios": por_clase,
        "limites": {
            "max_asientos_por_compra": (
                await parametros.valor(sesion, "max_asientos_por_compra")
                if lim is None
                else lim.max_asientos_por_compra
            ),
            "max_asientos_por_cuenta": None if lim is None else lim.max_asientos_por_cuenta,
        },
        "aviso_menores": dominio.aviso_menores(f.clasificacion),
    }
