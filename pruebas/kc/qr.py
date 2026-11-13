"""Token del QR de una entrada (E09 §9.1) y su verificacion con la llave
publica de `GET /entradas/llaves-publicas` (E07 §7)."""

from __future__ import annotations

import base64
import json
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

CLAVES_CARGA = ["e", "f", "s", "l", "a", "t", "d", "i", "m"]


def b64url(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def partes(token: str) -> tuple[str, str, str, str]:
    p = token.split(".")
    assert len(p) == 4 and p[0] == "KC1", f"token sin el formato KC1.<kid>.<carga>.<firma>: {token[:60]}…"
    return p[0], p[1], p[2], p[3]


def carga(token: str) -> tuple[dict[str, Any], str]:
    """(carga como dict, texto JSON tal como vino)."""
    _, _, c, _ = partes(token)
    assert "=" not in c, "la carga debe ir en base64url sin relleno"
    crudo = b64url(c).decode("ascii")
    return json.loads(crudo), crudo


def firma_valida(token: str, clave_publica_b64url: str) -> bool:
    _, kid, c, f = partes(token)
    assert "=" not in f, "la firma debe ir en base64url sin relleno"
    firma = b64url(f)
    assert len(firma) == 64, f"la firma Ed25519 mide 64 bytes, no {len(firma)}"
    llave = Ed25519PublicKey.from_public_bytes(b64url(clave_publica_b64url))
    try:
        llave.verify(firma, f"KC1.{kid}.{c}".encode("ascii"))
    except InvalidSignature:
        return False
    return True
