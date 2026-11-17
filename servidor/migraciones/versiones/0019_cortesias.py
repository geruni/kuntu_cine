"""T-042: ``cortesia`` y ``cortesia_asiento`` (E06 §9), y las FK que quedaron pendientes.

Revision: 0019
Anterior: 0018

Compatible hacia atras: dos tablas nuevas y dos FK sobre columnas que ya existen y que hasta hoy
siempre fueron nulas (``entrada.cortesia_id`` desde 0008 y ``comprobante.cortesia_id`` desde 0011).
Un indice mas que E06 no trae: ``cortesia_estado_idx`` (la lista de ``GET /admin/cortesias`` va
por funcion, pero el cupo cuenta solo las ``emitida`` y ``pendiente_aprobacion``).
"""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE cortesia (
          id uuid PRIMARY KEY,
          solicitante_id uuid NOT NULL REFERENCES cuenta(id),
          motivo text NOT NULL CHECK (length(trim(motivo)) >= 10),
          cantidad integer NOT NULL CHECK (cantidad > 0),
          estado text NOT NULL CHECK (estado IN ('pendiente_aprobacion','emitida','rechazada')),
          destinatario_correo citext,
          creado_en timestamptz NOT NULL,
          emitida_en timestamptz
        )
        """
    )
    op.execute(
        """
        CREATE TABLE cortesia_asiento (
          cortesia_id uuid NOT NULL REFERENCES cortesia(id),
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          asiento_id uuid NOT NULL REFERENCES asiento(id),
          entrada_id uuid REFERENCES entrada(id),
          PRIMARY KEY (cortesia_id, funcion_id, asiento_id)
        )
        """
    )
    op.execute("CREATE INDEX cortesia_asiento_funcion_idx ON cortesia_asiento (funcion_id)")
    op.execute("CREATE INDEX cortesia_estado_idx ON cortesia (estado)")
    op.execute(
        "ALTER TABLE entrada ADD CONSTRAINT entrada_cortesia_id_fkey "
        "FOREIGN KEY (cortesia_id) REFERENCES cortesia(id)"
    )
    op.execute(
        "ALTER TABLE comprobante ADD CONSTRAINT comprobante_cortesia_id_fkey "
        "FOREIGN KEY (cortesia_id) REFERENCES cortesia(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE comprobante DROP CONSTRAINT comprobante_cortesia_id_fkey")
    op.execute("ALTER TABLE entrada DROP CONSTRAINT entrada_cortesia_id_fkey")
    op.execute("DROP TABLE cortesia_asiento")
    op.execute("DROP TABLE cortesia")
