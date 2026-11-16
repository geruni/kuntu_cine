"""Rutas ``/api/prueba/*`` (V03 §2). Todas exigen ``X-KC-Clave-Prueba``.

Ruta de V03 §2 que aun no esta porque depende de un modulo que no existe todavia: ``/fila/{ambito}``
(fila). Responde ``404`` hasta que llegue su tarea.
"""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.routing import APIRoute
from pydantic import Field, field_validator, model_validator

from kuntur.cuentas import fachada as cuentas
from kuntur.plataforma.cripto import iguales
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada
from kuntur.soporte_pruebas import servicio

PREFIJO = "/api/prueba"


async def _exigir_clave(
    request: Request, x_kc_clave_prueba: Annotated[str | None, Header()] = None
) -> None:
    esperada = request.app.state.config.clave_prueba.get_secret_value()
    # Sin clave configurada no se entra nunca (una cadena vacia no puede ser la clave).
    if not esperada or not x_kc_clave_prueba or not iguales(x_kc_clave_prueba, esperada):
        raise ErrorDeNegocio("SIN_PERMISO", "Falta X-KC-Clave-Prueba o no coincide.")


router = APIRouter(prefix=PREFIJO, tags=["prueba"], dependencies=[Depends(_exigir_clave)])


class PedidoReinicio(EsquemaEntrada):
    escenario: Literal["base", "carga", "vacio"]


class PedidoReloj(EsquemaEntrada):
    desfase_seg: int | None = Field(default=None, ge=0)
    avanzar_seg: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _uno_de_los_dos(self) -> "PedidoReloj":
        if (self.desfase_seg is None) == (self.avanzar_seg is None):
            raise ValueError("Envie desfase_seg o avanzar_seg (uno de los dos)")
        return self


class PedidoSesiones(EsquemaEntrada):
    correos: list[str] | None = Field(default=None, min_length=1, max_length=servicio.MAX_SESIONES)
    cantidad: int | None = Field(default=None, ge=1, le=servicio.MAX_SESIONES)
    prefijo: str = Field(default="", pattern=r"^[a-z0-9._-]{0,40}$")

    @field_validator("correos")
    @classmethod
    def _correos(cls, valores: list[str] | None) -> list[str] | None:
        if valores is None:
            return None
        normales = [cuentas.normalizar_correo(v) for v in valores]
        if any(n is None for n in normales):
            raise ValueError("Hay correos invalidos")
        return [n for n in normales if n is not None]

    @model_validator(mode="after")
    def _uno_de_los_dos(self) -> "PedidoSesiones":
        if (self.correos is None) == (self.cantidad is None):
            raise ValueError("Envie correos o cantidad (uno de los dos)")
        return self

    def lista(self) -> list[str]:
        if self.correos is not None:
            return self.correos
        assert self.cantidad is not None  # noqa: S101  (lo garantiza el validador)
        return servicio.correos_de_prueba(self.cantidad, self.prefijo)


class PedidoFallas(EsquemaEntrada):
    puntos: dict[str, str]


def _estado(request: Request) -> Any:
    return request.app.state


@router.post("/reinicio")
async def reinicio(pedido: PedidoReinicio, request: Request) -> dict[str, str]:
    e = _estado(request)
    return await servicio.reiniciar(
        pedido.escenario, config=e.config, bd=e.bd, redis=e.redis, reloj=e.reloj, entorno=e.cuentas
    )


@router.get("/semilla")
async def semilla(request: Request) -> dict[str, Any]:
    return await servicio.semilla(_estado(request).bd)


class PedidoPreventaPrueba(EsquemaEntrada):
    """V03 §2 ``preventa`` (rangos de E06 §6)."""

    inicia_en_seg: int
    ritmo_admision_por_min: int = Field(ge=1, le=5000)
    max_asientos_por_compra: int = Field(ge=1, le=10)
    max_asientos_por_cuenta: int = Field(ge=1, le=2_147_483_647)


class PedidoFuncion(EsquemaEntrada):
    alias: str | None = Field(default=None, max_length=60)
    pelicula: str = Field(min_length=1, max_length=60)
    sede_codigo: str = Field(pattern=r"^[A-Z]{3}$")
    sala_numero: int = Field(ge=1, le=99)
    inicia_en_seg: int
    formato: Literal["2D", "3D"] | None = None
    idioma: Literal["doblada", "subtitulada"] | None = None
    estado: Literal["programada", "en_venta", "en_preventa", "en_curso", "finalizada"] | None = None
    preventa: PedidoPreventaPrueba | None = None


@router.post("/funciones")
async def funciones(pedido: PedidoFuncion, request: Request) -> dict[str, Any]:
    e = _estado(request)
    respuesta = await servicio.crear_funcion(e.bd, e.redis, e.reloj, pedido.model_dump())
    return {"alias": pedido.alias, **respuesta}


@router.post("/sesiones")
async def sesiones(pedido: PedidoSesiones, request: Request) -> dict[str, Any]:
    e = _estado(request)
    return await servicio.sesiones(e.bd, e.cuentas, pedido.lista())


class PedidoSesionPersonal(EsquemaEntrada):
    correo: str = Field(max_length=254)


@router.post("/sesiones-personal")
async def sesiones_personal(pedido: PedidoSesionPersonal, request: Request) -> dict[str, Any]:
    normal = cuentas.normalizar_correo(pedido.correo)
    if normal is None:
        raise ErrorDeNegocio("VALIDACION", "Correo invalido.")
    e = _estado(request)
    return await servicio.sesion_personal(e.bd, e.cuentas, normal)


@router.get("/codigos-acceso")
async def codigos_acceso(
    request: Request, correo: Annotated[str, Query(max_length=254)]
) -> dict[str, str]:
    normal = cuentas.normalizar_correo(correo)
    if normal is None:
        raise ErrorDeNegocio("VALIDACION", "Correo invalido.")
    e = _estado(request)

    async def vigente(codigo: str) -> bool:
        return await cuentas.codigo_de_acceso_vigente(
            e.bd, e.cuentas, normal, codigo, e.reloj.ahora()
        )

    return await servicio.ultimo_codigo(e.config, normal, vigente)


class PedidoPases(EsquemaEntrada):
    ambito: str = Field(pattern=r"^(general|preventa-[0-9a-f-]{36})$")
    cuenta_ids: list[UUID] = Field(max_length=servicio.MAX_SESIONES)


@router.post("/pases")
async def pases(pedido: PedidoPases, request: Request) -> dict[str, Any]:
    estado = _estado(request)
    return await servicio.otorgar_pases(
        estado.bd, estado.redis, estado.reloj, pedido.ambito, pedido.cuenta_ids
    )


@router.get("/fila/{ambito}")
async def fila_interna(ambito: str, request: Request) -> dict[str, Any]:
    estado = _estado(request)
    return await servicio.fila_interna(estado.bd, estado.redis, estado.reloj, ambito)


@router.get("/reloj")
async def ver_reloj(request: Request) -> dict[str, Any]:
    reloj = _estado(request).reloj
    await reloj.sincronizar()
    return servicio.estado_reloj(reloj)


@router.post("/reloj")
async def mover_reloj(pedido: PedidoReloj, request: Request) -> dict[str, Any]:
    e = _estado(request)
    return await servicio.mover_reloj(
        e.redis, e.reloj, fijar=pedido.desfase_seg, avanzar=pedido.avanzar_seg
    )


@router.post("/fallas")
async def activar_fallas(pedido: PedidoFallas, request: Request) -> dict[str, dict[str, str]]:
    return {"puntos": await servicio.activar_fallas(_estado(request).redis, pedido.puntos)}


@router.delete("/fallas")
async def desactivar_fallas(request: Request) -> dict[str, dict[str, str]]:
    return {"puntos": await servicio.desactivar_fallas(_estado(request).redis)}


@router.post("/trabajos/{nombre}")
async def ejecutar_trabajo(nombre: str, request: Request) -> dict[str, float]:
    e = _estado(request)
    ctx = servicio.contexto_trabajos(
        e.bd, e.reloj, e.fallas, e.redis, e.config, e.compras, e.comprobantes, e.correo
    )
    return await servicio.ejecutar_trabajo(nombre, ctx)


class PedidoCompraCompletada(EsquemaEntrada):
    cuenta_id: UUID
    funcion_id: UUID
    etiquetas: list[str] = Field(min_length=1, max_length=10)
    tipos: list[str] | None = Field(default=None, max_length=10)
    medio: Literal["yape", "tarjeta", "efectivo"] | None = None


@router.post("/compras-completadas")
async def compras_completadas(pedido: PedidoCompraCompletada, request: Request) -> dict[str, Any]:
    e = _estado(request)
    return await servicio.compra_completada(e.config, e.redis, e.compras, pedido.model_dump())


@router.get("/cuadre-dinero")
async def cuadre_dinero(request: Request) -> dict[str, Any]:
    e = _estado(request)
    return await servicio.cuadre_dinero(e.config, e.bd)


@router.get("/invariantes")
async def invariantes(request: Request) -> dict[str, Any]:
    e = _estado(request)
    return await servicio.invariantes(e.bd, e.reloj)


@router.get("/outbox")
async def outbox(request: Request) -> dict[str, int]:
    return await servicio.resumen_outbox(_estado(request).bd)


# Toda ruta de aqui exige X-KC-Clave-Prueba (y no existe en demo): asi se anota en openapi.json.
for _ruta in router.routes:
    if isinstance(_ruta, APIRoute):
        _ruta.openapi_extra = {**(_ruta.openapi_extra or {}), "x-kc-acceso": "clave_prueba"}
