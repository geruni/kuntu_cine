"""Trabajo ``emitir_comprobantes`` (cada 2 s; E02 §9, E09 §17.1).

- **Registrar → ``COMMIT`` → llamar → registrar el resultado.** En una transaccion se toman los
  pendientes (``FOR UPDATE SKIP LOCKED``), se numeran los que aun no tienen numero y se reservan
  (``proximo_intento_en`` = ahora + ``RESERVA``) para que otro ``worker`` no los envie a la vez.
  Despues del ``COMMIT`` se llama al proveedor, hasta 5 en paralelo.
- **Sin huecos:** el numero se asigna una sola vez, en la misma transaccion que lo guarda. Un
  reintento (o el envio despues de una caida) usa **el mismo** ``(serie, numero)``, que es la
  clave de idempotencia del proveedor (E08 §5.5).
- Una nota de credito espera a que su comprobante afectado este ``emitido``: el proveedor rechaza
  una nota sobre un documento que no conoce. No se numera mientras espera.
- Un error del proveedor suma un intento y espera ``min(2^intentos s, 5 min)``.
"""

import asyncio
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

import structlog

from kuntur.comprobantes import dominio, repositorio, servicio
from kuntur.comprobantes.puertos import (
    DocumentoAfectado,
    DocumentoFiscal,
    Linea,
    ProveedorComprobantes,
    ResultadoEmision,
)
from kuntur.notificaciones import fachada as notificaciones
from kuntur.plataforma import outbox
from kuntur.plataforma.errores import ErrorDeProveedor
from kuntur.plataforma.reloj import ZONA_LIMA

LOTE = 20
PARALELO = 5
RESERVA = timedelta(seconds=60)  # mas que el tiempo limite del proveedor (3 s + 10 s)
ESPERA_AFECTADO = timedelta(seconds=2)

_registro = structlog.get_logger("kuntur.comprobantes")


@dataclass(frozen=True)
class _Envio:
    comprobante_id: UUID
    documento: DocumentoFiscal


async def _preparar(ctx: Any) -> tuple[list[_Envio], bool]:
    ahora = ctx.reloj.ahora()
    envios: list[_Envio] = []
    rechazar: list[UUID] = []
    async with ctx.bd.transaccion() as sesion:
        lote = await repositorio.pendientes(sesion, ahora, LOTE)
        for c in lote:
            afectado = None
            if c.tipo == "nota_credito":
                afectado = await repositorio.obtener(sesion, c.comprobante_afectado_id)
                assert afectado is not None  # noqa: S101 (FK)
                if afectado.estado == "rechazado":
                    rechazar.append(c.id)
                    continue
                if afectado.estado != "emitido":
                    await repositorio.posponer(sesion, c.id, ahora + ESPERA_AFECTADO)
                    continue
            serie, numero = c.serie, c.numero
            if numero is None:
                serie = dominio.serie_de(c.tipo, None if afectado is None else afectado.tipo)
                numero = await repositorio.siguiente_numero(sesion, serie, c.tipo)
                await repositorio.numerar(sesion, c.id, serie, numero)
            await repositorio.posponer(sesion, c.id, ahora + RESERVA)
            envios.append(
                _Envio(
                    c.id,
                    DocumentoFiscal(
                        tipo=c.tipo,
                        serie=serie,
                        numero=numero,
                        fecha_emision=ahora.astimezone(ZONA_LIMA).date(),
                        total_centimos=c.total_centimos,
                        base_imponible_centimos=c.base_imponible_centimos,
                        igv_centimos=c.igv_centimos,
                        es_gratuita=c.es_gratuita,
                        lineas=[Linea(**li) for li in c.detalle["lineas"]],
                        receptor_doc_tipo=c.receptor_doc_tipo,
                        # Se descifra solo para enviarlo; nunca se registra.
                        receptor_doc_numero=servicio.receptor_en_claro(c),
                        receptor_nombre=c.receptor_nombre,
                        documento_afectado=None
                        if afectado is None
                        else DocumentoAfectado(afectado.tipo, afectado.serie, afectado.numero),
                        clave_idempotencia=c.clave_idempotencia,
                    ),
                )
            )
        for cid in rechazar:
            await _resolver(sesion, cid, "rechazado", None, {"motivo": "afectado_rechazado"}, ahora)
    return envios, len(lote) >= LOTE


async def _resolver(
    sesion: Any,
    comprobante_id: UUID,
    estado: str,
    referencia: str | None,
    respuesta: dict[str, Any],
    ahora: Any,
) -> None:
    fila = await repositorio.resolver(sesion, comprobante_id, estado, referencia, respuesta, ahora)
    if fila is None:
        return
    if estado == "emitido":
        await outbox.publicar(
            sesion,
            "comprobante.emitido",
            fila.id,
            {
                "comprobante_id": str(fila.id),
                "compra_id": None if fila.compra_id is None else str(fila.compra_id),
                "tipo": fila.tipo,
                "serie": fila.serie,
                "numero": fila.numero,
            },
            ahora=ahora,
        )
    else:
        # Lo revisa finanzas (E09 §17.1), en esta misma transaccion.
        _registro.error(
            "comprobante_rechazado", comprobante_id=str(fila.id), motivo=respuesta.get("motivo")
        )
        await notificaciones.avisar_finanzas(
            sesion,
            "comprobante.rechazado",
            {"comprobante_id": str(fila.id), "tipo": fila.tipo},
            f"comprobante.rechazado:{fila.id}",
            ahora,
        )


async def _enviar(ctx: Any, proveedor: ProveedorComprobantes, envio: _Envio) -> None:
    resultado: ResultadoEmision | None = None
    try:
        resultado = await proveedor.emitir(envio.documento)
    except ErrorDeProveedor:
        _registro.warning("comprobante_sin_respuesta", comprobante_id=str(envio.comprobante_id))
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        if resultado is None:
            fila = await repositorio.obtener(sesion, envio.comprobante_id)
            if fila is not None and fila.estado == "pendiente":
                await repositorio.fallo(
                    sesion, envio.comprobante_id, ahora + dominio.espera(fila.intentos + 1)
                )
            return
        await _resolver(
            sesion,
            envio.comprobante_id,
            "emitido" if resultado.estado == "aceptado" else "rechazado",
            resultado.referencia,
            resultado.respuesta,
            ahora,
        )


async def emitir_comprobantes(ctx: Any) -> bool:
    """Devuelve ``True`` si el lote vino lleno (el worker sigue sin esperar)."""
    proveedor: ProveedorComprobantes | None = ctx.extras.get("comprobantes")
    if proveedor is None:
        return False
    envios, lleno = await _preparar(ctx)
    limite = asyncio.Semaphore(PARALELO)

    async def uno(envio: _Envio) -> None:
        async with limite:
            try:
                await _enviar(ctx, proveedor, envio)
            except Exception:
                # El comprobante sigue reservado: vuelve a salir cuando venza la reserva.
                _registro.exception("comprobante_fallo", comprobante_id=str(envio.comprobante_id))

    await asyncio.gather(*(uno(e) for e in envios))
    return lleno
