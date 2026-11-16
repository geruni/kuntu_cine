"""Modelos de entrada de ``reventa`` (E07 §9)."""

from uuid import UUID

from pydantic import Field

from kuntur.plataforma.esquemas import EsquemaEntrada


class PedidoPublicar(EsquemaEntrada):
    entrada_id: UUID
    # Texto con dos decimales (E07 §1); lo valida ``desde_texto``.
    precio: str = Field(max_length=20)


class PedidoComprobante(EsquemaEntrada):
    """Como el de ``POST /compras`` (E07 §6.2); la forma de cada tipo la valida ``compras``."""

    tipo: str = Field(max_length=20)
    dni: str | None = Field(default=None, max_length=20)
    ruc: str | None = Field(default=None, max_length=20)
    razon_social: str | None = Field(default=None, max_length=200)


class PedidoCompraReventa(EsquemaEntrada):
    comprobante: PedidoComprobante
