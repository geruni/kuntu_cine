"""Contrasenas del personal (E10 §2.2): Argon2id de ``cryptography``, sin criptografia propia."""

import os
from functools import cache
from importlib import resources

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

LARGO_MINIMO = 12
# E10 §2.2: memoria 19 MiB, 2 iteraciones, paralelismo 1.
_MEMORIA_KIB = 19 * 1024
_ITERACIONES = 2
_PARALELISMO = 1


def _kdf() -> Argon2id:
    return Argon2id(
        salt=os.urandom(16),
        length=32,
        iterations=_ITERACIONES,
        lanes=_PARALELISMO,
        memory_cost=_MEMORIA_KIB,
    )


def cifrar(contrasena: str) -> str:
    """Hash en formato PHC (``$argon2id$v=19$m=19456,t=2,p=1$…``): lleva su sal y parametros."""
    return _kdf().derive_phc_encoded(contrasena.encode())


def coincide(contrasena: str, guardado: str) -> bool:
    try:
        Argon2id.verify_phc_encoded(contrasena.encode(), guardado)
    except (InvalidKey, ValueError):
        return False
    return True


# Hash de relleno para que una cuenta inexistente tarde lo mismo que una contrasena incorrecta.
HASH_DE_RELLENO = cifrar("relleno-para-igualar-tiempos")


@cache
def _comunes() -> frozenset[str]:
    texto = resources.files(__package__).joinpath("contrasenas_comunes.txt").read_text("utf-8")
    return frozenset(
        linea.strip().lower() for linea in texto.splitlines() if linea and not linea.startswith("#")
    )


def motivo_invalida(contrasena: str) -> str | None:
    """Por que no sirve como contrasena nueva, o ``None`` si sirve."""
    if len(contrasena) < LARGO_MINIMO:
        return f"Debe tener al menos {LARGO_MINIMO} caracteres."
    if contrasena.lower() in _comunes():
        return "Es una contrasena comun: elija otra."
    return None
