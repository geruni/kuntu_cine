"""Caja: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from kuntur.caja import dominio
from kuntur.caja.servicio import (
    ApartadosActivos,
    Turno,
    exigir_turno,
    registrar_apartados_activos,
    registrar_movimiento,
    turno,
    turno_abierto,
)

__all__ = [
    "ApartadosActivos",
    "Turno",
    "dominio",
    "exigir_turno",
    "registrar_apartados_activos",
    "registrar_movimiento",
    "turno",
    "turno_abierto",
]
