"""Auditoria encadenada (RF-ADM-03, E09 §12). Lo unico que otros modulos importan de ``auditoria``.

``registrar`` va **dentro de la transaccion del cambio**: si el cambio se revierte, el registro
tampoco existe. Un candado de transaccion (``pg_advisory_xact_lock``) hace que los ``seq`` sean
consecutivos sin huecos aunque varias peticiones registren a la vez.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.auditoria import repositorio
from kuntur.auditoria.dominio import (
    ACCIONES,
    HASH_INICIAL,
    SISTEMA,
    Actor,
    encadenar,
    forma_canonica,
    normalizar_datos,
)

__all__ = [
    "ACCIONES",
    "SISTEMA",
    "Actor",
    "Ancla",
    "Verificacion",
    "anclar",
    "anclar_dia",
    "consultar",
    "registrar",
    "verificar",
    "verificar_cadena",
]

_registro = structlog.get_logger("kuntur.auditoria")


async def registrar(
    sesion: AsyncSession,
    actor: Actor,
    accion: str,
    entidad: str,
    entidad_id: str,
    datos: Mapping[str, Any],
    *,
    ahora: datetime,
) -> int:
    """Agrega un registro a la cadena y devuelve su ``seq``.

    ``datos`` lleva el antes y el despues con identificadores y montos; **nunca** datos personales.
    """
    if accion not in ACCIONES:
        raise ValueError(f"accion fuera de E02 §15: {accion}")
    datos_normales = normalizar_datos(datos)
    await repositorio.tomar_candado(sesion)
    ultimo = await repositorio.ultimo(sesion)
    seq_anterior, hash_anterior = ultimo if ultimo is not None else (0, HASH_INICIAL)
    seq = seq_anterior + 1
    canon = forma_canonica(
        seq=seq,
        ocurrido_en=ahora,
        actor_id=actor.id,
        actor_rol=actor.rol,
        sede_id=actor.sede_id,
        accion=accion,
        entidad=entidad,
        entidad_id=entidad_id,
        datos=datos_normales,
    )
    await repositorio.insertar(
        sesion,
        seq=seq,
        ocurrido_en=ahora,
        actor_id=actor.id,
        actor_rol=actor.rol,
        sede_id=actor.sede_id,
        accion=accion,
        entidad=entidad,
        entidad_id=entidad_id,
        datos=datos_normales,
        hash_anterior=hash_anterior,
        hash_=encadenar(hash_anterior, canon),
    )
    return seq


@dataclass(frozen=True)
class Verificacion:
    """``GET /admin/auditoria/verificacion`` (E07 §14)."""

    primer_seq_alterado: int | None
    registros: int
    ultimo_hash: bytes | None

    @property
    def integra(self) -> bool:
        return self.primer_seq_alterado is None


async def verificar(sesion: AsyncSession) -> Verificacion:
    """La cadena completa (INV-17), con cuantos registros recorrio y el hash del ultimo (los dos
    salen del mismo recorrido: un registro que llega a la mitad no los descuadra)."""
    return await _recorrer(sesion)


async def consultar(
    sesion: AsyncSession,
    *,
    entidad: str | None = None,
    accion: str | None = None,
    actor_id: UUID | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    antes_de_seq: int | None = None,
    limite: int = 50,
) -> list[dict[str, Any]]:
    """Registros del mas reciente al mas antiguo, ``ocurrido_en`` en ``[desde, hasta)``."""
    filas = await repositorio.consultar(
        sesion,
        entidad=entidad,
        accion=accion,
        actor_id=actor_id,
        desde=desde,
        hasta=hasta,
        antes_de_seq=antes_de_seq,
        limite=limite,
    )
    return [
        {
            "seq": int(f.seq),
            "ocurrido_en": f.ocurrido_en,
            "actor_id": f.actor_id,
            "actor_rol": f.actor_rol,
            "accion": f.accion,
            "entidad": f.entidad,
            "entidad_id": f.entidad_id,
            "datos": f.datos,
            "hash": bytes(f.hash),
        }
        for f in filas
    ]


async def verificar_cadena(sesion: AsyncSession) -> int | None:
    """Primer ``seq`` que no cuadra, o ``None`` si la cadena y sus anclas estan intactas.

    Detecta: un registro alterado (su hash no coincide), un hueco o un registro borrado en medio
    (``seq`` no consecutivo o ``hash_anterior`` distinto), y el final borrado o reescrito (un ancla
    apunta a un ``seq`` que ya no existe o cuyo hash cambio).
    """
    return (await _recorrer(sesion)).primer_seq_alterado


async def _recorrer(sesion: AsyncSession) -> Verificacion:
    def alterada(seq: int) -> Verificacion:
        return Verificacion(primer_seq_alterado=seq, registros=esperado - 1, ultimo_hash=None)

    esperado = 1
    hash_previo = HASH_INICIAL
    async for fila in repositorio.recorrer(sesion):
        if int(fila.seq) != esperado or bytes(fila.hash_anterior) != hash_previo:
            return alterada(esperado)
        canon = forma_canonica(
            seq=int(fila.seq),
            ocurrido_en=fila.ocurrido_en,
            actor_id=fila.actor_id,
            actor_rol=fila.actor_rol,
            sede_id=fila.sede_id,
            accion=fila.accion,
            entidad=fila.entidad,
            entidad_id=fila.entidad_id,
            datos=fila.datos,
        )
        calculado = encadenar(hash_previo, canon)
        if calculado != bytes(fila.hash):
            return alterada(esperado)
        hash_previo = calculado
        esperado += 1
    ultimo_seq = esperado - 1
    for ancla in await repositorio.anclas(sesion):
        seq_hasta = int(ancla.seq_hasta)
        if seq_hasta > ultimo_seq:
            return alterada(ultimo_seq + 1)
        if seq_hasta == 0:
            continue
        if await repositorio.hash_de(sesion, seq_hasta) != bytes(ancla.hash):
            return alterada(seq_hasta)
    return Verificacion(
        primer_seq_alterado=None,
        registros=ultimo_seq,
        ultimo_hash=None if ultimo_seq == 0 else hash_previo,
    )


@dataclass(frozen=True)
class Ancla:
    fecha: date
    seq_hasta: int
    hash: bytes


async def anclar(
    sesion: AsyncSession, fecha: date, cierre: datetime, publicada_en: datetime
) -> Ancla | None:
    """Ancla de ``fecha``: el ultimo registro ocurrido antes de ``cierre`` (el fin de ese dia en
    Lima), aunque despues ya haya otros. Devuelve el ancla solo si **este** llamado la creo.

    ``publicada_en`` se guarda al crearla porque ``kuntur_app`` no puede hacer UPDATE en
    ``auditoria_ancla`` (E06 §1 regla 6): quien llama encola el correo a ``admin_ti`` en esta
    misma transaccion, asi que ancla y correo existen los dos o ninguno.
    """
    await repositorio.tomar_candado(sesion)  # que nadie agregue un registro a la mitad
    ultimo = await repositorio.ultimo_antes(sesion, cierre)
    seq, hash_ = ultimo if ultimo is not None else (0, HASH_INICIAL)
    if not await repositorio.guardar_ancla(sesion, fecha, seq, hash_, publicada_en):
        return None
    _registro.info("auditoria_anclada", seq_hasta=seq)
    return Ancla(fecha=fecha, seq_hasta=seq, hash=hash_)


async def anclar_dia(sesion: AsyncSession, fecha: date) -> bool:
    """Guarda el ancla de ``fecha`` con el ultimo registro de la cadena. Idempotente.

    Una cadena vacia se ancla con ``seq_hasta = 0`` y el hash inicial: tambien prueba algo (que no
    habia registros).
    """
    await repositorio.tomar_candado(sesion)  # que nadie agregue un registro a la mitad
    ultimo = await repositorio.ultimo(sesion)
    seq, hash_ = ultimo if ultimo is not None else (0, HASH_INICIAL)
    nueva = await repositorio.guardar_ancla(sesion, fecha, seq, hash_)
    if nueva:
        _registro.info("auditoria_anclada", seq_hasta=seq)
    return nueva
