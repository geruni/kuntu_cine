"""Control del simulador para las pruebas (E08 §5.4).

Sin autenticacion: el simulador solo existe en local y prueba.
"""

import time
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from simulador.almacen import CARGO, CARGOS, REEMBOLSO, REEMBOLSOS
from simulador.fallas import Alcance, Falla, Modo

router = APIRouter(prefix="/control", tags=["control"])


class _Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PedidoFalla(_Estricto):
    alcance: Alcance
    modo: Modo
    duracion_seg: int | None = Field(default=None, gt=0)
    demora_ms: int | None = Field(default=None, ge=0, le=120_000)

    @model_validator(mode="after")
    def _demora_solo_si_lenta(self) -> "PedidoFalla":
        if self.modo == "lenta" and self.demora_ms is None:
            raise ValueError("El modo lenta exige demora_ms")
        return self


class PedidoCargoExterno(_Estricto):
    monto_centimos: int = Field(gt=0)
    referencia: str = Field(min_length=1, max_length=100)


class PedidoReenvio(_Estricto):
    cargo_id: str = Field(min_length=1)


@router.post("/reinicio")
async def reinicio(request: Request) -> dict[str, bool]:
    await request.app.state.almacen.reiniciar()
    return {"ok": True}


@router.post("/fallas")
async def fallas(pedido: PedidoFalla, request: Request) -> dict[str, Any]:
    almacen = request.app.state.almacen
    if pedido.modo == "ninguna":
        await almacen.poner_falla(pedido.alcance, None)
        return {"alcance": pedido.alcance, "modo": "ninguna", "demora_ms": 0, "hasta": None}
    hasta = None if pedido.duracion_seg is None else time.time() + pedido.duracion_seg
    falla = Falla(modo=pedido.modo, demora_ms=pedido.demora_ms or 0, hasta=hasta)
    await almacen.poner_falla(pedido.alcance, falla.a_dict())
    return {"alcance": pedido.alcance, **falla.a_dict()}


@router.get("/cargos")
async def cargos(request: Request) -> dict[str, Any]:
    return {"items": await request.app.state.almacen.todos(CARGOS, CARGO)}


@router.post("/cargos", status_code=201)
async def cargo_externo(pedido: PedidoCargoExterno, request: Request) -> dict[str, Any]:
    cargo: dict[str, Any] = await request.app.state.pasarela.cargo_externo(
        pedido.monto_centimos, pedido.referencia
    )
    return cargo


@router.get("/reembolsos")
async def reembolsos(request: Request) -> dict[str, Any]:
    return {"items": await request.app.state.almacen.todos(REEMBOLSOS, REEMBOLSO)}


@router.get("/documentos")
async def documentos(request: Request) -> dict[str, Any]:
    return {"items": await request.app.state.proveedor.todos()}


@router.post("/avisos/reenvio")
async def reenvio(pedido: PedidoReenvio, request: Request) -> dict[str, Any]:
    aviso_id = await request.app.state.pasarela.reenviar_aviso(pedido.cargo_id)
    return {"aviso_id": aviso_id}
