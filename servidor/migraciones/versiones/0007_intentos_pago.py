"""T-021: ``intento_pago`` (E06 §7).

Revision: 0007
Anterior: 0006

Solo agrega una tabla: es compatible hacia atras.

Claves foraneas pendientes (E06 §1 regla 7):
- ``intento_pago.compra_id → compra(id)`` la agrega la migracion que crea ``compra`` (T-023).
"""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE intento_pago (
          id uuid PRIMARY KEY,
          compra_id uuid NOT NULL,
          clave_idempotencia uuid NOT NULL,
          huella_peticion bytea NOT NULL,
          medio text NOT NULL CHECK (medio IN ('yape','tarjeta','efectivo')),
          pasarela text NOT NULL CHECK (pasarela IN ('simulada','mercadopago','caja')),
          estado text NOT NULL CHECK (estado IN ('en_proceso','aprobado','rechazado')),
          monto_centimos integer NOT NULL CHECK (monto_centimos > 0),
          referencia_pasarela text,
          motivo_rechazo text,
          reintentable boolean,
          resuelto_por text CHECK (resuelto_por IN ('respuesta','aviso','conciliacion','caja')),
          creado_en timestamptz NOT NULL,
          resuelto_en timestamptz,
          CONSTRAINT intento_pago_compra_clave_uq UNIQUE (compra_id, clave_idempotencia)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX intento_pago_en_proceso_uq ON intento_pago (compra_id) "
        "WHERE estado = 'en_proceso'"
    )
    op.execute(
        "CREATE UNIQUE INDEX intento_pago_aprobado_uq ON intento_pago (compra_id) "
        "WHERE estado = 'aprobado'"
    )
    op.execute(
        "CREATE UNIQUE INDEX intento_pago_referencia_uq ON intento_pago "
        "(pasarela, referencia_pasarela) WHERE referencia_pasarela IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX intento_pago_pendiente_idx ON intento_pago (creado_en) "
        "WHERE estado = 'en_proceso'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE intento_pago")
