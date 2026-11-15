"""``/compras/{id}/comprobantes`` y ``/comprobantes/{id}`` (E07 §10; RF-CLI-10).

Quien: el dueno de la compra · ``reporte.exportar``. No hay ruta para borrar ni cambiar un
comprobante (CA-RNF-LEG-02-1): un ``DELETE`` no encuentra ruta.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Response

from kuntur.comprobantes import pdf, servicio
from kuntur.cuentas.fachada import ConSesion, Usuario, exigir_permiso
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(tags=["comprobantes"])


def _personal_con_permiso(usuario: Usuario) -> bool:
    """El personal pasa primero por su permiso; si no lo tiene, ``SIN_PERMISO`` (no revela nada)."""
    if usuario.es_cliente:
        return False
    exigir_permiso(usuario, "reporte.exportar")
    return True


@router.get("/compras/{compra_id}/comprobantes")
async def de_compra(compra_id: UUID, usuario: ConSesion, sesion: SesionBD) -> dict[str, Any]:
    puede = _personal_con_permiso(usuario)
    await servicio.exigir_acceso_compra(sesion, usuario, compra_id, puede_exportar=puede)
    return {"items": await servicio.vistas_de_compra(sesion, compra_id)}


@router.get("/comprobantes/{comprobante_id}")
async def ver(comprobante_id: UUID, usuario: ConSesion, sesion: SesionBD) -> dict[str, Any]:
    puede = _personal_con_permiso(usuario)
    c = await servicio.visible(sesion, usuario, comprobante_id, puede_exportar=puede)
    (vista,) = await servicio.vistas(sesion, [c])
    return vista


@router.get(
    "/comprobantes/{comprobante_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def ver_pdf(comprobante_id: UUID, usuario: ConSesion, sesion: SesionBD) -> Response:
    puede = _personal_con_permiso(usuario)
    c = await servicio.visible(sesion, usuario, comprobante_id, puede_exportar=puede)
    if c.estado != "emitido":
        # Un comprobante pendiente aun no tiene numero; uno rechazado no vale como comprobante.
        raise ErrorDeNegocio("ESTADO_INVALIDO", "El comprobante aun no esta emitido.")
    (vista,) = await servicio.vistas(sesion, [c])
    contenido = pdf.de_comprobante(vista, c.detalle["lineas"])
    return Response(
        contenido,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{c.serie}-{c.numero}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
