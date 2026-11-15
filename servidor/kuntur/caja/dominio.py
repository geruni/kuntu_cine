"""Arqueo de caja, sin base de datos (E09 §17.2; RN-46).

Los movimientos guardan el signo: positivo entra a caja (venta, diferencia de tarifa), negativo
sale (reembolso). ``ventas`` va en bruto: una venta que luego se reembolsa sigue contando como
venta, y el reembolso va aparte en ``reembolsos_efectivo`` (duda 51 de la verificadora).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from kuntur.plataforma.dinero import a_texto

TipoMovimiento = Literal["venta", "reembolso", "diferencia_tarifa"]
Medio = Literal["efectivo", "yape", "tarjeta"]
MEDIOS: tuple[Medio, ...] = ("efectivo", "yape", "tarjeta")


@dataclass(frozen=True)
class Movimiento:
    tipo: str
    medio: str
    monto_centimos: int


@dataclass(frozen=True)
class Arqueo:
    ventas: dict[str, int]
    reembolsos_efectivo: int
    efectivo_esperado: int


def arquear(fondo_inicial_centimos: int, movimientos: Iterable[Movimiento]) -> Arqueo:
    """``efectivo_esperado = fondo + Σ movimientos en efectivo`` (venta +, diferencia_tarifa +,
    reembolso −)."""
    ventas: dict[str, int] = dict.fromkeys(MEDIOS, 0)
    reembolsos = 0
    esperado = fondo_inicial_centimos
    for m in movimientos:
        if m.tipo == "venta":
            ventas[m.medio] += m.monto_centimos
        if m.medio == "efectivo":
            esperado += m.monto_centimos
            if m.tipo == "reembolso":
                reembolsos -= m.monto_centimos
    return Arqueo(ventas=ventas, reembolsos_efectivo=reembolsos, efectivo_esperado=esperado)


def con_signo(centimos: int) -> str:
    """``-600`` → ``"-6.00"``. E07 §1 no tiene montos negativos, pero la diferencia del arqueo
    puede serlo (faltante)."""
    return a_texto(centimos) if centimos >= 0 else "-" + a_texto(-centimos)


def monto_de(tipo: TipoMovimiento, centimos: int) -> int:
    """El signo que se guarda: un reembolso sale de la caja."""
    if centimos <= 0:
        raise ValueError("el monto de un movimiento se da en positivo")
    return -centimos if tipo == "reembolso" else centimos
