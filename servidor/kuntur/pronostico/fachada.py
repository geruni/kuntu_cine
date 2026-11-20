"""Pronostico: lo unico que otros modulos (y ``principal``/``worker``) importan de aqui (E03 §5).

No importa pandas ni scikit-learn: la API carga esta fachada y no tiene esas dependencias.
"""

from kuntur.pronostico import dominio
from kuntur.pronostico.servicio import (
    Esperado,
    cargar_historial,
    ejecutar_corrida,
    esperados,
    ocupacion_esperada,
    ocupaciones_esperadas,
    procesar_pendientes,
    puede_entrenar,
    quitar_funciones,
    registrar_precios_adulto,
)
from kuntur.pronostico.trabajos import atender_corridas, pronostico_semanal

__all__ = [
    "Esperado",
    "atender_corridas",
    "cargar_historial",
    "dominio",
    "ejecutar_corrida",
    "esperados",
    "ocupacion_esperada",
    "ocupaciones_esperadas",
    "procesar_pendientes",
    "pronostico_semanal",
    "puede_entrenar",
    "quitar_funciones",
    "registrar_precios_adulto",
]
