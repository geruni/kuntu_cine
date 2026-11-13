"""Reglas puras de la cartelera (E07 §4).

Los precios los calcula ``precios`` al consultar (RF-GER-07), con la ocupacion del momento.
"""

UMBRAL_SIMILITUD = 0.3  # E07 §4
AVISO_MENORES = "Los menores de 2 años no pagan si no ocupan butaca."  # RN-18, E07 §4.1


def clase_de_sala(tipo_sala: str) -> str:
    return "prime" if tipo_sala == "prime" else "regular"


def aviso_menores(clasificacion: str) -> str | None:
    """RN-18: solo en peliculas ``APT``."""
    return AVISO_MENORES if clasificacion == "APT" else None
