"""PostgreSQL y Redis reales en contenedores (testcontainers), uno por sesion de pruebas.

La base se crea con las migraciones de Alembic, igual que el servicio ``migrar``: asi las pruebas
de integracion tambien prueban las migraciones.
"""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

SERVIDOR = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def url_bd() -> Iterator[str]:
    with PostgresContainer("postgres:17", driver="asyncpg") as pg:
        url = pg.get_connection_url()
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=SERVIDOR,
            env={**os.environ, "KC_BD_URL": url},
            check=True,
        )
        yield url


@pytest.fixture(scope="session")
def url_redis() -> Iterator[str]:
    with RedisContainer("redis:7") as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/0"
