"""Fila: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from kuntur.fila.servicio import (
    GENERAL,
    ambito_de,
    exigir_pase,
    extender_cupo,
    interno,
    liberar_cupo,
    otorgar_pases,
    tiene_pase,
)
from kuntur.fila.trabajos import admitir_fila

__all__ = [
    "GENERAL",
    "admitir_fila",
    "ambito_de",
    "exigir_pase",
    "extender_cupo",
    "interno",
    "liberar_cupo",
    "otorgar_pases",
    "tiene_pase",
]
