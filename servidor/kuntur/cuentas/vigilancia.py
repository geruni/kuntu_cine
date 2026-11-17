"""Lo que ``cuentas`` (N1) pide a ``antifraude`` (N2) sin importarlo (E03 §7.3; T-043).

``principal`` registra la implementacion al arrancar (``registrar_vigilancia``). Sin registro (caja
blanca de cuentas) nada se limita ni se bloquea.

- ``limitar(sesion, alcance, sujeto)``: ``LIMITE_DE_PETICIONES`` si se paso un limite de E09 §13
  (``cuenta`` en las rutas que modifican; ``codigo_correo`` y ``codigo_origen`` en
  ``POST /autenticacion/codigos``).
- ``acceso_bloqueado(sesion, correo, ahora)``: R1 vigente para ese correo.
- ``acceso_fallido(correo)``: un codigo, contrasena o TOTP incorrecto (R1). Abre su propia
  transaccion: la de la peticion se revierte con ``CODIGO_INVALIDO``.
"""

from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession


class Vigilancia(Protocol):
    async def limitar(self, sesion: AsyncSession | None, alcance: str, sujeto: str) -> None: ...

    async def acceso_bloqueado(
        self, sesion: AsyncSession, correo: str, ahora: datetime
    ) -> bool: ...

    async def acceso_fallido(self, correo: str) -> None: ...


class _SinVigilancia:
    async def limitar(self, sesion: AsyncSession | None, alcance: str, sujeto: str) -> None:
        return None

    async def acceso_bloqueado(self, sesion: AsyncSession, correo: str, ahora: datetime) -> bool:
        return False

    async def acceso_fallido(self, correo: str) -> None:
        return None


_vigilancia: Vigilancia = _SinVigilancia()


def registrar_vigilancia(vigilancia: Vigilancia | None) -> None:
    global _vigilancia
    _vigilancia = vigilancia if vigilancia is not None else _SinVigilancia()


def vigilancia() -> Vigilancia:
    return _vigilancia
