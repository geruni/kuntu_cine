"""Trabajo ``expirar_apartados`` (E02 §9, cada 5 s; E09 §4.3)."""

from typing import Any

import structlog

from kuntur.inventario import servicio
from kuntur.plataforma import vivo

_registro = structlog.get_logger("kuntur.inventario")


async def expirar_apartados(ctx: Any) -> bool:
    """Libera los apartados vencidos, una transaccion por apartado.

    La parte de compras (compra ``cobrada``, intento en proceso con ``pago_gracia_seg``, compra
    ``iniciada`` → ``expirada``) llega con ``compras`` (T-023). Devuelve ``True`` si el lote vino
    lleno: el worker sigue sin esperar.
    """
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        candidatos = await servicio.vencidos(sesion, ahora)
    canal_vivo = ctx.extras.get("vivo") or vivo.Vivo(ctx.redis)
    ctx.extras["vivo"] = canal_vivo
    liberados = 0
    for apartado_id in candidatos:
        async with ctx.bd.transaccion() as sesion:
            ap = await servicio.apartado_de(sesion, apartado_id)
            cambios = await servicio.liberar_apartado(sesion, apartado_id, "vencido", ahora)
        if cambios is None or ap is None:
            continue
        liberados += 1
        # Despues del COMMIT: el aviso en vivo es de mejor esfuerzo (E03 §7.6).
        await canal_vivo.publicar(
            f"funcion:{ap.funcion_id}",
            "asientos.cambiados",
            {"cambios": [c.a_json() for c in cambios]},
        )
    if liberados:
        _registro.info("apartados_vencidos", cantidad=liberados)
    return len(candidatos) >= servicio.LOTE_EXPIRAR
