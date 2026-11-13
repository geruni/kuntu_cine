"""T-018: ``apartado`` y ``apartado_asiento`` (E06 §5).

Revision: 0006
Anterior: 0005

Claves foraneas pendientes (E06 §1 regla 7):
- Agrega ``asiento_funcion.apartado_id → apartado(id)`` (de la 0004).
- ``apartado.turno_caja_id → turno_caja(id)`` la agrega la migracion que crea ``turno_caja``.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE apartado (
          id uuid PRIMARY KEY,
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          canal text NOT NULL CHECK (canal IN ('web','taquilla','interno')),
          cuenta_id uuid REFERENCES cuenta(id),
          turno_caja_id uuid,
          estado text NOT NULL DEFAULT 'activo'
            CHECK (estado IN ('activo','convertido','vencido','cancelado','fallido')),
          ambito_fila text NOT NULL,
          version_precios_id uuid NOT NULL REFERENCES version_precios(id),
          creado_en timestamptz NOT NULL,
          vence_en timestamptz NOT NULL,
          cerrado_en timestamptz,
          CHECK (canal <> 'web' OR cuenta_id IS NOT NULL),
          CHECK (canal <> 'taquilla' OR turno_caja_id IS NOT NULL)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX apartado_activo_cuenta_uq ON apartado (funcion_id, cuenta_id) "
        "WHERE estado = 'activo' AND canal = 'web'"
    )
    op.execute(
        "CREATE UNIQUE INDEX apartado_activo_turno_uq ON apartado (funcion_id, turno_caja_id) "
        "WHERE estado = 'activo' AND canal = 'taquilla'"
    )
    op.execute("CREATE INDEX apartado_vence_idx ON apartado (vence_en) WHERE estado = 'activo'")
    op.execute(
        """
        CREATE TABLE apartado_asiento (
          apartado_id uuid NOT NULL REFERENCES apartado(id),
          asiento_id uuid NOT NULL REFERENCES asiento(id),
          precio_adulto_centimos integer NOT NULL CHECK (precio_adulto_centimos > 0),
          precios_por_tipo jsonb NOT NULL,
          detalle_precio jsonb NOT NULL,
          PRIMARY KEY (apartado_id, asiento_id)
        )
        """
    )
    op.execute(
        "ALTER TABLE asiento_funcion ADD CONSTRAINT asiento_funcion_apartado_fk "
        "FOREIGN KEY (apartado_id) REFERENCES apartado(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE asiento_funcion DROP CONSTRAINT asiento_funcion_apartado_fk")
    op.execute("DROP TABLE apartado_asiento, apartado")
