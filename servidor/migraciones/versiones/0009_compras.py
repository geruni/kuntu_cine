"""T-023: ``compra`` y ``compra_item`` (E06 §7).

Revision: 0009
Anterior: 0008

Solo agrega tablas y claves foraneas sobre columnas que hasta hoy siempre son nulas o no tienen
filas que las incumplan: es compatible hacia atras.

Claves foraneas pendientes (E06 §1 regla 7):
- Agrega ``intento_pago.compra_id → compra(id)`` (duda 85) y ``entrada.compra_id → compra(id)``,
  ``entrada.compra_item_id → compra_item(id)`` (duda 96).
- ``compra.turno_caja_id → turno_caja(id)`` la agrega la migracion que crea ``turno_caja``.
- ``compra.oferta_reventa_id`` no lleva FK en E06 §7.
"""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE compra (
          id uuid PRIMARY KEY,
          codigo text NOT NULL UNIQUE,
          canal text NOT NULL CHECK (canal IN ('web','taquilla')),
          origen text NOT NULL DEFAULT 'venta'
            CHECK (origen IN ('venta','reventa','regularizacion')),
          cuenta_id uuid REFERENCES cuenta(id),
          turno_caja_id uuid,
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          apartado_id uuid UNIQUE REFERENCES apartado(id),
          oferta_reventa_id uuid,
          entrada_regularizada_id uuid REFERENCES entrada(id),
          estado text NOT NULL DEFAULT 'iniciada'
            CHECK (estado IN ('iniciada','cobrada','completada','fallida','expirada',
                              'reembolsando','reembolsada')),
          total_centimos integer NOT NULL CHECK (total_centimos > 0),
          comprobante_tipo text NOT NULL CHECK (comprobante_tipo IN ('boleta','factura')),
          receptor_doc_tipo text CHECK (receptor_doc_tipo IN ('dni','ruc')),
          receptor_doc_cifrado bytea,
          receptor_nombre text,
          correo_entrega citext,
          vence_en timestamptz NOT NULL,
          rechazos integer NOT NULL DEFAULT 0,
          motivo_fin text,
          creado_en timestamptz NOT NULL,
          cobrada_en timestamptz,
          completada_en timestamptz,
          finalizada_en timestamptz,
          CHECK ((canal = 'web') = (cuenta_id IS NOT NULL)),
          CHECK ((canal = 'taquilla') = (turno_caja_id IS NOT NULL)),
          CHECK ((origen = 'venta') = (apartado_id IS NOT NULL)),
          CHECK ((origen = 'reventa') = (oferta_reventa_id IS NOT NULL)),
          CHECK ((origen = 'regularizacion') = (entrada_regularizada_id IS NOT NULL)),
          CHECK (origen <> 'regularizacion' OR canal = 'taquilla'),
          CHECK (comprobante_tipo <> 'factura' OR receptor_doc_tipo = 'ruc')
        )
        """
    )
    op.execute("CREATE INDEX compra_cuenta_idx ON compra (cuenta_id, creado_en DESC)")
    op.execute("CREATE INDEX compra_funcion_idx ON compra (funcion_id) WHERE estado = 'completada'")
    op.execute(
        "CREATE INDEX compra_pendiente_idx ON compra (estado, creado_en) "
        "WHERE estado IN ('iniciada','cobrada','reembolsando')"
    )
    op.execute(
        """
        CREATE TABLE compra_item (
          id uuid PRIMARY KEY,
          compra_id uuid NOT NULL REFERENCES compra(id),
          asiento_id uuid NOT NULL REFERENCES asiento(id),
          tipo_entrada text NOT NULL REFERENCES tipo_entrada(codigo),
          precio_centimos integer NOT NULL
            CHECK (precio_centimos > 0 AND precio_centimos % 50 = 0),
          precio_adulto_centimos integer NOT NULL,
          detalle_precio jsonb NOT NULL,
          UNIQUE (compra_id, asiento_id)
        )
        """
    )
    op.execute(
        "ALTER TABLE intento_pago ADD CONSTRAINT intento_pago_compra_fk "
        "FOREIGN KEY (compra_id) REFERENCES compra(id)"
    )
    op.execute(
        "ALTER TABLE entrada ADD CONSTRAINT entrada_compra_fk "
        "FOREIGN KEY (compra_id) REFERENCES compra(id)"
    )
    op.execute(
        "ALTER TABLE entrada ADD CONSTRAINT entrada_compra_item_fk "
        "FOREIGN KEY (compra_item_id) REFERENCES compra_item(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE entrada DROP CONSTRAINT entrada_compra_item_fk")
    op.execute("ALTER TABLE entrada DROP CONSTRAINT entrada_compra_fk")
    op.execute("ALTER TABLE intento_pago DROP CONSTRAINT intento_pago_compra_fk")
    op.execute("DROP TABLE compra_item, compra")
