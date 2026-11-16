"""Suscriptores de ``compras`` en la bandeja de salida (E03 §7.2). Los conectan ``principal`` y el
``worker`` al arrancar."""

from kuntur.compras import cancelacion, flujo
from kuntur.plataforma import outbox


def registrar(registro: outbox.RegistroSuscriptores | None = None) -> None:
    """Idempotente: llamarlo dos veces (varias apps en un proceso de pruebas) no suscribe dos."""
    registro = registro or outbox.suscriptores
    if flujo.al_completar_reembolso not in registro.de("reembolso.completado"):
        registro.suscribir("reembolso.completado", flujo.al_completar_reembolso)
    # E09 §8: abre sus propias transacciones (una por compra); necesita ``cancelacion.configurar``.
    if cancelacion.al_cancelar_funcion not in registro.de("funcion.cancelada"):
        registro.suscribir("funcion.cancelada", cancelacion.al_cancelar_funcion)
