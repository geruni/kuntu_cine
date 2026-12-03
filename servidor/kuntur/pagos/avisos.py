"""Aviso de la pasarela: ``POST /webhooks/pasarela/{pasarela}`` (E09 §5.5, E08 §5.3, RF-SIS-02).

- La firma se verifica sobre el cuerpo **exacto** recibido, en tiempo constante
  (``hmac.compare_digest``) y antes de interpretar el JSON: lo hace el adaptador
  (``verificar_aviso``). La ventana de ± 300 s es de hora real (duda 80).
- Un aviso repetido tiene un solo efecto: ``INSERT … ON CONFLICT (pasarela, evento_id) DO
  NOTHING``; y aunque se procese dos veces (cayo antes de marcarlo), lo que hace es idempotente.
- El resultado de un cobro lo aplica ``compras.procesar_resultado_pago`` (el mismo de la respuesta
  y de la conciliacion). ``compras`` esta por encima de ``pagos`` (E03 §4): se registra al
  arrancar con ``registrar_receptor`` (E03 §7.3).
- Ninguna transaccion queda abierta mientras se procesa: cada paso confirma la suya.
"""

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import structlog
import uuid6
from sqlalchemy import text

from kuntur.pagos import reembolsos, repositorio
from kuntur.pagos.puertos import AvisoPasarela, FirmaInvalida, ResultadoCargo
from kuntur.pagos.servicio import ServicioPagos
from kuntur.plataforma import metricas
from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.fallas import PuntosDeFalla
from kuntur.plataforma.reloj import Reloj

_registro = structlog.get_logger("kuntur.pagos")

Origen = Literal["respuesta", "aviso", "conciliacion"]
# compras.procesar_resultado_pago(intento_id, resultado, origen), ya con su entorno.
Receptor = Callable[[UUID, ResultadoCargo, Origen], Awaitable[None]]
_receptores: list[Receptor] = []


def registrar_receptor(receptor: Receptor) -> None:
    """``pagos.registrar_receptor(fn)`` de E03 §7.3: lo llama ``principal``."""
    _receptores[:] = [receptor]


@dataclass
class EntornoAvisos:
    bd: BaseDatos
    reloj: Reloj
    fallas: PuntosDeFalla
    servicio: ServicioPagos | None


def _clave_intento(cargo: ResultadoCargo) -> UUID | None:
    """La clave del cargo es ``intento_pago.id``; un cargo que no hizo el sistema trae otra."""
    try:
        return UUID(cargo.clave_idempotencia)
    except ValueError:
        return None


async def recibir_aviso(
    entorno: EntornoAvisos, pasarela: str, cabeceras: Mapping[str, str], cuerpo: bytes
) -> None:
    servicio = entorno.servicio
    if servicio is None or pasarela != servicio.nombre_pasarela:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No hay una pasarela con ese nombre.")
    try:
        aviso = servicio.pasarela.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)
    except FirmaInvalida:
        # Se registra sin el cuerpo ni la firma (E10) y se cuenta (CS-37; alerta FirmasInvalidas).
        metricas.m().avisos_firma_invalida.add(1, {"tipo": "webhook_pasarela"})
        _registro.warning("aviso_firma_invalida", pasarela=pasarela)
        raise ErrorDeNegocio("FIRMA_INVALIDA") from None

    ahora = entorno.reloj.ahora()
    async with entorno.bd.transaccion() as sesion:
        nuevo = (
            await sesion.execute(
                text(
                    "INSERT INTO webhook_pasarela (id, pasarela, evento_id, tipo, cuerpo, "
                    "recibido_en) VALUES (:id, :pasarela, :evento, :tipo, CAST(:cuerpo AS jsonb), "
                    ":ahora) ON CONFLICT (pasarela, evento_id) DO NOTHING RETURNING id"
                ),
                {
                    "id": uuid6.uuid7(),
                    "pasarela": pasarela,
                    "evento": aviso.evento_id,
                    "tipo": aviso.tipo,
                    "cuerpo": json.dumps(aviso.cuerpo),
                    "ahora": ahora,
                },
            )
        ).scalar_one_or_none()
        if nuevo is None:
            procesado = (
                await sesion.execute(
                    text(
                        "SELECT procesado_en FROM webhook_pasarela "
                        "WHERE pasarela = :pasarela AND evento_id = :evento"
                    ),
                    {"pasarela": pasarela, "evento": aviso.evento_id},
                )
            ).scalar_one_or_none()
            if procesado is not None:
                return  # repetido y ya procesado: 200 sin efecto
            # Recibido antes pero sin procesar (el proceso cayo): se procesa ahora.
    await entorno.fallas.punto("aviso_antes_de_procesar")
    await _procesar(entorno, servicio, aviso)
    async with entorno.bd.transaccion() as sesion:
        await sesion.execute(
            text(
                "UPDATE webhook_pasarela SET procesado_en = :ahora "
                "WHERE pasarela = :pasarela AND evento_id = :evento AND procesado_en IS NULL"
            ),
            {"pasarela": pasarela, "evento": aviso.evento_id, "ahora": entorno.reloj.ahora()},
        )


async def _procesar(entorno: EntornoAvisos, servicio: ServicioPagos, aviso: AvisoPasarela) -> None:
    if aviso.tipo in ("cargo.aprobado", "cargo.rechazado") and aviso.cargo is not None:
        await aplicar_cargo(
            entorno.bd, entorno.reloj, servicio.nombre_pasarela, aviso.cargo, "aviso"
        )
    elif aviso.tipo == "reembolso.completado" and aviso.reembolso is not None:
        async with entorno.bd.transaccion() as sesion:
            await reembolsos.confirmar_reembolso(
                sesion,
                aviso.reembolso.clave_idempotencia,
                aviso.reembolso.referencia_pasarela,
                entorno.reloj.ahora(),
            )
    else:
        _registro.info("aviso_ignorado", tipo=aviso.tipo)


async def aplicar_cargo(
    bd: BaseDatos,
    reloj: Reloj,
    pasarela: str,
    cargo: ResultadoCargo,
    origen: Origen,
    receptor: Receptor | None = None,
) -> str:
    """Lo comun al aviso y al paso C de ``conciliar_pagos`` (E09 §5.5 y §5.7 C).

    Con intento: ``procesar_resultado_pago`` (que sale sin hacer nada si ya no esta
    ``en_proceso``). Sin intento y aprobado: ``registrar_pago_sin_compra``. Devuelve que hizo.
    ``receptor``: el de quien llama (la conciliacion de ``compras``); si no, el registrado.
    """
    intento_id = _clave_intento(cargo)
    async with bd.transaccion() as sesion:
        intento = None if intento_id is None else await repositorio.obtener(sesion, intento_id)
        if intento is None:
            if cargo.estado != "aprobado":
                return "ignorado"
            creado = await reembolsos.registrar_pago_sin_compra(
                sesion, cargo, pasarela, reloj.ahora()
            )
            return "sin_compra" if creado is not None else "ya_registrado"
    if intento.estado != "en_proceso":
        return "ya_resuelto"
    receptor = receptor or (_receptores[0] if _receptores else None)
    if receptor is None:
        # Sin quien aplique el resultado no se puede procesar: el aviso queda sin marcar y la
        # pasarela lo reintenta.
        raise RuntimeError("pagos sin receptor de resultados (registrar_receptor)")
    await receptor(intento.id, cargo, origen)
    return "procesado"
