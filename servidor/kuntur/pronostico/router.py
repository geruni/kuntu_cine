"""``/admin/pronosticos/*`` (E07 §14; RF-OPE-04, RNF-DAT-01). Permiso ``pronostico.ver``:
operaciones solo su sede, gerencia comercial todas (E10 §4)."""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from kuntur.cuentas.fachada import Usuario, requiere
from kuntur.plataforma.bd import SesionBD
from kuntur.pronostico import dominio, servicio
from kuntur.pronostico.esquemas import PedidoCorrida

router = APIRouter(tags=["pronostico"])
Lector = Annotated[Usuario, Depends(requiere(dominio.PERMISO))]


@router.get("/admin/pronosticos/funciones")
async def funciones(
    usuario: Lector, sesion: SesionBD, semana_inicio: date, sede_id: UUID | None = None
) -> dict[str, Any]:
    """``{corrida, items: [{funcion_id, sede_id, pelicula_titulo, inicia_en, capacidad,
    entradas_esperadas, ocupacion_esperada}]}`` de la ultima corrida completada de esa semana.
    Sin ``sede_id``, la del usuario (gerencia: todas)."""
    return await servicio.funciones_de_semana(sesion, usuario, semana_inicio, sede_id)


@router.get("/admin/pronosticos/dulceria")
async def dulceria(
    usuario: Lector, sesion: SesionBD, semana_inicio: date, sede_id: UUID | None = None
) -> dict[str, Any]:
    """``{corrida, items: [{sede_id, fecha, producto, unidades_esperadas}]}``, por producto y
    dia."""
    return await servicio.dulceria_de_semana(sesion, usuario, semana_inicio, sede_id)


@router.get("/admin/pronosticos/corridas")
async def corridas(_: Lector, sesion: SesionBD) -> dict[str, Any]:
    """``{items: [corrida con metricas]}``, de la mas reciente a la mas antigua (hasta 100)."""
    return await servicio.listar_corridas(sesion)


@router.post("/admin/pronosticos/corridas", status_code=202)
async def pedir(
    pedido: PedidoCorrida, _: Lector, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    """``202 {corrida}`` con la corrida ``pendiente``: la entrena el ``worker`` (duda 333)."""
    return await servicio.pedir_corrida(
        sesion, pedido.semana_inicio, request.app.state.reloj.ahora()
    )
