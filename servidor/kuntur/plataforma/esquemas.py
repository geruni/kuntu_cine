"""Base de los modelos de entrada de la API."""

from pydantic import BaseModel, ConfigDict


class EsquemaEntrada(BaseModel):
    """E07 §1: un campo desconocido en la entrada es ``VALIDACION``, no se ignora en silencio."""

    model_config = ConfigDict(extra="forbid")
