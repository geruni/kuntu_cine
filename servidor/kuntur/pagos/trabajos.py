"""Trabajo ``procesar_reembolsos`` (cada 30 s; E02 §9, E09 §5.8).

- **Registrar → ``COMMIT`` → llamar → registrar el resultado.** El reembolso pasa a
  ``en_proceso`` en su propia transaccion; la pasarela se llama sin ninguna abierta.
- La clave hacia la pasarela es ``reembolso.id``: un reintento, o la consulta tras una caida, usa
  **la misma**, asi que la pasarela nunca devuelve dos veces (F18).
- Primero se revisan los ``en_proceso`` de mas de 2 min (el proceso cayo a mitad: F17, F18):
  si la pasarela ya lo tiene, se completa; si no, vuelve a ``pendiente`` y se envia en esta misma
  vuelta.
- Un reembolso por transaccion: la falla de uno no frena a los demas.
"""

from datetime import timedelta
from typing import Any

import structlog

from kuntur.pagos import reembolsos
from kuntur.pagos.puertos import ResultadoReembolso
from kuntur.pagos.servicio import ServicioPagos, SinRespuesta
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor
from kuntur.plataforma.fallas import FallaInyectada

LOTE = 100
EN_PROCESO_MAX_SEG = 120  # E09 §5.8: "en_proceso con mas de 2 min"
ESPERA_BASE_SEG = 30  # proximo_intento_en = ahora + min(30 s × 2^intentos, 1 h)
ESPERA_MAX_SEG = 3600
INTENTOS_MAX = 10

_registro = structlog.get_logger("kuntur.pagos")


def espera(intentos: int) -> timedelta:
    return timedelta(seconds=min(ESPERA_BASE_SEG * 2**intentos, ESPERA_MAX_SEG))


async def _completar(ctx: Any, reembolso_id: Any, r: ResultadoReembolso) -> None:
    async with ctx.bd.transaccion() as sesion:
        await reembolsos.completar(sesion, reembolso_id, r.referencia_pasarela, ctx.reloj.ahora())


async def _recuperar(ctx: Any, servicio: ServicioPagos) -> None:
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        atascados = await reembolsos.en_proceso_antes_de(
            sesion, ahora - timedelta(seconds=EN_PROCESO_MAX_SEG), LOTE
        )
    for r in atascados:
        try:
            hecho = await servicio.consultar_reembolso(str(r.id))
        except (ErrorDeNegocio, SinRespuesta, ErrorDeProveedor):
            _registro.warning("reembolso_sin_pasarela")
            return
        if hecho is not None and hecho.estado == "completado":
            await _completar(ctx, r.id, hecho)
        elif hecho is None:
            # La pasarela no lo recibio: se vuelve a enviar con la misma clave.
            async with ctx.bd.transaccion() as sesion:
                await reembolsos.devolver(sesion, r.id, ctx.reloj.ahora(), None)


async def _enviar(ctx: Any, servicio: ServicioPagos, r: reembolsos.Reembolso) -> None:
    if r.medio == "efectivo":
        # Lo paga un cajero (E07 §6, RN-27).
        async with ctx.bd.transaccion() as sesion:
            await reembolsos.a_taquilla(sesion, r.id)
        return
    async with ctx.bd.transaccion() as sesion:
        intentos = await reembolsos.tomar(sesion, r.id, ctx.reloj.ahora())
    if intentos is None:
        return
    await ctx.fallas.punto("antes_de_reembolsar")
    error: str | None = None
    definitivo = False
    resultado: ResultadoReembolso | None = None
    try:
        assert r.cargo_referencia is not None  # noqa: S101 (CHECK de E06 §7)
        resultado = await servicio.reembolsar(
            clave_idempotencia=str(r.id),
            referencia_pasarela=r.cargo_referencia,
            monto_centimos=r.monto_centimos,
        )
    except ErrorDeProveedor as exc:
        error, definitivo = "pasarela_rechazo", not exc.reintentable
    except (SinRespuesta, ErrorDeNegocio):
        error = "pasarela_sin_respuesta"
    await ctx.fallas.punto("despues_de_reembolsar")
    if resultado is not None:
        if resultado.estado == "completado":
            await _completar(ctx, r.id, resultado)
        elif resultado.estado == "rechazado":
            async with ctx.bd.transaccion() as sesion:
                await reembolsos.a_revision(sesion, r.id, "pasarela_rechazo", ctx.reloj.ahora())
        # 'pendiente': sigue en_proceso; lo consulta _recuperar o lo completa el aviso.
        return
    async with ctx.bd.transaccion() as sesion:
        if definitivo or intentos >= INTENTOS_MAX:
            # Reintentar con la misma clave no lo arregla: lo revisa finanzas (a_revision le
            # deja la notificacion). Queda fuera de INV-09.
            await reembolsos.a_revision(
                sesion, r.id, error or "pasarela_rechazo", ctx.reloj.ahora()
            )
            _registro.error("reembolso_requiere_revision", reembolso_id=str(r.id))
        else:
            await reembolsos.devolver(sesion, r.id, ctx.reloj.ahora() + espera(intentos), error)


async def procesar_reembolsos(ctx: Any) -> bool:
    """Devuelve ``True`` si el lote vino lleno (el worker sigue sin esperar)."""
    servicio: ServicioPagos | None = ctx.extras.get("pagos")
    if servicio is None:
        return False
    await _recuperar(ctx, servicio)
    async with ctx.bd.transaccion() as sesion:
        lote = await reembolsos.pendientes(sesion, ctx.reloj.ahora(), LOTE)
    for r in lote:
        try:
            await _enviar(ctx, servicio, r)
        except FallaInyectada:
            raise  # un punto de falla 'abortar' se ve igual que en la API
        except Exception:
            _registro.exception("reembolso_fallo", reembolso_id=str(r.id))
    return len(lote) >= LOTE
