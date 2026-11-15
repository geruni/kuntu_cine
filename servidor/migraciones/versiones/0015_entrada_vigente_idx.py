"""Duda 153: indice parcial para ``vencer_entradas``.

Revision: 0015
Anterior: 0014

Solo agrega un indice: es compatible hacia atras. ``vencer_entradas`` busca cada 5 min las
funciones con entradas ``vigente``; sin el indice recorre toda ``entrada``.
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS entrada_vigente_idx ON entrada (funcion_id) "
        "WHERE estado = 'vigente'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS entrada_vigente_idx")
