"""T-032: ``dispositivo`` y ``validacion`` (E06 §8). ``aforo_funcion`` ya existe (0004).

Revision: 0014
Anterior: 0013

Solo agrega tablas: es compatible hacia atras.
"""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE dispositivo (
          id uuid PRIMARY KEY,
          sede_id uuid NOT NULL REFERENCES sede(id),
          nombre text NOT NULL,
          registrado_por uuid NOT NULL REFERENCES cuenta(id),
          ultimo_latido_en timestamptz,
          ultima_sincronizacion_en timestamptz,
          pendientes_reportados integer NOT NULL DEFAULT 0,
          funciones_activas uuid[] NOT NULL DEFAULT '{}',
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE validacion (
          id uuid PRIMARY KEY,
          entrada_id uuid REFERENCES entrada(id),
          funcion_id uuid REFERENCES funcion(id),
          dispositivo_id uuid NOT NULL REFERENCES dispositivo(id),
          personal_id uuid NOT NULL REFERENCES cuenta(id),
          tipo text NOT NULL CHECK (tipo IN ('ingreso','salida','reingreso')),
          modo text NOT NULL CHECK (modo IN ('en_linea','sin_conexion')),
          resultado text NOT NULL CHECK (resultado IN ('aceptada','rechazada')),
          motivo_rechazo text,
          conflicto text NOT NULL DEFAULT 'ninguno'
            CHECK (conflicto IN ('ninguno','duplicada','entrada_no_vigente')),
          conflicto_con_id uuid REFERENCES validacion(id),
          ocurrida_en timestamptz NOT NULL,
          hlc text NOT NULL,
          recibida_en timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX validacion_entrada_idx ON validacion (entrada_id)")
    op.execute("CREATE INDEX validacion_funcion_idx ON validacion (funcion_id, recibida_en)")


def downgrade() -> None:
    op.execute("DROP TABLE validacion, dispositivo")
