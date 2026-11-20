"""Reglas del pronostico sin base de datos (E09 §15). Sin pandas ni scikit-learn: la API importa
este modulo y no lleva esas dependencias (E03 §2)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Lima")
PERMISO = "pronostico.ver"  # E02 §5, E10 §4

# E09 §15.2
MODELO = "HistGradientBoostingRegressor"
ITERACIONES = 300
TASA_APRENDIZAJE = 0.06
SEMILLA = 42
PLIEGUES = 6
SEMANAS_LINEA_BASE = 4
MINIMO_ENTRADAS_MAPE = 5
# E09 §15.3 paso 3
SEMANAS_TASA_DULCERIA = 8
DIAS_LINEA_BASE_DULCERIA = 4

ESTADOS = ("pendiente", "completada", "fallida")  # E06 §12 (pendiente: duda 333)
JUEVES = 3


def inicio_semana_de_cine(dia: date) -> date:
    """El jueves que abre la semana de cine (jueves a miercoles) de ese dia."""
    return dia - timedelta(days=(dia.weekday() - JUEVES) % 7)


def semana_siguiente(ahora: datetime) -> date:
    """El jueves de la semana de cine siguiente a la de ``ahora`` (hora de Lima, E09 §15.3)."""
    return inicio_semana_de_cine(ahora.astimezone(ZONA).date()) + timedelta(days=7)


def es_jueves(dia: date) -> bool:
    return dia.weekday() == JUEVES


def franja(hora: time) -> int:
    """Franja horaria de la linea base: la de ``factor_hora`` de E09 §15.1 (11–15 h, 15–19 h y
    19–23:30 h). Antes de las 11 cuenta en la primera; despues de las 23:30, en la ultima."""
    if hora < time(15):
        return 0
    if hora < time(19):
        return 1
    return 2


def semanas_desde_estreno(dia: date, estreno: date) -> int:
    """Semanas completas desde el estreno; 0 antes del estreno (preventa)."""
    return max((dia - estreno).days // 7, 0)


MIL = Decimal("0.001")
DECIMO = Decimal("0.1")


def ocupacion_guardada(valor: float) -> Decimal:
    """``numeric(4,3)`` entre 0 y 1 (E06 §12): la ocupacion del modelo, acotada y redondeada."""
    acotada = min(max(valor, 0.0), 1.0)
    return Decimal(repr(acotada)).quantize(MIL, rounding=ROUND_HALF_UP)


def entradas_esperadas(ocupacion: Decimal, capacidad: int) -> Decimal:
    """``numeric(7,1)``. Sale de la ocupacion **ya redondeada**: asi las dos columnas coinciden
    salvo por el redondeo a una decima."""
    return (ocupacion * capacidad).quantize(DECIMO, rounding=ROUND_HALF_UP)


def unidades_guardadas(valor: float) -> Decimal:
    """``numeric(8,1)``, nunca negativa."""
    return Decimal(repr(max(valor, 0.0))).quantize(DECIMO, rounding=ROUND_HALF_UP)


# --- entrada y salida del modelo (las arma el servicio; las usa ``modelo``) ---------------------


@dataclass(frozen=True)
class FuncionFutura:
    """Una funcion por pronosticar, con las variables de E09 §15.2."""

    id: UUID
    fecha: date  # en Lima
    hora: time  # en Lima
    sede_id: UUID
    sala_tipo: str
    formato: str
    genero: str | None
    semanas_desde_estreno: int
    popularidad: float
    es_feriado: bool
    precio_centimos: int | None  # adulto sin pronostico; None si no hay precio
    capacidad: int


@dataclass(frozen=True)
class Datos:
    """Lo que el modelo lee de la base, ya fuera de la transaccion.

    ``historial``: ``(fecha, hora_inicio, sede_id, sala_tipo, formato, genero,
    semanas_desde_estreno, popularidad, es_feriado, precio_centimos, capacidad,
    entradas_vendidas)``. ``dulceria``: ``(fecha, sede_id, producto_id, unidades, asistentes)``.
    """

    historial: Sequence[tuple[Any, ...]]
    dulceria: Sequence[tuple[Any, ...]]
    productos: Sequence[UUID]
    sedes: Sequence[UUID]
    futuras: Sequence[FuncionFutura]
    semana_inicio: date


@dataclass(frozen=True)
class Resultado:
    metricas: dict[str, Any]
    supera_linea_base: bool
    funciones: list[tuple[UUID, Decimal, Decimal]]  # (funcion_id, ocupacion, entradas)
    dulceria: list[tuple[UUID, UUID, date, Decimal]]  # (sede_id, producto_id, fecha, unidades)
