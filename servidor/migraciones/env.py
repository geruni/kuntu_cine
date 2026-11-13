"""Entorno de Alembic: migraciones asincronas contra ``KC_BD_URL``.

Las migraciones se escriben en SQL explicito (``op.execute``) para que coincidan con E06 linea a
linea; no hay metadatos de SQLAlchemy que comparar, asi que no se usa ``--autogenerate``.
"""

import asyncio
import os

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine


def _url() -> str:
    url = os.environ.get("KC_BD_URL")
    if not url:
        raise RuntimeError("Falta KC_BD_URL")
    return url


def _migrar(conexion: object) -> None:
    context.configure(connection=conexion, transaction_per_migration=True)  # type: ignore[arg-type]
    with context.begin_transaction():
        context.run_migrations()


async def _en_linea() -> None:
    motor = create_async_engine(_url())
    async with motor.connect() as conexion:
        await conexion.run_sync(_migrar)
        await conexion.commit()
    await motor.dispose()


if context.is_offline_mode():
    context.configure(url=_url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(_en_linea())
