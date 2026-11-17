"""T-006: parametro (E06 §4, E02 §10), auditoria y auditoria_ancla (E06 §10) y privilegios (E06 §1.6).

Revision: 0002
Anterior: 0001

``parametro.actualizado_por`` referencia a ``cuenta(id)``, que aun no existe: la clave foranea la
agrega la migracion que crea ``cuenta`` (E06 §1 regla 7).
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# (clave, valor, minimo, maximo, descripcion). Valores de E02 §10. E02 no fija minimo ni maximo:
# ver la duda 16 de avance/implementadora.md. Regla usada: un conteo, una duracion que define un
# plazo o un monto maximo no puede ser 0 (minimo 1); un margen que puede no existir (gracia,
# publicidad, limpieza, ventanas) admite 0; un porcentaje va de 0 a 100.
PARAMETROS: list[tuple[str, int, int | None, int | None, str]] = [
    ("apartado_duracion_seg", 480, 1, None, "Duracion del apartado, en segundos (RN-12)"),
    ("pago_gracia_seg", 120, 0, None, "Gracia para terminar un pago iniciado, en segundos (S-11)"),
    ("pago_max_intentos", 3, 1, None, "Intentos de pago por compra (S-10)"),
    ("max_asientos_por_compra", 10, 1, None, "Asientos por compra (RN-10)"),
    ("preventa_max_asientos_por_cuenta", 6, 1, None, "Asientos por cuenta en preventa (RN-10)"),
    ("publicidad_min", 15, 0, None, "Publicidad antes de la pelicula, en minutos (RN-01)"),
    ("limpieza_min", 20, 0, None, "Limpieza entre funciones, en minutos (RN-02)"),
    (
        "taquilla_venta_hasta_min",
        20,
        0,
        None,
        "Venta en taquilla hasta N min despues del inicio (RN-06)",
    ),
    (
        "cambio_precio_umbral_aprobacion_pct",
        30,
        0,
        100,
        "Cambio de precio que exige aprobacion, en % (RN-21)",
    ),
    ("cortesia_cupo_pct", 5, 0, 100, "Cupo de cortesias, en % de la sala (RN-20)"),
    ("cortesia_umbral_masiva", 20, 1, None, "Cortesias que vuelven masiva una emision (RN-20)"),
    (
        "boleta_monto_dni_centimos",
        70000,
        0,
        None,
        "Monto de boleta desde el que se exige DNI, en centimos (RN-25)",
    ),
    ("yape_max_cargo_centimos", 200000, 1, None, "Maximo por cargo con Yape, en centimos (RN-22)"),
    ("reembolso_plazo_min", 120, 0, None, "Reembolso hasta N min antes del inicio (RN-27)"),
    (
        "cancelacion_plazo_eleccion_h",
        48,
        1,
        None,
        "Plazo para elegir tras una cancelacion, en horas (RN-29)",
    ),
    ("reventa_comision_pct", 10, 0, 100, "Comision de reventa, en % (RN-32)"),
    ("reventa_max_ofertas_por_funcion", 4, 1, None, "Ofertas de reventa por funcion (RN-34)"),
    ("ingreso_abre_min_antes", 30, 0, None, "El ingreso abre N min antes del inicio (RN-36)"),
    (
        "ingreso_cierra_min_despues",
        30,
        0,
        None,
        "El ingreso cierra N min despues del inicio (RN-36)",
    ),
    ("aforo_alerta_pct", 90, 1, 100, "Aforo que dispara la alerta, en % (RN-38)"),
    ("pase_duracion_seg", 600, 1, None, "Duracion del pase de la fila, en segundos (RN-41)"),
    ("fila_max_activos", 2000, 1, None, "Personas con pase activo a la vez (RNF-REN-06)"),
    (
        "fila_ritmo_general_por_min",
        500,
        1,
        None,
        "Admisiones por minuto de la fila general (RNF-ESP-02)",
    ),
    ("fila_sondeo_seg", 6, 1, None, "Intervalo de sondeo de la fila, en segundos (RNF-ESP-03, 04)"),
    ("acceso_max_intentos", 5, 1, None, "Intentos de acceso antes del bloqueo (RF-ADM-04)"),
    ("acceso_bloqueo_min", 15, 1, None, "Bloqueo de acceso, en minutos (RF-ADM-04)"),
    (
        "pago_rechazos_para_bloqueo",
        3,
        1,
        None,
        "Rechazos de pago en 30 min que bloquean (RF-ADM-04)",
    ),
    ("pago_bloqueo_min", 30, 1, None, "Bloqueo de pagos, en minutos (RF-ADM-04)"),
    ("antifraude_max_compras_hora", 5, 1, None, "Compras por cuenta por hora (RF-ADM-04)"),
    ("limite_cuenta_por_seg", 5, 1, None, "Peticiones por segundo por cuenta (RNF-SEG-09)"),
    (
        "reclamo_plazo_dias_habiles",
        15,
        1,
        None,
        "Plazo de respuesta de reclamos, en dias habiles (AV-09)",
    ),
    (
        "cuenta_inactividad_dias",
        1095,
        1,
        None,
        "Inactividad que permite borrar la cuenta, en dias (RN-45)",
    ),
]


def _sql(valor: int | str | None) -> str:
    if valor is None:
        return "NULL"
    if isinstance(valor, int):
        return str(valor)
    return "'" + valor.replace("'", "''") + "'"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE parametro (
          clave text PRIMARY KEY,
          valor jsonb NOT NULL,
          minimo numeric,
          maximo numeric,
          descripcion text NOT NULL,
          actualizado_por uuid,
          actualizado_en timestamptz NOT NULL
        )
        """
    )
    filas = ",\n".join(
        f"({_sql(c)}, '{v}'::jsonb, {_sql(mn)}, {_sql(mx)}, {_sql(d)}, now())"
        for c, v, mn, mx, d in PARAMETROS
    )
    # now(): marca de la migracion, no logica de negocio.
    op.execute(
        "INSERT INTO parametro (clave, valor, minimo, maximo, descripcion, actualizado_en) "
        f"VALUES\n{filas}"
    )

    op.execute(
        """
        CREATE TABLE auditoria (
          seq bigint PRIMARY KEY,
          ocurrido_en timestamptz NOT NULL,
          actor_id uuid,
          actor_rol text NOT NULL,
          sede_id uuid,
          accion text NOT NULL,
          entidad text NOT NULL,
          entidad_id text NOT NULL,
          datos jsonb NOT NULL,
          hash_anterior bytea NOT NULL,
          hash bytea NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX auditoria_entidad_idx ON auditoria (entidad, entidad_id)")
    op.execute("CREATE INDEX auditoria_accion_idx ON auditoria (accion, ocurrido_en)")
    op.execute(
        """
        CREATE TABLE auditoria_ancla (
          fecha date PRIMARY KEY,
          seq_hasta bigint NOT NULL,
          hash bytea NOT NULL,
          publicada_en timestamptz
        )
        """
    )
    # E06 §10. A nivel de sentencia: bloquea tambien un UPDATE o DELETE que no toque filas.
    op.execute(
        """
        CREATE FUNCTION auditoria_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'la auditoria es inmutable (%)', TG_OP
            USING ERRCODE = 'insufficient_privilege';
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER auditoria_inmutable BEFORE UPDATE OR DELETE OR TRUNCATE ON auditoria "
        "FOR EACH STATEMENT EXECUTE FUNCTION auditoria_inmutable()"
    )

    # E06 §1.6: privilegios de kuntur_app.
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO kuntur_app")
    op.execute("REVOKE UPDATE, DELETE ON auditoria, auditoria_ancla FROM kuntur_app")
    op.execute("REVOKE ALL ON alembic_version FROM kuntur_app")
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE kuntur_migraciones IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO kuntur_app"
    )


def downgrade() -> None:
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE kuntur_migraciones IN SCHEMA public "
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM kuntur_app"
    )
    op.execute("DROP TABLE auditoria_ancla")
    op.execute("DROP TRIGGER auditoria_inmutable ON auditoria")
    op.execute("DROP TABLE auditoria")
    op.execute("DROP FUNCTION auditoria_inmutable()")
    op.execute("DROP TABLE parametro")
    op.execute(
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public FROM kuntur_app"
    )
