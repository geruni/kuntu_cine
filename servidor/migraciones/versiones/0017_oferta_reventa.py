"""T-040: ``oferta_reventa`` (E06 §9) con ``oferta_publicada_uq`` y ``oferta_funcion_idx``.

Revision: 0017
Anterior: 0016

Solo agrega una tabla y sus indices: es compatible hacia atras. ``compra.oferta_reventa_id`` y
``reembolso.oferta_reventa_id`` siguen sin FK, como en E06 §7.

Un indice mas, que E06 no trae: ``oferta_reserva_idx`` sobre ``reserva_compra_id``. El finalizador
y la expiracion de la compra buscan la oferta por la compra que la reservo; sin el indice seria un
recorrido completo de la tabla por cada compra de reventa.
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE oferta_reventa (
          id uuid PRIMARY KEY,
          entrada_id uuid NOT NULL REFERENCES entrada(id),
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          vendedor_cuenta_id uuid NOT NULL REFERENCES cuenta(id),
          precio_centimos integer NOT NULL
            CHECK (precio_centimos > 0 AND precio_centimos % 50 = 0),
          comision_centimos integer NOT NULL CHECK (comision_centimos >= 0),
          neto_centimos integer NOT NULL CHECK (neto_centimos > 0),
          estado text NOT NULL DEFAULT 'publicada'
            CHECK (estado IN ('publicada','vendida','retirada','expirada')),
          reserva_compra_id uuid REFERENCES compra(id),
          reserva_vence_en timestamptz,
          compra_id uuid REFERENCES compra(id),
          entrada_nueva_id uuid REFERENCES entrada(id),
          motivo_cierre text,
          publicada_en timestamptz NOT NULL,
          cerrada_en timestamptz,
          CHECK (neto_centimos = precio_centimos - comision_centimos)
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX oferta_publicada_uq ON oferta_reventa (entrada_id) "
        "WHERE estado = 'publicada'"
    )
    op.execute(
        "CREATE INDEX oferta_funcion_idx ON oferta_reventa (funcion_id) WHERE estado = 'publicada'"
    )
    op.execute(
        "CREATE INDEX oferta_reserva_idx ON oferta_reventa (reserva_compra_id) "
        "WHERE reserva_compra_id IS NOT NULL"
    )
    op.execute(
        "CREATE INDEX oferta_vendedor_idx ON oferta_reventa (vendedor_cuenta_id, publicada_en DESC)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE oferta_reventa")
