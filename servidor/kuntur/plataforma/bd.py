"""PostgreSQL: motor, sesiones y transaccion por peticion (E03 §7.1, §9).

- Nivel ``READ COMMITTED``. Las carreras se resuelven con ``UPDATE ... WHERE estado =``,
  ``SELECT ... FOR UPDATE`` en el orden fijo de bloqueo y restricciones de la base, no con el nivel.
- Una peticion que modifica datos usa **una** transaccion: la abre ``sesion_bd`` y la confirma al
  terminar el manejador, *antes* de enviar la respuesta. Si la confirmacion falla, el cliente recibe
  el error y no un ``200`` de algo que no quedo guardado.
- ``al_confirmar`` registra acciones para despues del ``COMMIT`` (``vivo.publicar``, E03 §7.6).
  Si la transaccion se revierte no se ejecutan.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

import structlog
from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_CLAVE_AL_CONFIRMAR = "kc_al_confirmar"
_registro = structlog.get_logger("kuntur.bd")

AccionPosterior = Callable[[], Awaitable[None]]


class BaseDatos:
    def __init__(self, url: str, *, tamano: int = 10, desborde: int = 5) -> None:
        self.motor: AsyncEngine = create_async_engine(
            url,
            pool_size=tamano,
            max_overflow=desborde,
            pool_pre_ping=True,
            isolation_level="READ COMMITTED",
            # Las sentencias SQL pueden contener datos personales: nunca se registran (E10 §7.3).
            echo=False,
            hide_parameters=True,
        )
        self.fabrica = async_sessionmaker(self.motor, expire_on_commit=False, autoflush=False)

    @asynccontextmanager
    async def transaccion(self) -> AsyncIterator[AsyncSession]:
        """Una transaccion: ``COMMIT`` si el bloque termina bien, ``ROLLBACK`` si lanza."""
        async with self.fabrica() as sesion:
            async with sesion.begin():
                yield sesion
            await _ejecutar_posteriores(sesion)

    async def responde(self) -> bool:
        try:
            async with self.motor.connect() as conexion:
                await conexion.execute(text("SELECT 1"))
            return True
        except Exception:  # cualquier falla de red o de autenticacion significa "no listo"
            return False

    async def cerrar(self) -> None:
        await self.motor.dispose()


def al_confirmar(sesion: AsyncSession, accion: AccionPosterior) -> None:
    """Ejecuta ``accion`` despues del ``COMMIT`` de esta transaccion (y nunca si se revierte)."""
    pendientes: list[AccionPosterior] = sesion.info.setdefault(_CLAVE_AL_CONFIRMAR, [])
    pendientes.append(accion)


async def _ejecutar_posteriores(sesion: AsyncSession) -> None:
    pendientes: list[AccionPosterior] = sesion.info.pop(_CLAVE_AL_CONFIRMAR, [])
    for accion in pendientes:
        try:
            await accion()
        except Exception:
            # Lo posterior al COMMIT es de mejor esfuerzo (avisos en vivo): no deshace la peticion.
            _registro.exception("accion_posterior_fallo")


def _base_de(request: Request) -> BaseDatos:
    base: Any = request.app.state.bd
    assert isinstance(base, BaseDatos)  # noqa: S101  (lo instala principal.crear_app)
    return base


async def _sesion_bd(request: Request) -> AsyncIterator[AsyncSession]:
    async with _base_de(request).transaccion() as sesion:
        yield sesion


# scope="function": la salida de la dependencia (el COMMIT) corre al volver el manejador,
# antes de enviar la respuesta.
SesionBD = Annotated[AsyncSession, Depends(_sesion_bd, scope="function")]
