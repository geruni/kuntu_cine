"""Trabajo ``enviar_correos`` (cada 2 s; E02 §9, E09 §17.1).

Igual que ``emitir_comprobantes``: en una transaccion se toman los pendientes (lotes de 20,
``FOR UPDATE SKIP LOCKED``), se arma cada correo (plantilla + lo que aportan compras o
comprobantes, como el PDF) y se reservan 60 s; despues del ``COMMIT`` se envian, hasta 5 a la vez,
con su ``clave_idempotencia`` (``Message-ID``). Un error suma un intento y espera
``min(2^intentos s, 5 min)``; a los 10 intentos, o si reintentar no sirve, queda ``fallido``.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from uuid import UUID

import structlog

from kuntur.notificaciones import plantillas, repositorio, servicio
from kuntur.notificaciones.puertos import Adjunto, ServicioCorreo
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.errores import ErrorDeProveedor

LOTE = 20
PARALELO = 5
INTENTOS_MAX = 10
RESERVA = timedelta(seconds=60)  # mas que el tiempo limite del correo (15 s)
ESPERA_MAX = timedelta(minutes=5)

# Que aporta cada plantilla al enviarse: (contexto registrado, campo de ``datos`` con su id).
CONTEXTO: dict[str, tuple[str, str] | None] = {
    "compra_completada": ("compra", "compra_id"),
    "compra_fallida": ("compra", "compra_id"),
    "compra_reembolsando": ("compra", "compra_id"),
    "compra_reembolsada": ("compra", "compra_id"),
    "reembolso_en_taquilla": ("compra", "compra_id"),
    "comprobante_emitido": ("comprobante", "comprobante_id"),
    "aprobacion_pendiente": None,
    "reventa_publicada": ("oferta", "oferta_id"),
    "reventa_vendida": ("oferta", "oferta_id"),
    "reventa_expirada": ("oferta", "oferta_id"),
    "funcion_cancelada": ("opcion", "opcion_id"),
    "cortesia_emitida": ("cortesia", "cortesia_id"),
    "ancla_auditoria": None,
    "reclamo_constancia": ("reclamo", "reclamo_id"),
    "reclamo_respuesta": ("reclamo", "reclamo_id"),
}

# Plantillas que muestran tal cual campos de ``datos`` (no hay entidad de la que leerlos): el ancla
# lleva su fecha, su ``seq`` y su hash, que son justamente lo que debe salir de la base.
CAMPOS_DIRECTOS: dict[str, tuple[str, ...]] = {
    "ancla_auditoria": ("fecha", "seq_hasta", "hash"),
}

_registro = structlog.get_logger("kuntur.notificaciones")


def espera(intentos: int) -> timedelta:
    return ESPERA_MAX if intentos >= 9 else min(timedelta(seconds=2**intentos), ESPERA_MAX)


@dataclass(frozen=True)
class _Correo:
    correo_id: UUID
    clave: str
    destino: str = field(repr=False)
    asunto: str = field(repr=False)
    html: str = field(repr=False)
    texto: str = field(repr=False)
    adjuntos: list[Adjunto] = field(default_factory=list, repr=False)


async def _armar(sesion: Any, fila: Any) -> _Correo:
    datos = fila.datos
    valores: dict[str, str] = {"enlace": servicio.config().url_publica or "/"}
    if datos.get("monto_centimos") is not None:
        valores["monto"] = a_texto(int(datos["monto_centimos"]))
    if datos.get("tipo") is not None:
        valores["tipo"] = str(datos["tipo"])
    for campo in CAMPOS_DIRECTOS.get(fila.plantilla, ()):
        valores[campo] = str(datos[campo])
    adjuntos: list[Adjunto] = []
    origen = CONTEXTO[fila.plantilla]
    if origen is not None:
        nombre, campo = origen
        fuente = servicio.config().contextos[nombre]
        aportado = await fuente(sesion, UUID(str(datos[campo])))
        if aportado is None:
            raise LookupError(f"{nombre} sin datos para el correo")
        valores.update(aportado[0])
        adjuntos = aportado[1]
    armado = plantillas.armar(fila.plantilla, **valores)
    return _Correo(
        correo_id=fila.id,
        clave=fila.clave_idempotencia,
        destino=servicio.destino_en_claro(bytes(fila.destino_cifrado)),
        asunto=armado.asunto,
        html=armado.html,
        texto=armado.texto,
        adjuntos=adjuntos,
    )


async def _preparar(ctx: Any) -> tuple[list[_Correo], bool]:
    ahora = ctx.reloj.ahora()
    listos: list[_Correo] = []
    async with ctx.bd.transaccion() as sesion:
        lote = await repositorio.correos_pendientes(sesion, ahora, LOTE)
        for fila in lote:
            try:
                listos.append(await _armar(sesion, fila))
            except Exception:
                # Sin el contenido (lleva el correo y datos de la compra): solo cual y por que.
                _registro.exception("correo_no_se_pudo_armar", correo_id=str(fila.id))
                await repositorio.correo_fallo(
                    sesion, fila.id, ahora + espera(fila.intentos + 1), INTENTOS_MAX, False
                )
                continue
            await repositorio.reservar_correo(sesion, fila.id, ahora + RESERVA)
    return listos, len(lote) >= LOTE


async def _enviar(ctx: Any, servicio_correo: ServicioCorreo, c: _Correo) -> None:
    error: ErrorDeProveedor | None = None
    try:
        await servicio_correo.enviar(
            destino=c.destino,
            asunto=c.asunto,
            html=c.html,
            texto=c.texto,
            adjuntos=c.adjuntos,
            clave_idempotencia=c.clave,
        )
    except ErrorDeProveedor as exc:
        error = exc
    ahora = ctx.reloj.ahora()
    async with ctx.bd.transaccion() as sesion:
        if error is None:
            await repositorio.correo_enviado(sesion, c.correo_id, ahora)
            return
        _registro.warning("correo_no_enviado", correo_id=str(c.correo_id))
        intentos = (await repositorio.correos_intentos(sesion, c.correo_id)) or 0
        await repositorio.correo_fallo(
            sesion,
            c.correo_id,
            ahora + espera(intentos + 1),
            INTENTOS_MAX,
            not error.reintentable,
        )


async def enviar_correos(ctx: Any) -> bool:
    """Devuelve ``True`` si el lote vino lleno (el worker sigue sin esperar)."""
    servicio_correo: ServicioCorreo | None = ctx.extras.get("correo")
    if servicio_correo is None:
        return False
    listos, lleno = await _preparar(ctx)
    limite = asyncio.Semaphore(PARALELO)

    async def uno(c: _Correo) -> None:
        async with limite:
            try:
                await _enviar(ctx, servicio_correo, c)
            except Exception:
                # Sigue reservado: vuelve a salir cuando venza la reserva.
                _registro.exception("correo_fallo", correo_id=str(c.correo_id))

    await asyncio.gather(*(uno(c) for c in listos))
    return lleno
