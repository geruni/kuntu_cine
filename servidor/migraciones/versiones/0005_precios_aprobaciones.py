"""T-017: precios (E06 §4) y ``solicitud_aprobacion`` (E06 §9).

Revision: 0005
Anterior: 0004

Diferencia con E06 §4 (duda 68): la clave primaria de ``regla_precio`` es ``(version_id, id)`` y no
solo ``id``. E09 §2.6 pide que una copia conserve el ``id`` de cada regla para emparejarlas al
detectar un cambio grande; con ``id`` como clave sola, copiar una version seria imposible.

Indice nuevo, fuera de E06 §5 (duda 69): ``asiento_funcion (asiento_id)``. Sin el, borrar un asiento
(``PUT /admin/salas/{id}/asientos``) revisa la FK de ``asiento_funcion`` recorriendo la tabla entera
por cada fila: con 400 000 filas supera el ``statement_timeout`` (CA-RF-OPE-01-5).

Los cuatro tipos de entrada de E02 §6 se insertan aqui (datos de referencia de todo entorno); la
semilla de pruebas los repone tras cada reinicio.
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

_TIPOS = """
INSERT INTO tipo_entrada
  (codigo, abreviatura, nombre, descuento_pct, requiere_documento, documento_texto, revendible)
VALUES
  ('adulto', 'AD', 'Adulto', 0, false, NULL, true),
  ('nino', 'NI', 'Niño', 30, true, 'DNI o partida que acredite menos de 12 años', false),
  ('adulto_mayor', 'AM', 'Adulto mayor', 30, true, 'DNI que acredite 60 años o más', false),
  ('discapacidad', 'DI', 'Persona con discapacidad', 30, true, 'Carné del CONADIS', false)
"""


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE tipo_entrada (
          codigo text PRIMARY KEY CHECK (codigo ~ '^[a-z][a-z_]{2,19}$'),
          abreviatura text NOT NULL UNIQUE
            CHECK (abreviatura ~ '^[A-Z]{2}$' AND abreviatura <> 'CO'),
          nombre text NOT NULL,
          descuento_pct numeric(5,2) NOT NULL CHECK (descuento_pct >= 0 AND descuento_pct < 100),
          requiere_documento boolean NOT NULL,
          documento_texto text,
          revendible boolean NOT NULL,
          activo boolean NOT NULL DEFAULT true,
          CHECK (descuento_pct = 0 OR (requiere_documento AND documento_texto IS NOT NULL)),
          CHECK (NOT revendible OR codigo = 'adulto'),
          CHECK (codigo <> 'adulto' OR descuento_pct = 0)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE version_precios (
          id uuid PRIMARY KEY,
          numero integer NOT NULL UNIQUE,
          estado text NOT NULL DEFAULT 'borrador'
            CHECK (estado IN ('borrador','pendiente_aprobacion','aprobada','rechazada')),
          tope_descuento_pct numeric(5,2) NOT NULL DEFAULT 50
            CHECK (tope_descuento_pct BETWEEN 0 AND 90),
          vigente_desde timestamptz,
          vigente_hasta timestamptz,
          basada_en_id uuid REFERENCES version_precios(id),
          creado_por uuid NOT NULL REFERENCES cuenta(id),
          aprobado_por uuid REFERENCES cuenta(id),
          nota text NOT NULL DEFAULT '',
          creado_en timestamptz NOT NULL,
          CHECK (estado <> 'aprobada' OR vigente_desde IS NOT NULL),
          CHECK (vigente_hasta IS NULL OR vigente_hasta > vigente_desde)
        )
        """
    )
    # La version vigente se busca entre las aprobadas, por vigente_desde (E06 §4).
    op.execute(
        "CREATE INDEX version_precios_vigencia_idx ON version_precios (vigente_desde DESC) "
        "WHERE estado = 'aprobada'"
    )
    op.execute(
        """
        CREATE TABLE precio_base (
          version_id uuid NOT NULL REFERENCES version_precios(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          formato text NOT NULL CHECK (formato IN ('2D','3D')),
          clase_precio text NOT NULL CHECK (clase_precio IN ('regular','prime')),
          monto_centimos integer NOT NULL CHECK (monto_centimos > 0 AND monto_centimos % 50 = 0),
          piso_centimos integer NOT NULL CHECK (piso_centimos >= 50 AND piso_centimos % 50 = 0),
          techo_centimos integer NOT NULL CHECK (techo_centimos % 50 = 0),
          PRIMARY KEY (version_id, sede_id, formato, clase_precio),
          CHECK (piso_centimos <= monto_centimos AND monto_centimos <= techo_centimos)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE regla_precio (
          id uuid NOT NULL,
          version_id uuid NOT NULL REFERENCES version_precios(id),
          nombre text NOT NULL,
          prioridad integer NOT NULL,
          ajuste_pct numeric(6,2) NOT NULL
            CHECK (ajuste_pct > -100 AND ajuste_pct <= 200 AND ajuste_pct <> 0),
          condiciones jsonb NOT NULL,
          activa boolean NOT NULL DEFAULT true,
          PRIMARY KEY (version_id, id)
        )
        """
    )
    op.execute(_TIPOS)
    op.execute(
        """
        CREATE TABLE solicitud_aprobacion (
          id uuid PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('cambio_precio','cortesia_masiva')),
          referencia_id uuid NOT NULL,
          solicitante_id uuid NOT NULL REFERENCES cuenta(id),
          estado text NOT NULL DEFAULT 'pendiente'
            CHECK (estado IN ('pendiente','aprobada','rechazada','cancelada')),
          resumen jsonb NOT NULL,
          aprobador_id uuid REFERENCES cuenta(id),
          comentario text,
          creado_en timestamptz NOT NULL,
          resuelta_en timestamptz,
          CHECK (aprobador_id IS NULL OR aprobador_id <> solicitante_id),
          UNIQUE (tipo, referencia_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX solicitud_aprobacion_estado_idx ON solicitud_aprobacion (estado, creado_en)"
    )
    op.execute("CREATE INDEX asiento_funcion_asiento_idx ON asiento_funcion (asiento_id)")


def downgrade() -> None:
    op.execute("DROP INDEX asiento_funcion_asiento_idx")
    op.execute("DROP TABLE solicitud_aprobacion")
    op.execute("DROP TABLE regla_precio, precio_base, version_precios, tipo_entrada")
