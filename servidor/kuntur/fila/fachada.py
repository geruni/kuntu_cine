"""Fila: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from kuntur.fila.servicio import (
    GENERAL,
    ambito_de,
    exigir_pase,
    extender_cupo,
    liberar_cupo,
    otorgar_pases,
    tiene_pase,
)

__all__ = [
    "GENERAL",
    "ambito_de",
    "exigir_pase",
    "extender_cupo",
    "liberar_cupo",
    "otorgar_pases",
    "tiene_pase",
]
