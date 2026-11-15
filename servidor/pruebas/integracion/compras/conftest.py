"""El sistema completo con la pasarela simulada **real** (el ``simulador`` en su propio proceso).

Como el ``sistema`` de cuentas, pero con ``KC_PASARELA_URL`` apuntando al simulador de la sesion
(con el sufijo ``/pasarela/v1``, como en ``.env.ejemplo``) y el proveedor de comprobantes del mismo
simulador (T-026).
"""

from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.engine import make_url

from kuntur.plataforma.config import obtener_config
from kuntur.principal import crear_app
from pruebas.integracion.cuentas.conftest import CLAVE, ORIGEN, Buzon, Sistema
from pruebas.integracion.pagos.conftest import (
    PUBLICA,
    SECRETA,
    SECRETO_WEBHOOK,
    TOKEN_COMPROBANTES,
    Simulador,
    simulador,
)

__all__ = ["simulador", "sistema"]


@pytest.fixture
async def sistema(
    url_bd: str, url_bd_app: str, url_redis: str, simulador: Simulador
) -> AsyncIterator[Sistema]:
    admin = make_url(url_bd)
    config = obtener_config().model_copy(
        update={
            "entorno": "prueba",
            "bd_url": SecretStr(url_bd_app),
            "redis_url": url_redis,
            "clave_prueba": SecretStr(CLAVE),
            "postgres_usuario": admin.username,
            "postgres_clave": SecretStr(str(admin.password)),
            "url_publica": ORIGEN,
            "pasarela": "simulada",
            "pasarela_url": f"{simulador.url}/pasarela/v1",
            "pasarela_clave_secreta": SecretStr(SECRETA),
            "pasarela_clave_publica": PUBLICA,
            "pasarela_secreto_webhook": SecretStr(SECRETO_WEBHOOK),
            "comprobantes_url": f"{simulador.url}/comprobantes/v1",
            "comprobantes_token": SecretStr(TOKEN_COMPROBANTES),
        }
    )
    app = crear_app(config)
    buzon = Buzon()
    app.state.cuentas.enviador = buzon
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://p",
        headers={"X-KC-Clave-Prueba": CLAVE},
        timeout=30,
    ) as http:
        s = Sistema(app, http, buzon)
        await s.reinicio("base")
        yield s
        await s.reinicio("vacio")
    await app.state.compras.pagos.cerrar()
    await app.state.comprobantes.cerrar()
    await app.state.bd.cerrar()
    await app.state.redis.aclose()
