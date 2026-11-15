"""T-027: ``notificacion`` y ``correo_saliente`` (E06 §11).

Revision: 0012
Anterior: 0011

Solo agrega tablas nuevas: es compatible hacia atras. Sus claves foraneas (``→ cuenta``) apuntan a
una tabla que ya existe: no queda ninguna pendiente de E06 §1 regla 7.
"""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE notificacion (
          id uuid PRIMARY KEY,
          cuenta_id uuid NOT NULL REFERENCES cuenta(id),
          tipo text NOT NULL,
          titulo text NOT NULL,
          cuerpo text NOT NULL,
          datos jsonb NOT NULL DEFAULT '{}',
          clave_idempotencia text NOT NULL UNIQUE,
          leida_en timestamptz,
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX notificacion_cuenta_idx ON notificacion (cuenta_id, creado_en DESC)")
    op.execute(
        """
        CREATE TABLE correo_saliente (
          id uuid PRIMARY KEY,
          cuenta_id uuid REFERENCES cuenta(id),
          destino_cifrado bytea NOT NULL,
          plantilla text NOT NULL,
          datos jsonb NOT NULL,
          clave_idempotencia text NOT NULL UNIQUE,
          estado text NOT NULL DEFAULT 'pendiente'
            CHECK (estado IN ('pendiente','enviado','fallido')),
          intentos integer NOT NULL DEFAULT 0,
          proximo_intento_en timestamptz NOT NULL,
          creado_en timestamptz NOT NULL,
          enviado_en timestamptz
        )
        """
    )
    op.execute(
        "CREATE INDEX correo_pendiente_idx ON correo_saliente (proximo_intento_en) "
        "WHERE estado = 'pendiente'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE correo_saliente, notificacion")
