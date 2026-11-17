"""Reventa: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

``reventa`` no tiene operaciones para otros modulos salvo los registros de E03 §7.3 (el
finalizador de las compras de origen ``reventa`` y lo que la vista de una entrada necesita) y
``retirar_de_funcion``, para la cancelacion de una funcion (T-041).
"""

from kuntur.reventa import dominio
from kuntur.reventa.servicio import (
    contexto_correo,
    expirar_ofertas_reventa,
    finalizar,
    ofertas_de_entradas,
    ofertas_publicadas_desde,
    registrar_resumen_funciones,
    retirar_de_funcion,
)

ORIGEN = "reventa"  # compra.origen que finaliza este modulo (E02 §7)

__all__ = [
    "ORIGEN",
    "contexto_correo",
    "dominio",
    "expirar_ofertas_reventa",
    "finalizar",
    "ofertas_de_entradas",
    "ofertas_publicadas_desde",
    "registrar_resumen_funciones",
    "retirar_de_funcion",
]
