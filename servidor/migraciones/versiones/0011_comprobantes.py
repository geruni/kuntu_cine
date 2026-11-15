"""T-026: ``serie_comprobante`` y ``comprobante`` (E06 §9).

Revision: 0011
Anterior: 0010

Solo agrega tablas nuevas: es compatible hacia atras.

Claves foraneas pendientes (E06 §1 regla 7): ``comprobante → compra`` y ``comprobante → reembolso``
se declaran en linea porque sus tablas ya existen. ``comprobante → cortesia`` queda para la
migracion de ``cortesia`` (T-042): la columna existe desde ahora, sin FK.

Las series (``B001``, ``F001``, ``BC01``, ``FC01``) no se siembran aqui: el ``worker`` crea la fila
con su primer numero (``INSERT … ON CONFLICT DO UPDATE``), asi tambien existen despues de que
``POST /api/prueba/reinicio`` vacia la tabla.
"""

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE serie_comprobante (
          serie text PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('boleta','factura','nota_credito')),
          ultimo_numero integer NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE TABLE comprobante (
          id uuid PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('boleta','factura','nota_credito')),
          serie text REFERENCES serie_comprobante(serie),
          numero integer,
          compra_id uuid REFERENCES compra(id),
          cortesia_id uuid,
          reembolso_id uuid REFERENCES reembolso(id),
          comprobante_afectado_id uuid REFERENCES comprobante(id),
          receptor_doc_tipo text,
          receptor_doc_cifrado bytea,
          receptor_nombre text,
          total_centimos integer NOT NULL CHECK (total_centimos >= 0),
          base_imponible_centimos integer NOT NULL,
          igv_centimos integer NOT NULL,
          es_gratuita boolean NOT NULL DEFAULT false,
          detalle jsonb NOT NULL,
          estado text NOT NULL DEFAULT 'pendiente'
            CHECK (estado IN ('pendiente','emitido','rechazado')),
          clave_idempotencia text NOT NULL UNIQUE,
          referencia_proveedor text,
          respuesta_proveedor jsonb,
          intentos integer NOT NULL DEFAULT 0,
          proximo_intento_en timestamptz NOT NULL,
          creado_en timestamptz NOT NULL,
          emitido_en timestamptz,
          UNIQUE (serie, numero),
          CHECK ((tipo = 'nota_credito') = (comprobante_afectado_id IS NOT NULL)),
          CHECK (total_centimos = base_imponible_centimos + igv_centimos)
        )
        """
    )
    op.execute("CREATE INDEX comprobante_compra_idx ON comprobante (compra_id)")
    op.execute(
        "CREATE INDEX comprobante_pendiente_idx ON comprobante (proximo_intento_en) "
        "WHERE estado = 'pendiente'"
    )


def downgrade() -> None:
    op.execute("DROP TABLE comprobante, serie_comprobante")
