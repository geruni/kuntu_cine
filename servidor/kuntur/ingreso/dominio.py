"""Decision de la puerta en linea (E09 §10.1, RN-36, RN-37). Puro: sin base de datos ni reloj.

El orden de las comprobaciones es el de E09 §10.1: primero la sede y la funcion (lo que dice de la
puerta), despues la ventana de ingreso y al final el estado de la entrada.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

TipoValidacion = Literal["ingreso", "salida", "reingreso"]
Motivo = Literal[
    "QR_ILEGIBLE",
    "FIRMA_INVALIDA",
    "OTRA_SEDE",
    "OTRA_FUNCION",
    "FUERA_DE_HORARIO",
    "ENTRADA_ANULADA",
    "ENTRADA_EN_REVENTA",
    "ENTRADA_YA_USADA",
    "ENTRADA_VENCIDA",
    "ENTRADA_DESCONOCIDA",
    "ASIENTO_YA_INGRESADO",
    "ENTRADA_NO_INGRESADA",
    "SIN_SALIDA_REGISTRADA",
]  # E02 §11, motivos de rechazo en la puerta

_POR_ESTADO: dict[str, Motivo] = {
    "anulada": "ENTRADA_ANULADA",
    "en_reventa": "ENTRADA_EN_REVENTA",
    "vencida": "ENTRADA_VENCIDA",
    "usada": "ENTRADA_YA_USADA",
}

HORIZONTE_FUNCIONES_DEL_DIA = timedelta(hours=6)  # E07 §8, GET /ingreso/funciones


@dataclass(frozen=True)
class Ventana:
    abre_en: datetime
    cierra_en: datetime

    def contiene(self, momento: datetime) -> bool:
        """Bordes inclusivos: a 30 min antes y a 30 min despues exactos todavia se entra."""
        return self.abre_en <= momento <= self.cierra_en

    def toca(self, desde: datetime, hasta: datetime) -> bool:
        """La ventana se cruza con ``[desde, hasta]``."""
        return self.abre_en <= hasta and self.cierra_en >= desde


def ventana(inicia_en: datetime, abre_min_antes: int, cierra_min_despues: int) -> Ventana:
    """RN-36: de ``inicia_en − ingreso_abre_min_antes`` a
    ``inicia_en + ingreso_cierra_min_despues``."""
    return Ventana(
        inicia_en - timedelta(minutes=abre_min_antes),
        inicia_en + timedelta(minutes=cierra_min_despues),
    )


@dataclass(frozen=True)
class Caso:
    """Lo que la decision necesita, ya leido de la base (la entrada bloqueada)."""

    tipo: TipoValidacion
    ahora: datetime
    sede_puerta: UUID
    funciones_activas: Collection[UUID]
    funcion_id: UUID
    sede_funcion: UUID
    ventana_ingreso: Ventana
    termina_en: datetime
    estado: str
    fuera: bool


Movimiento = Literal["usada", "salida", "reingreso"]


def decidir(caso: Caso) -> tuple[Motivo | None, Movimiento | None]:
    """``(motivo_rechazo, None)`` o ``(None, movimiento)`` si se acepta."""
    if caso.sede_puerta != caso.sede_funcion:
        return "OTRA_SEDE", None
    if caso.funcion_id not in caso.funciones_activas:
        return "OTRA_FUNCION", None
    if caso.tipo == "ingreso":
        if not caso.ventana_ingreso.contiene(caso.ahora):
            return "FUERA_DE_HORARIO", None
        if caso.estado == "vigente":
            return None, "usada"
        return _POR_ESTADO.get(caso.estado, "ENTRADA_DESCONOCIDA"), None
    if caso.tipo == "salida":
        if caso.estado == "usada" and not caso.fuera:
            return None, "salida"
        return "ENTRADA_NO_INGRESADA", None
    # reingreso: "hasta termina_en" (E09 §10.1). Despues, FUERA_DE_HORARIO (duda 143).
    if caso.ahora > caso.termina_en:
        return "FUERA_DE_HORARIO", None
    if caso.estado == "usada" and caso.fuera:
        return None, "reingreso"
    return "SIN_SALIDA_REGISTRADA", None


def porcentaje(dentro: int, capacidad: int) -> int:
    """Entero hacia abajo: 54 de 60 es 90."""
    return 0 if capacidad <= 0 else (dentro * 100) // capacidad


def en_alerta(dentro: int, capacidad: int, pct: int) -> bool:
    """RN-38 con aritmetica entera (sin ``float``): ``dentro / capacidad >= pct / 100``."""
    return capacidad > 0 and dentro * 100 >= capacidad * pct


# --- sincronizacion de lo validado sin conexion (E09 §10.3, RN-39, S-31) ---------------------

Conflicto = Literal["ninguno", "duplicada", "entrada_no_vigente"]  # E06 §8, validacion.conflicto
CambioEntrada = Literal["usada", "salida", "reingreso"]

_NO_VIGENTES = frozenset({"anulada", "en_reventa", "vencida"})
# (ingresos, salidas, reingresos) que suma cada tipo: lo que paso en la puerta, pase lo que pase
# con la entrada.
AFORO_POR_TIPO: dict[TipoValidacion, tuple[int, int, int]] = {
    "ingreso": (1, 0, 0),
    "salida": (0, 1, 0),
    "reingreso": (0, 0, 1),
}


@dataclass(frozen=True)
class Sincronizada:
    conflicto: Conflicto
    cambio: CambioEntrada | None  # que hacerle a la entrada; None: nada
    aforo: tuple[int, int, int]


def decidir_sincronizada(tipo: TipoValidacion, estado: str | None, fuera: bool) -> Sincronizada:
    """Una validacion **aceptada** sin conexion. Nunca se rechaza (RN-39): la persona ya entro o
    salio, asi que el aforo se mueve siempre (S-31) y lo raro queda como ``conflicto``.

    ``estado`` es el de la entrada bloqueada; ``None`` si la base no la tiene (duda 163).
    Para ``salida`` y ``reingreso`` E09 §10.3 no define conflictos: se marca
    ``entrada_no_vigente`` cuando la entrada esta anulada, en reventa, vencida o no existe
    (duda 164)."""
    movimiento = AFORO_POR_TIPO[tipo]
    if estado is None or estado in _NO_VIGENTES:
        return Sincronizada("entrada_no_vigente", None, movimiento)
    if tipo == "ingreso":
        if estado == "vigente":
            return Sincronizada("ninguno", "usada", movimiento)
        return Sincronizada("duplicada", None, movimiento)
    # Solo una entrada usada tiene salida o reingreso; si ``fuera`` ya vale lo pedido, no cambia.
    if tipo == "salida":
        cambio: CambioEntrada | None = "salida" if estado == "usada" and not fuera else None
    else:
        cambio = "reingreso" if estado == "usada" and fuera else None
    return Sincronizada("ninguno", cambio, movimiento)
