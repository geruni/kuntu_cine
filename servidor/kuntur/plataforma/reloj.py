"""Reloj de negocio (E03 §7.4).

``Reloj.ahora()`` es la unica fuente de "ahora" para la logica de negocio; el valor se pasa a SQL
como ``:ahora``. En ``local`` y ``prueba`` suma el desfase de ``kc:prueba:reloj_desfase_seg``, que
comparten todos los procesos ``api`` y el ``worker``.

``ahora()`` es sincrono para poder usarse en el dominio; el desfase se refresca con
``await sincronizar()`` al inicio de cada peticion (middleware) y de cada ciclo del ``worker``.
Asi una prueba que mueve el reloj ve el cambio en la siguiente peticion, sin importar la replica.
"""

from collections.abc import Awaitable
from datetime import UTC, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

CLAVE_DESFASE = "kc:prueba:reloj_desfase_seg"  # E02 §13


class LectorDesfase(Protocol):
    def get(self, name: str, /) -> Awaitable[bytes | str | None]: ...


class Reloj:
    def __init__(self, *, con_desfase: bool, lector: LectorDesfase | None = None) -> None:
        self._con_desfase = con_desfase
        self._lector = lector
        self._desfase = 0

    @property
    def desfase_seg(self) -> int:
        return self._desfase

    def ahora(self) -> datetime:
        """Momento actual en UTC, con zona."""
        real = datetime.now(UTC)
        return real + timedelta(seconds=self._desfase) if self._desfase else real

    async def sincronizar(self) -> None:
        """Lee el desfase compartido. Fuera de ``local``/``prueba`` no hace nada."""
        if not self._con_desfase or self._lector is None:
            return
        valor = await self._lector.get(CLAVE_DESFASE)
        if valor is None:
            self._desfase = 0
            return
        texto = valor.decode() if isinstance(valor, bytes) else valor
        self._desfase = int(texto)

    def fijar_desfase_local(self, segundos: int) -> None:
        """Solo para pruebas de caja blanca: fija el desfase sin pasar por Redis."""
        if not self._con_desfase:
            raise RuntimeError("el reloj de este entorno no admite desfase")
        self._desfase = segundos


ZONA_LIMA = ZoneInfo("America/Lima")


def en_lima(momento: datetime) -> str:
    """E07 §1: las fechas se responden en ISO 8601 con la zona de Lima (``-05:00``)."""
    return momento.astimezone(ZONA_LIMA).isoformat()
