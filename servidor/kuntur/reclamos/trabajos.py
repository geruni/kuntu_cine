"""Trabajo ``vigilar_reclamos`` (08:00 de Lima, E02 §9; CA-RNF-LEG-03-1).

Lo programa el ``worker`` como los demas de hora fija (``ejecucion_trabajo``). Una sola transaccion:
solo inserta bandejas, sin llamar a nadie. Correrlo dos veces (o con dos ``worker``) no repite
avisos: la clave de cada uno es ``reclamo.por_vencer:<reclamo_id>:<cuenta_id>``.
"""

from typing import Any

import structlog

from kuntur.reclamos import servicio

_registro = structlog.get_logger("kuntur.reclamos")


async def vigilar_reclamos(ctx: Any) -> None:
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        avisos = await servicio.vigilar(sesion, ahora)
    _registro.info("vigilar_reclamos", avisos_nuevos=avisos)
