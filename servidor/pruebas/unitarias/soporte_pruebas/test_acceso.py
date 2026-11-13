"""La API de apoyo a pruebas no existe en demo y exige su clave (V03 §2, CS-35)."""

import httpx
import pytest
from pydantic import SecretStr

from kuntur.plataforma.config import Config, obtener_config
from kuntur.principal import crear_app

CLAVE = "clave-de-prueba-unitaria"


def _config(entorno: str, clave: str = CLAVE) -> Config:
    return obtener_config().model_copy(
        update={"entorno": entorno, "clave_prueba": SecretStr(clave)}
    )


async def _get(
    config: Config, ruta: str, cabeceras: dict[str, str] | None = None
) -> httpx.Response:
    transporte = httpx.ASGITransport(app=crear_app(config))
    async with httpx.AsyncClient(transport=transporte, base_url="http://p") as c:
        return await c.get(ruta, headers=cabeceras or {})


@pytest.mark.parametrize("ruta", ["/api/prueba/reloj", "/api/prueba/outbox", "/api/prueba/semilla"])
async def test_en_demo_no_existe(ruta: str) -> None:
    r = await _get(_config("demo"), ruta, {"X-KC-Clave-Prueba": CLAVE})
    assert r.status_code == 404
    assert r.json()["codigo"] == "NO_ENCONTRADO"


@pytest.mark.parametrize(
    "cabeceras", [{}, {"X-KC-Clave-Prueba": "otra"}, {"X-KC-Clave-Prueba": ""}]
)
async def test_sin_la_clave_correcta_no_hay_acceso(cabeceras: dict[str, str]) -> None:
    r = await _get(_config("local"), "/api/prueba/semilla", cabeceras)
    assert r.status_code == 403
    assert r.json()["codigo"] == "SIN_PERMISO"


async def test_sin_clave_configurada_nadie_entra() -> None:
    r = await _get(_config("local", clave=""), "/api/prueba/semilla", {"X-KC-Clave-Prueba": ""})
    assert r.status_code == 403


async def test_con_clave_pasa_el_control() -> None:
    # Una ruta que responde sin base ni Redis: con la clave correcta llega al servicio (404 del
    # trabajo inexistente), no al 403 del control. La forma de /semilla la cubre la integracion.
    r = await _get_post(
        _config("prueba"), "/api/prueba/trabajos/no_existe", {"X-KC-Clave-Prueba": CLAVE}
    )
    assert r.status_code == 404
    assert r.json()["codigo"] == "NO_ENCONTRADO"


async def _get_post(config: Config, ruta: str, cabeceras: dict[str, str]) -> httpx.Response:
    transporte = httpx.ASGITransport(app=crear_app(config))
    async with httpx.AsyncClient(transport=transporte, base_url="http://p") as c:
        return await c.post(ruta, headers=cabeceras)
