"""Modelos de entrada de ``/reclamos`` y ``/admin/reclamos`` (E07 §10 y §10.1).

Los campos obligatorios son las columnas ``NOT NULL`` de E06 §11. Un texto en blanco cuenta como
faltante. Los mensajes de error no repiten el valor recibido (E07 §2): puede ser un dato personal.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from kuntur.cuentas.fachada import normalizar_correo
from kuntur.plataforma.dinero import PATRON_TEXTO
from kuntur.plataforma.esquemas import EsquemaEntrada
from kuntur.reclamos import dominio

TEXTO_LIBRE_MAX = 4000


def _no_en_blanco(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    if not v:
        raise ValueError("No puede quedar en blanco.")
    return v


class PedidoReclamo(EsquemaEntrada):
    tipo: Literal["reclamo", "queja"]
    sede_id: UUID
    nombre: str = Field(max_length=200)
    doc_tipo: Literal["dni", "ce", "pasaporte", "ruc"]
    doc_numero: str = Field(max_length=20)
    domicilio: str = Field(max_length=300)
    telefono: str | None = Field(default=None, max_length=20)
    correo: str = Field(max_length=254)
    es_menor: bool = False
    apoderado_nombre: str | None = Field(default=None, max_length=200)
    bien_tipo: Literal["producto", "servicio"]
    # Texto con dos decimales (E07 §1); el servicio lo pasa a centimos.
    monto_reclamado: str | None = Field(default=None, max_length=20)
    descripcion: str = Field(max_length=TEXTO_LIBRE_MAX)
    pedido: str = Field(max_length=TEXTO_LIBRE_MAX)
    codigo_compra: str | None = Field(default=None, max_length=20)

    @field_validator("nombre", "domicilio", "descripcion", "pedido", "doc_numero")
    @classmethod
    def _obligatorio(cls, v: str) -> str:
        texto = _no_en_blanco(v)
        assert texto is not None  # noqa: S101
        return texto

    @field_validator("apoderado_nombre", "telefono", "codigo_compra")
    @classmethod
    def _opcional(cls, v: str | None) -> str | None:
        # Un opcional en blanco es lo mismo que no enviarlo.
        return None if v is None or not v.strip() else v.strip()

    @field_validator("telefono")
    @classmethod
    def _telefono(cls, v: str | None) -> str | None:
        if v is not None and not dominio.TELEFONO.match(v):
            raise ValueError("Escribe solo numeros (puede empezar con +).")
        return v

    @field_validator("correo")
    @classmethod
    def _correo(cls, v: str) -> str:
        correo = normalizar_correo(v)
        if correo is None:
            raise ValueError("Escribe un correo valido.")
        return correo

    @field_validator("monto_reclamado")
    @classmethod
    def _monto(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if not PATRON_TEXTO.match(v) or v.replace("0", "").replace(".", "") == "":
            raise ValueError("El monto debe tener la forma 18.50 y ser mayor que cero.")
        return v

    def errores_de_coherencia(self) -> list[dict[str, str]]:
        """Lo que depende de dos campos. Va aparte del validador de pydantic para que cada error
        nombre su campo (un ``model_validator`` lo pondria en la raiz)."""
        errores = []
        if not dominio.FORMATOS_DOC[self.doc_tipo].match(self.doc_numero):
            errores.append(
                {"campo": "doc_numero", "mensaje": "No tiene el formato de ese documento."}
            )
        if self.es_menor and self.apoderado_nombre is None:
            # E06 §11: CHECK (NOT es_menor OR apoderado_nombre IS NOT NULL).
            errores.append(
                {"campo": "apoderado_nombre", "mensaje": "Es obligatorio si es menor de edad."}
            )
        return errores

    def centimos(self) -> int | None:
        if self.monto_reclamado is None:
            return None
        enteros, decimales = self.monto_reclamado.split(".")
        return int(enteros) * 100 + int(decimales)


class PedidoRespuesta(EsquemaEntrada):
    respuesta: str = Field(max_length=TEXTO_LIBRE_MAX)

    @field_validator("respuesta")
    @classmethod
    def _largo(cls, v: str) -> str:
        v = v.strip()
        if len(v) < dominio.RESPUESTA_MIN:
            raise ValueError(f"Escribe al menos {dominio.RESPUESTA_MIN} caracteres.")
        return v
