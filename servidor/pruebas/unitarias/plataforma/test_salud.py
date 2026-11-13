import httpx
import pytest

from kuntur.principal import crear_app


async def _get(ruta: str, *, bd: bool = True, redis: bool = True) -> httpx.Response:
    app = crear_app()

    async def bd_responde() -> bool:
        return bd

    app.state.bd.responde = bd_responde

    class RedisFalso:
        async def ping(self) -> bool:
            if not redis:
                raise ConnectionError
            return True

        async def get(self, _: str) -> None:
            return None

    app.state.redis = RedisFalso()
    transporte = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as cliente:
        return await cliente.get(ruta)


async def test_salud_vivo_responde_ok() -> None:
    respuesta = await _get("/api/v1/salud/vivo")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


async def test_salud_vivo_no_existe_fuera_del_prefijo() -> None:
    respuesta = await _get("/salud/vivo")
    assert respuesta.status_code == 404


@pytest.mark.parametrize(
    ("bd", "redis", "estado"), [(True, True, 200), (False, True, 503), (True, False, 503)]
)
async def test_salud_listo(bd: bool, redis: bool, estado: int) -> None:
    respuesta = await _get("/api/v1/salud/listo", bd=bd, redis=redis)
    assert respuesta.status_code == estado
    assert respuesta.json() == {
        "estado": "ok" if estado == 200 else "no_listo",
        "bd": bd,
        "redis": redis,
    }
