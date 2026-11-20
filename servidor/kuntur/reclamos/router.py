"""``/reclamos``, ``/yo/reclamos`` y ``/admin/reclamos`` (E07 §10; RF-CLI-22, RNF-LEG-03)."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from kuntur.cuentas.fachada import PUBLICA, Cliente, ClienteOpcional, Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.reclamos import dominio, servicio
from kuntur.reclamos.esquemas import PedidoReclamo, PedidoRespuesta

router = APIRouter(tags=["reclamos"])
Gestor = Annotated[Usuario, Depends(requiere(dominio.PERMISO))]


def _entorno(request: Request) -> servicio.Entorno:
    entorno: servicio.Entorno = request.app.state.reclamos
    return entorno


@router.post("/reclamos", status_code=201, openapi_extra=PUBLICA)
async def presentar(
    pedido: PedidoReclamo, usuario: ClienteOpcional, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """Publico o con sesion de cliente (el reclamo queda ligado a la cuenta). ``201 {numero,
    codigo_seguimiento, vence_en}``; la constancia llega por correo (y a la bandeja, con cuenta)."""
    entorno = _entorno(request)
    return await servicio.registrar_reclamo(
        sesion, entorno.cifrador, entorno.firmador, usuario, pedido,
        request.app.state.reloj.ahora(),
    )  # fmt: skip


@router.get("/reclamos/{numero}", openapi_extra=PUBLICA)
async def seguir(
    numero: str,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    codigo_seguimiento: str | None = None,
) -> dict[str, Any]:
    """Sin el codigo correcto (o con un numero que no existe), ``NO_ENCONTRADO``. Sin datos del
    reclamante."""
    respuesta.headers["Cache-Control"] = "private, no-store"
    return await servicio.seguimiento(
        sesion, _entorno(request).firmador, numero, codigo_seguimiento
    )


@router.get("/yo/reclamos")
async def mios(usuario: Cliente, sesion: SesionBD) -> dict[str, Any]:
    """Los reclamos presentados con esta cuenta, del mas nuevo al mas antiguo."""
    return await servicio.mis_reclamos(sesion, usuario)


@router.get("/admin/reclamos")
async def listar(
    usuario: Gestor,
    request: Request,
    sesion: SesionBD,
    estado: Literal["registrado", "en_atencion", "respondido"] | None = None,
) -> dict[str, Any]:
    """``{items: [reclamo_completo]}`` de su sede (supervisor) o de todas (finanzas), del mas nuevo
    al mas antiguo, hasta 500."""
    return await servicio.listar(sesion, _entorno(request).cifrador, usuario, estado)


@router.post("/admin/reclamos/{reclamo_id}/atencion")
async def atender(
    reclamo_id: UUID, usuario: Gestor, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """``registrado → en_atencion``; ``200 reclamo_completo``."""
    return await servicio.atender(sesion, _entorno(request).cifrador, usuario, reclamo_id)


@router.post("/admin/reclamos/{reclamo_id}/respuesta")
async def responder(
    reclamo_id: UUID,
    pedido: PedidoRespuesta,
    usuario: Gestor,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    """``en_atencion → respondido``; ``200 reclamo_completo``. Envia el correo
    ``reclamo_respuesta``."""
    return await servicio.responder(
        sesion, _entorno(request).cifrador, usuario, reclamo_id, pedido.respuesta,
        request.app.state.reloj.ahora(),
    )  # fmt: skip
