"""Solicitudes que exigen un segundo aprobador (RN-20, RN-21; E06 §9; E07 §13).

El efecto de aprobar o rechazar lo pone el modulo dueno de lo solicitado: ``precios`` para
``cambio_precio``, ``cortesias`` para ``cortesia_masiva``. Se registran con ``registrar_resolutor``
desde ``principal`` (E03 §7.3) y corren en la **misma transaccion** que la resolucion.
"""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

import uuid6
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.aprobaciones import repositorio
from kuntur.auditoria.fachada import Actor
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.reloj import en_lima

TipoSolicitud = Literal["cambio_precio", "cortesia_masiva"]
TIPOS: frozenset[str] = frozenset({"cambio_precio", "cortesia_masiva"})


@dataclass(frozen=True)
class Solicitud:
    id: UUID
    tipo: str
    referencia_id: UUID
    solicitante_id: UUID


# (sesion, solicitud, aprobada, actor que resuelve, ahora)
Resolutor = Callable[[AsyncSession, Solicitud, bool, Actor, datetime], Awaitable[None]]
_RESOLUTORES: dict[str, Resolutor] = {}


def registrar_resolutor(tipo: str, resolutor: Resolutor) -> None:
    if tipo not in TIPOS:
        raise ValueError(f"tipo de solicitud fuera de E06 §9: {tipo}")
    _RESOLUTORES[tipo] = resolutor


def _solicitud(f: Any) -> Solicitud:
    return Solicitud(f.id, f.tipo, f.referencia_id, f.solicitante_id)


def vista(f: Any) -> dict[str, Any]:
    return {
        "id": str(f.id),
        "tipo": f.tipo,
        "referencia_id": str(f.referencia_id),
        "solicitante": {"id": str(f.solicitante_id)},
        "resumen": f.resumen,
        "estado": f.estado,
        "aprobador": None if f.aprobador_id is None else {"id": str(f.aprobador_id)},
        "comentario": f.comentario,
        "creado_en": en_lima(f.creado_en),
        "resuelta_en": None if f.resuelta_en is None else en_lima(f.resuelta_en),
    }


async def solicitar(
    sesion: AsyncSession,
    tipo: str,
    referencia_id: UUID,
    solicitante_id: UUID,
    resumen: Mapping[str, Any],
    *,
    ahora: datetime,
) -> UUID:
    """Crea la solicitud ``pendiente`` y publica ``aprobacion.solicitada`` (E08 §2).

    Hay una sola solicitud por (tipo, referencia) (E06 §9): si la anterior se rechazo o se
    cancelo, se reabre; si sigue pendiente, es ``ESTADO_INVALIDO``.
    """
    if tipo not in TIPOS:
        raise ValueError(f"tipo de solicitud fuera de E06 §9: {tipo}")
    previa = await repositorio.de_referencia(sesion, tipo, referencia_id, bloquear=True)
    if previa is None:
        solicitud_id = uuid6.uuid7()
        await repositorio.insertar(
            sesion,
            solicitud_id=solicitud_id,
            tipo=tipo,
            referencia_id=referencia_id,
            solicitante_id=solicitante_id,
            resumen=dict(resumen),
            ahora=ahora,
        )
    else:
        solicitud_id = previa.id
        if not await repositorio.reabrir(
            sesion,
            solicitud_id=solicitud_id,
            solicitante_id=solicitante_id,
            resumen=dict(resumen),
            ahora=ahora,
        ):
            raise ErrorDeNegocio("ESTADO_INVALIDO", "Ya hay una solicitud para esto.")
    await outbox.publicar(
        sesion,
        "aprobacion.solicitada",
        solicitud_id,
        {"solicitud_id": str(solicitud_id), "tipo": tipo, "solicitante_id": str(solicitante_id)},
        ahora=ahora,
    )
    return solicitud_id


async def cancelar_de(
    sesion: AsyncSession, tipo: str, referencia_id: UUID, *, ahora: datetime
) -> None:
    """Cancela la solicitud pendiente de esa referencia, si la hay (lo solicitado ya no aplica)."""
    previa = await repositorio.de_referencia(sesion, tipo, referencia_id, bloquear=True)
    if previa is not None:
        await repositorio.cancelar(sesion, previa.id, ahora)


async def listar(sesion: AsyncSession, estado: str | None) -> dict[str, Any]:
    return {"items": [vista(f) for f in await repositorio.listar(sesion, estado)]}


async def resolver(
    sesion: AsyncSession,
    solicitud_id: UUID,
    *,
    aprobada: bool,
    actor: Actor,
    comentario: str | None,
    ahora: datetime,
) -> dict[str, Any]:
    """Aprueba o rechaza. Nadie resuelve su propia solicitud (RN-20, INV-15)."""
    if actor.id is None:
        raise ErrorDeNegocio("SIN_PERMISO")
    fila = await repositorio.solicitud(sesion, solicitud_id, bloquear=True)
    if fila is None:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe esa solicitud.")
    if fila.estado != "pendiente":
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La solicitud ya se resolvio.")
    if fila.solicitante_id == actor.id:
        raise ErrorDeNegocio("AUTOAPROBACION_PROHIBIDA")
    estado = "aprobada" if aprobada else "rechazada"
    if not await repositorio.resolver(
        sesion,
        solicitud_id=solicitud_id,
        estado=estado,
        aprobador_id=actor.id,
        comentario=comentario,
        ahora=ahora,
    ):
        raise ErrorDeNegocio("ESTADO_INVALIDO", "La solicitud ya se resolvio.")
    resolutor = _RESOLUTORES.get(fila.tipo)
    if resolutor is None:
        # Sin el modulo dueno no hay efecto que aplicar: mejor no resolver a medias.
        raise RuntimeError(f"sin resolutor para {fila.tipo}")
    await resolutor(sesion, _solicitud(fila), aprobada, actor, ahora)
    await outbox.publicar(
        sesion,
        "aprobacion.resuelta",
        solicitud_id,
        {
            "solicitud_id": str(solicitud_id),
            "tipo": fila.tipo,
            "estado": estado,
            "solicitante_id": str(fila.solicitante_id),
        },
        ahora=ahora,
    )
    actual = await repositorio.solicitud(sesion, solicitud_id)
    return vista(actual)
