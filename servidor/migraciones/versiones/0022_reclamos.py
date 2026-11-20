"""T-047: ``reclamo`` (E06 §11), el Libro de Reclamaciones.

Revision: 0022
Anterior: 0021

Compatible hacia atras: una tabla nueva que nadie lee todavia. Las columnas y restricciones son las
de E06 §11. Indices que E06 no trae: ``reclamo_sede_idx`` (``GET /admin/reclamos`` va por sede, el
mas nuevo primero), ``reclamo_cuenta_idx`` (``GET /yo/reclamos``) y ``reclamo_pendiente_idx``
(``vigilar_reclamos`` busca los no respondidos por ``vence_en``). Los privilegios de ``kuntur_app``
y ``kuntur_lectura`` llegan por los ``DEFAULT PRIVILEGES`` de 0002 y 0021.
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE reclamo (
          id uuid PRIMARY KEY,
          numero text NOT NULL UNIQUE,
          codigo_seguimiento_hash bytea NOT NULL,
          cuenta_id uuid REFERENCES cuenta(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          tipo text NOT NULL CHECK (tipo IN ('reclamo','queja')),
          nombre text NOT NULL,
          doc_tipo text NOT NULL,
          doc_cifrado bytea NOT NULL,
          domicilio_cifrado bytea NOT NULL,
          telefono_cifrado bytea,
          correo citext NOT NULL,
          es_menor boolean NOT NULL DEFAULT false,
          apoderado_nombre text,
          bien_tipo text NOT NULL CHECK (bien_tipo IN ('producto','servicio')),
          monto_reclamado_centimos integer,
          descripcion text NOT NULL,
          pedido text NOT NULL,
          compra_id uuid REFERENCES compra(id),
          estado text NOT NULL DEFAULT 'registrado'
            CHECK (estado IN ('registrado','en_atencion','respondido')),
          respuesta text,
          respondido_por uuid REFERENCES cuenta(id),
          registrado_en timestamptz NOT NULL,
          vence_en timestamptz NOT NULL,
          respondido_en timestamptz,
          CHECK (NOT es_menor OR apoderado_nombre IS NOT NULL),
          CHECK (estado <> 'respondido' OR respuesta IS NOT NULL)
        )
        """
    )
    op.execute("CREATE INDEX reclamo_sede_idx ON reclamo (sede_id, registrado_en DESC)")
    op.execute("CREATE INDEX reclamo_cuenta_idx ON reclamo (cuenta_id) WHERE cuenta_id IS NOT NULL")
    op.execute(
        "CREATE INDEX reclamo_pendiente_idx ON reclamo (vence_en) WHERE estado <> 'respondido'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE reclamo")
