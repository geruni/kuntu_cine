"""``CorreoSmtp`` contra un Mailpit real, y la lectura del codigo que usa la API de pruebas."""

import time
import uuid
from collections.abc import Iterator

import httpx
import pytest
from testcontainers.core.container import DockerContainer

from kuntur.notificaciones import fachada as notificaciones
from kuntur.notificaciones.adaptadores.smtp import CorreoSmtp
from kuntur.plataforma.config import obtener_config
from kuntur.plataforma.errores import ErrorDeNegocio, ErrorDeProveedor
from kuntur.soporte_pruebas import servicio


@pytest.fixture(scope="module")
def mailpit() -> Iterator[tuple[str, str]]:
    """(URL SMTP, URL HTTP) de un Mailpit recien levantado."""
    with DockerContainer("axllent/mailpit:latest").with_exposed_ports(1025, 8025) as c:
        host = c.get_container_host_ip()
        http = f"http://{host}:{c.get_exposed_port(8025)}"
        for _ in range(100):
            try:
                if httpx.get(f"{http}/api/v1/info", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        yield f"smtp://{host}:{c.get_exposed_port(1025)}", http


async def test_envia_el_codigo_y_la_api_de_pruebas_lo_lee(
    mailpit: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    smtp, http = mailpit
    monkeypatch.setattr(servicio, "_url_mailpit", lambda _config: http)
    enviar = notificaciones.enviador_de_codigos(CorreoSmtp(smtp, "no-responder@kuntur.local"))
    correo = f"c-{uuid.uuid4().hex[:6]}@prueba.kuntur"
    await enviar(correo, "111111", 10, str(uuid.uuid4()))
    await enviar(correo, "222222", 10, str(uuid.uuid4()))
    leido = await servicio.ultimo_codigo(obtener_config(), correo)
    assert (leido["correo"], leido["codigo"]) == (correo, "222222")
    with pytest.raises(ErrorDeNegocio):
        await servicio.ultimo_codigo(obtener_config(), "nadie@prueba.kuntur")

    # Un codigo que ya no sirve no se entrega: quien lo pide espera al nuevo (duda 64).
    async def ya_no_sirve(_codigo: str) -> bool:
        return False

    async def sirve(codigo: str) -> bool:
        return codigo == "222222"

    with pytest.raises(ErrorDeNegocio) as error:
        await servicio.ultimo_codigo(obtener_config(), correo, ya_no_sirve)
    assert error.value.codigo == "NO_ENCONTRADO"
    assert (await servicio.ultimo_codigo(obtener_config(), correo, sirve))["codigo"] == "222222"


async def test_smtp_caido_es_error_de_proveedor_reintentable() -> None:
    correo = CorreoSmtp("smtp://127.0.0.1:1", "no-responder@kuntur.local", tiempo_limite=1)
    with pytest.raises(ErrorDeProveedor) as error:
        await correo.enviar(
            destino="a@b.pe", asunto="x", html="x", texto="x", adjuntos=[], clave_idempotencia="k"
        )
    assert error.value.reintentable
    assert "a@b.pe" not in str(error.value)


def test_sin_smtp_no_hay_servicio_de_correo() -> None:
    config = obtener_config().model_copy(update={"correo_smtp_url": ""})
    assert notificaciones.crear_servicio_correo(config) is None
    con = config.model_copy(update={"correo_smtp_url": "smtp://correo:1025"})
    assert isinstance(notificaciones.crear_servicio_correo(con), CorreoSmtp)
