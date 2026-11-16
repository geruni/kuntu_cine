"""Modelos de entrada de ``compras`` (E07 §6)."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from kuntur.plataforma.esquemas import EsquemaEntrada


class PedidoApartado(EsquemaEntrada):
    funcion_id: UUID
    # E07 §6 dice [1..10]; el tope real es max_asientos_por_compra (LIMITE_ASIENTOS, E09 §3 regla
    # 1). Aqui solo se corta lo absurdo.
    asiento_ids: list[UUID] = Field(max_length=100)


class PedidoItem(EsquemaEntrada):
    asiento_id: UUID
    tipo_entrada: str = Field(min_length=1, max_length=40)


class PedidoComprobante(EsquemaEntrada):
    """E07 §6.2. La forma de cada tipo (boleta con DNI opcional, factura con RUC y razon social)
    la valida ``dominio.comprobante``."""

    tipo: str = Field(max_length=20)
    dni: str | None = Field(default=None, max_length=20)
    ruc: str | None = Field(default=None, max_length=20)
    razon_social: str | None = Field(default=None, max_length=200)


class PedidoCompra(EsquemaEntrada):
    apartado_id: UUID
    items: list[PedidoItem] = Field(min_length=1, max_length=100)
    comprobante: PedidoComprobante
    correo_entrega: str | None = Field(default=None, max_length=254)


class PedidoPago(EsquemaEntrada):
    """E07 §6.3. ``monto_recibido`` es solo de efectivo en taquilla."""

    medio: Literal["yape", "tarjeta", "efectivo"]
    token: str | None = Field(default=None, min_length=1, max_length=200)
    monto_recibido: str | None = Field(default=None, max_length=20)


class PedidoEleccion(EsquemaEntrada):
    """E07 §6: ``{eleccion: "reembolso"}`` o ``{eleccion: "cambio", funcion_destino_id,
    asiento_ids}``."""

    eleccion: Literal["reembolso", "cambio"]
    funcion_destino_id: UUID | None = None
    asiento_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=100)
