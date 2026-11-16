"""T-037: ``preventa`` (E06 §6), ``preventa_viva_uq`` y la FK ``funcion.preventa_id`` que dejo
pendiente la 0004.

Revision: 0016
Anterior: 0015

Agrega una tabla, su indice y una FK sobre una columna que hasta hoy siempre es nula: es
compatible hacia atras.
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE preventa (
          id uuid PRIMARY KEY,
          pelicula_id uuid NOT NULL REFERENCES pelicula(id),
          nombre text NOT NULL,
          inicia_en timestamptz NOT NULL,
          ritmo_admision_por_min integer NOT NULL
            CHECK (ritmo_admision_por_min BETWEEN 1 AND 5000),
          max_activos integer NOT NULL DEFAULT 2000 CHECK (max_activos BETWEEN 1 AND 2000),
          max_asientos_por_compra integer NOT NULL CHECK (max_asientos_por_compra BETWEEN 1 AND 10),
          max_asientos_por_cuenta integer NOT NULL CHECK (max_asientos_por_cuenta >= 1),
          estado text NOT NULL DEFAULT 'programada'
            CHECK (estado IN ('programada','abierta','agotada','cerrada')),
          creado_por uuid NOT NULL REFERENCES cuenta(id),
          creado_en timestamptz NOT NULL,
          cerrada_en timestamptz
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX preventa_viva_uq ON preventa (pelicula_id) "
        "WHERE estado IN ('programada','abierta')"
    )
    op.execute(
        "ALTER TABLE funcion ADD CONSTRAINT funcion_preventa_fk "
        "FOREIGN KEY (preventa_id) REFERENCES preventa(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE funcion DROP CONSTRAINT IF EXISTS funcion_preventa_fk")
    op.execute("DROP TABLE preventa")
