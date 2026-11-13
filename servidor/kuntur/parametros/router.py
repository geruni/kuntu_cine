"""``GET /admin/parametros`` y ``PUT /admin/parametros/{clave}`` (E07 §13, RF-GER-16).

``parametros`` esta por debajo de ``cuentas`` (E03 §4) y no puede importar su dependencia de
permiso. Por eso este router **no** se protege solo: ``principal`` lo incluye con
``requiere("parametro.administrar")``, que deja el ``Actor`` en ``request.state.actor`` (duda 17).
Si alguien lo incluyera sin esa dependencia, falla cerrado: sin actor no hay acceso.
"""

from typing import Any

from fastapi import APIRouter, Request

from kuntur.auditoria.fachada import Actor
from kuntur.parametros import fachada as parametros
from kuntur.parametros.dominio import Parametro
from kuntur.plataforma.bd import SesionBD
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.esquemas import EsquemaEntrada

router = APIRouter(prefix="/admin/parametros", tags=["parametros"])


class PedidoValor(EsquemaEntrada):
    # Sin tipo fijo: la regla (entero, minimo y maximo) la aplica parametros.establecer.
    valor: Any


def _actor(request: Request) -> Actor:
    actor = getattr(request.state, "actor", None)
    if not isinstance(actor, Actor):
        raise ErrorDeNegocio("SIN_PERMISO")
    return actor


def _vista(p: Parametro) -> dict[str, Any]:
    return {
        "clave": p.clave,
        "valor": p.valor,
        "minimo": None if p.minimo is None else int(p.minimo),
        "maximo": None if p.maximo is None else int(p.maximo),
        "descripcion": p.descripcion,
    }


@router.get("")
async def listar(request: Request, sesion: SesionBD) -> dict[str, Any]:
    _actor(request)
    return {"items": [_vista(p) for p in await parametros.listar(sesion)]}


@router.put("/{clave}")
async def establecer(
    clave: str, pedido: PedidoValor, request: Request, sesion: SesionBD
) -> dict[str, Any]:
    actor = _actor(request)
    ahora = request.app.state.reloj.ahora()
    return _vista(await parametros.establecer(sesion, clave, pedido.valor, actor, ahora=ahora))
