"""T-009: tablas de ``cuentas`` (E06 §2) y documentos legales iniciales.

Revision: 0003
Anterior: 0002

- ``personal.sede_id`` referencia a ``sede(id)``, que aun no existe: esa clave foranea la agrega la
  migracion que crea ``sede`` (E06 §1 regla 7).
- Agrega la clave foranea pendiente ``parametro.actualizado_por → cuenta(id)`` (de la 0002).
- Carga la version ``1.0`` de los tres documentos legales (RF-CLI-21, RNF-LEG-04): sin ellos nadie
  podria registrarse. Son datos de referencia, como ``parametro``: el reinicio de pruebas no los
  vacia.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Vigentes desde antes del inicio del proyecto: el reloj de prueba solo avanza.
VIGENTE_DESDE = "2026-11-01T00:00:00-05:00"

DOCUMENTOS = {
    "terminos": """# Términos y condiciones de Kuntur Cines

Versión 1.0. Proyecto académico: no se venden entradas reales ni se cobra dinero real.

1. Para comprar se necesita una cuenta personal. Quien se registra declara ser mayor de edad.
2. Cada compra vende cada asiento una sola vez. El precio que se cobra es el que muestra el sistema
   al confirmar la compra.
3. Las entradas se validan en la puerta con su código QR. Una entrada usada no vuelve a servir.
4. Las cancelaciones, los reembolsos y los cambios de función siguen la política de cancelación.
5. Las películas M14 y M18 pueden exigir un documento de identidad en el ingreso.
""",
    "privacidad": """# Política de privacidad de Kuntur Cines

Versión 1.0. Ley N.º 29733 de Protección de Datos Personales.

1. Datos que se piden: correo y nombre para la cuenta. El DNI o el RUC solo cuando un comprobante o
   un tipo de entrada lo exige; el teléfono es opcional.
2. Para qué: vender y validar entradas, emitir comprobantes y atender reclamos.
3. Los datos sensibles se guardan cifrados. Los registros del sistema no guardan datos personales.
4. Puede descargar sus datos, retirar el consentimiento de comunicaciones comerciales y borrar su
   cuenta desde "Mi cuenta". Los comprobantes se conservan por obligación tributaria.
""",
    "politica_cancelacion": """# Política de cancelación de Kuntur Cines

Versión 1.0.

1. Puede cancelar una compra y recibir el reembolso hasta 120 minutos antes del inicio de la
   función.
2. Si Kuntur cancela una función, puede elegir entre el reembolso y el cambio a otra función
   dentro de las 48 horas siguientes al aviso. Si no elige, se reembolsa de forma automática.
3. El reembolso vuelve al mismo medio de pago. Lo pagado en efectivo se devuelve en taquilla.
""",
}


def _texto(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE cuenta (
          id uuid PRIMARY KEY,
          tipo text NOT NULL CHECK (tipo IN ('cliente','personal')),
          correo citext,
          nombre text,
          dni_cifrado bytea,
          dni_indice bytea,
          telefono_cifrado bytea,
          estado text NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa','bloqueada','eliminada')),
          declaro_mayor_edad_en timestamptz,
          bloqueada_hasta timestamptz,
          creado_en timestamptz NOT NULL,
          ultimo_acceso_en timestamptz,
          eliminada_en timestamptz
        )
        """
    )
    op.execute(
        "CREATE UNIQUE INDEX cuenta_correo_uq ON cuenta (tipo, correo) WHERE estado <> 'eliminada'"
    )
    op.execute(
        """
        CREATE TABLE personal (
          cuenta_id uuid PRIMARY KEY REFERENCES cuenta(id),
          rol text NOT NULL CHECK (rol IN ('cajero','personal_ingreso','supervisor_sede',
                                           'operaciones','gerencia_comercial','finanzas',
                                           'admin_ti')),
          sede_id uuid,
          contrasena_hash text NOT NULL,
          debe_cambiar_contrasena boolean NOT NULL DEFAULT true,
          totp_secreto_cifrado bytea,
          totp_confirmado_en timestamptz,
          totp_ultimo_paso bigint,
          activo boolean NOT NULL DEFAULT true,
          CHECK ((rol IN ('cajero','personal_ingreso','supervisor_sede','operaciones'))
                 = (sede_id IS NOT NULL))
        )
        """
    )
    op.execute(
        """
        CREATE TABLE credencial_passkey (
          id uuid PRIMARY KEY,
          cuenta_id uuid NOT NULL REFERENCES cuenta(id),
          credencial_id bytea NOT NULL UNIQUE,
          clave_publica bytea NOT NULL,
          contador integer NOT NULL DEFAULT 0,
          nombre text NOT NULL,
          creado_en timestamptz NOT NULL,
          ultimo_uso_en timestamptz
        )
        """
    )
    op.execute(
        """
        CREATE TABLE codigo_acceso (
          id uuid PRIMARY KEY,
          correo citext NOT NULL,
          codigo_hash bytea NOT NULL,
          vence_en timestamptz NOT NULL,
          intentos integer NOT NULL DEFAULT 0,
          usado_en timestamptz,
          creado_en timestamptz NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX codigo_acceso_correo_idx ON codigo_acceso (correo, creado_en DESC)")
    op.execute(
        """
        CREATE TABLE sesion (
          id uuid PRIMARY KEY,
          cuenta_id uuid NOT NULL REFERENCES cuenta(id),
          token_hash bytea NOT NULL UNIQUE,
          metodo text NOT NULL CHECK (metodo IN ('codigo','passkey','contrasena')),
          mfa_verificado_en timestamptz,
          dispositivo text NOT NULL,
          creado_en timestamptz NOT NULL,
          ultimo_uso_en timestamptz NOT NULL,
          vence_en timestamptz NOT NULL,
          revocada_en timestamptz
        )
        """
    )
    op.execute("CREATE INDEX sesion_cuenta_idx ON sesion (cuenta_id) WHERE revocada_en IS NULL")
    op.execute(
        """
        CREATE TABLE documento_legal (
          tipo text NOT NULL CHECK (tipo IN ('terminos','privacidad','politica_cancelacion')),
          version text NOT NULL,
          contenido_md text NOT NULL,
          vigente_desde timestamptz NOT NULL,
          PRIMARY KEY (tipo, version)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE consentimiento (
          id uuid PRIMARY KEY,
          cuenta_id uuid NOT NULL REFERENCES cuenta(id),
          tipo text NOT NULL CHECK (tipo IN ('terminos','privacidad','marketing')),
          version text NOT NULL,
          otorgado boolean NOT NULL,
          registrado_en timestamptz NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX consentimiento_cuenta_idx ON consentimiento (cuenta_id, tipo, registrado_en DESC)"
    )
    op.execute(
        "ALTER TABLE parametro ADD CONSTRAINT parametro_actualizado_por_fk "
        "FOREIGN KEY (actualizado_por) REFERENCES cuenta(id)"
    )
    filas = ",\n".join(
        f"({_texto(tipo)}, '1.0', {_texto(contenido)}, '{VIGENTE_DESDE}')"
        for tipo, contenido in DOCUMENTOS.items()
    )
    op.execute(
        f"INSERT INTO documento_legal (tipo, version, contenido_md, vigente_desde) VALUES\n{filas}"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE parametro DROP CONSTRAINT parametro_actualizado_por_fk")
    op.execute(
        "DROP TABLE consentimiento, documento_legal, sesion, codigo_acceso, credencial_passkey, "
        "personal, cuenta"
    )
