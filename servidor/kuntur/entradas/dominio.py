"""Token del QR de una entrada (E09 §9). Puro: sin base de datos ni llaves guardadas.

``KC1.<kid>.<carga>.<firma>``:

- ``carga`` = base64url sin relleno del JSON compacto (sin espacios) con las claves en este orden:
  ``e, f, s, l, a, t, d, i, m`` (E09 §9.1).
- ``firma`` = base64url sin relleno de la firma Ed25519 (64 bytes) sobre los bytes ASCII de
  ``KC1.<kid>.<carga>``.

Ed25519 es determinista (RFC 8032): la misma carga con la misma llave da siempre el mismo token.
Por eso el token no se guarda: se vuelve a firmar al mostrar la entrada.
"""

import base64
import binascii
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIJO = "KC1"
LARGO_FIRMA = 64
ABREVIATURA_CORTESIA = "CO"  # E02 §6: reservada para cortesias

BANDERA_DOCUMENTO = 1  # verificar documento de tarifa reducida (RN-17)
BANDERA_M18 = 2  # pelicula M18 (se suman)

_KID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")

MotivoRechazo = Literal["QR_ILEGIBLE", "FIRMA_INVALIDA"]


class TokenInvalido(Exception):
    """El token no verifica. ``motivo`` es el de E09 §9.2 (y E02 §11, motivos de la puerta)."""

    def __init__(self, motivo: MotivoRechazo) -> None:
        super().__init__(motivo)
        self.motivo: MotivoRechazo = motivo


@dataclass(frozen=True)
class CargaQR:
    e: UUID  # entrada.id
    f: UUID  # funcion.id
    s: str  # codigo de sede
    l: int  # numero de sala  # noqa: E741  (nombre fijado por E09 §9.1)
    a: str  # etiqueta del asiento
    t: str  # tipo_entrada.abreviatura, o CO
    d: int  # banderas
    i: int  # inicio de la funcion, segundos Unix
    m: int  # emision, segundos Unix

    def a_json(self) -> bytes:
        datos = {
            "e": str(self.e),
            "f": str(self.f),
            "s": self.s,
            "l": self.l,
            "a": self.a,
            "t": self.t,
            "d": self.d,
            "i": self.i,
            "m": self.m,
        }
        # ensure_ascii: el lector decodifica la carga como ASCII.
        return json.dumps(datos, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def banderas(*, requiere_documento: bool, clasificacion: str) -> int:
    return (BANDERA_DOCUMENTO if requiere_documento else 0) + (
        BANDERA_M18 if clasificacion == "M18" else 0
    )


def segundos_unix(momento: datetime) -> int:
    if momento.tzinfo is None:
        raise ValueError("se necesita una fecha con zona")
    return int(momento.timestamp())


def b64url(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode("ascii")


def _desde_b64url(texto: str) -> bytes:
    """Estricto: solo la forma canonica. Sin esto, los bits sobrantes del ultimo caracter dejarian
    varios textos distintos para el mismo token, y uno "alterado" seguiria verificando."""
    if not _B64URL.match(texto):
        raise ValueError("no es base64url sin relleno")
    datos = base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))
    if b64url(datos) != texto:
        raise ValueError("base64url no canonico")
    return datos


def firmar(carga: CargaQR, kid: str, firma: Callable[[bytes], bytes]) -> str:
    """Arma el token. ``firma`` firma con la llave privada de ``kid`` (64 bytes Ed25519)."""
    if not _KID.match(kid):
        raise ValueError("kid invalido")
    mensaje = f"{PREFIJO}.{kid}.{b64url(carga.a_json())}"
    sello = firma(mensaje.encode("ascii"))
    if len(sello) != LARGO_FIRMA:
        raise ValueError("una firma Ed25519 mide 64 bytes")
    return f"{mensaje}.{b64url(sello)}"


def _carga(datos: Any) -> CargaQR:
    if not isinstance(datos, dict) or list(datos) != ["e", "f", "s", "l", "a", "t", "d", "i", "m"]:
        raise ValueError("claves de la carga")
    enteros = ("l", "d", "i", "m")
    textos = ("e", "f", "s", "a", "t")
    if any(not isinstance(datos[k], int) or isinstance(datos[k], bool) for k in enteros):
        raise ValueError("tipos de la carga")
    if any(not isinstance(datos[k], str) for k in textos):
        raise ValueError("tipos de la carga")
    return CargaQR(
        e=UUID(datos["e"]),
        f=UUID(datos["f"]),
        s=datos["s"],
        l=datos["l"],
        a=datos["a"],
        t=datos["t"],
        d=datos["d"],
        i=datos["i"],
        m=datos["m"],
    )


def verificar(token: str, llaves: Mapping[str, bytes]) -> CargaQR:
    """E09 §9.2. ``llaves``: ``kid`` → llave publica cruda (32 bytes) de las llaves ``activa`` o
    ``solo_verificacion``. Lanza ``TokenInvalido``.

    La firma demuestra que Kuntur emitio la entrada; **no** que siga vigente.
    """
    partes = token.split(".")
    if len(partes) != 4 or partes[0] != PREFIJO:
        raise TokenInvalido("QR_ILEGIBLE")
    _, kid, carga_b64, firma_b64 = partes
    publica = llaves.get(kid)
    if publica is None:
        raise TokenInvalido("FIRMA_INVALIDA")
    try:
        sello = _desde_b64url(firma_b64)
        mensaje = f"{PREFIJO}.{kid}.{carga_b64}".encode("ascii")
        Ed25519PublicKey.from_public_bytes(publica).verify(sello, mensaje)
    except (InvalidSignature, ValueError, binascii.Error, UnicodeEncodeError) as exc:
        raise TokenInvalido("FIRMA_INVALIDA") from exc
    try:
        return _carga(json.loads(_desde_b64url(carga_b64).decode("ascii")))
    except (ValueError, UnicodeDecodeError, binascii.Error, KeyError) as exc:
        raise TokenInvalido("QR_ILEGIBLE") from exc
