"""T-043: ``bloqueo`` y ``alerta_antifraude`` (E06 §11).

Revision: 0020
Anterior: 0019

Compatible hacia atras: dos tablas nuevas que nadie lee todavia. Indices que E06 no trae (duda 279):
``alerta_antifraude_regla_cuenta_idx`` (la deduplicacion busca la alerta previa de la misma regla y
cuenta) y ``alerta_antifraude_estado_idx`` (``GET /admin/alertas-antifraude?estado=``, la mas nueva
primero).
"""

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE bloqueo (
          id uuid PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('acceso','pago')),
          sujeto text NOT NULL,
          motivo text NOT NULL,
          hasta timestamptz NOT NULL,
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX bloqueo_sujeto_idx ON bloqueo (tipo, sujeto, hasta)")
    op.execute(
        """
        CREATE TABLE alerta_antifraude (
          id uuid PRIMARY KEY,
          regla text NOT NULL,
          cuenta_id uuid REFERENCES cuenta(id),
          compra_id uuid REFERENCES compra(id),
          detalle jsonb NOT NULL,
          estado text NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','revisada')),
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX alerta_antifraude_regla_cuenta_idx "
        "ON alerta_antifraude (regla, cuenta_id, creado_en)"
    )
    op.execute(
        "CREATE INDEX alerta_antifraude_estado_idx "
        "ON alerta_antifraude (estado, creado_en DESC, id)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE alerta_antifraude")
    op.execute("DROP TABLE bloqueo")
