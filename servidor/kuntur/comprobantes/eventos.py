"""Suscriptores de ``comprobantes`` en la bandeja de salida (E03 §7.2, E09 §17.1). Los conectan
``principal`` y el ``worker`` al arrancar."""

from kuntur.comprobantes import servicio
from kuntur.plataforma import outbox


def registrar(registro: outbox.RegistroSuscriptores | None = None) -> None:
    """Idempotente: llamarlo dos veces (varias apps en un proceso de pruebas) no suscribe dos."""
    registro = registro or outbox.suscriptores
    for tipo, fn in (
        ("compra.completada", servicio.al_completar_compra),
        ("reembolso.completado", servicio.al_completar_reembolso),
    ):
        if fn not in registro.de(tipo):
            registro.suscribir(tipo, fn)
