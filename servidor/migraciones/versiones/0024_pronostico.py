"""T-049: tablas de ``pronostico`` (E06 §12).

Revision: 0024
Anterior: 0023

Compatible hacia atras: seis tablas nuevas que solo lee el modulo nuevo. Las columnas y
restricciones son las de E06 §12, con un cambio decidido con la persona a cargo (duda 333):
``corrida_pronostico.estado`` admite ``'pendiente'`` ademas de ``'completada'`` y ``'fallida'``. La
API no entrena (scikit-learn vive solo en la imagen del ``worker``, E03 §2): deja la corrida
``pendiente`` y el ``worker`` la resuelve.

Indices que E06 no trae: ``corrida_pronostico_pendiente_idx`` (el ``worker`` busca las pendientes
cada segundo) y ``corrida_pronostico_semana_idx`` (las rutas buscan la ultima corrida de una semana).
Los privilegios de ``kuntur_app`` y ``kuntur_lectura`` sobre las tablas llegan por los ``DEFAULT
PRIVILEGES`` de 0002 y 0021; la secuencia de ``historial_funcion.id`` (``IDENTITY``) necesita
``USAGE`` aparte, porque esos privilegios por omision son solo de tablas.
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE historial_funcion (
          id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          fecha date NOT NULL,
          hora_inicio time NOT NULL,
          sede_id uuid NOT NULL REFERENCES sede(id),
          sala_tipo text NOT NULL,
          formato text NOT NULL,
          pelicula_ref text NOT NULL,
          genero text NOT NULL,
          semanas_desde_estreno integer NOT NULL,
          popularidad numeric(4,2) NOT NULL,
          es_feriado boolean NOT NULL,
          precio_centimos integer NOT NULL,
          capacidad integer NOT NULL,
          entradas_vendidas integer NOT NULL CHECK (entradas_vendidas BETWEEN 0 AND capacidad)
        )
        """
    )
    op.execute("CREATE INDEX historial_funcion_idx ON historial_funcion (sede_id, fecha)")
    op.execute(
        """
        CREATE TABLE producto_dulceria (
          id uuid PRIMARY KEY,
          nombre text NOT NULL UNIQUE,
          unidad text NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE historial_dulceria (
          fecha date NOT NULL,
          sede_id uuid NOT NULL REFERENCES sede(id),
          producto_id uuid NOT NULL REFERENCES producto_dulceria(id),
          unidades integer NOT NULL CHECK (unidades >= 0),
          asistentes integer NOT NULL,
          PRIMARY KEY (fecha, sede_id, producto_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE corrida_pronostico (
          id uuid PRIMARY KEY,
          semana_inicio date NOT NULL,
          ejecutada_en timestamptz NOT NULL,
          estado text NOT NULL CHECK (estado IN ('pendiente','completada','fallida')),
          modelo text NOT NULL,
          metricas jsonb NOT NULL,
          supera_linea_base boolean NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX corrida_pronostico_pendiente_idx ON corrida_pronostico (ejecutada_en) "
        "WHERE estado = 'pendiente'"
    )
    op.execute(
        "CREATE INDEX corrida_pronostico_semana_idx "
        "ON corrida_pronostico (semana_inicio, ejecutada_en DESC)"
    )
    op.execute(
        """
        CREATE TABLE pronostico_funcion (
          corrida_id uuid NOT NULL REFERENCES corrida_pronostico(id),
          funcion_id uuid NOT NULL REFERENCES funcion(id),
          entradas_esperadas numeric(7,1) NOT NULL,
          ocupacion_esperada numeric(4,3) NOT NULL CHECK (ocupacion_esperada BETWEEN 0 AND 1),
          PRIMARY KEY (corrida_id, funcion_id)
        )
        """
    )
    op.execute("CREATE INDEX pronostico_funcion_idx ON pronostico_funcion (funcion_id)")
    op.execute(
        """
        CREATE TABLE pronostico_dulceria (
          corrida_id uuid NOT NULL REFERENCES corrida_pronostico(id),
          sede_id uuid NOT NULL REFERENCES sede(id),
          producto_id uuid NOT NULL REFERENCES producto_dulceria(id),
          fecha date NOT NULL,
          unidades_esperadas numeric(8,1) NOT NULL,
          PRIMARY KEY (corrida_id, sede_id, producto_id, fecha)
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kuntur_app') THEN
            GRANT USAGE ON SEQUENCE historial_funcion_id_seq TO kuntur_app;
          END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE pronostico_dulceria")
    op.execute("DROP TABLE pronostico_funcion")
    op.execute("DROP TABLE corrida_pronostico")
    op.execute("DROP TABLE historial_dulceria")
    op.execute("DROP TABLE producto_dulceria")
    op.execute("DROP TABLE historial_funcion")
