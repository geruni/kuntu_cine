"""T-030: ``turno_caja`` y ``movimiento_caja`` (E06 §9).

Revision: 0013
Anterior: 0012

Solo agrega tablas y claves foraneas sobre columnas que hasta hoy siempre son nulas (no habia
turnos, asi que ningun apartado ni compra de taquilla): es compatible hacia atras.

Claves foraneas pendientes (E06 §1 regla 7):
- Agrega ``apartado.turno_caja_id → turno_caja(id)`` (de la 0006) y
  ``compra.turno_caja_id → turno_caja(id)`` (de la 0009).
"""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE turno_caja (
          id uuid PRIMARY KEY,
          cajero_id uuid NOT NULL REFERENCES cuenta(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          estado text NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto','cerrado')),
          fondo_inicial_centimos integer NOT NULL CHECK (fondo_inicial_centimos >= 0),
          efectivo_esperado_centimos integer,
          efectivo_contado_centimos integer,
          diferencia_centimos integer,
          motivo_diferencia text,
          abierto_en timestamptz NOT NULL,
          cerrado_en timestamptz,
          CHECK (estado = 'abierto'
                 OR (efectivo_contado_centimos IS NOT NULL AND diferencia_centimos IS NOT NULL)),
          CHECK (COALESCE(diferencia_centimos, 0) = 0 OR motivo_diferencia IS NOT NULL)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX turno_caja_abierto_uq ON turno_caja (cajero_id) "
        "WHERE estado = 'abierto'"
    )
    op.execute(
        """
        CREATE TABLE movimiento_caja (
          id uuid PRIMARY KEY,
          turno_caja_id uuid NOT NULL REFERENCES turno_caja(id),
          tipo text NOT NULL CHECK (tipo IN ('venta','reembolso','diferencia_tarifa')),
          medio text NOT NULL CHECK (medio IN ('efectivo','yape','tarjeta')),
          monto_centimos integer NOT NULL,
          compra_id uuid REFERENCES compra(id),
          reembolso_id uuid REFERENCES reembolso(id),
          entrada_id uuid REFERENCES entrada(id),
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX movimiento_caja_turno_idx ON movimiento_caja (turno_caja_id)")
    op.execute(
        "ALTER TABLE apartado ADD CONSTRAINT apartado_turno_caja_fk "
        "FOREIGN KEY (turno_caja_id) REFERENCES turno_caja(id)"
    )
    op.execute(
        "ALTER TABLE compra ADD CONSTRAINT compra_turno_caja_fk "
        "FOREIGN KEY (turno_caja_id) REFERENCES turno_caja(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE compra DROP CONSTRAINT compra_turno_caja_fk")
    op.execute("ALTER TABLE apartado DROP CONSTRAINT apartado_turno_caja_fk")
    op.execute("DROP TABLE movimiento_caja, turno_caja")
