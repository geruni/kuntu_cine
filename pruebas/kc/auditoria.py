"""Auditoria encadenada (E07 §14; E09 §12; E06 §10; RF-FIN-04, RF-ADM-03).

- `GET /admin/auditoria?entidad&accion&actor_id&desde&hasta` con paginacion (E07 §1).
- `GET /admin/auditoria/verificacion` → `{integra, registros, ultimo_hash}` (INV-17, V03 §5).
- `ancla_auditoria` (E02 §9, 00:05): guarda el hash de cierre del dia y lo envia por correo
  a los `admin_ti` (E09 §12). El formato del correo no esta fijado: se busca un hash de 64
  caracteres hexadecimales.
"""

from __future__ import annotations

import json
import re
from typing import Any

from kc import correo
from kc.apoyo import Apoyo
from kc.http import Usuario, esperar_estado, hasta, todas_las_paginas

ADMIN = "admin@prueba.kuntur"
ACCIONES = (  # E02 §15
    "precio.version_publicada", "precio.version_aprobada", "precio.version_rechazada",
    "precio.tipo_entrada_creado", "precio.tipo_entrada_modificado", "parametro.modificado",
    "preventa.creada", "preventa.modificada", "preventa.ritmo_cambiado", "preventa.cerrada",
    "cortesia.solicitada", "cortesia.emitida", "cortesia.rechazada", "reembolso.creado",
    "reembolso.pagado_en_taquilla", "sede.creada", "sede.modificada", "funcion.creada",
    "funcion.cancelada", "asiento.bloqueado", "asiento.desbloqueado", "personal.creado",
    "personal.modificado", "personal.mfa_restablecido", "caja.turno_abierto", "caja.turno_cerrado",
    "conciliacion.diferencia_resuelta", "reclamo.respondido", "cuenta.eliminada",
)
CAMPOS = ("seq", "ocurrido_en", "actor_id", "actor_rol", "accion", "entidad", "entidad_id", "datos", "hash")  # E07 §14
HASH = re.compile(r"\b[0-9a-fA-F]{64}\b")


def registros(u: Usuario, **filtros: Any) -> list[dict[str, Any]]:
    """Todos los registros que cumplen los filtros (recorre `cursor_siguiente`)."""
    params = {k: v for k, v in filtros.items() if v is not None}
    params.setdefault("limite", 200)
    return todas_las_paginas(u, "/admin/auditoria", params)


def de_entidad(u: Usuario, accion: str, entidad_id: str) -> list[dict[str, Any]]:
    return [x for x in registros(u, accion=accion) if str(x.get("entidad_id")) == str(entidad_id)]


def esperar_registro(u: Usuario, accion: str, entidad_id: str, maximo_s: float = 10) -> dict[str, Any]:
    """El registro se escribe en la transaccion del cambio (E09 §12); el margen cubre a los
    que nacen en un suscriptor del outbox (por ejemplo `reembolso.creado` de una conciliacion)."""
    return hasta(lambda: (de_entidad(u, accion, entidad_id) or [None])[0], maximo_s, cada_s=1,
                 mensaje=f"registro de auditoria {accion} de {entidad_id}")


def verificacion(u: Usuario) -> dict[str, Any]:
    return esperar_estado(u.get("/admin/auditoria/verificacion"), 200)


def integra(u: Usuario) -> dict[str, Any]:
    """INV-17 (V03 §5)."""
    v = verificacion(u)
    assert v.get("integra") is True, f"la cadena de auditoria no esta integra: {v}"
    return v


def sin_datos_personales(registro: dict[str, Any], valores: list[str]) -> None:
    """E09 §12: `datos` nunca lleva datos personales."""
    texto = json.dumps(registro, ensure_ascii=False).lower()
    presentes = [v for v in valores if v and v.lower() in texto]
    assert not presentes, f"el registro {registro.get('seq')} ({registro.get('accion')}) trae {presentes}"


# --- ancla diaria -----------------------------------------------------------------------
def correos_ancla() -> list[dict[str, Any]]:
    return correo.mensajes_a(ADMIN)


def hashes_en(mensaje: dict[str, Any]) -> set[str]:
    det = correo.detalle(mensaje["ID"])
    texto = f"{det.get('Subject', '')}\n{det.get('Text', '')}\n{det.get('HTML', '')}"
    return {h.lower() for h in HASH.findall(texto)}


def esperar_correo_ancla(antes: int, maximo_s: float = 30, apoyo: Apoyo | None = None) -> list[dict[str, Any]]:
    """Correos nuevos a `admin_ti` con un hash (V03 §6: correo en ≤ 30 s)."""

    def nuevos() -> list[dict[str, Any]] | None:
        if apoyo is not None:
            apoyo.trabajo("enviar_correos")
        todos = correos_ancla()
        con_hash = [m for m in todos[: max(0, len(todos) - antes)] if hashes_en(m)]
        return con_hash or None

    return hasta(nuevos, maximo_s, cada_s=1, mensaje="correo del ancla de auditoria a admin_ti")
