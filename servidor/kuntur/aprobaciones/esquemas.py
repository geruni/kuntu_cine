"""Modelos de entrada de ``aprobaciones`` (E07 §13)."""

from pydantic import Field

from kuntur.plataforma.esquemas import EsquemaEntrada


class PedidoAprobacion(EsquemaEntrada):
    comentario: str | None = Field(default=None, max_length=1000)


class PedidoRechazo(EsquemaEntrada):
    comentario: str = Field(min_length=1, max_length=1000)
