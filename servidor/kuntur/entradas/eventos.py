"""Suscriptores de ``entradas`` en la bandeja de salida (E03 §5, E08 §1.2). Los conectan
``principal`` y el ``worker`` al arrancar."""

from kuntur.entradas import servicio
from kuntur.plataforma import outbox


def registrar(registro: outbox.RegistroSuscriptores | None = None) -> None:
    """Idempotente: llamarlo dos veces no suscribe dos."""
    registro = registro or outbox.suscriptores
    if servicio.al_cancelar_funcion not in registro.de("funcion.cancelada"):
        registro.suscribir("funcion.cancelada", servicio.al_cancelar_funcion)
