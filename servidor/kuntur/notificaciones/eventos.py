"""Suscriptores de ``notificaciones`` en la bandeja de salida (E03 §7.2, E08 §1.2). Los conectan
``principal`` y el ``worker`` al arrancar."""

from kuntur.notificaciones.suscriptores import SUSCRIPTORES
from kuntur.plataforma import outbox


def registrar(registro: outbox.RegistroSuscriptores | None = None) -> None:
    """Idempotente: llamarlo dos veces (varias apps en un proceso de pruebas) no suscribe dos."""
    registro = registro or outbox.suscriptores
    for tipo, fn in SUSCRIPTORES.items():
        if fn not in registro.de(tipo):
            registro.suscribir(tipo, fn)
