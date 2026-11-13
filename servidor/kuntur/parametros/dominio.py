"""Validacion de un valor de parametro (RF-GER-16). Sin base de datos."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Parametro:
    clave: str
    valor: int
    minimo: Decimal | None
    maximo: Decimal | None
    descripcion: str


def motivo_invalido(valor: Any, minimo: Decimal | None, maximo: Decimal | None) -> str | None:
    """Por que ``valor`` no sirve, o ``None``. Todos los parametros de E02 §10 son enteros."""
    if isinstance(valor, bool) or not isinstance(valor, int):
        return "Debe ser un numero entero"
    if minimo is not None and valor < minimo:
        return f"Debe ser mayor o igual que {minimo}"
    if maximo is not None and valor > maximo:
        return f"Debe ser menor o igual que {maximo}"
    return None
