"""T-022: ``llave_firma`` y ``entrada`` (E06 §8).

Revision: 0008
Anterior: 0007

Solo agrega tablas y una restriccion sobre una columna que hoy siempre es nula: es compatible
hacia atras.

Claves foraneas pendientes (E06 §1 regla 7):
- Agrega ``asiento_funcion.entrada_id → entrada(id)`` (de la 0004), diferible como pide E06 §8.
- ``entrada.compra_id → compra(id)`` y ``entrada.compra_item_id → compra_item(id)`` las agrega la
  migracion que crea ``compra`` (T-023); ``entrada.cortesia_id → cortesia(id)``, la de
  ``cortesia`` (T-042).
"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE llave_firma (
          kid text PRIMARY KEY,
          algoritmo text NOT NULL DEFAULT 'Ed25519',
          clave_publica bytea NOT NULL,
          clave_privada_cifrada bytea,
          estado text NOT NULL CHECK (estado IN ('activa','solo_verificacion','retirada')),
          creada_en timestamptz NOT NULL
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX llave_firma_activa_uq ON llave_firma ((true)) WHERE estado = 'activa'"
    )
    op.execute(
        """
        CREATE TABLE entrada (
          id uuid PRIMARY KEY,
          compra_id uuid,
          compra_item_id uuid,
          cortesia_id uuid,
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          asiento_id uuid NOT NULL REFERENCES asiento(id),
          asiento_etiqueta text NOT NULL,
          cuenta_id uuid REFERENCES cuenta(id),
          tipo_entrada text NOT NULL REFERENCES tipo_entrada(codigo),
          es_cortesia boolean NOT NULL DEFAULT false,
          precio_centimos integer NOT NULL,
          estado text NOT NULL DEFAULT 'vigente'
            CHECK (estado IN ('vigente','en_reventa','usada','anulada','vencida')),
          requiere_documento boolean NOT NULL,
          entrada_origen_id uuid REFERENCES entrada(id),
          motivo_anulacion text,
          fuera boolean NOT NULL DEFAULT false,
          kid text NOT NULL REFERENCES llave_firma(kid),
          emitida_en timestamptz NOT NULL,
          usada_en timestamptz,
          anulada_en timestamptz,
          CHECK (es_cortesia = (cortesia_id IS NOT NULL)),
          CHECK ((es_cortesia AND precio_centimos = 0) OR (NOT es_cortesia AND precio_centimos > 0))
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX entrada_viva_uq ON entrada (funcion_id, asiento_id) "
        "WHERE estado IN ('vigente','en_reventa','usada')"
    )
    op.execute("CREATE INDEX entrada_cuenta_idx ON entrada (cuenta_id, funcion_id)")
    op.execute("CREATE INDEX entrada_compra_idx ON entrada (compra_id)")
    op.execute("CREATE INDEX entrada_funcion_idx ON entrada (funcion_id)")
    op.execute(
        "ALTER TABLE asiento_funcion ADD CONSTRAINT asiento_funcion_entrada_fk "
        "FOREIGN KEY (entrada_id) REFERENCES entrada(id) DEFERRABLE INITIALLY DEFERRED"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE asiento_funcion DROP CONSTRAINT asiento_funcion_entrada_fk")
    op.execute("DROP TABLE entrada, llave_firma")
