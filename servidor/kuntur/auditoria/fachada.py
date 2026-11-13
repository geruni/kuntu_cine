"""Auditoria encadenada (RF-ADM-03, E09 §12). Lo unico que otros modulos importan de ``auditoria``.

``registrar`` va **dentro de la transaccion del cambio**: si el cambio se revierte, el registro
tampoco existe. Un candado de transaccion (``pg_advisory_xact_lock``) hace que los ``seq`` sean
consecutivos sin huecos aunque varias peticiones registren a la vez.
"""

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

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

__all__ = ["SISTEMA", "Actor", "anclar_dia", "registrar", "verificar_cadena"]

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


async def verificar_cadena(sesion: AsyncSession) -> int | None:
    """Primer ``seq`` que no cuadra, o ``None`` si la cadena y sus anclas estan intactas.

    Detecta: un registro alterado (su hash no coincide), un hueco o un registro borrado en medio
    (``seq`` no consecutivo o ``hash_anterior`` distinto), y el final borrado o reescrito (un ancla
    apunta a un ``seq`` que ya no existe o cuyo hash cambio).
    """
    esperado = 1
    hash_previo = HASH_INICIAL
    async for fila in repositorio.recorrer(sesion):
        if int(fila.seq) != esperado or bytes(fila.hash_anterior) != hash_previo:
            return esperado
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
            return esperado
        hash_previo = calculado
        esperado += 1
    ultimo_seq = esperado - 1
    for ancla in await repositorio.anclas(sesion):
        seq_hasta = int(ancla.seq_hasta)
        if seq_hasta > ultimo_seq:
            return ultimo_seq + 1
        if seq_hasta == 0:
            continue
        if await repositorio.hash_de(sesion, seq_hasta) != bytes(ancla.hash):
            return seq_hasta
    return None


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
