import httpx

from kuntur.principal import crear_app


async def test_salud_vivo_responde_ok() -> None:
    transporte = httpx.ASGITransport(app=crear_app())
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as cliente:
        respuesta = await cliente.get("/api/v1/salud/vivo")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}


async def test_salud_vivo_no_existe_fuera_del_prefijo() -> None:
    transporte = httpx.ASGITransport(app=crear_app())
    async with httpx.AsyncClient(transport=transporte, base_url="http://prueba") as cliente:
        respuesta = await cliente.get("/salud/vivo")
    assert respuesta.status_code == 404
