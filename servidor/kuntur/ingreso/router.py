"""``/ingreso/*`` y ``/sedes/{id}/aforo|lectores`` (E07 §8)."""

from typing import Annotated, Any, Literal, get_args
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, Field, model_validator

from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.ingreso import dominio, servicio
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(tags=["ingreso"])

Portero = Annotated[Usuario, Depends(requiere("ingreso.validar"))]
VeAforo = Annotated[Usuario, Depends(requiere("aforo.ver"))]
VeLectores = Annotated[Usuario, Depends(requiere("lectores.ver"))]

# E02 §14: <ms, 13 digitos>-<contador, 6 digitos>-<dispositivo_id>.
PATRON_HLC = r"^\d{13}-\d{6}-[0-9A-Fa-f-]{36}$"
# Un QR puede traer cualquier texto: lo que no es un token se rechaza como QR_ILEGIBLE, no como
# VALIDACION; el limite solo acota el tamano de la peticion.
MAX_TOKEN = 4096


class PedidoDispositivo(EsquemaEntrada):
    id: UUID
    nombre: str = Field(min_length=1, max_length=80)


class PedidoValidacion(EsquemaEntrada):
    id: UUID
    dispositivo_id: UUID
    tipo: Literal["ingreso", "salida", "reingreso"]
    token_qr: str = Field(max_length=MAX_TOKEN)
    funciones_activas: list[UUID] = Field(max_length=50)
    ocurrida_en: AwareDatetime
    hlc: str = Field(pattern=PATRON_HLC)


class ValidacionHecha(EsquemaEntrada):
    """E07 §8.3. Una aceptada trae su entrada y no trae motivo; una rechazada trae un motivo de
    E02 §11 (con QR ilegible o falso, sin entrada)."""

    id: UUID
    tipo: Literal["ingreso", "salida", "reingreso"]
    entrada_id: UUID | None = None
    funcion_id: UUID | None = None
    resultado: Literal["aceptada", "rechazada"]
    motivo_rechazo: str | None = None
    ocurrida_en: AwareDatetime
    hlc: str = Field(pattern=PATRON_HLC)

    @model_validator(mode="after")
    def _coherente(self) -> "ValidacionHecha":
        if self.resultado == "aceptada":
            if self.motivo_rechazo is not None:
                raise ValueError("una validacion aceptada no lleva motivo_rechazo")
            if self.entrada_id is None:
                raise ValueError("una validacion aceptada lleva entrada_id")
        elif self.motivo_rechazo not in get_args(dominio.Motivo):
            raise ValueError("motivo_rechazo no es un motivo de rechazo de la puerta")
        return self


class PedidoSincronizacion(EsquemaEntrada):
    dispositivo_id: UUID
    # E07 §8.3: hasta 500. Mas, VALIDACION (lo revisa tambien el servicio).
    validaciones: list[ValidacionHecha] = Field(max_length=servicio.MAX_SINCRONIZACION)

    @model_validator(mode="after")
    def _hlc_del_dispositivo(self) -> "PedidoSincronizacion":
        # E02 §14: el hlc termina en el id del lector que lo genero (duda 168).
        sufijo = str(self.dispositivo_id).lower()
        if any(v.hlc[21:].lower() != sufijo for v in self.validaciones):
            raise ValueError("el hlc de cada validacion termina en el dispositivo_id")
        return self


class PedidoLatido(EsquemaEntrada):
    dispositivo_id: UUID
    pendientes: int = Field(ge=0, le=1_000_000)
    funciones_activas: list[UUID] = Field(max_length=50)


def _entorno(request: Request) -> servicio.Entorno:
    entorno: servicio.Entorno = request.app.state.ingreso
    return entorno


@router.post("/ingreso/dispositivos", status_code=201)
async def registrar_dispositivo(
    pedido: PedidoDispositivo, usuario: Portero, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.registrar_dispositivo(
        sesion, usuario, pedido.id, pedido.nombre.strip() or pedido.nombre,
        request.app.state.reloj.ahora(),
    )  # fmt: skip


@router.get("/ingreso/funciones")
async def funciones(
    sede_id: Annotated[UUID, Query()], usuario: Portero, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.funciones_del_dia(
        sesion, usuario, sede_id, request.app.state.reloj.ahora()
    )


@router.get("/ingreso/manifiesto")
async def manifiesto(
    funcion_id: Annotated[list[UUID], Query(max_length=servicio.MAX_FUNCIONES_MANIFIESTO)],
    usuario: Portero,
    request: Request,
    sesion: SesionBD,
) -> dict[str, Any]:
    return await servicio.manifiesto(sesion, usuario, funcion_id, request.app.state.reloj.ahora())


@router.post("/ingreso/validaciones")
async def validar(pedido: PedidoValidacion, usuario: Portero, request: Request) -> dict[str, Any]:
    return await servicio.validar(
        _entorno(request),
        usuario,
        servicio.PedidoValidacion(
            id=pedido.id,
            dispositivo_id=pedido.dispositivo_id,
            tipo=pedido.tipo,
            token_qr=pedido.token_qr,
            funciones_activas=tuple(pedido.funciones_activas),
            ocurrida_en=pedido.ocurrida_en,
            hlc=pedido.hlc,
        ),
    )


@router.post("/ingreso/sincronizaciones")
async def sincronizar(
    pedido: PedidoSincronizacion, usuario: Portero, request: Request
) -> dict[str, Any]:
    return await servicio.sincronizar(
        _entorno(request),
        usuario,
        pedido.dispositivo_id,
        [
            servicio.ValidacionSinConexion(
                id=v.id,
                tipo=v.tipo,
                entrada_id=v.entrada_id,
                funcion_id=v.funcion_id,
                resultado=v.resultado,
                motivo_rechazo=v.motivo_rechazo,
                ocurrida_en=v.ocurrida_en,
                hlc=v.hlc,
            )
            for v in pedido.validaciones
        ],
    )


@router.post("/ingreso/latidos", status_code=204)
async def latido(
    pedido: PedidoLatido, usuario: Portero, request: Request, sesion: SesionBD
) -> Response:
    await servicio.latido(
        sesion, usuario, pedido.dispositivo_id, pedido.pendientes, pedido.funciones_activas,
        request.app.state.reloj.ahora(),
    )  # fmt: skip
    return Response(status_code=204)


@router.get("/sedes/{sede_id}/aforo")
async def aforo(
    sede_id: UUID, usuario: VeAforo, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.aforo_de_sede(sesion, usuario, sede_id, request.app.state.reloj.ahora())


@router.get("/sedes/{sede_id}/lectores")
async def lectores(
    sede_id: UUID, usuario: VeLectores, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    return await servicio.lectores_de_sede(
        sesion, usuario, sede_id, request.app.state.reloj.ahora()
    )
