"""``POST /webhooks/pasarela/{pasarela}`` (E07 §15, E08 §5.3) y la conciliacion (E07 §14).

Publica de forma explicita: la autentica la firma del aviso, no una sesion. Sin ``SesionBD``: el
procesamiento abre y confirma sus propias transacciones (puede llegar hasta emitir las entradas).
"""

from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field

from kuntur.auditoria.fachada import Actor
from kuntur.cuentas.fachada import PUBLICA, Usuario, requiere, requiere_aparte
from kuntur.pagos import avisos, conciliacion
from kuntur.pagos import reembolsos as reembolsos_mod
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada
from kuntur.plataforma.reloj import ZONA_LIMA, rango_de_dias

router = APIRouter(tags=["pagos"])


@router.post("/webhooks/pasarela/{pasarela}", openapi_extra=PUBLICA)
async def aviso_pasarela(pasarela: str, request: Request) -> dict[str, Any]:
    estado = request.app.state
    cuerpo = await request.body()  # el cuerpo exacto: la firma se calcula sobre estos bytes
    await avisos.recibir_aviso(
        avisos.EntornoAvisos(bd=estado.bd, reloj=estado.reloj, fallas=estado.fallas,
                             servicio=estado.pagos),
        pasarela,
        request.headers,
        cuerpo,
    )  # fmt: skip
    return {"recibido": True}


# --- conciliacion (E07 §14, RF-FIN-01) ---------------------------------------------------------

Finanzas = Annotated[Usuario, Depends(requiere("conciliacion.gestionar"))]
FinanzasAparte = Annotated[Usuario, Depends(requiere_aparte("conciliacion.gestionar"))]


class PedidoEjecucion(EsquemaEntrada):
    fecha: date


class PedidoResolucion(EsquemaEntrada):
    resolucion: str = Field(max_length=conciliacion.RESOLUCION_MAX)


def _actor(usuario: Usuario) -> Actor:
    return Actor(id=usuario.cuenta_id, rol=usuario.rol, sede_id=usuario.sede_id)


@router.get("/admin/conciliacion/diferencias")
async def diferencias(
    _: Finanzas,
    sesion: SesionBD,
    estado: Annotated[str | None, Query(max_length=20)] = None,
) -> dict[str, Any]:
    return {"items": await conciliacion.listar(sesion, estado)}


@router.post("/admin/conciliacion/ejecuciones", status_code=202)
async def ejecutar_conciliacion(
    pedido: PedidoEjecucion, _: FinanzasAparte, request: Request
) -> dict[str, Any]:
    """Concilia ese dia ya (la misma ``conciliar_dia`` del trabajo de las 03:00). Sin
    ``SesionBD``: la pasarela se consulta sin ninguna transaccion abierta (E03 §7.1). Un dia
    futuro no tiene nada que conciliar → ``VALIDACION``; hoy se acepta (lo ocurrido hasta ahora)."""
    estado = request.app.state
    hoy = estado.reloj.ahora().astimezone(ZONA_LIMA).date()
    if pedido.fecha > hoy:
        raise ErrorDeNegocio(
            "VALIDACION",
            "No se puede conciliar un dia que aun no llega.",
            errores=[{"campo": "fecha", "mensaje": "Posterior a hoy"}],
        )
    resultado = await conciliacion.conciliar_dia_o_503(
        estado.bd, estado.reloj, estado.pagos, pedido.fecha
    )
    return {
        "fecha": resultado.fecha.isoformat(),
        "cargos": resultado.cargos,
        "reembolsos": resultado.reembolsos,
        "diferencias_nuevas": resultado.diferencias_nuevas,
    }


@router.post("/admin/conciliacion/diferencias/{diferencia_id}/resolucion")
async def resolver_diferencia(
    diferencia_id: UUID,
    pedido: PedidoResolucion,
    usuario: Finanzas,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await conciliacion.resolver(
        sesion, diferencia_id, pedido.resolucion, _actor(usuario), request.app.state.reloj.ahora()
    )


# --- reembolsos (E07 §14, RF-FIN-02) -----------------------------------------------------------

ConReembolsoManual = Annotated[Usuario, Depends(requiere("reembolso.manual"))]


def rango(desde: date | None, hasta: date | None) -> tuple[datetime | None, datetime | None]:
    try:
        return rango_de_dias(desde, hasta)
    except ValueError:
        raise ErrorDeNegocio(
            "VALIDACION",
            "El rango de fechas esta al reves.",
            errores=[{"campo": "desde", "mensaje": "Posterior a hasta"}],
        ) from None


@router.get("/admin/reembolsos")
async def reembolsos(
    _: ConReembolsoManual,
    sesion: SesionBD,
    estado: Annotated[str | None, Query(max_length=30)] = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> dict[str, Any]:
    if estado is not None and estado not in reembolsos_mod.ESTADOS:
        raise ErrorDeNegocio(
            "VALIDACION",
            "Estado de reembolso desconocido.",
            errores=[{"campo": "estado", "mensaje": "Desconocido"}],
        )
    inicio, fin = rango(desde, hasta)
    filas = await reembolsos_mod.listar(sesion, estado, inicio, fin)
    return {"items": [reembolsos_mod.vista_finanzas(r) for r in filas]}
