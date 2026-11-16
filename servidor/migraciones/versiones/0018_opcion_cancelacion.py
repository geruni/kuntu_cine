"""T-041: ``opcion_cancelacion`` (E06 §7), unica por compra y funcion, con su indice de vencidas.

Revision: 0018
Anterior: 0017

Solo agrega una tabla y sus indices: es compatible hacia atras. ``UNIQUE (compra_id, funcion_id)``
es lo que hace idempotente la cancelacion masiva (CB-61): si el proceso muere a la mitad y el evento
``funcion.cancelada`` se vuelve a entregar, una compra ya tratada no recibe otra opcion.

Un indice mas, que E06 no trae: ``opcion_funcion_idx`` sobre ``funcion_id`` (la cancelacion
reanudada busca las opciones ya creadas de la funcion). ``GET /yo/opciones-cancelacion`` busca por
compra: le sirve la unicidad, que empieza por ``compra_id``.
"""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE opcion_cancelacion (
          id uuid PRIMARY KEY,
          compra_id uuid NOT NULL REFERENCES compra(id),
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          funcion_sugerida_id uuid REFERENCES funcion(id),
          estado text NOT NULL DEFAULT 'pendiente'
            CHECK (estado IN ('pendiente','reembolso_elegido','cambio_elegido',
                              'reembolso_automatico')),
          monto_centimos integer NOT NULL,
          entradas uuid[] NOT NULL,
          funcion_destino_id uuid REFERENCES funcion(id),
          vence_en timestamptz NOT NULL,
          resuelta_en timestamptz,
          UNIQUE (compra_id, funcion_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX opcion_cancelacion_vence_idx ON opcion_cancelacion (vence_en) "
        "WHERE estado = 'pendiente'"
    )
    op.execute("CREATE INDEX opcion_funcion_idx ON opcion_cancelacion (funcion_id)")


def downgrade() -> None:
    op.execute("DROP TABLE opcion_cancelacion")
