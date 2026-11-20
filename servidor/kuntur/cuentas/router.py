"""Rutas de E07 §3: clientes (T-009), personal (T-010), llaves de acceso (T-015) y derechos del
titular (T-048: ``GET /yo/datos`` y ``DELETE /yo``)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from kuntur.cuentas import passkeys, personal, servicio, titular
from kuntur.cuentas.acceso import (
    PUBLICA,
    Cliente,
    ClienteAparte,
    ConSesion,
    SesionCualquiera,
    borrar_cookies,
    entorno_de,
    origen_de,
    poner_sesion,
    requiere,
)
from kuntur.cuentas.dominio import Usuario, dispositivo_de
from kuntur.cuentas.esquemas import (
    PedidoAccesoPasskey,
    PedidoBorrado,
    PedidoCambioCuenta,
    PedidoCambioPersonal,
    PedidoCodigo,
    PedidoContrasena,
    PedidoIngresoPersonal,
    PedidoMarketing,
    PedidoNuevoPersonal,
    PedidoRegistro,
    PedidoRegistroPasskey,
    PedidoSesion,
    PedidoTotp,
    PedidoVacio,
)
from kuntur.cuentas.vigilancia import vigilancia
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio

router = APIRouter(tags=["cuentas"])

Agente = Annotated[str | None, Header(alias="User-Agent")]
TIPOS_DOCUMENTO = ("terminos", "privacidad", "politica_cancelacion")
Administrador = Annotated[Usuario, Depends(requiere("personal.administrar"))]


@router.post("/autenticacion/codigos", status_code=202, openapi_extra=PUBLICA)
async def pedir_codigo(pedido: PedidoCodigo, request: Request, sesion: SesionBD) -> dict[str, Any]:
    # E09 §13: 3 por correo cada 10 min y 10 por origen cada hora (antifraude, E03 §7.3). El
    # correo primero: un correo ya agotado no gasta el cupo del origen.
    await vigilancia().limitar(sesion, "codigo_correo", pedido.correo)
    await vigilancia().limitar(sesion, "codigo_origen", origen_de(request))
    await servicio.pedir_codigo(entorno_de(request), sesion, pedido.correo)
    return {}


@router.post("/autenticacion/sesiones", openapi_extra=PUBLICA)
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


@router.post("/cuentas", status_code=201, openapi_extra=PUBLICA)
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


# --- llaves de acceso (T-015) ------------------------------------------------------------


@router.post("/autenticacion/passkeys/registro/opciones")
async def opciones_registro_passkey(
    usuario: Cliente, request: Request, sesion: SesionBD, pedido: PedidoVacio | None = None
) -> dict[str, Any]:
    return await passkeys.opciones_registro(entorno_de(request), sesion, usuario.cuenta_id)


@router.post("/autenticacion/passkeys/registro", status_code=201)
async def registrar_passkey(
    pedido: PedidoRegistroPasskey, usuario: Cliente, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await passkeys.registrar(
        entorno_de(request), sesion, usuario.cuenta_id, pedido.credencial(), pedido.nombre
    )


@router.post("/autenticacion/passkeys/acceso/opciones", openapi_extra=PUBLICA)
async def opciones_acceso_passkey(
    request: Request, pedido: PedidoVacio | None = None
) -> dict[str, Any]:
    return await passkeys.opciones_acceso(entorno_de(request))


@router.post("/autenticacion/passkeys/acceso", openapi_extra=PUBLICA)
async def acceder_con_passkey(
    pedido: PedidoAccesoPasskey,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    user_agent: Agente = None,
) -> dict[str, Any]:
    entorno = entorno_de(request)
    acceso = await passkeys.acceder(
        entorno, sesion, pedido.credencial(), dispositivo_de(user_agent)
    )
    poner_sesion(respuesta, acceso.sesion, entorno.reloj.ahora())
    return await servicio.vista_cuenta(sesion, acceso.cuenta_id)


@router.get("/yo/passkeys")
async def mis_passkeys(usuario: Cliente, sesion: SesionBD) -> dict[str, Any]:
    return await passkeys.listar(sesion, usuario.cuenta_id)


@router.delete("/yo/passkeys/{passkey_id}", status_code=204)
async def borrar_passkey(
    usuario: Cliente, sesion: SesionBD, passkey_id: Annotated[UUID, Path()]
) -> None:
    await passkeys.borrar(sesion, usuario.cuenta_id, passkey_id)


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


@router.get("/yo/datos")
async def mis_datos(usuario: Cliente, request: Request, sesion: SesionBD) -> JSONResponse:
    """E07 §3, E10 §7.2: un archivo JSON con todo lo del titular. Lleva datos personales
    descifrados: nadie en el camino debe guardarlo (``private, no-store``)."""
    datos = await titular.datos_del_titular(entorno_de(request), sesion, usuario)
    fecha = datos["generado_en"][:10]
    return JSONResponse(
        jsonable_encoder(datos),
        headers={
            "Content-Disposition": f'attachment; filename="kuntur-mis-datos-{fecha}.json"',
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/yo", status_code=204)
async def borrar_cuenta(
    pedido: PedidoBorrado, usuario: ClienteAparte, request: Request, respuesta: Response
) -> None:
    await titular.borrar_cuenta(entorno_de(request), usuario, pedido.codigo)
    # Las sesiones ya no existen: el navegador tampoco debe guardar sus cookies.
    borrar_cookies(respuesta)


@router.get("/documentos-legales/{tipo}", openapi_extra=PUBLICA)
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


# --- personal (T-010) --------------------------------------------------------------------


@router.post("/autenticacion/personal/sesiones", openapi_extra=PUBLICA)
async def ingresar_personal(
    pedido: PedidoIngresoPersonal,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    user_agent: Agente = None,
) -> dict[str, str]:
    entorno = entorno_de(request)
    nueva, mfa = await personal.ingresar(
        entorno, sesion, pedido.correo, pedido.contrasena, dispositivo_de(user_agent)
    )
    poner_sesion(respuesta, nueva, entorno.reloj.ahora())
    return {"mfa": mfa}


@router.post("/autenticacion/personal/totp/enrolamiento")
async def enrolar_totp(
    usuario: SesionCualquiera, request: Request, sesion: SesionBD
) -> dict[str, str]:
    return await personal.enrolar_totp(entorno_de(request), sesion, usuario)


@router.post("/autenticacion/personal/totp/verificacion")
async def verificar_totp(
    pedido: PedidoTotp,
    usuario: SesionCualquiera,
    request: Request,
    respuesta: Response,
    sesion: SesionBD,
    user_agent: Agente = None,
) -> dict[str, Any]:
    entorno = entorno_de(request)
    nueva = await personal.verificar_totp(
        entorno, sesion, usuario, pedido.codigo, dispositivo_de(user_agent)
    )
    poner_sesion(respuesta, nueva, entorno.reloj.ahora())
    return await servicio.vista_cuenta(sesion, usuario.cuenta_id)


@router.put("/yo/contrasena", status_code=204)
async def cambiar_contrasena(
    pedido: PedidoContrasena, usuario: SesionCualquiera, request: Request, sesion: SesionBD
) -> None:
    await personal.cambiar_contrasena(
        entorno_de(request), sesion, usuario, pedido.actual, pedido.nueva
    )


@router.get("/admin/personal")
async def listar_personal(
    _: Administrador,
    sesion: SesionBD,
    limite: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: UUID | None = None,
) -> dict[str, Any]:
    return await personal.listar(sesion, limite, cursor)


@router.post("/admin/personal", status_code=201)
async def crear_personal(
    pedido: PedidoNuevoPersonal, usuario: Administrador, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await personal.crear(
        entorno_de(request),
        sesion,
        usuario,
        correo=pedido.correo,
        nombre=pedido.nombre,
        rol=pedido.rol,
        sede_id=pedido.sede_id,
        contrasena_inicial=pedido.contrasena_inicial,
    )


@router.patch("/admin/personal/{cuenta_id}")
async def modificar_personal(
    cuenta_id: UUID,
    pedido: PedidoCambioPersonal,
    usuario: Administrador,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    cambios = {c: getattr(pedido, c) for c in pedido.model_fields_set}
    if cambios.get("rol", "") is None or ("activo" in cambios and cambios["activo"] is None):
        raise ErrorDeNegocio("VALIDACION", "rol y activo no pueden ser null.")
    return await personal.modificar(entorno_de(request), sesion, usuario, cuenta_id, **cambios)


@router.post("/admin/personal/{cuenta_id}/restablecimiento-mfa", status_code=204)
async def restablecer_mfa(
    cuenta_id: UUID, usuario: Administrador, request: Request, sesion: SesionBD
) -> None:
    await personal.restablecer_mfa(entorno_de(request), sesion, usuario, cuenta_id)
