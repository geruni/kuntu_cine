"""Cadena de hash de la auditoria (E09 §12). Reglas puras: sin base de datos ni reloj."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

HASH_INICIAL = bytes(32)  # hash_anterior de seq = 1

# E02 §15
ACCIONES: frozenset[str] = frozenset(
    {
        "precio.version_publicada",
        "precio.version_aprobada",
        "precio.version_rechazada",
        "precio.tipo_entrada_creado",
        "precio.tipo_entrada_modificado",
        "parametro.modificado",
        "preventa.creada",
        "preventa.modificada",
        "preventa.ritmo_cambiado",
        "preventa.cerrada",
        "cortesia.solicitada",
        "cortesia.emitida",
        "cortesia.rechazada",
        "reembolso.creado",
        "reembolso.pagado_en_taquilla",
        "sede.creada",
        "sede.modificada",
        "funcion.creada",
        "funcion.cancelada",
        "asiento.bloqueado",
        "asiento.desbloqueado",
        "personal.creado",
        "personal.modificado",
        "personal.mfa_restablecido",
        "caja.turno_abierto",
        "caja.turno_cerrado",
        "conciliacion.diferencia_resuelta",
        "reclamo.respondido",
        "cuenta.eliminada",
    }
)

# E02 §5, mas 'sistema' (E06 §10).
ROLES: frozenset[str] = frozenset(
    {
        "cliente",
        "cajero",
        "personal_ingreso",
        "supervisor_sede",
        "operaciones",
        "gerencia_comercial",
        "finanzas",
        "admin_ti",
        "sistema",
    }
)


@dataclass(frozen=True)
class Actor:
    id: UUID | None
    rol: str
    sede_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.rol not in ROLES:
            raise ValueError(f"rol fuera de E02 §5: {self.rol}")
        if self.rol == "sistema" and self.id is not None:
            raise ValueError("el sistema no tiene actor_id")


SISTEMA = Actor(id=None, rol="sistema")


def normalizar_datos(datos: Mapping[str, Any]) -> dict[str, Any]:
    """Pasa ``datos`` por JSON y rechaza ``float``.

    El hash se recalcula a partir de lo que devuelve ``jsonb``: un ``float`` puede volver escrito de
    otra forma y romper la cadena sin que nadie la haya alterado. Montos en centimos (enteros) o
    texto.
    """

    def revisar(valor: Any) -> None:
        if isinstance(valor, float):
            raise TypeError("la auditoria no admite float: use centimos o texto")
        if isinstance(valor, Mapping):
            for v in valor.values():
                revisar(v)
        elif isinstance(valor, list | tuple):
            for v in valor:
                revisar(v)

    revisar(datos)
    resultado: dict[str, Any] = json.loads(json.dumps(dict(datos), default=str))
    return resultado


def _texto(valor: UUID | str | None) -> str | None:
    return None if valor is None else str(valor)


def forma_canonica(
    *,
    seq: int,
    ocurrido_en: datetime,
    actor_id: UUID | str | None,
    actor_rol: str,
    sede_id: UUID | str | None,
    accion: str,
    entidad: str,
    entidad_id: str,
    datos: Mapping[str, Any],
) -> bytes:
    """JSON con claves ordenadas, sin espacios, UTF-8; fecha en UTC con microsegundos."""
    if ocurrido_en.tzinfo is None:
        raise ValueError("ocurrido_en debe tener zona")
    registro = {
        "seq": seq,
        "ocurrido_en": ocurrido_en.astimezone(UTC).isoformat(timespec="microseconds"),
        "actor_id": _texto(actor_id),
        "actor_rol": actor_rol,
        "sede_id": _texto(sede_id),
        "accion": accion,
        "entidad": entidad,
        "entidad_id": entidad_id,
        "datos": datos,
    }
    return json.dumps(registro, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def encadenar(hash_anterior: bytes, canon: bytes) -> bytes:
    return hashlib.sha256(hash_anterior + canon).digest()
