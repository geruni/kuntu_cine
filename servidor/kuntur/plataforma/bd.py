"""PostgreSQL: motor, sesiones y transaccion por peticion (E03 §7.1, §9).

- Nivel ``READ COMMITTED``. Las carreras se resuelven con ``UPDATE ... WHERE estado =``,
  ``SELECT ... FOR UPDATE`` en el orden fijo de bloqueo y restricciones de la base, no con el nivel.
- Una peticion que modifica datos usa **una** transaccion: la abre ``sesion_bd`` y la confirma al
  terminar el manejador, *antes* de enviar la respuesta. Si la confirmacion falla, el cliente recibe
  el error y no un ``200`` de algo que no quedo guardado.
- ``al_confirmar`` registra acciones para despues del ``COMMIT`` (``vivo.publicar``, E03 §7.6).
  Si la transaccion se revierte no se ejecutan.
"""

import ssl
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any
from uuid import uuid4

import structlog
from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

_CLAVE_AL_CONFIRMAR = "kc_al_confirmar"
_registro = structlog.get_logger("kuntur.bd")

AccionPosterior = Callable[[], Awaitable[None]]


# Conexiones de la API por replica (E11 §2.1: ``max_connections`` 100 = 4 procesos x 15 + worker 5 +
# margen). Si una replica corre mas procesos (T-053, experimento de las dudas 393 y 401), se las
# reparten: el total no crece y la base no rechaza conexiones en una rafaga.
CONEXIONES_API_POR_REPLICA = 30


def grupo_por_proceso(procesos: int) -> tuple[int, int]:
    """``(tamano, desborde)`` de cada proceso de la API: 2/3 fijas y el resto de desborde."""
    parte = CONEXIONES_API_POR_REPLICA // max(procesos, 1)
    tamano = max(parte * 2 // 3, 1)
    return tamano, max(parte - tamano, 0)


# Parametros de la URL que son de libpq/psycopg y que asyncpg no entiende: Neon los incluye en las
# cadenas de conexion que entrega.
_PARAMETROS_LIBPQ = ("sslmode", "channel_binding")


def es_agrupador(url: URL) -> bool:
    """Si la URL apunta al punto de acceso con agrupador de Neon (``ep-...-pooler...``).

    El agrupador es PgBouncer en modo transaccion: no admite sentencias preparadas por conexion
    (E11 §3, AV-15).
    """
    return "-pooler" in (url.host or "")


def url_directa(url: URL) -> URL:
    """El punto de acceso directo de Neon (sin ``-pooler``): lo usan las migraciones, que necesitan
    ``SET ROLE`` y bloqueos de sesion que el agrupador no conserva (E11 §3)."""
    return url.set(host=(url.host or "").replace("-pooler", "", 1))


def argumentos_de_motor(url: str | URL) -> tuple[URL, dict[str, Any]]:
    """``(url, connect_args)`` listos para ``create_async_engine``.

    - ``sslmode`` y ``channel_binding`` (estilo libpq) se quitan y, si piden TLS, se pasa un
      contexto que **verifica** el certificado (Neon usa certificados publicos).
    - Con agrupador, se desactiva la cache de sentencias preparadas en ``asyncpg`` y en SQLAlchemy y
      cada sentencia preparada lleva un nombre unico, como pide la documentacion de SQLAlchemy para
      PgBouncer.
    """
    url = make_url(url) if isinstance(url, str) else url
    consulta = dict(url.query)
    modo_ssl = str(consulta.get("sslmode", "disable"))
    for nombre in _PARAMETROS_LIBPQ:
        consulta.pop(nombre, None)
    argumentos: dict[str, Any] = {}
    if modo_ssl not in ("disable", "allow", "prefer"):
        argumentos["ssl"] = ssl.create_default_context()
    if es_agrupador(url):
        consulta["prepared_statement_cache_size"] = "0"
        argumentos["statement_cache_size"] = 0
        argumentos["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid4()}__"
    return url.set(query=consulta), argumentos


class BaseDatos:
    def __init__(self, url: str, *, tamano: int = 10, desborde: int = 5) -> None:
        url_motor, argumentos = argumentos_de_motor(url)
        self.motor: AsyncEngine = create_async_engine(
            url_motor,
            connect_args=argumentos,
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
