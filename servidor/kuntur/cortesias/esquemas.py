"""Modelos de entrada de ``/admin/cortesias`` (E07 §14)."""

from uuid import UUID

from pydantic import Field, field_validator

from kuntur.cortesias import dominio
from kuntur.cuentas.fachada import normalizar_correo
from kuntur.plataforma.esquemas import EsquemaEntrada


class ItemCortesia(EsquemaEntrada):
    funcion_id: UUID
    asiento_ids: list[UUID] = Field(min_length=1, max_length=500)


class PedidoCortesia(EsquemaEntrada):
    motivo: str = Field(max_length=500)
    destinatario_correo: str | None = Field(default=None, max_length=254)
    items: list[ItemCortesia] = Field(min_length=1, max_length=50)

    @field_validator("motivo")
    @classmethod
    def _motivo(cls, v: str) -> str:
        v = v.strip()
        if len(v) < dominio.MOTIVO_MIN:
            raise ValueError(f"El motivo debe tener al menos {dominio.MOTIVO_MIN} caracteres.")
        return v

    @field_validator("destinatario_correo")
    @classmethod
    def _correo(cls, v: str | None) -> str | None:
        if v is None:
            return None
        correo = normalizar_correo(v)
        if correo is None:
            raise ValueError("Escribe un correo valido.")
        return correo
