"""Pasarela simulada: tokens, cargos y reembolsos (E08 §5.1 y §5.2)."""

import asyncio
import hmac
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from simulador.almacen import (
    CARGO,
    CARGOS,
    IDEM_CARGO,
    IDEM_REEMBOLSO,
    PENDIENTES,
    REEMBOLSO,
    REEMBOLSOS,
    TOKEN,
    Almacen,
)
from simulador.avisos import Avisos, ahora_iso
from simulador.config import Config
from simulador.errores import ErrorSim
from simulador.fallas import cortar
from simulador.ids import nuevo_id

Efecto = Literal["normal", "lenta", "error_500", "cortar", "pendiente"]


@dataclass(frozen=True)
class Comportamiento:
    estado: Literal["aprobado", "rechazado", "pendiente"]
    motivo: str | None = None
    reintentable: bool = False
    efecto: Efecto = "normal"


APROBADO = Comportamiento("aprobado")

# Valores de prueba de E08 §5.1.
TARJETAS: dict[str, Comportamiento] = {
    "4111111111111111": APROBADO,
    "4000000000000002": Comportamiento("rechazado", "fondos_insuficientes", reintentable=True),
    "4000000000000069": Comportamiento("rechazado", "sospecha_fraude", reintentable=False),
    "4000000000000119": Comportamiento("aprobado", efecto="lenta"),
    "4000000000000127": Comportamiento("aprobado", efecto="error_500"),
    "4000000000000135": Comportamiento("aprobado", efecto="cortar"),
    "4000000000000143": Comportamiento("pendiente", efecto="pendiente"),
}
YAPE: dict[str, Comportamiento] = {
    "123456": APROBADO,
    "000000": Comportamiento("rechazado", "codigo_invalido", reintentable=True),
    "999999": Comportamiento("rechazado", "cuenta_bloqueada", reintentable=False),
}
# Codigo de Yape fuera de la tabla: como en Yape real, un codigo equivocado (duda 27).
YAPE_DESCONOCIDO = Comportamiento("rechazado", "codigo_invalido", reintentable=True)


def comportamiento_tarjeta(numero: str) -> Comportamiento:
    # Tarjeta valida fuera de la tabla: aprobada, como en el entorno de pruebas de una pasarela.
    return TARJETAS.get(numero, APROBADO)


def comportamiento_yape(codigo: str) -> Comportamiento:
    return YAPE.get(codigo, YAPE_DESCONOCIDO)


def vencimiento_valido(mm_aa: str, hoy: datetime) -> bool:
    coincide = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", mm_aa)
    if coincide is None:
        return False
    mes, anio = int(coincide.group(1)), 2000 + int(coincide.group(2))
    return (anio, mes) >= (hoy.year, hoy.month)


def _exigir_bearer(autorizacion: str | None, esperada: str) -> None:
    prefijo = "Bearer "
    if autorizacion is None or not autorizacion.startswith(prefijo):
        raise ErrorSim(401, "no_autorizado", "Falta Authorization: Bearer <clave>")
    if not hmac.compare_digest(autorizacion[len(prefijo) :].encode(), esperada.encode()):
        raise ErrorSim(401, "no_autorizado", "Clave incorrecta")


def _ms(momento: datetime) -> int:
    return int(momento.timestamp() * 1000)


def _fecha(texto: str, campo: str) -> datetime:
    try:
        valor = datetime.fromisoformat(texto)
    except ValueError as e:
        raise ErrorSim(422, "validacion", f"{campo} no es una fecha ISO 8601") from e
    if valor.tzinfo is None:
        raise ErrorSim(422, "validacion", f"{campo} debe llevar zona horaria")
    return valor


# --- modelos ----------------------------------------------------------------------------


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PedidoTokenTarjeta(_Estricto):
    medio: Literal["tarjeta"]
    numero: str = Field(pattern=r"^\d{13,19}$")
    vencimiento: str
    cvv: str = Field(pattern=r"^\d{3,4}$")
    titular: str = Field(min_length=1, max_length=100)


class PedidoTokenYape(_Estricto):
    medio: Literal["yape"]
    celular: str = Field(pattern=r"^9\d{8}$")
    codigo: str = Field(pattern=r"^\d{6}$")


class PedidoCargo(_Estricto):
    monto_centimos: int = Field(gt=0)
    moneda: Literal["PEN"]
    medio: Literal["tarjeta", "yape"]
    token: str = Field(min_length=1)
    referencia: str = Field(min_length=1, max_length=100)


class PedidoReembolso(_Estricto):
    cargo_id: str = Field(min_length=1)
    monto_centimos: int = Field(gt=0)


# --- servicio ---------------------------------------------------------------------------


class Pasarela:
    def __init__(self, almacen: Almacen, avisos: Avisos, config: Config) -> None:
        self.almacen = almacen
        self.avisos = avisos
        self.config = config
        # Una sola instancia y un solo proceso: el candado hace atomicos los pasos de un cargo o
        # un reembolso (clave de idempotencia, token de un solo uso, saldo reembolsable).
        self._candado = asyncio.Lock()

    async def tokenizar(self, pedido: PedidoTokenTarjeta | PedidoTokenYape) -> dict[str, Any]:
        ahora = datetime.now(UTC)
        if isinstance(pedido, PedidoTokenTarjeta):
            if not vencimiento_valido(pedido.vencimiento, ahora):
                raise ErrorSim(422, "validacion", "vencimiento invalido o pasado (MM/AA)")
            comp, ultimos4 = comportamiento_tarjeta(pedido.numero), pedido.numero[-4:]
        else:
            comp, ultimos4 = comportamiento_yape(pedido.codigo), None
        vida = self.config.tiempos.token_vida_s
        token = nuevo_id(f"tok_{pedido.medio}").lower()
        vence_en = datetime.fromtimestamp(ahora.timestamp() + vida, UTC).isoformat()
        # Solo se guarda el comportamiento: nunca el numero de tarjeta ni el codigo.
        await self.almacen.guardar(
            f"{TOKEN}{token}",
            {
                "medio": pedido.medio,
                "estado": comp.estado,
                "motivo": comp.motivo,
                "reintentable": comp.reintentable,
                "efecto": comp.efecto,
            },
            vida_s=vida,
        )
        return {"token": token, "medio": pedido.medio, "vence_en": vence_en, "ultimos4": ultimos4}

    async def cobrar(self, clave: str, pedido: PedidoCargo) -> tuple[dict[str, Any], bool, Efecto]:
        """Devuelve ``(cargo, es_nuevo, efecto)``. Misma clave → el mismo cargo, sin cobrar."""
        async with self._candado:
            cargo_id = await self.almacen.texto(f"{IDEM_CARGO}{clave}")
            if cargo_id is not None:
                existente = await self.almacen.leer(f"{CARGO}{cargo_id}")
                assert existente is not None  # noqa: S101
                return existente, False, "normal"
            token = await self.almacen.leer(f"{TOKEN}{pedido.token}")
            if token is None:
                raise ErrorSim(422, "token_invalido", "El token no existe, vencio o ya se uso")
            if token["medio"] != pedido.medio:
                raise ErrorSim(422, "token_invalido", "El token es de otro medio de pago")
            await self.almacen.borrar(f"{TOKEN}{pedido.token}")
            ahora = datetime.now(UTC)
            cargo = {
                "id": nuevo_id("car"),
                "estado": token["estado"],
                "motivo": token["motivo"],
                "reintentable": token["reintentable"],
                "monto_centimos": pedido.monto_centimos,
                "moneda": pedido.moneda,
                "medio": pedido.medio,
                "referencia": pedido.referencia,
                "clave_idempotencia": clave,
                "reembolsado_centimos": 0,
                "creado_en": ahora.isoformat(),
            }
            await self._registrar_cargo(cargo, ahora)
            efecto: Efecto = token["efecto"]
            if efecto == "pendiente":
                await self.almacen.indexar(
                    PENDIENTES,
                    cargo["id"],
                    _ms(ahora) + int(self.config.tiempos.pendiente_s * 1000),
                )
            elif efecto != "cortar":
                # "cortar" (…0135) no envia aviso: solo lo encuentra la conciliacion.
                await self.avisos.programar(f"cargo.{cargo['estado']}", cargo, cargo_id=cargo["id"])
            return cargo, True, efecto

    async def _registrar_cargo(self, cargo: dict[str, Any], ahora: datetime) -> None:
        await self.almacen.guardar(f"{CARGO}{cargo['id']}", cargo)
        await self.almacen.indexar(CARGOS, cargo["id"], _ms(ahora))
        await self.almacen.poner_texto(f"{IDEM_CARGO}{cargo['clave_idempotencia']}", cargo["id"])

    async def cargo_externo(self, monto_centimos: int, referencia: str) -> dict[str, Any]:
        """Cargo aprobado que el servidor no conoce (``pago_sin_compra``). Sin aviso (duda 30)."""
        ahora = datetime.now(UTC)
        cargo = {
            "id": nuevo_id("car"),
            "estado": "aprobado",
            "motivo": None,
            "reintentable": False,
            "monto_centimos": monto_centimos,
            "moneda": "PEN",
            "medio": "tarjeta",
            "referencia": referencia,
            "clave_idempotencia": nuevo_id("ext").lower(),
            "reembolsado_centimos": 0,
            "creado_en": ahora.isoformat(),
        }
        async with self._candado:
            await self._registrar_cargo(cargo, ahora)
        return cargo

    async def resolver_pendientes(self) -> int:
        """Aprueba los cargos ``pendiente`` cuyo plazo llego y agenda su aviso."""
        ids = await self.almacen.vencidos(PENDIENTES, int(time.time() * 1000))
        for cargo_id in ids:
            async with self._candado:
                cargo = await self.almacen.leer(f"{CARGO}{cargo_id}")
                if cargo is None or cargo["estado"] != "pendiente":
                    continue
                cargo["estado"] = "aprobado"
                await self.almacen.guardar(f"{CARGO}{cargo_id}", cargo)
            await self.avisos.programar("cargo.aprobado", cargo, cargo_id=cargo_id)
        return len(ids)

    async def reenviar_aviso(self, cargo_id: str) -> str | None:
        cargo = await self.almacen.leer(f"{CARGO}{cargo_id}")
        if cargo is None:
            raise ErrorSim(404, "no_encontrado", "Ese cargo no existe")
        if cargo["estado"] == "pendiente":
            raise ErrorSim(409, "cargo_pendiente", "El cargo aun no se resuelve")
        return await self.avisos.programar(
            f"cargo.{cargo['estado']}", cargo, cargo_id=cargo_id, forzar=True
        )

    async def cargo(self, cargo_id: str) -> dict[str, Any]:
        cargo = await self.almacen.leer(f"{CARGO}{cargo_id}")
        if cargo is None:
            raise ErrorSim(404, "no_encontrado", "Ese cargo no existe")
        return cargo

    async def buscar(
        self,
        indice: str,
        prefijo: str,
        idem: str,
        clave: str | None,
        desde: str | None,
        hasta: str | None,
    ) -> list[dict[str, Any]]:
        if clave is not None:
            objeto_id = await self.almacen.texto(f"{idem}{clave}")
            if objeto_id is None:
                return []
            return await self.almacen.objetos(prefijo, [objeto_id])
        if desde is None or hasta is None:
            raise ErrorSim(422, "validacion", "Envie clave_idempotencia, o desde y hasta")
        ids = await self.almacen.entre(
            indice, _ms(_fecha(desde, "desde")), _ms(_fecha(hasta, "hasta"))
        )
        return await self.almacen.objetos(prefijo, ids)

    async def reembolsar(self, clave: str, pedido: PedidoReembolso) -> tuple[dict[str, Any], bool]:
        async with self._candado:
            reembolso_id = await self.almacen.texto(f"{IDEM_REEMBOLSO}{clave}")
            if reembolso_id is not None:
                existente = await self.almacen.leer(f"{REEMBOLSO}{reembolso_id}")
                assert existente is not None  # noqa: S101
                return existente, False
            cargo = await self.almacen.leer(f"{CARGO}{pedido.cargo_id}")
            if cargo is None:
                raise ErrorSim(404, "no_encontrado", "Ese cargo no existe")
            if cargo["estado"] != "aprobado":
                raise ErrorSim(422, "cargo_no_aprobado", "Solo se reembolsa un cargo aprobado")
            saldo = cargo["monto_centimos"] - cargo["reembolsado_centimos"]
            if pedido.monto_centimos > saldo:
                raise ErrorSim(422, "monto_excede_saldo", f"Saldo reembolsable: {saldo}")
            cargo["reembolsado_centimos"] += pedido.monto_centimos
            await self.almacen.guardar(f"{CARGO}{cargo['id']}", cargo)
            ahora = datetime.now(UTC)
            reembolso = {
                "id": nuevo_id("ree"),
                "cargo_id": cargo["id"],
                "estado": "completado",
                "monto_centimos": pedido.monto_centimos,
                "clave_idempotencia": clave,
                "creado_en": ahora.isoformat(),
            }
            await self.almacen.guardar(f"{REEMBOLSO}{reembolso['id']}", reembolso)
            await self.almacen.indexar(REEMBOLSOS, reembolso["id"], _ms(ahora))
            await self.almacen.poner_texto(f"{IDEM_REEMBOLSO}{clave}", reembolso["id"])
        await self.avisos.programar("reembolso.completado", reembolso)
        return reembolso, True


# --- rutas ------------------------------------------------------------------------------

router = APIRouter(prefix="/pasarela/v1", tags=["pasarela"])
Autorizacion = Annotated[str | None, Header()]
ClaveIdem = Annotated[str | None, Header(alias="Idempotency-Key")]


def _pasarela(request: Request) -> Pasarela:
    pasarela: Pasarela = request.app.state.pasarela
    return pasarela


def _exigir_clave_idem(clave: str | None) -> str:
    if clave is None or not 1 <= len(clave) <= 200:
        raise ErrorSim(422, "validacion", "Falta la cabecera Idempotency-Key")
    return clave


@router.post("/tokens", status_code=201)
async def crear_token(
    pedido: Annotated[PedidoTokenTarjeta | PedidoTokenYape, Field(discriminator="medio")],
    request: Request,
    authorization: Autorizacion = None,
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_publica)
    return await pasarela.tokenizar(pedido)


@router.post("/cargos", status_code=201)
async def crear_cargo(
    pedido: PedidoCargo,
    request: Request,
    response: Response,
    authorization: Autorizacion = None,
    idempotency_key: ClaveIdem = None,
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_secreta)
    cargo, nuevo, efecto = await pasarela.cobrar(_exigir_clave_idem(idempotency_key), pedido)
    if not nuevo:
        response.status_code = 200
        return cargo
    if efecto == "cortar":
        await cortar(request.scope)
    if efecto == "lenta":
        await asyncio.sleep(pasarela.config.tiempos.respuesta_lenta_s)
    if efecto == "error_500":
        raise ErrorSim(500, "error_interno", "Falla simulada despues de cobrar")
    return cargo


@router.get("/cargos/{cargo_id}")
async def ver_cargo(
    cargo_id: str, request: Request, authorization: Autorizacion = None
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_secreta)
    return await pasarela.cargo(cargo_id)


@router.get("/cargos")
async def listar_cargos(
    request: Request,
    authorization: Autorizacion = None,
    clave_idempotencia: Annotated[str | None, Query()] = None,
    desde: Annotated[str | None, Query()] = None,
    hasta: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_secreta)
    items = await pasarela.buscar(CARGOS, CARGO, IDEM_CARGO, clave_idempotencia, desde, hasta)
    return {"items": items}


@router.post("/reembolsos", status_code=201)
async def crear_reembolso(
    pedido: PedidoReembolso,
    request: Request,
    response: Response,
    authorization: Autorizacion = None,
    idempotency_key: ClaveIdem = None,
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_secreta)
    reembolso, nuevo = await pasarela.reembolsar(_exigir_clave_idem(idempotency_key), pedido)
    if not nuevo:
        response.status_code = 200
    return reembolso


@router.get("/reembolsos")
async def listar_reembolsos(
    request: Request,
    authorization: Autorizacion = None,
    clave_idempotencia: Annotated[str | None, Query()] = None,
    desde: Annotated[str | None, Query()] = None,
    hasta: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    pasarela = _pasarela(request)
    _exigir_bearer(authorization, pasarela.config.clave_secreta)
    items = await pasarela.buscar(
        REEMBOLSOS, REEMBOLSO, IDEM_REEMBOLSO, clave_idempotencia, desde, hasta
    )
    return {"items": items}


__all__ = ["Pasarela", "ahora_iso", "router"]
