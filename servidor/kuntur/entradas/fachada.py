"""Entradas: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5)."""

from kuntur.entradas import dominio
from kuntur.entradas.servicio import (
    EntradaPorEmitir,
    anular,
    asegurar_llave_activa,
    cambiar_fuera,
    de_compra,
    de_funciones,
    emitir,
    llaves_para_verificar,
    marcar_usada,
    obtener,
    registrar_codigos_compra,
    registrar_resumen_funciones,
    regularizar,
    una,
    vistas_de_compra,
    vivas_de_cuenta,
)
from kuntur.entradas.trabajos import vencer_entradas
from kuntur.plataforma.config import Config
from kuntur.plataforma.cripto import Cifrador

__all__ = [
    "EntradaPorEmitir",
    "anular",
    "asegurar_llave_activa",
    "cambiar_fuera",
    "crear_cifrador",
    "de_compra",
    "de_funciones",
    "dominio",
    "emitir",
    "llaves_para_verificar",
    "marcar_usada",
    "obtener",
    "registrar_codigos_compra",
    "registrar_resumen_funciones",
    "regularizar",
    "una",
    "vencer_entradas",
    "vistas_de_compra",
    "vivas_de_cuenta",
]


def crear_cifrador(config: Config) -> Cifrador:
    """El que protege ``llave_firma.clave_privada_cifrada`` (``KC_CLAVE_DATOS``, E10 §6)."""
    return Cifrador(config.llave_datos())
