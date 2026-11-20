"""Historial sintetico del pronostico (E09 §15.1; V03 §3.6 "historial sintetico de 104 semanas").

Una fila de ``historial_funcion`` por cada dia de 104 semanas, cada sala y 5 funciones por dia::

    ocupacion = base_sede × factor_dia × factor_hora × atractivo × factor_feriado × factor_precio
                × ruido
    atractivo = popularidad × exp(−0,35 × semanas_desde_estreno), popularidad ~ Beta(2, 3)
    entradas_vendidas = redondear(capacidad × min(ocupacion, 1))

y una de ``historial_dulceria`` por dia, sede y producto:
``asistentes × tasa × lognormal(0; 0,15)``.

Decisiones donde E09 no fija el detalle (dudas 334 y 335 de ``avance/implementadora.md``):

- **Las 104 semanas son semanas de cine completas** (jueves a miercoles) que terminan el miercoles
  anterior a la semana de cine del reinicio. Asi el historial es el mismo sea cual sea el dia del
  reinicio, salvo por las fechas: el mismo modelo, las mismas metricas (reproducible).
- **Peliculas sinteticas:** dos estrenos nacionales cada jueves (desde 6 semanas antes del
  historial), 6 semanas en cartelera, con los generos de la semilla. Cada funcion elige una de las
  peliculas en cartelera con probabilidad proporcional a su ``atractivo``: las salas dan mas
  funciones a la mas vista, como en un cine real.
- **Feriados:** no hay lista de feriados ni de vacaciones escolares en E02 §10 (duda 315), asi que
  ``factor_feriado`` = 1 y ``es_feriado`` = falso en todo el historial. Es lo conservador: no se
  inventa un parametro.
- **Precio:** P-04 describe el punto de partida, "precio fijo toda la semana": cada funcion del
  historial se vendio al precio base de la version 1 de la semilla (V03 §3.4) segun su zona, formato
  y clase. Por eso ``factor_precio`` = (base / base) ^ −0,6 = 1 y el modelo no tiene variacion de
  precio de la que aprender (el precio relativo es constante en el historial).
- **Calibracion** (P-04: ≈ 22 % de lunes a miercoles y sabados cerca del lleno): ``BASE_SEDE``.
  Los numeros medidos estan en "Que dejo T-049" de ``avance/implementadora.md``.

Sin numpy: lo genera la API al reiniciar el escenario, y la API no lleva las dependencias del
modelo (E03 §2). ``random.Random(42)`` da la misma secuencia en cualquier maquina.
"""

import math
import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.catalogo import fachada as catalogo
from kuntur.pronostico import fachada as pronostico
from semilla import catalogo as semilla_catalogo

SEMILLA = 42
SEMANAS = 104
HORAS = (time(11), time(14), time(17), time(20), time(23))  # V03 §3.6

# factor_dia por weekday() de Python (0 = lunes), E09 §15.1.
FACTOR_DIA = (0.45, 0.50, 0.55, 0.85, 1.10, 1.45, 1.30)
# Calibrada para P-04 (ver la nota del modulo). Lima un poco mas que provincia.
BASE_SEDE = {"LOL": 1.44, "SMG": 1.39, "SUR": 1.49, "AQP": 1.30, "TRU": 1.25, "CUS": 1.34}
DECAIMIENTO = 0.35
SEMANAS_EN_CARTELERA = 6
ESTRENOS_POR_SEMANA = 2
GENEROS = ("accion", "animacion", "aventura", "drama", "suspenso", "terror")  # los de la semilla
RUIDO_FUNCION = 0.25
RUIDO_DULCERIA = 0.15

# Version 1 de la semilla (V03 §3.4): base en centimos por zona, formato y clase.
PRECIO_BASE = {
    ("lima", "2D", "regular"): 1800,
    ("lima", "3D", "regular"): 2200,
    ("lima", "2D", "prime"): 3500,
    ("provincia", "2D", "regular"): 1500,
    ("provincia", "3D", "regular"): 1900,
}


@dataclass(frozen=True)
class Producto:
    nombre: str
    unidad: str
    tasa: float  # unidades por asistente


PRODUCTOS = (
    Producto("Canchita grande", "balde", 0.30),
    Producto("Canchita mediana", "balde", 0.22),
    Producto("Gaseosa mediana", "vaso", 0.45),
    Producto("Agua sin gas", "botella", 0.12),
    Producto("Nachos con queso", "porcion", 0.08),
    Producto("Hot dog", "unidad", 0.06),
)
_ESPACIO_PRODUCTOS = UUID("0b6f3c9e-1f7a-5d42-8e3b-6b756e747572")


def producto_id(nombre: str) -> UUID:
    """Ids fijos: el mismo producto en cada reinicio (como las sedes, duda 301)."""
    return uuid5(_ESPACIO_PRODUCTOS, nombre)


@dataclass(frozen=True)
class Sala:
    numero: int
    tipo: str  # 'regular' | '3d' | 'prime'
    capacidad: int


@dataclass(frozen=True)
class SedeHistorial:
    id: UUID
    codigo: str
    zona: str  # 'lima' | 'provincia'
    salas: tuple[Sala, ...]


@dataclass(frozen=True)
class _Pelicula:
    ref: str
    genero: str
    popularidad: float  # ya redondeada a 2 decimales (numeric(4,2))
    estreno: int  # semana del estreno (0 = primera semana del historial)


def factor_hora(hora: time) -> float:
    """E09 §15.1: 11–15 h 0,70 · 15–19 h 1,00 · 19–23:30 h 1,25."""
    if hora < time(15):
        return 0.70
    if hora < time(19):
        return 1.00
    return 1.25


def formato_y_clase(tipo_sala: str) -> tuple[str, str]:
    return ("3D" if tipo_sala == "3d" else "2D"), catalogo.dominio.clase_de_sala(tipo_sala)


def precio(zona: str, tipo_sala: str) -> int:
    """Precio fijo toda la semana (P-04): el base de la version 1 (V03 §3.4), en centimos."""
    formato, clase = formato_y_clase(tipo_sala)
    return PRECIO_BASE[(zona, formato, clase)]


def inicio_del_historial(hoy: date) -> date:
    """El jueves que abre la primera de las 104 semanas de cine completas antes de ``hoy``."""
    return catalogo.dominio.inicio_semana_de_cine(hoy) - timedelta(weeks=SEMANAS)


def _peliculas(azar: random.Random) -> list[_Pelicula]:
    peliculas = []
    for semana in range(-SEMANAS_EN_CARTELERA, SEMANAS):
        for k in range(ESTRENOS_POR_SEMANA):
            popularidad = round(azar.betavariate(2, 3), 2)
            peliculas.append(
                _Pelicula(
                    ref=f"S{semana + SEMANAS_EN_CARTELERA:03d}-{k + 1}",
                    genero=azar.choice(GENEROS),
                    popularidad=popularidad,
                    estreno=semana,
                )
            )
    return peliculas


@dataclass(frozen=True)
class Historial:
    """Filas en el orden de las columnas de ``pronostico.COLUMNAS_*`` (sin fechas absolutas: el
    dia es un desfase desde el inicio, para poder reutilizar lo generado)."""

    funciones: tuple[tuple[Any, ...], ...]  # (dia, hora, sede_id, sala_tipo, formato, ref, ...)
    dulceria: tuple[tuple[Any, ...], ...]  # (dia, sede_id, producto_id, unidades, asistentes)


@lru_cache(maxsize=2)
def generar(sedes: tuple[SedeHistorial, ...]) -> Historial:
    """Todo el historial, determinista (semilla 42). Se guarda en memoria: el reinicio del
    escenario ``base`` lo pide una vez por archivo de pruebas y siempre sale igual."""
    azar = random.Random(SEMILLA)  # noqa: S311 - azar reproducible, no criptografico
    peliculas = _peliculas(azar)
    funciones: list[tuple[Any, ...]] = []
    dulceria: list[tuple[Any, ...]] = []
    for semana in range(SEMANAS):
        en_cartelera = [p for p in peliculas if 0 <= semana - p.estreno < SEMANAS_EN_CARTELERA]
        atractivos = [
            p.popularidad * math.exp(-DECAIMIENTO * (semana - p.estreno)) for p in en_cartelera
        ]
        acumulados = list(_acumular(atractivos))
        for dia_en_semana in range(7):
            dia = semana * 7 + dia_en_semana
            dia_semana = (3 + dia_en_semana) % 7  # la semana de cine empieza el jueves
            for sede in sedes:
                asistentes = 0
                for sala in sede.salas:
                    formato, _ = formato_y_clase(sala.tipo)
                    for hora in HORAS:
                        i = azar.choices(range(len(en_cartelera)), cum_weights=acumulados)[0]
                        p, atractivo = en_cartelera[i], atractivos[i]
                        monto = precio(sede.zona, sala.tipo)
                        base = PRECIO_BASE[(sede.zona, *formato_y_clase(sala.tipo))]
                        ocupacion = (
                            BASE_SEDE[sede.codigo]
                            * FACTOR_DIA[dia_semana]
                            * factor_hora(hora)
                            * atractivo
                            * 1.0  # factor_feriado: sin lista de feriados (duda 315)
                            * (monto / base) ** -0.6
                            * azar.lognormvariate(0.0, RUIDO_FUNCION)
                        )
                        entradas = math.floor(sala.capacidad * min(ocupacion, 1.0) + 0.5)
                        asistentes += entradas
                        funciones.append(
                            (
                                dia,
                                hora,
                                sede.id,
                                sala.tipo,
                                formato,
                                p.ref,
                                p.genero,
                                semana - p.estreno,
                                Decimal(f"{p.popularidad:.2f}"),
                                False,
                                monto,
                                sala.capacidad,
                                entradas,
                            )
                        )
                for producto in PRODUCTOS:
                    unidades = math.floor(
                        asistentes * producto.tasa * azar.lognormvariate(0.0, RUIDO_DULCERIA) + 0.5
                    )
                    dulceria.append(
                        (dia, sede.id, producto_id(producto.nombre), unidades, asistentes)
                    )
    return Historial(tuple(funciones), tuple(dulceria))


def _acumular(valores: Sequence[float]) -> Iterator[float]:
    total = 0.0
    for v in valores:
        total += v
        yield total


def con_fechas(historial: Historial, inicio: date) -> tuple[list[tuple[Any, ...]], ...]:
    """Las filas listas para ``COPY``: el desfase del dia pasa a fecha."""
    fechas = [inicio + timedelta(days=d) for d in range(SEMANAS * 7)]
    return (
        [(fechas[f[0]], *f[1:]) for f in historial.funciones],
        [(fechas[d[0]], *d[1:]) for d in historial.dulceria],
    )


async def sedes_de_la_semilla(
    sesion: AsyncSession, zonas: dict[str, str]
) -> tuple[SedeHistorial, ...]:
    """Las sedes y salas sembradas, en el orden de V03 §3.1 (el orden fija la secuencia al azar)."""
    salas = await catalogo.salas_por_codigo(sesion)
    sedes_ids = (await catalogo.ids_semilla(sesion))["sedes"]
    resultado = []
    for codigo, zona in zonas.items():
        propias = sorted(
            (int(c.split("-")[1]), s) for c, s in salas.items() if c.split("-")[0] == codigo
        )
        resultado.append(
            SedeHistorial(
                id=UUID(sedes_ids[codigo]),
                codigo=codigo,
                zona=zona,
                salas=tuple(Sala(n, s.tipo, s.capacidad) for n, s in propias),
            )
        )
    return tuple(resultado)


async def sembrar_escenario(sesion: AsyncSession, ahora: datetime, _: Any) -> None:
    """Sembrador del escenario ``base`` (V03 §3.6)."""
    zonas = {s.codigo: s.zona_precio for s in semilla_catalogo.SEDES}
    await sembrar(sesion, ahora.astimezone(catalogo.dominio.ZONA).date(), zonas)


async def sembrar(sesion: AsyncSession, hoy: date, zonas: dict[str, str]) -> None:
    """Productos de dulceria e historial de 104 semanas (V03 §3.6), con ``COPY``."""
    sedes = await sedes_de_la_semilla(sesion, zonas)
    funciones, dulceria = con_fechas(generar(sedes), inicio_del_historial(hoy))
    await pronostico.cargar_historial(
        sesion,
        productos=[(producto_id(p.nombre), p.nombre, p.unidad) for p in PRODUCTOS],
        funciones=funciones,
        dulceria=dulceria,
    )
