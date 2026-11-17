"""Suscriptores de ``antifraude`` en la bandeja de salida (E03 §5, E08 §1.2). Los conectan
``principal`` y el ``worker`` al arrancar.

Idempotentes: cuentan hechos guardados en PostgreSQL y no repiten un bloqueo vigente ni una alerta
ya creada para la misma condicion. La hora es la del evento (el suscriptor no recibe el reloj).
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.antifraude import servicio
from kuntur.plataforma import outbox
from kuntur.plataforma.outbox import Evento


async def al_completar_compra(sesion: AsyncSession, evento: Evento) -> None:
    """R3 a R5."""
    await servicio.evaluar_compra(sesion, dict(evento.datos), evento.creado_en)


async def al_fallar_compra(sesion: AsyncSession, evento: Evento) -> None:
    """R2. El rechazo ya se evaluo al registrarlo (E09 §5.2); aqui se vuelve a mirar por si la
    compra fallo por otro camino. No cuenta dos veces: cuenta rechazos guardados."""
    cuenta = evento.datos.get("cuenta_id")
    if cuenta is None:
        return
    await servicio.evaluar_pagos_rechazados(sesion, UUID(str(cuenta)), evento.creado_en)


async def al_publicar_oferta(sesion: AsyncSession, evento: Evento) -> None:
    """R6 (duda 281: E03 §5 no lista este evento entre los de antifraude)."""
    vendedor = evento.datos.get("vendedor_cuenta_id")
    if vendedor is None:
        return
    await servicio.evaluar_reventa(sesion, UUID(str(vendedor)), evento.creado_en)


def registrar(registro: outbox.RegistroSuscriptores | None = None) -> None:
    """Idempotente: llamarlo dos veces (varias apps en un proceso de pruebas) no suscribe dos."""
    registro = registro or outbox.suscriptores
    for tipo, fn in (
        ("compra.completada", al_completar_compra),
        ("compra.fallida", al_fallar_compra),
        ("oferta.publicada", al_publicar_oferta),
    ):
        if fn not in registro.de(tipo):
            registro.suscribir(tipo, fn)
