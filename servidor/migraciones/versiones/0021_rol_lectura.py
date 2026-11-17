"""Privilegios de ``kuntur_lectura`` (V03 §1; duda 91 de la verificadora): solo ``SELECT``.

Revision: 0021
Anterior: 0020

El rol lo crea ``env.py`` con el superusuario, como a ``kuntur_app`` (las migraciones corren como
``kuntur_migraciones``, que no puede crear roles). Si no existe (una base administrada sin
superusuario), esta migracion no hace nada. Compatible hacia atras: solo agrega lecturas.
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

_SI_EXISTE = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kuntur_lectura') THEN
    {}
  END IF;
END
$$
"""


def upgrade() -> None:
    op.execute(
        _SI_EXISTE.format(
            "GRANT SELECT ON ALL TABLES IN SCHEMA public TO kuntur_lectura; "
            "REVOKE ALL ON alembic_version FROM kuntur_lectura; "
            "ALTER DEFAULT PRIVILEGES FOR ROLE kuntur_migraciones IN SCHEMA public "
            "GRANT SELECT ON TABLES TO kuntur_lectura;"
        )
    )


def downgrade() -> None:
    op.execute(
        _SI_EXISTE.format(
            "ALTER DEFAULT PRIVILEGES FOR ROLE kuntur_migraciones IN SCHEMA public "
            "REVOKE SELECT ON TABLES FROM kuntur_lectura; "
            "REVOKE SELECT ON ALL TABLES IN SCHEMA public FROM kuntur_lectura;"
        )
    )
