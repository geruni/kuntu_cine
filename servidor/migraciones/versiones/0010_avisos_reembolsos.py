"""T-024: ``webhook_pasarela``, ``diferencia_conciliacion``, ``reembolso`` y ``reembolso_entrada``
(E06 §7).

Revision: 0010
Anterior: 0009

Solo agrega tablas nuevas: es compatible hacia atras. ``reembolso`` llega aqui aunque lo envie
``procesar_reembolsos`` (T-025): ``registrar_pago_sin_compra`` (E09 §5.7.1) ya lo crea.

Claves foraneas pendientes (E06 §1 regla 7) que se cierran aqui, porque sus dos tablas ya existen:
``reembolso → diferencia_conciliacion`` y ``reembolso_entrada → entrada``. Se crea primero
``diferencia_conciliacion`` para poder declararla en linea. ``reembolso.oferta_reventa_id`` no
lleva FK en E06 §7.
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE webhook_pasarela (
          id uuid PRIMARY KEY,
          pasarela text NOT NULL,
          evento_id text NOT NULL,
          tipo text NOT NULL,
          cuerpo jsonb NOT NULL,
          recibido_en timestamptz NOT NULL,
          procesado_en timestamptz,
          CONSTRAINT webhook_pasarela_evento_uq UNIQUE (pasarela, evento_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE diferencia_conciliacion (
          id uuid PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('pago_sin_compra','compra_sin_pago','monto_distinto',
                                             'reembolso_sin_registro','reembolso_no_ejecutado')),
          pasarela text NOT NULL,
          referencia_pasarela text,
          compra_id uuid REFERENCES compra(id),
          monto_pasarela_centimos integer,
          monto_sistema_centimos integer,
          estado text NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','resuelta')),
          detectada_en timestamptz NOT NULL,
          resuelta_por uuid REFERENCES cuenta(id),
          resolucion text,
          resuelta_en timestamptz
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX diferencia_abierta_uq ON diferencia_conciliacion "
        "(tipo, pasarela, referencia_pasarela) WHERE estado = 'abierta'"
    )
    op.execute(
        """
        CREATE TABLE reembolso (
          id uuid PRIMARY KEY,
          compra_id uuid REFERENCES compra(id),
          intento_pago_id uuid REFERENCES intento_pago(id),
          pasarela text NOT NULL,
          cargo_referencia text,
          diferencia_conciliacion_id uuid
            CONSTRAINT reembolso_diferencia_fk REFERENCES diferencia_conciliacion(id),
          motivo text NOT NULL CHECK (motivo IN ('falla_post_cobro','cancelacion_cliente',
                                                 'cancelacion_funcion','manual_reclamo',
                                                 'pago_a_vendedor_reventa','pago_sin_compra')),
          monto_centimos integer NOT NULL CHECK (monto_centimos > 0),
          medio text NOT NULL CHECK (medio IN ('yape','tarjeta','efectivo')),
          estado text NOT NULL DEFAULT 'pendiente'
            CHECK (estado IN ('pendiente','en_proceso','completado','pendiente_en_taquilla',
                              'requiere_revision')),
          clave_idempotencia text NOT NULL CONSTRAINT reembolso_clave_uq UNIQUE,
          referencia_pasarela text,
          solicitado_por uuid REFERENCES cuenta(id),
          motivo_texto text,
          oferta_reventa_id uuid,
          intentos integer NOT NULL DEFAULT 0,
          proximo_intento_en timestamptz NOT NULL,
          ultimo_error text,
          creado_en timestamptz NOT NULL,
          completado_en timestamptz,
          CHECK (motivo <> 'manual_reclamo'
                 OR (motivo_texto IS NOT NULL AND solicitado_por IS NOT NULL)),
          CHECK ((motivo = 'pago_sin_compra') = (compra_id IS NULL)),
          CHECK ((compra_id IS NULL) = (intento_pago_id IS NULL)),
          CHECK ((motivo = 'pago_sin_compra') = (diferencia_conciliacion_id IS NOT NULL)),
          CHECK (medio = 'efectivo' OR cargo_referencia IS NOT NULL)
        )
        """
    )
    op.execute(
        "CREATE INDEX reembolso_pendiente_idx ON reembolso (proximo_intento_en) "
        "WHERE estado IN ('pendiente','en_proceso')"
    )
    # No esta en E06, pero la vista de la compra y la suma de INV-07 buscan por compra e intento.
    op.execute("CREATE INDEX reembolso_compra_idx ON reembolso (compra_id)")
    op.execute("CREATE INDEX reembolso_intento_idx ON reembolso (intento_pago_id)")
    op.execute(
        """
        CREATE TABLE reembolso_entrada (
          reembolso_id uuid NOT NULL REFERENCES reembolso(id),
          entrada_id uuid NOT NULL CONSTRAINT reembolso_entrada_entrada_fk REFERENCES entrada(id),
          PRIMARY KEY (reembolso_id, entrada_id)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE reembolso_entrada, reembolso, diferencia_conciliacion, webhook_pasarela")
