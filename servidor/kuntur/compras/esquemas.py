"""Modelos de entrada de ``compras`` (E07 §6)."""

from uuid import UUID

from pydantic import Field

from kuntur.plataforma.esquemas import EsquemaEntrada


class PedidoApartado(EsquemaEntrada):
    funcion_id: UUID
    # E07 §6 dice [1..10]; el tope real es max_asientos_por_compra (LIMITE_ASIENTOS, E09 §3 regla
    # 1). Aqui solo se corta lo absurdo.
    asiento_ids: list[UUID] = Field(max_length=100)
