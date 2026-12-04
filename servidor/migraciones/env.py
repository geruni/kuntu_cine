"""Entorno de Alembic: migraciones asincronas y roles de E06 §1.6.

- ``kuntur_migraciones`` (sin inicio de sesion) es **dueno** de las tablas. Las migraciones corren con
  ``SET ROLE kuntur_migraciones``, asi todo objeto nuevo queda a su nombre.
- ``kuntur_app`` es el usuario de ``api`` y ``worker`` (su URL es ``KC_BD_URL``). No es dueno de
  nada: tiene ``SELECT, INSERT, UPDATE, DELETE`` (solo ``SELECT, INSERT`` en la auditoria).
- ``kuntur_lectura`` (V03 §1) es el de los invariantes y las pruebas "por SQL": solo ``SELECT``
  (migracion 0021) y toda transaccion de solo lectura. Sin contrasena: solo entra por el socket
  local del contenedor ``db`` (``docker compose exec db psql -U kuntur_lectura``).

Antes de migrar se preparan los roles con el superusuario de la imagen de PostgreSQL
(``POSTGRES_USER``, ``POSTGRES_PASSWORD``): se crean si faltan, la contrasena de ``kuntur_app`` se
sincroniza con la de ``KC_BD_URL`` y las tablas que hubiera creado el superusuario pasan a
``kuntur_migraciones``. Sin ``POSTGRES_PASSWORD`` se migra con ``KC_BD_URL`` tal cual: los roles
deben existir ya (por ejemplo, en una base administrada).

Las migraciones se escriben en SQL explicito (``op.execute``) para que coincidan con E06; no se usa
``--autogenerate``.
"""

import asyncio
import os

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import URL, Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from kuntur.plataforma.bd import argumentos_de_motor, url_directa

DUENO = "kuntur_migraciones"
APP = "kuntur_app"
LECTURA = "kuntur_lectura"
TIEMPO_LIMITE_APP = "5s"  # E11 §2.3: statement_timeout del rol kuntur_app


def _url_app() -> URL:
    url = os.environ.get("KC_BD_URL")
    if not url:
        raise RuntimeError("Falta KC_BD_URL")
    return make_url(url)


def _url_admin(app: URL) -> URL | None:
    clave = os.environ.get("POSTGRES_PASSWORD")
    if not clave:
        return None
    # Con Neon, KC_BD_URL es la del agrupador: las migraciones van por el punto de acceso directo
    # (E11 §3). En local no hay "-pooler" y la URL queda igual.
    return url_directa(app).set(username=os.environ.get("POSTGRES_USER", "kuntur"), password=clave)


def _literal(texto: str) -> str:
    # ALTER ROLE ... PASSWORD no admite parametros: se escapa como literal SQL.
    return "'" + texto.replace("'", "''") + "'"


async def _preparar_roles(admin: URL, app: URL) -> None:
    if app.username != APP:
        raise RuntimeError(f"KC_BD_URL debe usar el usuario {APP} (E06 §1.6)")
    url_motor, argumentos = argumentos_de_motor(admin)
    motor = create_async_engine(url_motor, connect_args=argumentos, isolation_level="AUTOCOMMIT")
    async with motor.connect() as c:
        roles = set((await c.execute(text("SELECT rolname FROM pg_roles"))).scalars())
        if DUENO not in roles:
            await c.execute(text(f"CREATE ROLE {DUENO} NOLOGIN"))
        # En una base administrada (Neon) el creador de un rol no puede hacer SET ROLE a el sin
        # pertenecerle: sin esta concesion, la migracion falla con "permission denied to set role".
        await c.execute(text(f"GRANT {DUENO} TO CURRENT_USER"))
        if APP not in roles:
            await c.execute(text(f"CREATE ROLE {APP} LOGIN"))
        await c.execute(
            text(f"ALTER ROLE {APP} WITH LOGIN PASSWORD {_literal(app.password or '')}")
        )
        await c.execute(text(f"ALTER ROLE {APP} SET statement_timeout = '{TIEMPO_LIMITE_APP}'"))
        if LECTURA not in roles:
            await c.execute(text(f"CREATE ROLE {LECTURA} LOGIN"))
        # Aunque alguien le diera un permiso de escritura por error, no podria usarlo.
        await c.execute(text(f"ALTER ROLE {LECTURA} SET default_transaction_read_only = on"))
        base = app.database or "kuntur"
        await c.execute(text(f'GRANT CREATE, CONNECT ON DATABASE "{base}" TO {DUENO}'))
        await c.execute(text(f'GRANT CONNECT ON DATABASE "{base}" TO {APP}'))
        await c.execute(text(f'GRANT CONNECT ON DATABASE "{base}" TO {LECTURA}'))
        await c.execute(text(f"GRANT USAGE, CREATE ON SCHEMA public TO {DUENO}"))
        await c.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP}"))
        await c.execute(text(f"GRANT USAGE ON SCHEMA public TO {LECTURA}"))
        # Tablas creadas antes de que existieran los roles (T-003 migraba como superusuario).
        ajenas = (
            await c.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tableowner <> :dueno"
                ),
                {"dueno": DUENO},
            )
        ).scalars()
        for tabla in list(ajenas):
            await c.execute(text(f'ALTER TABLE public."{tabla}" OWNER TO {DUENO}'))
    await motor.dispose()


def _migrar(conexion: Connection, como_dueno: bool) -> None:
    if como_dueno:
        conexion.execute(text(f"SET ROLE {DUENO}"))
        conexion.commit()  # SET ROLE es de la sesion: sigue vigente en cada migracion
    context.configure(connection=conexion, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


async def _en_linea() -> None:
    app = _url_app()
    admin = _url_admin(app)
    if admin is not None:
        await _preparar_roles(admin, app)
    url_motor, argumentos = argumentos_de_motor(admin or app)
    motor = create_async_engine(url_motor, connect_args=argumentos)
    async with motor.connect() as conexion:
        await conexion.run_sync(_migrar, admin is not None)
        await conexion.commit()
    await motor.dispose()


if context.is_offline_mode():
    context.configure(url=_url_app().render_as_string(hide_password=False), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(_en_linea())
