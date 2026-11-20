"""T-048: version 1.1 de la politica de cancelacion (CA-RNF-LEG-04-1, RN-27 a RN-30).

Revision: 0023
Anterior: 0022

La 1.0 (migracion 0003) no decia que el reembolso es del 100 %, ni que pasado el plazo se puede
revender (RN-28), ni que el reembolso anula las entradas y libera los asientos (RN-30). No se edita:
``documento_legal`` guarda cada version (E06 §2) y ``GET /documentos-legales/{tipo}`` devuelve la de
``vigente_desde`` mas reciente que ya empezo. Solo se inserta una fila: compatible hacia atras.

La politica de cancelacion no se acepta al registrarse (solo terminos y privacidad, RN-43), asi que
una version nueva no cambia ningun consentimiento.
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

VERSION = "1.1"
# El dia en que se publica (hora de Lima). El reloj de prueba parte de la hora real y solo avanza.
VIGENTE_DESDE = "2026-11-20T00:00:00-05:00"

CONTENIDO = """# Política de cancelación de Kuntur Cines

Versión 1.1.

1. **Cancelación por el cliente (RN-27).** Puede cancelar su compra hasta 120 minutos (2 horas)
   antes del inicio de la función. Se reembolsa el 100 % de todas las entradas vigentes de la
   compra, al mismo medio de pago, y se emite la nota de crédito. Lo pagado en efectivo se
   devuelve en la taquilla de la sede.
2. **Pasado ese plazo (RN-28)** no hay reembolso por decisión del cliente, pero puede revender sus
   entradas en la reventa de Kuntur Cines, con las condiciones de la reventa.
3. **Si Kuntur cancela o reprograma una función (RN-29)**, cada comprador elige entre el reembolso
   del 100 % o el cambio a otra función de la misma película, sin costo adicional. Tiene 48 horas
   desde el aviso para elegir; si no elige, se reembolsa de forma automática.
4. **Efecto del reembolso (RN-30).** Todo reembolso anula las entradas reembolsadas y libera sus
   asientos: ya no sirven para entrar.
"""


def _texto(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def upgrade() -> None:
    op.execute(
        "INSERT INTO documento_legal (tipo, version, contenido_md, vigente_desde) VALUES "
        f"('politica_cancelacion', '{VERSION}', {_texto(CONTENIDO)}, '{VIGENTE_DESDE}')"
    )


def downgrade() -> None:
    op.execute(
        f"DELETE FROM documento_legal WHERE tipo = 'politica_cancelacion' AND version = '{VERSION}'"
    )
