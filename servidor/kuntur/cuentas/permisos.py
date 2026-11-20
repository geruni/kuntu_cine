"""Matriz permiso → roles de E10 §4. **Unico** lugar donde se decide que rol puede que.

``"sede"``: solo recursos de la sede del usuario; ``"todas"``: todas las sedes. Las notas de la
matriz que son reglas de negocio (cupo de cortesias, "otro gerente" en aprobaciones, S-27, S-42,
S-43) las imponen sus modulos; aqui solo esta quien tiene el permiso y con que alcance.
"""

from typing import Literal

Alcance = Literal["sede", "todas"]

ROLES_PERSONAL = (
    "cajero",
    "personal_ingreso",
    "supervisor_sede",
    "operaciones",
    "gerencia_comercial",
    "finanzas",
    "admin_ti",
)
# E02 §5: roles con sede obligatoria (personal.sede_id NOT NULL).
ROLES_CON_SEDE = frozenset({"cajero", "personal_ingreso", "supervisor_sede", "operaciones"})

PERMISOS: dict[str, dict[str, Alcance]] = {
    "taquilla.vender": {"cajero": "sede"},
    "caja.operar": {"cajero": "sede"},
    "ingreso.validar": {"personal_ingreso": "sede", "supervisor_sede": "sede"},
    "aforo.ver": {"supervisor_sede": "sede", "operaciones": "sede", "gerencia_comercial": "todas"},
    "lectores.ver": {"supervisor_sede": "sede"},
    "catalogo.administrar": {"operaciones": "sede"},
    "sede.administrar": {"operaciones": "todas"},
    "pelicula.administrar": {"operaciones": "todas"},
    "funcion.cancelar": {"operaciones": "sede"},
    "asiento.bloquear": {"operaciones": "sede"},
    "pronostico.ver": {"operaciones": "sede", "gerencia_comercial": "todas"},
    "precio.administrar": {"gerencia_comercial": "todas"},
    "preventa.administrar": {"gerencia_comercial": "todas"},
    "parametro.administrar": {"gerencia_comercial": "todas"},
    "panel.ver": {"gerencia_comercial": "todas"},
    "cortesia.emitir": {"supervisor_sede": "sede", "gerencia_comercial": "todas"},
    "aprobacion.resolver": {"gerencia_comercial": "todas"},
    "reembolso.manual": {"finanzas": "todas"},
    "conciliacion.gestionar": {"finanzas": "todas"},
    "reporte.exportar": {"finanzas": "todas"},
    "reclamo.gestionar": {"supervisor_sede": "sede", "finanzas": "todas"},
    "auditoria.ver": {"gerencia_comercial": "todas", "finanzas": "todas", "admin_ti": "todas"},
    "antifraude.ver": {"finanzas": "todas", "admin_ti": "todas"},
    "personal.administrar": {"admin_ti": "todas"},
}


def alcance(permiso: str, rol: str) -> Alcance | None:
    """El alcance del permiso para ese rol, o ``None`` si no lo tiene (el cliente, nunca)."""
    if permiso not in PERMISOS:
        raise KeyError(f"permiso fuera de E02 §5: {permiso}")
    return PERMISOS[permiso].get(rol)


def permisos_de(rol: str) -> list[str]:
    """Los permisos del rol, ordenados. La web los usa para mostrar pantallas y botones (T-051);
    quien decide sigue siendo el servidor, que vuelve a comprobar cada ruta."""
    return sorted(p for p, roles in PERMISOS.items() if rol in roles)
