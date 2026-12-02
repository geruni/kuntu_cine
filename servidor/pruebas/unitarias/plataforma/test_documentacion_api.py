"""T-054: `/api/v1/docs` y `/api/v1/openapi.json` son rutas publicas que E07 no declara (E10 §1,
negar por defecto). Solo existen en local y prueba; el esquema del repositorio se sigue
generando."""

import httpx
import pytest
from pydantic import SecretStr

from kuntur.plataforma.config import Config
from kuntur.principal import crear_app

_RELLENO = SecretStr("A" * 43 + "=")  # 32 bytes en base64, como en guiones/exportar_openapi.py


def _config(entorno: str) -> Config:
    # Los campos con validation_alias tienen valor por defecto; mypy no lo ve (como obtener_config).
    return Config(  # type: ignore[call-arg]
        entorno=entorno,  # type: ignore[arg-type]
        bd_url=SecretStr("postgresql+asyncpg://nadie@localhost/nada"),
        clave_datos=_RELLENO,
        clave_indice=_RELLENO,
        clave_sesion=_RELLENO,
    )


async def _estado(entorno: str, ruta: str) -> int:
    transporte = httpx.ASGITransport(app=crear_app(_config(entorno)))
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as c:
        return (await c.get(ruta)).status_code


@pytest.mark.parametrize("ruta", ["/api/v1/docs", "/api/v1/openapi.json"])
async def test_fuera_de_local_y_prueba_no_hay_documentacion_publica(ruta: str) -> None:
    assert await _estado("demo", ruta) == 404


async def test_en_local_sigue_la_documentacion() -> None:
    assert await _estado("local", "/api/v1/openapi.json") == 200


def test_make_openapi_sigue_generando_el_esquema_en_demo() -> None:
    """guiones/exportar_openapi.py usa entorno demo y app.openapi(): no depende de la ruta."""
    esquema = crear_app(_config("demo")).openapi()
    assert len(esquema["paths"]) > 100
