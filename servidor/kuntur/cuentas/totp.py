"""Segundo factor TOTP (RFC 6238, E10 §2.2) con la primitiva de ``cryptography``.

SHA-1, 6 digitos, pasos de 30 s y tolerancia de ± 1 paso. Usa el reloj **real** (E03 §7.4): el
reloj de prueba no lo mueve. Devuelve el paso aceptado para impedir que un codigo se use dos veces
(``personal.totp_ultimo_paso``).
"""

import base64
import secrets
from urllib.parse import quote, urlencode

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

PASO_SEG = 30
DIGITOS = 6
TOLERANCIA_PASOS = 1
EMISOR = "Kuntur Cines"


def nuevo_secreto() -> bytes:
    """160 bits aleatorios."""
    return secrets.token_bytes(20)


def en_base32(secreto: bytes) -> str:
    return base64.b32encode(secreto).decode().rstrip("=")


def desde_base32(texto: str) -> bytes:
    return base64.b32decode(texto.upper() + "=" * (-len(texto) % 8))


def uri_otpauth(secreto: bytes, cuenta: str) -> str:
    etiqueta = quote(f"{EMISOR}:{cuenta}")
    consulta = urlencode(
        {
            "secret": en_base32(secreto),
            "issuer": EMISOR,
            "algorithm": "SHA1",
            "digits": DIGITOS,
            "period": PASO_SEG,
        }
    )
    return f"otpauth://totp/{etiqueta}?{consulta}"


def _totp(secreto: bytes) -> TOTP:
    # SHA-1 lo fija RFC 6238 y E10 §2.2 (lo usan las apps de autenticacion), no es una eleccion.
    return TOTP(secreto, DIGITOS, SHA1(), PASO_SEG, enforce_key_length=False)  # noqa: S303


def codigo_en(secreto: bytes, paso: int) -> str:
    return _totp(secreto).generate(paso * PASO_SEG).decode()


def paso_valido(
    secreto: bytes, codigo: str, ahora_unix: float, ultimo_paso: int | None
) -> int | None:
    """El paso que coincide con ``codigo`` dentro de la tolerancia, si es posterior a
    ``ultimo_paso``; si no, ``None``. Recorre siempre los tres pasos (tiempo parejo)."""
    if len(codigo) != DIGITOS or not codigo.isdigit():
        return None
    actual = int(ahora_unix // PASO_SEG)
    hallado = None
    for paso in range(actual - TOLERANCIA_PASOS, actual + TOLERANCIA_PASOS + 1):
        if secrets.compare_digest(codigo_en(secreto, paso), codigo) and hallado is None:
            hallado = paso
    if hallado is None or (ultimo_paso is not None and hallado <= ultimo_paso):
        return None
    return hallado
