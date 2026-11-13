"""T-003: extensiones de E06 §1 y tablas de plataforma (outbox_evento, ejecucion_trabajo).

Revision: 0001
Anterior: ninguna
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # E06 §1. Las usan tablas de tareas posteriores; se crean una vez, aqui.
    for extension in ("pg_trgm", "unaccent", "btree_gist", "citext"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {extension}")

    # E06 §11
    op.execute(
        """
        CREATE TABLE outbox_evento (
          id uuid PRIMARY KEY,
          tipo text NOT NULL,
          agregado_id text NOT NULL,
          datos jsonb NOT NULL,
          traza_id text,
          creado_en timestamptz NOT NULL,
          disponible_en timestamptz NOT NULL,
          intentos integer NOT NULL DEFAULT 0,
          ultimo_error text,
          procesado_en timestamptz
        )
        """
    )
    op.execute(
        "CREATE INDEX outbox_pendiente_idx ON outbox_evento (disponible_en) "
        "WHERE procesado_en IS NULL"
    )
    op.execute(
        """
        CREATE TABLE ejecucion_trabajo (
          nombre text PRIMARY KEY,
          ultima_ejecucion_en timestamptz NOT NULL,
          ultimo_resultado text NOT NULL CHECK (ultimo_resultado IN ('ok','error')),
          actualizado_en timestamptz NOT NULL
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE ejecucion_trabajo")
    op.execute("DROP TABLE outbox_evento")
