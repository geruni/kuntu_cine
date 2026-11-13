"""Identificadores al estilo ULID (``car_01J…``), ordenables por tiempo."""

import secrets
import time

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def ulid(ms: int | None = None) -> str:
    instante = int(time.time() * 1000) if ms is None else ms
    valor = (instante << 80) | secrets.randbits(80)
    letras = []
    for _ in range(26):
        letras.append(_CROCKFORD[valor & 31])
        valor >>= 5
    return "".join(reversed(letras))


def nuevo_id(prefijo: str) -> str:
    return f"{prefijo}_{ulid()}"
