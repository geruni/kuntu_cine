"""Configuracion del proceso a partir de las variables ``KC_*`` (E02 §12).

Se lee una sola vez por proceso (``obtener_config``). Las llaves se guardan como ``SecretStr``
para que nunca aparezcan en un ``repr`` ni en un registro por accidente.
"""

import base64
import binascii
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Entorno = Literal["local", "prueba", "demo"]

# Las llaves de E10 §6 son de 32 bytes (AES-256 y HMAC-SHA-256).
LARGO_LLAVE = 32


def _decodificar_llave(valor: SecretStr, nombre: str) -> bytes:
    try:
        crudo = base64.b64decode(valor.get_secret_value(), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"{nombre} no es base64 valido") from exc
    if len(crudo) != LARGO_LLAVE:
        raise ValueError(f"{nombre} debe tener {LARGO_LLAVE} bytes")
    return crudo


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KC_", extra="ignore", frozen=True)

    entorno: Entorno = "local"
    proceso: Literal["api", "worker", "todo"] = "api"
    url_publica: str = "https://localhost:8443"

    bd_url: SecretStr
    redis_url: str = "redis://redis:6379/0"

    clave_datos: SecretStr
    clave_indice: SecretStr
    clave_sesion: SecretStr

    # Vacio = sin exportador OTLP (la observabilidad llega en T-052).
    otel_endpoint: str = ""
    fallas: str = ""
    clave_prueba: SecretStr = SecretStr("")

    # Pasarela (E02 §4, §12). Vacia = sin pasarela configurada (pruebas de caja blanca).
    pasarela: Literal["simulada", "mercadopago"] = "simulada"
    pasarela_url: str = ""
    pasarela_clave_secreta: SecretStr = SecretStr("")
    pasarela_clave_publica: str = ""  # la usa el navegador para tokenizar: no es secreta
    pasarela_secreto_webhook: SecretStr = SecretStr("")

    # Proveedor de comprobantes (E02 §4, §12). Vacio = sin proveedor (pruebas de caja blanca): los
    # comprobantes quedan pendientes hasta que haya uno.
    comprobantes_url: str = ""
    comprobantes_token: SecretStr = SecretStr("")

    # Correo (E02 §4, §12). Vacio = sin envio (pruebas de caja blanca).
    correo: Literal["smtp", "http"] = "smtp"
    correo_smtp_url: str = ""
    correo_http_token: SecretStr = SecretStr("")
    correo_remitente: str = "no-responder@kuntur.local"

    # Superusuario de la imagen de PostgreSQL. Solo lo usan migrar (para crear los roles) y, en
    # local/prueba, POST /api/prueba/reinicio (para vaciar la auditoria inmutable). No son KC_*:
    # son las variables de la imagen oficial, que ya estan en .env.
    postgres_usuario: str = Field("kuntur", validation_alias="POSTGRES_USER")
    postgres_clave: SecretStr | None = Field(None, validation_alias="POSTGRES_PASSWORD")

    # Procesos Uvicorn de esta replica de la API. No es KC_*: es la variable que el propio Uvicorn
    # lee para ``--workers`` (servidor/arrancar.sh). La API la usa para repartirse las conexiones
    # de la base entre sus procesos (``bd.grupo_por_proceso``, T-053).
    procesos_api: int = Field(2, ge=1, validation_alias="WEB_CONCURRENCY")

    @field_validator("clave_datos", "clave_indice", "clave_sesion")
    @classmethod
    def _llave_de_32_bytes(cls, valor: SecretStr, info: ValidationInfo) -> SecretStr:
        _decodificar_llave(valor, info.field_name or "llave")
        return valor

    @property
    def es_entorno_de_prueba(self) -> bool:
        """``local`` y ``prueba`` habilitan el reloj con desfase y las fallas (E03 §7.4)."""
        return self.entorno in ("local", "prueba")

    def llave_datos(self) -> bytes:
        return _decodificar_llave(self.clave_datos, "KC_CLAVE_DATOS")

    def llave_indice(self) -> bytes:
        return _decodificar_llave(self.clave_indice, "KC_CLAVE_INDICE")

    def llave_sesion(self) -> bytes:
        return _decodificar_llave(self.clave_sesion, "KC_CLAVE_SESION")


@lru_cache(maxsize=1)
def obtener_config() -> Config:
    return Config()  # type: ignore[call-arg]  # los campos obligatorios llegan del entorno
