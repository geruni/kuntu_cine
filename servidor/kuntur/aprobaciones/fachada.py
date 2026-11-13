"""Aprobaciones: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from kuntur.aprobaciones.servicio import (
    Resolutor,
    Solicitud,
    cancelar_de,
    registrar_resolutor,
    solicitar,
)

__all__ = ["Resolutor", "Solicitud", "cancelar_de", "registrar_resolutor", "solicitar"]
