"""Llaves publicas en memoria para la validacion en linea (T-032, duda 54; E09 §9.2)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from kuntur.entradas import dominio as qr
from kuntur.entradas import fachada as entradas
from kuntur.ingreso import servicio


class BaseFalsa:
    @asynccontextmanager
    async def transaccion(self) -> AsyncIterator[None]:
        yield None


def _publica(privada: Ed25519PrivateKey) -> bytes:
    return privada.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


@pytest.fixture
def lecturas(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    estado: dict[str, Any] = {"n": 0, "llaves": {}}

    async def leer(_s: Any) -> dict[str, bytes]:
        estado["n"] += 1
        return dict(estado["llaves"])

    monkeypatch.setattr(entradas, "llaves_para_verificar", leer)
    monkeypatch.setattr(servicio, "llaves", servicio.CacheLlaves(vigencia=300, reintento=5))
    return estado


async def test_no_relee_la_base_en_cada_validacion(lecturas: dict[str, Any]) -> None:
    lecturas["llaves"] = {"k1": b"x" * 32}
    for _ in range(50):
        await servicio.llaves.obtener(BaseFalsa(), "k1")  # type: ignore[arg-type]
    assert lecturas["n"] == 1


async def test_un_kid_inventado_no_obliga_a_leer_cada_vez(lecturas: dict[str, Any]) -> None:
    await servicio.llaves.obtener(BaseFalsa(), "k1")  # type: ignore[arg-type]
    for i in range(20):
        await servicio.llaves.obtener(BaseFalsa(), f"falso{i}")  # type: ignore[arg-type]
    assert lecturas["n"] == 1


async def test_llave_recreada_verifica_tras_recargar(
    lecturas: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    vieja, nueva = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    lecturas["llaves"] = {"k1": _publica(vieja)}
    await servicio.llaves.obtener(BaseFalsa(), "k1")  # type: ignore[arg-type]
    # El reinicio de pruebas (o una rotacion) deja otra llave con el mismo kid.
    lecturas["llaves"] = {"k1": _publica(nueva)}
    carga = qr.CargaQR(e=uuid4(), f=uuid4(), s="LOL", l=5, a="A-1", t="AD", d=0, i=1, m=1)
    token = qr.firmar(carga, "k1", nueva.sign)
    monkeypatch.setattr(servicio.llaves, "_cargada", servicio.llaves._cargada - 10)
    assert (await servicio._verificar(BaseFalsa(), token)).a == "A-1"  # type: ignore[arg-type]
    assert lecturas["n"] == 2
    # Una firma falsa recarga como mucho una vez cada 5 s.
    falso = qr.firmar(carga, "k1", Ed25519PrivateKey.generate().sign)
    for _ in range(5):
        with pytest.raises(qr.TokenInvalido) as exc:
            await servicio._verificar(BaseFalsa(), falso)  # type: ignore[arg-type]
        assert exc.value.motivo == "FIRMA_INVALIDA"
    assert lecturas["n"] == 2
