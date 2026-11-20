"""Lo que ``compras`` aporta a los derechos del titular (E10 §7.2, T-048). Lo registra
``principal`` en ``cuentas`` (E03 §7.3).

- ``parte_datos(entorno)``: las compras de la cuenta para ``GET /yo/datos``, con el receptor del
  comprobante descifrado y el correo de entrega, y sus opciones de cancelacion. Las entradas de cada
  compra van **sin** ``token_qr`` (duda 330); estan tambien en la parte ``entradas``.
- ``impide_borrar``: compras en curso, opciones de cancelacion pendientes o reembolsos sin
  completar (S-37; duda 328).
- ``limpiar``: ``receptor_doc_cifrado``, ``receptor_nombre`` y ``correo_entrega`` en NULL, en la
  transaccion del borrado. La compra y sus entradas se conservan.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kuntur.compras import repositorio
from kuntur.compras.flujo import AAD_DOCUMENTO, Entorno, vista
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.dinero import a_texto
from kuntur.plataforma.reloj import en_lima

ParteDatos = Callable[[AsyncSession, UUID, datetime], Awaitable[list[dict[str, Any]]]]


def _fecha(momento: datetime | None) -> str | None:
    return None if momento is None else en_lima(momento)


def _sin_qr(compra: dict[str, Any]) -> dict[str, Any]:
    return {
        **compra,
        "entradas": [
            {k: v for k, v in e.items() if k != "token_qr"} for e in compra.get("entradas", [])
        ],
    }


def parte_datos(entorno: Entorno) -> ParteDatos:
    async def compras_del_titular(
        sesion: AsyncSession, cuenta_id: UUID, ahora: datetime
    ) -> list[dict[str, Any]]:
        opciones: dict[UUID, list[dict[str, Any]]] = {}
        for o in await repositorio.opciones_de_cuenta(sesion, cuenta_id):
            opciones.setdefault(o.compra_id, []).append(
                {
                    "id": str(o.id),
                    "funcion_id": str(o.funcion_id),
                    "estado": o.estado,
                    "monto": a_texto(int(o.monto_centimos)),
                    "funcion_destino_id": None
                    if o.funcion_destino_id is None
                    else str(o.funcion_destino_id),
                    "vence_en": en_lima(o.vence_en),
                    "resuelta_en": _fecha(o.resuelta_en),
                }
            )
        resultado = []
        for c in await repositorio.todas_de_cuenta(sesion, cuenta_id):
            documento = (
                None
                if c.receptor_doc_cifrado is None
                else entorno.cifrador_datos.descifrar(bytes(c.receptor_doc_cifrado), AAD_DOCUMENTO)
            )
            resultado.append(
                {
                    **_sin_qr(await vista(sesion, entorno, c, ahora)),
                    "receptor": {
                        "doc_tipo": c.receptor_doc_tipo,
                        "doc_numero": documento,
                        "nombre": c.receptor_nombre,
                    },
                    "correo_entrega": c.correo_entrega,
                    "creado_en": en_lima(c.creado_en),
                    "cobrada_en": _fecha(c.cobrada_en),
                    "completada_en": _fecha(c.completada_en),
                    "finalizada_en": _fecha(c.finalizada_en),
                    "opciones_cancelacion": opciones.get(c.id, []),
                }
            )
        return resultado

    return compras_del_titular


async def impide_borrar(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> bool:
    if await repositorio.en_curso_de_cuenta(sesion, cuenta_id):
        return True
    if await repositorio.opcion_pendiente_de_cuenta(sesion, cuenta_id):
        return True
    return await pagos.hay_reembolsos_sin_completar(
        sesion, await repositorio.ids_de_cuenta(sesion, cuenta_id)
    )


async def limpiar(sesion: AsyncSession, cuenta_id: UUID, ahora: datetime) -> None:
    await repositorio.limpiar_personales_de_cuenta(sesion, cuenta_id)
