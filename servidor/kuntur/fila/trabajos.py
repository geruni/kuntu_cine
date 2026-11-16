"""Trabajo ``admitir_fila`` (E02 §9, cada 1 s; E09 §6.3 a §6.5)."""

from typing import Any

import structlog

from kuntur.fila import servicio

_registro = structlog.get_logger("kuntur.fila")


async def admitir_fila(ctx: Any) -> None:
    """Un ``tick`` por ambito vivo. T-037 agrega, antes del ``tick`` de cada preventa, la
    apertura en PostgreSQL (``programada → abierta``, funciones ``→ en_preventa``), el ritmo de
    la preventa y la pausa o el agotado de E09 §6.5.

    Un ambito que falla no detiene a los demas. Sin Redis no hay nada que admitir: el ciclo
    siguiente sigue donde quedo (la cubeta acumula a lo sumo 5 s, E09 §6.4).
    """
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        cfg = await servicio.configuracion(sesion)
        vivos = await servicio.ambitos_vivos(sesion)
    for ambito in vivos:
        try:
            await servicio.tick(ctx.redis, ambito, vivos, cfg, ahora)
        except servicio.FALLAS_REDIS:
            _registro.warning("fila_tick_sin_redis", ambito_general=ambito == servicio.GENERAL)
