"""Reglas puras de la cartelera (E07 §4).

**Precio provisional (T-012 → T-017):** las versiones de precios llegan con T-017. Mientras tanto,
``precio_desde`` y ``precios`` muestran el precio **base** de la version 1 de la semilla (V03 §3.4)
para todos los tipos de entrada, sin reglas ni descuentos (duda 57). T-017 reemplaza esta tabla
por el motor de precios.
"""

UMBRAL_SIMILITUD = 0.3  # E07 §4
TIPOS_DE_ENTRADA = ("adulto", "nino", "adulto_mayor", "discapacidad")  # E02 §6, semilla
AVISO_MENORES = "Los menores de 2 años no pagan si no ocupan butaca."  # RN-18, E07 §4.1

# (zona, formato, clase) → centimos. V03 §3.4.
PRECIO_BASE_PROVISIONAL: dict[tuple[str, str, str], int] = {
    ("lima", "2D", "regular"): 1800,
    ("lima", "3D", "regular"): 2200,
    ("lima", "2D", "prime"): 3500,
    ("provincia", "2D", "regular"): 1500,
    ("provincia", "3D", "regular"): 1900,
}


def clase_de_sala(tipo_sala: str) -> str:
    return "prime" if tipo_sala == "prime" else "regular"


def precio_base(zona: str, formato: str, tipo_sala: str) -> int | None:
    return PRECIO_BASE_PROVISIONAL.get((zona, formato, clase_de_sala(tipo_sala)))


def aviso_menores(clasificacion: str) -> str | None:
    """RN-18: solo en peliculas ``APT``."""
    return AVISO_MENORES if clasificacion == "APT" else None
