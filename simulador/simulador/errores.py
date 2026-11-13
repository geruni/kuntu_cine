"""Errores del simulador. No usan el formato de E07: es otro sistema, con su propio contrato."""

from typing import Any


class ErrorSim(Exception):
    def __init__(self, estado: int, codigo: str, detalle: str = "") -> None:
        super().__init__(codigo)
        self.estado = estado
        self.codigo = codigo
        self.detalle = detalle

    def cuerpo(self) -> dict[str, Any]:
        return {"error": self.codigo, "detalle": self.detalle}


class ConexionCortada(Exception):
    """La conexion se corto a proposito y no hay respuesta que enviar."""
