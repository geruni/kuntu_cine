"""Autenticador WebAuthn de software para las pruebas: clave P-256, atestacion ``none``,
credencial descubrible. Arma las respuestas como ``PublicKeyCredential.toJSON()``."""

import base64
import hashlib
import json
import os
import struct
from dataclasses import dataclass, field
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

UP, UV, AT = 0x01, 0x04, 0x40


def b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


def de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


@dataclass
class Autenticador:
    origen: str = "https://localhost:8443"
    rp_id: str = "localhost"
    clave: ec.EllipticCurvePrivateKey = field(
        default_factory=lambda: ec.generate_private_key(ec.SECP256R1())
    )
    credencial_id: bytes = field(default_factory=lambda: os.urandom(32))
    contador: int = 0
    usuario: bytes | None = None

    def _cose(self) -> bytes:
        numeros = self.clave.public_key().public_numbers()
        return cbor2.dumps(
            {
                1: 2,
                3: -7,
                -1: 1,
                -2: numeros.x.to_bytes(32, "big"),
                -3: numeros.y.to_bytes(32, "big"),
            }
        )

    def _cliente(self, tipo: str, desafio: str, origen: str | None) -> bytes:
        return json.dumps(
            {
                "type": tipo,
                "challenge": desafio,
                "origin": origen or self.origen,
                "crossOrigin": False,
            }
        ).encode()

    def crear(self, opciones: dict[str, Any], *, origen: str | None = None) -> dict[str, Any]:
        """Respuesta a ``navigator.credentials.create`` para ``opciones``."""
        self.usuario = de_b64(opciones["user"]["id"])
        datos_cliente = self._cliente("webauthn.create", opciones["challenge"], origen)
        datos = (
            hashlib.sha256(opciones["rp"]["id"].encode()).digest()
            + bytes([UP | UV | AT])
            + struct.pack(">I", self.contador)
            + bytes(16)
            + struct.pack(">H", len(self.credencial_id))
            + self.credencial_id
            + self._cose()
        )
        atestacion = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": datos})
        return {
            "id": b64(self.credencial_id),
            "rawId": b64(self.credencial_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(datos_cliente),
                "attestationObject": b64(atestacion),
                "transports": ["internal"],
            },
            "clientExtensionResults": {},
            "authenticatorAttachment": "platform",
        }

    def obtener(
        self, opciones: dict[str, Any], *, origen: str | None = None, contador: int | None = None
    ) -> dict[str, Any]:
        """Respuesta a ``navigator.credentials.get`` (firma con el contador siguiente)."""
        self.contador = self.contador + 1 if contador is None else contador
        datos_cliente = self._cliente("webauthn.get", opciones["challenge"], origen)
        datos = (
            hashlib.sha256(opciones["rpId"].encode()).digest()
            + bytes([UP | UV])
            + struct.pack(">I", self.contador)
        )
        firma = self.clave.sign(
            datos + hashlib.sha256(datos_cliente).digest(), ec.ECDSA(hashes.SHA256())
        )
        return {
            "id": b64(self.credencial_id),
            "rawId": b64(self.credencial_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64(datos_cliente),
                "authenticatorData": b64(datos),
                "signature": b64(firma),
                "userHandle": b64(self.usuario) if self.usuario else None,
            },
            "clientExtensionResults": {},
        }
