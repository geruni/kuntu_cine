"""Reglas puras de las cortesias (E09 §16; RN-20). Sin base de datos."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from kuntur.plataforma.errores import ErrorDeNegocio

PERMISO = "cortesia.emitir"
TIPO_SOLICITUD = "cortesia_masiva"  # E02 §13
MOTIVO_MIN = 10  # E07 §14: motivo < 10 caracteres → VALIDACION
# Una funcion admite cortesias mientras no empezo y se puede cancelar: asi la cancelacion
# (``entradas.al_cancelar_funcion``) siempre encuentra las cortesias que debe anular (duda 264).
ESTADOS_QUE_ADMITEN = frozenset({"programada", "en_preventa", "en_venta"})


@dataclass(frozen=True)
class Item:
    funcion_id: UUID
    asiento_ids: tuple[UUID, ...]


def cupo(capacidad: int, pct: int) -> int:
    """``piso(capacidad × cortesia_cupo_pct / 100)`` en enteros (E09 §16)."""
    return capacidad * pct // 100


def excede_cupo(capacidad: int, pct: int, usados: int, nuevos: int) -> bool:
    """CB-64: ``usados`` son las cortesias emitidas **y** pendientes de la funcion, de cualquier
    operacion."""
    return usados + nuevos > cupo(capacidad, pct)


def es_masiva(cantidad: int, umbral: int) -> bool:
    """RN-20: la operacion entera (todas sus funciones) cuenta para el umbral."""
    return cantidad > umbral


def admite_cortesias(estado: str, inicia_en: datetime, ahora: datetime) -> bool:
    return estado in ESTADOS_QUE_ADMITEN and ahora < inicia_en


def _validacion(campo: str, mensaje: str) -> ErrorDeNegocio:
    return ErrorDeNegocio("VALIDACION", mensaje, errores=[{"campo": campo, "mensaje": mensaje}])


def normalizar_items(items: Sequence[Item]) -> list[Item]:
    """Una entrada por funcion, en orden de ``funcion_id`` (orden fijo de los candados del cupo y
    de los asientos). La misma funcion dos veces se junta; un asiento repetido es un error."""
    if not items:
        raise _validacion("items", "Elige al menos una funcion y un asiento.")
    por_funcion: dict[UUID, list[UUID]] = {}
    for item in items:
        if not item.asiento_ids:
            raise _validacion("items", "Cada funcion necesita al menos un asiento.")
        por_funcion.setdefault(item.funcion_id, []).extend(item.asiento_ids)
    resultado = []
    for funcion_id in sorted(por_funcion):
        asientos = por_funcion[funcion_id]
        if len(set(asientos)) != len(asientos):
            raise _validacion("items", "Un asiento esta repetido.")
        resultado.append(Item(funcion_id, tuple(asientos)))
    return resultado


def tipo_de_entrada(permitidos: Sequence[str]) -> str:
    """El tipo con que se emite la entrada: ``adulto`` si el asiento lo admite; si no (silla de
    ruedas), el que admite. El precio es 0 igual y el QR dice ``CO`` (E09 §9.1)."""
    if "adulto" in permitidos:
        return "adulto"
    if not permitidos:
        raise ErrorDeNegocio("VALIDACION", "Ese asiento no admite ningun tipo de entrada.")
    return permitidos[0]
