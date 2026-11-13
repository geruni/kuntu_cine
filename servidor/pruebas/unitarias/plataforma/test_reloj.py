"""Reloj con desfase de prueba (E03 §7.4)."""

from datetime import UTC, datetime, timedelta

import pytest

from kuntur.plataforma.reloj import CLAVE_DESFASE, Reloj


class LectorFalso:
    def __init__(self) -> None:
        self.valores: dict[str, bytes] = {}

    async def get(self, name: str, /) -> bytes | None:
        return self.valores.get(name)


async def test_sin_desfase_es_la_hora_real_en_utc() -> None:
    reloj = Reloj(con_desfase=True, lector=LectorFalso())
    await reloj.sincronizar()
    ahora = reloj.ahora()
    assert ahora.tzinfo is UTC
    assert abs(ahora - datetime.now(UTC)) < timedelta(seconds=1)


async def test_desfase_compartido_se_suma() -> None:
    lector = LectorFalso()
    reloj = Reloj(con_desfase=True, lector=lector)
    lector.valores[CLAVE_DESFASE] = b"3600"
    await reloj.sincronizar()
    assert reloj.desfase_seg == 3600
    diferencia = reloj.ahora() - datetime.now(UTC)
    assert timedelta(seconds=3599) < diferencia < timedelta(seconds=3601)
    del lector.valores[CLAVE_DESFASE]
    await reloj.sincronizar()
    assert reloj.desfase_seg == 0


async def test_en_demo_se_ignora_el_desfase() -> None:
    lector = LectorFalso()
    lector.valores[CLAVE_DESFASE] = b"3600"
    reloj = Reloj(con_desfase=False, lector=lector)
    await reloj.sincronizar()
    assert reloj.desfase_seg == 0
    with pytest.raises(RuntimeError):
        reloj.fijar_desfase_local(10)
