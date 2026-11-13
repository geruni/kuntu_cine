"""Rutas de clientes de E07 §3 (T-009). Las de personal llegan con T-010; las llaves de acceso,
con T-015; ``GET /yo/datos`` y ``DELETE /yo``, con T-048."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Header, Path, Request, Response

from kuntur.cuentas import servicio
from kuntur.cuentas.acceso import (
    Cliente,
    ConSesion,
    SesionCualquiera,
    borrar_cookies,
    entorno_de,
    poner_sesion,
)
from kuntur.cuentas.dominio import dispositivo_de
from kuntur.cuentas.esquemas import (
    PedidoCambioCuenta,
    PedidoCodigo,
    PedidoMarketing,
    PedidoRegistro,
    PedidoSesion,
)
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(tags=["cuentas"])

Agente = Annotated[str | None, Header(alias="User-Agent")]
TIPOS_DOCUMENTO = ("terminos", "privacidad", "politica_cancelacion")


@router.post("/autenticacion/codigos", status_code=202)
async def pedir_codigo(pedido: PedidoCodigo, request: Request, sesion: SesionBD) -> dict[str, Any]:
    await servicio.pedir_codigo(entorno_de(request), sesion, pedido.correo)
    return {}


@router.post("/autenticacion/sesiones")
async def ingresar(
    pedido: PedidoSesion, request: Request, respuesta: Response, user_agent: Agente = None
) -> dict[str, Any]:
    entorno = entorno_de(request)
    ingreso = await servicio.ingresar_con_codigo(
        entorno, pedido.correo, pedido.codigo, dispositivo_de(user_agent)
    )
    if ingreso.token_registro is not None:
        return {"registro_pendiente": True, "token_registro": ingreso.token_registro}
    assert ingreso.sesion is not None and ingreso.cuenta_id is not None  # noqa: S101
    poner_sesion(respuesta, ingreso.sesion, entorno.reloj.ahora())
    async with entorno.bd.transaccion() as sesion:
        return await servicio.vista_cuenta(sesion, ingreso.cuenta_id)


@router.post("/cuentas", status_code=201)
async def registrar(
    pedido: PedidoRegistro,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    user_agent: Agente = None,
) -> dict[str, Any]:
    entorno = entorno_de(request)
    cuenta_id, nueva = await servicio.registrar_cliente(
        entorno,
        sesion,
        token_registro=pedido.token_registro,
        nombre=pedido.nombre,
        terminos=pedido.consentimientos.terminos,
        privacidad=pedido.consentimientos.privacidad,
        marketing=pedido.consentimientos.marketing,
        dispositivo=dispositivo_de(user_agent),
    )
    poner_sesion(respuesta, nueva, entorno.reloj.ahora())
    return await servicio.vista_cuenta(sesion, cuenta_id)


@router.delete("/autenticacion/sesiones/actual", status_code=204)
async def salir(
    usuario: SesionCualquiera, request: Request, respuesta: Response, sesion: SesionBD
) -> None:
    await servicio.cerrar_sesion(entorno_de(request), sesion, usuario, usuario.sesion_id)
    borrar_cookies(respuesta)


@router.get("/yo")
async def yo(usuario: ConSesion, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.vista_cuenta(sesion, usuario.cuenta_id)


@router.patch("/yo")
async def cambiar_yo(
    pedido: PedidoCambioCuenta, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.actualizar_cuenta(
        entorno_de(request), sesion, usuario, nombre=pedido.nombre, telefono=pedido.telefono
    )


@router.get("/yo/sesiones")
async def mis_sesiones(usuario: ConSesion, request: Request, sesion: SesionBD) -> dict[str, Any]:
    return {"items": await servicio.listar_sesiones(entorno_de(request), sesion, usuario)}


@router.delete("/yo/sesiones/{sesion_id}", status_code=204)
async def cerrar_otra(
    sesion_id: UUID, usuario: ConSesion, request: Request, sesion: SesionBD
) -> None:
    await servicio.cerrar_sesion(entorno_de(request), sesion, usuario, sesion_id)


@router.get("/yo/consentimientos")
async def mis_consentimientos(usuario: Cliente, sesion: SesionBD) -> dict[str, Any]:
    return await servicio.consentimientos(sesion, usuario.cuenta_id)


@router.put("/yo/consentimientos/marketing")
async def cambiar_marketing(
    pedido: PedidoMarketing, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.cambiar_marketing(entorno_de(request), sesion, usuario, pedido.otorgado)


@router.get("/documentos-legales/{tipo}")
async def documento_legal(
    tipo: Annotated[str, Path(max_length=40)],
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
) -> dict[str, Any]:
    if tipo not in TIPOS_DOCUMENTO:
        raise ErrorDeNegocio("NO_ENCONTRADO", "No existe ese documento legal.")
    documento = await servicio.documento_legal(entorno_de(request), sesion, tipo)
    respuesta.headers["Cache-Control"] = "public, max-age=300"  # E07 §3 [cache 300 s]
    return documento
