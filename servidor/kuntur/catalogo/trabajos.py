"""Trabajo ``actualizar_estados_funcion`` (E02 §9, cada 60 s; E05 §2.4)."""

from typing import Any

import structlog

from kuntur.catalogo import servicio

_registro = structlog.get_logger("kuntur.catalogo")


async def actualizar_estados_funcion(ctx: Any) -> bool:
    """``programada → en_venta → en_curso → finalizada`` segun el reloj de negocio.

    La apertura de preventas (``programada → en_preventa``) y el cierre de las preventas cuyas
    funciones ya empezaron son de ``admitir_fila`` y de las preventas (T-037).
    """
    async with ctx.bd.transaccion() as sesion:
        cambios = await servicio.actualizar_estados(sesion, ctx.reloj.ahora())
    if any(cambios.values()):
        _registro.info("estados_funcion", **cambios)
    return False
