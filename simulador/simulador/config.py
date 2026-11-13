"""Configuracion del simulador.

Reusa las variables ``KC_*`` de E02 §12 que el servidor usa para hablarle: asi las dos puntas
comparten las mismas claves sin nombres nuevos.
"""

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tiempos:
    """Demoras del contrato (E08 §5). Las pruebas propias las acortan; el servicio usa estas."""

    aviso_demora_s: float = 1.0
    reintentos_aviso_s: tuple[float, ...] = (5.0, 30.0, 120.0, 600.0)
    pendiente_s: float = 20.0
    respuesta_lenta_s: float = 30.0
    token_vida_s: int = 600
    ciclo_s: float = 0.2
    aviso_tiempo_limite_s: float = 10.0


@dataclass(frozen=True)
class Config:
    redis_url: str
    clave_secreta: str
    clave_publica: str
    secreto_webhook: str
    token_comprobantes: str
    url_publica: str
    tiempos: Tiempos = field(default_factory=Tiempos)

    @property
    def url_avisos(self) -> str:
        return f"{self.url_publica.rstrip('/')}/api/v1/webhooks/pasarela/simulada"

    @classmethod
    def desde_entorno(cls) -> "Config":
        def exigir(nombre: str) -> str:
            valor = os.environ.get(nombre, "")
            if not valor:
                raise RuntimeError(f"Falta {nombre}")
            return valor

        return cls(
            # Base 1 (E11 §2.1): el servidor usa la 0 y su reinicio de pruebas solo vacia esa.
            redis_url=os.environ.get("KC_REDIS_URL", "redis://localhost:6379/1"),
            clave_secreta=exigir("KC_PASARELA_CLAVE_SECRETA"),
            clave_publica=exigir("KC_PASARELA_CLAVE_PUBLICA"),
            secreto_webhook=exigir("KC_PASARELA_SECRETO_WEBHOOK"),
            token_comprobantes=exigir("KC_COMPROBANTES_TOKEN"),
            url_publica=exigir("KC_URL_PUBLICA"),
        )
