"""Pagos: lo unico que otros modulos (y ``principal``) importan de aqui (E03 §5).

Hoy: el puerto ``PasarelaPagos`` con su adaptador simulado, las llamadas con tiempos, reintentos y
cortacircuitos (``ServicioPagos``) y el registro de ``intento_pago`` (T-021); el aviso de la
pasarela, el pago sin compra y la confirmacion de reembolsos (T-024).

``compras`` usa solo esta fachada: nunca un adaptador (CA-RNF-COM-02-1).
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.pagos import conciliacion, reembolsos, repositorio
from kuntur.pagos.adaptadores.simulada import PasarelaSimulada
from kuntur.pagos.avisos import Receptor, aplicar_cargo, registrar_receptor
from kuntur.pagos.conciliacion import conciliar_dia, conciliar_dia_o_503
from kuntur.pagos.puertos import (
    AvisoPasarela,
    FirmaInvalida,
    PasarelaPagos,
    ResultadoCargo,
    ResultadoReembolso,
)
from kuntur.pagos.reembolsos import (
    Reembolso,
    ReembolsoExcedido,
    compras_con_reembolso_atascado,
    pagar_en_taquilla,
    registrar_pago_sin_compra,
    solicitar_reembolso,
)
from kuntur.pagos.repositorio import IntentoPago
from kuntur.pagos.servicio import (
    ServicioPagos,
    SinRespuesta,
    Tiempos,
    aplicar_resultado,
    huella_peticion,
    misma_peticion,
    registrar_efectivo,
    registrar_intento,
)
from kuntur.pagos.trabajos import procesar_reembolsos
from kuntur.plataforma.config import Config
from kuntur.plataforma.cortacircuitos import Cortacircuitos
from kuntur.plataforma.reloj import Reloj

__all__ = [
    "AvisoPasarela",
    "FirmaInvalida",
    "IntentoPago",
    "PasarelaPagos",
    "Receptor",
    "Reembolso",
    "ReembolsoExcedido",
    "ResultadoCargo",
    "ResultadoReembolso",
    "ServicioPagos",
    "SinRespuesta",
    "Tiempos",
    "aplicar_cargo",
    "aplicar_resultado",
    "compras_con_reembolso_atascado",
    "conciliacion",
    "conciliar_dia",
    "conciliar_dia_o_503",
    "crear_pasarela",
    "crear_servicio_pagos",
    "entradas_de_reembolso",
    "hay_reembolsos_sin_completar",
    "huella_peticion",
    "intento",
    "intento_por_clave",
    "intentos_de_compra",
    "intentos_en_proceso_antes_de",
    "medios_aprobados",
    "misma_peticion",
    "pagar_en_taquilla",
    "procesar_reembolsos",
    "rechazados_de_compras",
    "reembolso",
    "reembolso_por_clave",
    "reembolsos",
    "reembolsos_de_compra",
    "reembolsos_entre",
    "registrar_efectivo",
    "registrar_intento",
    "registrar_pago_sin_compra",
    "registrar_receptor",
    "solicitar_reembolso",
    "totales_por_medio",
    "vista_reembolso",
    "vista_reembolso_finanzas",
]

NOMBRE_CORTACIRCUITOS = "pasarela"  # E02 §13: kc:cortacircuitos:pasarela


def crear_pasarela(config: Config) -> PasarelaPagos | None:
    """El adaptador de ``KC_PASARELA``. ``None`` si no hay pasarela configurada.

    ``PasarelaMercadoPago`` es opcional (T-059, AV-11): pedirla sin tenerla es un error de
    configuracion, no una razon para cobrar con otra.
    """
    if config.pasarela == "mercadopago":
        raise RuntimeError("KC_PASARELA=mercadopago aun no tiene adaptador (T-059)")
    if not config.pasarela_url:
        return None
    return PasarelaSimulada(
        config.pasarela_url,
        config.pasarela_clave_secreta.get_secret_value(),
        config.pasarela_secreto_webhook.get_secret_value(),
    )


def crear_servicio_pagos(config: Config, redis: Any, reloj: Reloj) -> ServicioPagos | None:
    pasarela = crear_pasarela(config)
    if pasarela is None:
        return None
    return ServicioPagos(pasarela, Cortacircuitos(NOMBRE_CORTACIRCUITOS, redis, reloj))


async def intento(
    sesion: AsyncSession, intento_id: UUID, *, para_actualizar: bool = False
) -> IntentoPago | None:
    return await repositorio.obtener(sesion, intento_id, para_actualizar=para_actualizar)


async def intento_por_clave(
    sesion: AsyncSession, compra_id: UUID, clave_idempotencia: UUID
) -> IntentoPago | None:
    return await repositorio.por_clave(sesion, compra_id, clave_idempotencia)


async def intentos_en_proceso_antes_de(
    sesion: AsyncSession, limite_en: datetime, n: int
) -> list[IntentoPago]:
    return await repositorio.en_proceso_antes_de(sesion, limite_en, n)


async def intentos_de_compra(sesion: AsyncSession, compra_id: UUID) -> list[IntentoPago]:
    return await repositorio.de_compra(sesion, compra_id)


async def rechazados_de_compras(
    sesion: AsyncSession, compra_ids: list[UUID], desde: datetime
) -> list[tuple[bytes, datetime]]:
    """(huella_peticion, resuelto_en) de los intentos rechazados despues de ``desde`` (R2 y R5 de
    antifraude, por medio de compras)."""
    if not compra_ids:
        return []
    filas = await repositorio.rechazados_de_compras(sesion, compra_ids, desde)
    return [(bytes(f.huella_peticion), f.resuelto_en) for f in filas]


async def hay_reembolsos_sin_completar(sesion: AsyncSession, compra_ids: Sequence[UUID]) -> bool:
    """Para el borrado de cuenta (E10 §7.2, S-37): algun reembolso de esas compras sin
    completar. Cubre tambien el pago al vendedor de una reventa (va sobre su propia compra)."""
    return await reembolsos.hay_sin_completar(sesion, compra_ids)


async def reembolsos_de_compra(sesion: AsyncSession, compra_id: UUID) -> list[Reembolso]:
    return await reembolsos.de_compra(sesion, compra_id)


def vista_reembolso(r: Reembolso) -> dict[str, Any]:
    return reembolsos.vista(r)


async def reembolso(sesion: AsyncSession, reembolso_id: UUID) -> Reembolso | None:
    return await reembolsos.obtener(sesion, reembolso_id)


async def reembolso_por_clave(sesion: AsyncSession, clave: str) -> Reembolso | None:
    return await reembolsos.por_clave(sesion, clave)


async def entradas_de_reembolso(sesion: AsyncSession, reembolso_id: UUID) -> set[UUID]:
    return await reembolsos.entradas_de(sesion, reembolso_id)


def vista_reembolso_finanzas(r: Reembolso) -> dict[str, Any]:
    return reembolsos.vista_finanzas(r)


async def reembolsos_entre(
    sesion: AsyncSession, estado: str | None, desde: datetime | None, hasta: datetime | None
) -> list[Reembolso]:
    """Para ``GET /admin/reembolsos`` y ``reembolsos.csv``."""
    return await reembolsos.listar(sesion, estado, desde, hasta)


async def medios_aprobados(sesion: AsyncSession, compra_ids: list[UUID]) -> dict[UUID, str]:
    """El medio del intento aprobado de cada compra (``ventas.csv``)."""
    return await repositorio.medios_aprobados(sesion, compra_ids)


async def totales_por_medio(sesion: AsyncSession, compra_ids: list[UUID]) -> list[Any]:
    """Para el panel (``reportes``, RF-GER-12): por medio del intento aprobado de esas compras,
    ``medio, compras, total_centimos`` (el intento aprobado cobra el total de la compra)."""
    return await repositorio.totales_por_medio(sesion, compra_ids)
