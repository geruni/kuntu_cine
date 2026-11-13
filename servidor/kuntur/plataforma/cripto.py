"""Criptografia aplicada de E10 §6. Solo primitivas de ``cryptography`` y ``secrets``.

Valor cifrado (``*_cifrado``)::

    byte 0      : version de la llave (0x01)
    bytes 1-12  : nonce aleatorio de 96 bits
    resto       : texto cifrado + etiqueta de 16 bytes
    AAD         : "<tabla>.<columna>"

El AAD ata el valor a su columna: copiar el DNI cifrado de una fila a ``telefono_cifrado`` no se
descifra. Con la version en el primer byte se podra rotar la llave sin migrar todo de golpe.
"""

import hashlib
import hmac
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

VERSION_LLAVE = 0x01
LARGO_NONCE = 12
LARGO_ETIQUETA = 16
_AAD = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")


class ErrorDescifrado(Exception):
    """El valor fue alterado, se cifro con otra llave o pertenece a otra columna."""


def _validar_aad(aad: str) -> bytes:
    if not _AAD.match(aad):
        raise ValueError('el AAD debe ser "<tabla>.<columna>"')
    return aad.encode()


def _validar_llave(llave: bytes) -> None:
    if len(llave) != 32:
        raise ValueError("AES-256-GCM necesita una llave de 32 bytes")


class Cifrador:
    """AES-256-GCM con la llave ``KC_CLAVE_DATOS``."""

    def __init__(self, llave: bytes) -> None:
        _validar_llave(llave)
        self._aes = AESGCM(llave)

    def cifrar(self, texto: str | bytes, aad: str) -> bytes:
        datos = texto.encode() if isinstance(texto, str) else texto
        nonce = secrets.token_bytes(LARGO_NONCE)
        return bytes([VERSION_LLAVE]) + nonce + self._aes.encrypt(nonce, datos, _validar_aad(aad))

    def descifrar_bytes(self, valor: bytes, aad: str) -> bytes:
        if len(valor) < 1 + LARGO_NONCE + LARGO_ETIQUETA or valor[0] != VERSION_LLAVE:
            raise ErrorDescifrado("formato o version de llave desconocidos")
        nonce, cifrado = valor[1 : 1 + LARGO_NONCE], valor[1 + LARGO_NONCE :]
        try:
            return self._aes.decrypt(nonce, cifrado, _validar_aad(aad))
        except InvalidTag as exc:
            raise ErrorDescifrado("no se pudo autenticar el valor") from exc

    def descifrar(self, valor: bytes, aad: str) -> str:
        return self.descifrar_bytes(valor, aad).decode()


class IndiceCiego:
    """HMAC-SHA-256 con ``KC_CLAVE_INDICE``: permite buscar por DNI o correo sin descifrar.

    El llamador normaliza antes (por ejemplo, el correo en minusculas): dos textos distintos dan
    indices distintos.
    """

    def __init__(self, llave: bytes) -> None:
        _validar_llave(llave)
        self._llave = llave

    def calcular(self, valor: str) -> bytes:
        return hmac.new(self._llave, valor.encode(), hashlib.sha256).digest()


class Firmador:
    """HMAC-SHA-256 con ``KC_CLAVE_SESION`` (codigos de acceso, CSRF, token de registro)."""

    def __init__(self, llave: bytes) -> None:
        _validar_llave(llave)
        self._llave = llave

    def firmar(self, mensaje: bytes) -> bytes:
        return hmac.new(self._llave, mensaje, hashlib.sha256).digest()

    def verificar(self, mensaje: bytes, firma: bytes) -> bool:
        return iguales(self.firmar(mensaje), firma)


def iguales(a: bytes | str, b: bytes | str) -> bool:
    """Comparacion en tiempo constante (codigos, firmas, tokens)."""
    a_b = a.encode() if isinstance(a, str) else a
    b_b = b.encode() if isinstance(b, str) else b
    return hmac.compare_digest(a_b, b_b)


def token_aleatorio(bytes_: int = 32) -> str:
    """Token de 256 bits por omision, apto para URL (tokens de sesion, E10 §6)."""
    return secrets.token_urlsafe(bytes_)


def huella(token: str) -> bytes:
    """SHA-256 de un token: es lo que se guarda en la base, nunca el token."""
    return hashlib.sha256(token.encode()).digest()
