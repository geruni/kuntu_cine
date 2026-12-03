"""``/apartados``, ``/compras`` y ``/yo/compras`` (E07 §6; RF-CLI-05, 07, 08, 11, 26)."""

import base64
import binascii
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field

from kuntur.compras import cancelacion, flujo, manual, servicio
from kuntur.compras.esquemas import PedidoApartado, PedidoCompra, PedidoEleccion, PedidoPago
from kuntur.cuentas.fachada import Cliente, ConSesion, ConSesionAparte, Usuario, requiere
from kuntur.fila import fachada as fila
from kuntur.plataforma import bd, metricas
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(tags=["compras"])

# La sede se mira despues, con la del recurso leida de la base (E10 §3 regla 2).
Cajero = Annotated[Usuario, Depends(requiere("taquilla.vender"))]


def _entorno(request: Request) -> flujo.Entorno:
    entorno: flujo.Entorno = request.app.state.compras
    return entorno


def _despues(request: Request, sesion: Any, posterior: servicio.Posterior) -> None:
    """Avisos en vivo y cupo de la fila, solo si la transaccion se confirma (E03 §7.6)."""
    app = request.app

    async def avisar() -> None:
        if posterior.canal and posterior.cambios:
            await app.state.vivo.publicar(
                posterior.canal, "asientos.cambiados", {"cambios": posterior.cambios}
            )
        if posterior.compra is not None:
            await app.state.vivo.publicar(
                f"compra:{posterior.compra['compra_id']}", "compra.actualizada", posterior.compra
            )
        if posterior.cupo is not None:
            ambito, cuenta_id, hasta = posterior.cupo
            await fila.extender_cupo(app.state.redis, ambito, cuenta_id, hasta)

    bd.al_confirmar(sesion, avisar)


# --- apartados ---------------------------------------------------------------------------


@router.post("/apartados", status_code=201)
async def apartar(
    pedido: PedidoApartado, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    try:
        apartado, posterior = await servicio.apartar(
            sesion,
            request.app.state.redis,
            usuario,
            pedido.funcion_id,
            pedido.asiento_ids,
            request.app.state.reloj.ahora(),
        )
    except ErrorDeNegocio as exc:
        # E11 §6.2: el resultado es el codigo de E02 §11 (no_disponible, aislado, limite...).
        metricas.m().apartar.add(1, {"resultado": exc.codigo.lower()})
        raise

    async def contar() -> None:
        metricas.m().apartar.add(1, {"resultado": "ok"})  # solo si la transaccion se confirmo

    bd.al_confirmar(sesion, contar)
    _despues(request, sesion, posterior)
    return apartado


@router.get("/apartados/{apartado_id}")
async def obtener(apartado_id: UUID, usuario: ConSesion, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.obtener(sesion, usuario, apartado_id)


@router.delete("/apartados/{apartado_id}", status_code=204)
async def cancelar(
    apartado_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> Response:
    posterior = await servicio.cancelar(
        sesion, usuario, apartado_id, request.app.state.reloj.ahora()
    )
    _despues(request, sesion, posterior)
    return Response(status_code=204)


# --- compras -----------------------------------------------------------------------------


@router.post("/compras", status_code=201)
async def crear_compra(
    pedido: PedidoCompra, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await flujo.crear(
        sesion,
        _entorno(request),
        usuario,
        flujo.PedidoCompra(
            apartado_id=pedido.apartado_id,
            items=[(i.asiento_id, i.tipo_entrada) for i in pedido.items],
            comprobante_tipo=pedido.comprobante.tipo,
            dni=pedido.comprobante.dni,
            ruc=pedido.comprobante.ruc,
            razon_social=pedido.comprobante.razon_social,
            correo_entrega=pedido.correo_entrega,
        ),
        request.app.state.reloj.ahora(),
    )


@router.get("/compras/{compra_id}")
async def ver_compra(
    compra_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await flujo.ver(sesion, _entorno(request), usuario, compra_id)


@router.post("/compras/{compra_id}/pagos")
async def pagar(
    compra_id: UUID,
    pedido: PedidoPago,
    usuario: ConSesionAparte,
    request: Request,
    idempotency_key: Annotated[UUID, Header()],
) -> JSONResponse:
    """Sin ``SesionBD``: cada paso abre y confirma su propia transaccion, y la pasarela se llama
    con ninguna abierta (E09 §5.1). La sesion tambien se valida aparte (``ConSesionAparte``)."""
    respuesta = await flujo.pagar(
        _entorno(request),
        usuario,
        compra_id,
        clave=idempotency_key,
        medio=pedido.medio,
        token=pedido.token,
        monto_recibido=pedido.monto_recibido,
    )
    return JSONResponse(respuesta.compra, status_code=respuesta.estado)


@router.post("/compras/{compra_id}/cancelacion")
async def cancelar_compra(
    compra_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """RF-CLI-16. No llama a la pasarela: crea el reembolso y lo envia ``procesar_reembolsos``."""
    entorno = _entorno(request)
    compra, avisos = await flujo.cancelar(
        sesion, entorno, usuario, compra_id, request.app.state.reloj.ahora()
    )

    async def avisar() -> None:
        await flujo.publicar(entorno, avisos)

    bd.al_confirmar(sesion, avisar)
    return compra


# --- historial ---------------------------------------------------------------------------


def _leer_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    if cursor is None:
        return None
    try:
        texto = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        momento, _, ident = texto.partition("|")
        return datetime.fromisoformat(momento), UUID(ident)
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise ErrorDeNegocio(
            "VALIDACION", "Cursor invalido.", errores=[{"campo": "cursor", "mensaje": "Invalido"}]
        ) from None


def _escribir_cursor(posicion: tuple[datetime, UUID]) -> str:
    texto = f"{posicion[0].isoformat()}|{posicion[1]}"
    return base64.urlsafe_b64encode(texto.encode()).rstrip(b"=").decode()


@router.get("/yo/compras")
async def mis_compras(
    usuario: Cliente,
    request: Request,
    sesion: SesionBD,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> dict[str, Any]:
    items, siguiente = await flujo.de_cuenta(
        sesion, _entorno(request), usuario.cuenta_id, limite, _leer_cursor(cursor)
    )
    return {
        "items": items,
        "cursor_siguiente": None if siguiente is None else _escribir_cursor(siguiente),
    }


# --- opciones por funcion cancelada (E07 §6, RN-29, E09 §8) -----------------------------------


@router.get("/yo/opciones-cancelacion")
async def mis_opciones(usuario: Cliente, request: Request, sesion: SesionBD) -> dict[str, Any]:
    return await cancelacion.de_cuenta(sesion, usuario, request.app.state.reloj.ahora())


@router.post("/opciones-cancelacion/{opcion_id}/eleccion")
async def elegir_opcion(
    opcion_id: UUID,
    pedido: PedidoEleccion,
    usuario: Cliente,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``200 opcion``. ``cambio`` no cobra nada (S-21)."""
    if pedido.eleccion == "cambio":
        faltan = [c for c in ("funcion_destino_id", "asiento_ids") if getattr(pedido, c) is None]
    else:
        # Un reembolso con datos de cambio es un pedido ambiguo: se rechaza en vez de adivinar.
        faltan = [
            c for c in ("funcion_destino_id", "asiento_ids") if getattr(pedido, c) is not None
        ]
    if faltan:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Pedido de eleccion incompleto o con campos de mas.",
            errores=[{"campo": c, "mensaje": "Revisa este campo"} for c in faltan],
        )
    entorno = _entorno(request)
    opcion, avisos = await cancelacion.elegir(
        sesion,
        entorno,
        usuario,
        opcion_id,
        pedido.eleccion,
        pedido.funcion_destino_id,
        pedido.asiento_ids,
        request.app.state.reloj.ahora(),
    )

    async def avisar() -> None:
        await flujo.publicar(entorno, avisos)

    bd.al_confirmar(sesion, avisar)
    return opcion


# --- taquilla (E07 §6, §11) ----------------------------------------------------------------


@router.get("/taquilla/compras")
async def buscar_en_taquilla(
    usuario: Cajero,
    request: Request,
    sesion: SesionBD,
    codigo: Annotated[str, Query(min_length=1, max_length=20)],
) -> dict[str, Any]:
    """RF-TAQ-03: una compra de la sede por su codigo ``KC-…``."""
    return await flujo.buscar_por_codigo(sesion, _entorno(request), usuario, codigo)


@router.post("/taquilla/reembolsos/{reembolso_id}/pago-en-efectivo")
async def pagar_reembolso_en_efectivo(
    reembolso_id: UUID, usuario: Cajero, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """RN-27: entrega en efectivo un reembolso ``pendiente_en_taquilla`` (una sola vez)."""
    return await flujo.pagar_reembolso_en_efectivo(
        sesion, usuario, reembolso_id, request.app.state.reloj.ahora()
    )


@router.post("/taquilla/entradas/{entrada_id}/regularizacion", status_code=201)
async def regularizar(
    entrada_id: UUID, usuario: Cajero, request: Request, sesion: SesionBD
) -> JSONResponse:
    """RN-17: ``201 compra`` (origen ``regularizacion``) o ``200 entrada`` si la diferencia es 0."""
    resultado = await flujo.regularizar(
        sesion, _entorno(request), usuario, entrada_id, request.app.state.reloj.ahora()
    )
    return JSONResponse(resultado.cuerpo, status_code=resultado.estado)


# --- reembolso manual de finanzas (E07 §14, RF-FIN-02) ---------------------------------------

ConReembolsoManual = Annotated[Usuario, Depends(requiere("reembolso.manual"))]


class PedidoReembolsoManual(EsquemaEntrada):
    compra_id: UUID
    entrada_ids: list[UUID] | None = Field(default=None, max_length=100)
    monto: str | None = Field(default=None, max_length=20)
    # Opcional en el esquema: la falta y el texto corto dan el mismo VALIDACION de manual.py.
    motivo_texto: str | None = Field(default=None, max_length=manual.MOTIVO_MAX)


@router.post("/admin/reembolsos-manuales", status_code=201)
async def reembolso_manual(
    pedido: PedidoReembolsoManual,
    usuario: ConReembolsoManual,
    request: Request,
    sesion: SesionBD,
    idempotency_key: Annotated[UUID, Header()],
) -> dict[str, Any]:
    """Crea el reembolso ``pendiente`` (lo envia ``procesar_reembolsos``; sin pasarela aqui)."""
    reembolso, avisos = await manual.reembolsar(
        sesion,
        usuario,
        manual.PedidoManual(
            compra_id=pedido.compra_id,
            entrada_ids=pedido.entrada_ids,
            monto=pedido.monto,
            motivo_texto=pedido.motivo_texto,
        ),
        idempotency_key,
        request.app.state.reloj.ahora(),
    )
    entorno = _entorno(request)

    async def avisar() -> None:
        await flujo.publicar(entorno, avisos)

    bd.al_confirmar(sesion, avisar)
    return reembolso
