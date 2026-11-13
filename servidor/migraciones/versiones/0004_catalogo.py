"""T-011: catalogo (E06 §3), ``asiento_funcion`` (E06 §5) y ``aforo_funcion`` (E06 §8).

Revision: 0004
Anterior: 0003

Claves foraneas pendientes (E06 §1 regla 7):
- Agrega ``personal.sede_id → sede(id)`` (de la 0003).
- ``funcion.preventa_id → preventa(id)`` la agrega la migracion que crea ``preventa`` (T-037).
- ``asiento_funcion.apartado_id → apartado(id)`` la agrega la de ``apartado`` (T-018) y
  ``asiento_funcion.entrada_id → entrada(id)``, la de ``entrada``.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE sede (
          id uuid PRIMARY KEY,
          codigo text NOT NULL UNIQUE,
          nombre text NOT NULL,
          ciudad text NOT NULL,
          zona_precio text NOT NULL CHECK (zona_precio IN ('lima','provincia')),
          direccion text NOT NULL,
          activa boolean NOT NULL DEFAULT true
        )
        """
    )
    op.execute(
        """
        CREATE TABLE sala (
          id uuid PRIMARY KEY,
          sede_id uuid NOT NULL REFERENCES sede(id),
          numero integer NOT NULL,
          tipo text NOT NULL CHECK (tipo IN ('regular','3d','prime')),
          capacidad integer NOT NULL CHECK (capacidad > 0),
          activa boolean NOT NULL DEFAULT true,
          UNIQUE (sede_id, numero)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE asiento (
          id uuid PRIMARY KEY,
          sala_id uuid NOT NULL REFERENCES sala(id),
          fila text NOT NULL,
          numero integer NOT NULL,
          etiqueta text NOT NULL,
          tipo text NOT NULL CHECK (tipo IN ('regular','prime','silla_ruedas','acompanante')),
          clase_precio text NOT NULL CHECK (clase_precio IN ('regular','prime')),
          columna integer NOT NULL,
          pareja_asiento_id uuid REFERENCES asiento(id),
          activo boolean NOT NULL DEFAULT true,
          UNIQUE (sala_id, fila, numero),
          UNIQUE (sala_id, fila, columna)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE pelicula (
          id uuid PRIMARY KEY,
          titulo text NOT NULL,
          titulo_busqueda text NOT NULL,
          sinopsis text NOT NULL,
          duracion_min integer NOT NULL CHECK (duracion_min BETWEEN 30 AND 300),
          clasificacion text NOT NULL CHECK (clasificacion IN ('APT','M14','M18')),
          generos text[] NOT NULL DEFAULT '{}',
          poster_url text NOT NULL,
          estreno_en date NOT NULL,
          popularidad_estimada numeric(3,2) NOT NULL DEFAULT 0.50
            CHECK (popularidad_estimada BETWEEN 0 AND 1),
          activa boolean NOT NULL DEFAULT true
        )
        """
    )
    op.execute(
        "CREATE INDEX pelicula_titulo_trgm ON pelicula USING gin (titulo_busqueda gin_trgm_ops)"
    )
    op.execute(
        """
        CREATE TABLE funcion (
          id uuid PRIMARY KEY,
          pelicula_id uuid NOT NULL REFERENCES pelicula(id),
          sala_id uuid NOT NULL REFERENCES sala(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          formato text NOT NULL CHECK (formato IN ('2D','3D')),
          idioma text NOT NULL CHECK (idioma IN ('doblada','subtitulada')),
          inicia_en timestamptz NOT NULL,
          termina_en timestamptz NOT NULL,
          ocupa_sala_hasta timestamptz NOT NULL,
          venta_desde timestamptz NOT NULL,
          estado text NOT NULL DEFAULT 'programada'
            CHECK (estado IN ('programada','en_venta','en_preventa','en_curso','finalizada',
                              'cancelada')),
          preventa_id uuid,
          reprogramada_desde_id uuid REFERENCES funcion(id),
          capacidad integer NOT NULL,
          cancelada_en timestamptz,
          motivo_cancelacion text,
          creado_en timestamptz NOT NULL,
          CHECK (termina_en > inicia_en AND ocupa_sala_hasta >= termina_en),
          CONSTRAINT funcion_sin_cruce EXCLUDE USING gist (
            sala_id WITH =, tstzrange(inicia_en, ocupa_sala_hasta, '[)') WITH &&
          ) WHERE (estado <> 'cancelada')
        )
        """
    )
    op.execute(
        "CREATE INDEX funcion_cartelera_idx ON funcion (sede_id, inicia_en) "
        "WHERE estado IN ('en_venta','en_preventa')"
    )
    op.execute(
        "CREATE INDEX funcion_pelicula_idx ON funcion (pelicula_id, inicia_en) "
        "WHERE estado IN ('en_venta','en_preventa')"
    )
    op.execute(
        "CREATE INDEX funcion_reloj_idx ON funcion (estado, inicia_en) "
        "WHERE estado IN ('programada','en_venta','en_preventa','en_curso')"
    )
    # RN-03 en la base, ademas del servicio (E06 §3).
    op.execute(
        """
        CREATE FUNCTION funcion_valida_formato() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.formato = '3D' AND (SELECT tipo FROM sala WHERE id = NEW.sala_id) <> '3d' THEN
            RAISE EXCEPTION 'funcion 3D en sala sin 3D' USING ERRCODE = 'check_violation',
              CONSTRAINT = 'funcion_valida_formato';
          END IF;
          RETURN NEW;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER funcion_valida_formato BEFORE INSERT OR UPDATE ON funcion "
        "FOR EACH ROW EXECUTE FUNCTION funcion_valida_formato()"
    )
    op.execute(
        """
        CREATE TABLE asiento_funcion (
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          asiento_id uuid NOT NULL REFERENCES asiento(id),
          estado text NOT NULL DEFAULT 'libre'
            CHECK (estado IN ('libre','apartado','vendido','bloqueado')),
          apartado_id uuid,
          entrada_id uuid,
          motivo_bloqueo text,
          version integer NOT NULL DEFAULT 0,
          actualizado_en timestamptz NOT NULL,
          PRIMARY KEY (funcion_id, asiento_id),
          CHECK ((estado = 'apartado') = (apartado_id IS NOT NULL)),
          CHECK ((estado = 'vendido') = (entrada_id IS NOT NULL)),
          CHECK ((estado = 'bloqueado') = (motivo_bloqueo IS NOT NULL))
        ) WITH (fillfactor = 80)
        """
    )
    op.execute(
        "CREATE INDEX asiento_funcion_apartado_idx ON asiento_funcion (apartado_id) "
        "WHERE apartado_id IS NOT NULL"
    )
    op.execute(
        """
        CREATE TABLE aforo_funcion (
          funcion_id uuid PRIMARY KEY REFERENCES funcion(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          capacidad integer NOT NULL,
          ingresos integer NOT NULL DEFAULT 0,
          salidas integer NOT NULL DEFAULT 0,
          reingresos integer NOT NULL DEFAULT 0,
          dentro integer NOT NULL DEFAULT 0 CHECK (dentro >= 0),
          alerta_emitida_en timestamptz
        )
        """
    )
    # E11 §2.3: tabla con muchas actualizaciones.
    op.execute(
        "ALTER TABLE asiento_funcion SET (autovacuum_vacuum_scale_factor = 0.05)"
    )
    op.execute(
        "ALTER TABLE personal ADD CONSTRAINT personal_sede_fk "
        "FOREIGN KEY (sede_id) REFERENCES sede(id)"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE personal DROP CONSTRAINT personal_sede_fk")
    op.execute("DROP TABLE aforo_funcion, asiento_funcion")
    op.execute("DROP TRIGGER funcion_valida_formato ON funcion")
    op.execute("DROP FUNCTION funcion_valida_formato()")
    op.execute("DROP TABLE funcion, pelicula, asiento, sala, sede")
