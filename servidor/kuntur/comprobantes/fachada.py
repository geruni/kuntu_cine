"""Comprobantes: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

Boleta, factura y nota de credito (E09 §17.1): el suscriptor de ``compra.completada`` y de
``reembolso.completado`` deja el comprobante ``pendiente``; el trabajo ``emitir_comprobantes`` lo
numera y lo envia al ``ProveedorComprobantes``.
"""

from kuntur.comprobantes.adaptadores.simulados import ComprobantesSimulados
from kuntur.comprobantes.puertos import ProveedorComprobantes
from kuntur.comprobantes.servicio import (
    DatosVenta,
    DuenoCompra,
    FuenteVenta,
    configurar,
    contexto_correo,
    resumenes_de_compra,
    solicitar_comprobante,
    solicitar_comprobante_cortesia,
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
    "contexto_correo",
    "crear_proveedor",
    "emitir_comprobantes",
    "resumenes_de_compra",
    "solicitar_comprobante",
    "solicitar_comprobante_cortesia",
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
