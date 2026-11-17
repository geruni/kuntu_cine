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
from sqlalchemy.engine import make_url
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

SERVIDOR = Path(__file__).resolve().parents[2]


CLAVE_APP = "clave-de-prueba-app"


@pytest.fixture(scope="session")
def _postgres() -> Iterator[tuple[str, str]]:
    """Devuelve (URL del superusuario, URL de ``kuntur_app``) con las migraciones aplicadas."""
    with PostgresContainer("postgres:17", driver="asyncpg") as pg:
        admin = make_url(pg.get_connection_url())
        app = admin.set(username="kuntur_app", password=CLAVE_APP)
        # Igual que el servicio migrar: KC_BD_URL es la de la app y el superusuario prepara roles.
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=SERVIDOR,
            env={
                **os.environ,
                "KC_BD_URL": app.render_as_string(hide_password=False),
                "POSTGRES_USER": str(admin.username),
                "POSTGRES_PASSWORD": str(admin.password),
            },
            check=True,
        )
        yield admin.render_as_string(hide_password=False), app.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def url_bd(_postgres: tuple[str, str]) -> str:
    """Superusuario: para preparar y espiar datos en las pruebas."""
    return _postgres[0]


@pytest.fixture(scope="session")
def url_bd_app(_postgres: tuple[str, str]) -> str:
    """``kuntur_app``: con los privilegios reales de ``api`` y ``worker`` (E06 §1.6)."""
    return _postgres[1]


@pytest.fixture(scope="session")
def url_redis() -> Iterator[str]:
    with RedisContainer("redis:7") as r:
        yield f"redis://{r.get_container_host_ip()}:{r.get_exposed_port(6379)}/0"


@pytest.fixture
def sin_limites_de_peticiones(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quita los limites de peticiones de E09 §13 (por cuenta, por correo, por ruta) para las
    pruebas que disparan rafagas de una cuenta midiendo otra cosa: carreras de 10 o 20 peticiones
    a la vez, la secuencia de un cajero, varios codigos para un correo. R1 a R6 siguen activos.
    Los limites se prueban en ``compras/test_antifraude.py`` y en la aceptacion (T-043)."""
    from kuntur.antifraude.dominio import Decision
    from kuntur.antifraude.limites import Limitador

    async def permitir(*_: object, **__: object) -> Decision:
        return Decision(True)

    monkeypatch.setattr(Limitador, "ventana", permitir)
    monkeypatch.setattr(Limitador, "cubeta", permitir)
