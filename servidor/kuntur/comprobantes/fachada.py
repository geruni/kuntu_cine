"""Comprobantes: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

Boleta, factura y nota de credito (E09 §17.1): el suscriptor de ``compra.completada`` y de
``reembolso.completado`` deja el comprobante ``pendiente``; el trabajo ``emitir_comprobantes`` lo
numera y lo envia al ``ProveedorComprobantes``.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from kuntur.comprobantes import trabajos
from kuntur.comprobantes.adaptadores.simulados import ComprobantesSimulados
from kuntur.comprobantes.puertos import ProveedorComprobantes
from kuntur.comprobantes.servicio import (
    DatosVenta,
    DuenoCompra,
    FuenteVenta,
    configurar,
    resumenes_de_compra,
    solicitar_comprobante,
    solicitar_nota_credito,
)
from kuntur.comprobantes.trabajos import emitir_comprobantes
from kuntur.plataforma.config import Config

__all__ = [
    "DatosVenta",
    "DuenoCompra",
    "FuenteVenta",
    "ProveedorComprobantes",
    "configurar",
    "crear_proveedor",
    "emitir_comprobantes",
    "registrar_al_rechazar",
    "resumenes_de_compra",
    "solicitar_comprobante",
    "solicitar_nota_credito",
]


def crear_proveedor(config: Config) -> ComprobantesSimulados | None:
    """``ComprobantesSimulados`` (el unico adaptador, E02 §4). ``None`` sin
    ``KC_COMPROBANTES_URL``: los comprobantes quedan pendientes."""
    if not config.comprobantes_url:
        return None
    return ComprobantesSimulados(
        config.comprobantes_url, config.comprobantes_token.get_secret_value()
    )


# (sesion, fila del comprobante rechazado: id, tipo, serie, numero, compra_id, reembolso_id, ahora)
AlRechazar = Callable[[Any, Any, Any], Awaitable[None]]


def registrar_al_rechazar(fn: AlRechazar) -> None:
    """Quien avisa a finanzas de un comprobante rechazado (E09 §17.1). Idempotente."""
    if fn not in trabajos.AL_RECHAZAR:
        trabajos.AL_RECHAZAR.append(fn)
