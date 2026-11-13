"""Puerto ``ServicioCorreo`` (E02 §4, E03 §6)."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Adjunto:
    nombre: str
    tipo_mime: str
    contenido: bytes


class ServicioCorreo(Protocol):
    async def enviar(
        self,
        *,
        destino: str,
        asunto: str,
        html: str,
        texto: str,
        adjuntos: list[Adjunto],
        clave_idempotencia: str,
    ) -> None:
        """Envia un correo. Lanza ``ErrorDeProveedor`` si falla (E03 §6 regla 1)."""
        ...
