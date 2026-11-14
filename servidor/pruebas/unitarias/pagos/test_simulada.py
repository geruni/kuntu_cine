"""``PasarelaSimulada`` traduce HTTP al puerto sin dejar salir excepciones de ``httpx``."""

import hashlib
import hmac
import json
import time

import httpx
import pytest

from kuntur.pagos.adaptadores.simulada import PasarelaSimulada
from kuntur.pagos.puertos import FirmaInvalida
from kuntur.plataforma.errores import ErrorDeProveedor

CARGO = {
    "id": "car_1",
    "estado": "aprobado",
    "motivo": None,
    "reintentable": False,
    "monto_centimos": 3750,
    "moneda": "PEN",
    "medio": "yape",
    "referencia": "KC-1",
    "clave_idempotencia": "clave-1",
    "reembolsado_centimos": 0,
    "creado_en": "2026-11-14T10:00:00+00:00",
}


def _pasarela(manejador: httpx.MockTransport, *, reloj: float | None = None) -> PasarelaSimulada:
    return PasarelaSimulada(
        "http://sim:9000/",
        "secreta",
        "secreto-avisos",
        transporte=manejador,
        reloj_real=(lambda: reloj) if reloj is not None else time.time,
    )


async def _cobrar(p: PasarelaSimulada) -> object:
    return await p.crear_cargo(
        clave_idempotencia="clave-1",
        monto_centimos=3750,
        medio="yape",
        token="tok",
        referencia="KC-1",
    )


async def test_envia_clave_bearer_y_cuerpo_y_traduce_el_cargo() -> None:
    vistas: list[httpx.Request] = []

    def manejar(peticion: httpx.Request) -> httpx.Response:
        vistas.append(peticion)
        return httpx.Response(201, json=CARGO)

    r = await _cobrar(_pasarela(httpx.MockTransport(manejar)))
    assert r.estado == "aprobado" and r.referencia_pasarela == "car_1"  # type: ignore[attr-defined]
    (p,) = vistas
    assert str(p.url) == "http://sim:9000/pasarela/v1/cargos"
    assert p.headers["Idempotency-Key"] == "clave-1"
    assert p.headers["Authorization"] == "Bearer secreta"
    assert json.loads(p.content) == {
        "monto_centimos": 3750,
        "moneda": "PEN",
        "medio": "yape",
        "token": "tok",
        "referencia": "KC-1",
    }


@pytest.mark.parametrize(
    "fallo",
    [
        httpx.ConnectError("rechazada"),
        httpx.ReadTimeout("lenta"),
        httpx.RemoteProtocolError("cortada"),
    ],
)
async def test_sin_respuesta_es_reintentable(fallo: Exception) -> None:
    def manejar(_: httpx.Request) -> httpx.Response:
        raise fallo

    with pytest.raises(ErrorDeProveedor) as exc:
        await _cobrar(_pasarela(httpx.MockTransport(manejar)))
    assert exc.value.reintentable is True


async def test_5xx_es_reintentable_y_4xx_no() -> None:
    with pytest.raises(ErrorDeProveedor) as exc:
        await _cobrar(_pasarela(httpx.MockTransport(lambda _: httpx.Response(503))))
    assert exc.value.reintentable is True
    with pytest.raises(ErrorDeProveedor) as exc:
        await _cobrar(
            _pasarela(httpx.MockTransport(lambda _: httpx.Response(401, json={"error": "x"})))
        )
    assert exc.value.reintentable is False


async def test_token_invalido_es_rechazo_reintentable_sin_referencia() -> None:
    respuesta = httpx.Response(422, json={"error": "token_invalido", "detalle": "vencio"})
    r = await _cobrar(_pasarela(httpx.MockTransport(lambda _: respuesta)))
    assert (r.estado, r.motivo, r.reintentable, r.referencia_pasarela) == (  # type: ignore[attr-defined]
        "rechazado",
        "token_invalido",
        True,
        None,
    )


async def test_respuesta_ilegible_es_definitiva() -> None:
    for respuesta in (
        httpx.Response(201, text="no es json"),
        httpx.Response(201, json=[1]),
        httpx.Response(201, json={**CARGO, "estado": "raro"}),
        httpx.Response(201, json={"estado": "aprobado"}),
    ):
        with pytest.raises(ErrorDeProveedor) as exc:
            await _cobrar(_pasarela(httpx.MockTransport(lambda _, r=respuesta: r)))
        assert exc.value.reintentable is False


async def test_consultas_y_reembolso() -> None:
    reembolso = {
        "id": "ree_1",
        "cargo_id": "car_1",
        "estado": "completado",
        "monto_centimos": 100,
        "clave_idempotencia": "r1",
        "creado_en": "…",
    }

    def manejar(p: httpx.Request) -> httpx.Response:
        if p.url.path.endswith("/cargos") and p.method == "GET":
            vacia = p.url.params.get("clave_idempotencia") == "nada"
            return httpx.Response(200, json={"items": [] if vacia else [CARGO]})
        if p.url.path.endswith("/reembolsos") and p.method == "POST":
            if json.loads(p.content)["monto_centimos"] > 3750:
                return httpx.Response(422, json={"error": "monto_excede_saldo"})
            return httpx.Response(201, json=reembolso)
        if p.url.path.endswith("/reembolsos"):
            return httpx.Response(200, json={"items": [reembolso]})
        return httpx.Response(404)

    p = _pasarela(httpx.MockTransport(manejar))
    assert (await p.consultar_cargo(clave_idempotencia="clave-1")).referencia_pasarela == "car_1"  # type: ignore[union-attr]
    assert await p.consultar_cargo(clave_idempotencia="nada") is None
    from datetime import UTC, datetime

    lista = await p.listar_cargos(desde=datetime(2026, 1, 1, tzinfo=UTC), hasta=datetime.now(UTC))
    assert [c.referencia_pasarela for c in lista] == ["car_1"]
    r = await p.crear_reembolso(
        clave_idempotencia="r1", referencia_pasarela="car_1", monto_centimos=100
    )
    assert (r.estado, r.referencia_cargo) == ("completado", "car_1")
    assert (await p.consultar_reembolso(clave_idempotencia="r1")).referencia_pasarela == "ree_1"  # type: ignore[union-attr]
    with pytest.raises(ErrorDeProveedor):
        await p.crear_reembolso(
            clave_idempotencia="r2", referencia_pasarela="car_1", monto_centimos=9999
        )
    await p.cerrar()


def _firmado(cuerpo: bytes, t: int, secreto: bytes = b"secreto-avisos") -> dict[str, str]:
    v1 = hmac.new(secreto, str(t).encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
    return {"X-Sim-Firma": f"t={t},v1={v1}"}


def test_aviso_firmado_se_verifica_con_la_hora_real() -> None:
    cuerpo = json.dumps(
        {
            "id": "evt_1",
            "tipo": "cargo.aprobado",
            "creado_en": "2026-11-14T10:00:00+00:00",
            "datos": CARGO,
        },
        separators=(",", ":"),
    ).encode()
    p = _pasarela(httpx.MockTransport(lambda _: httpx.Response(500)), reloj=1_000_000)
    aviso = p.verificar_aviso(cabeceras=_firmado(cuerpo, 1_000_000 - 300), cuerpo=cuerpo)
    assert aviso.evento_id == "evt_1" and aviso.cargo is not None
    assert aviso.cargo.clave_idempotencia == "clave-1"
    assert aviso.creado_en is not None
    for cabeceras in (
        _firmado(cuerpo, 1_000_000 - 301),
        _firmado(cuerpo, 1_000_000 + 301),
        _firmado(cuerpo, 1_000_000, b"otro"),
        {"X-Sim-Firma": "t=abc,v1=00"},
        {"X-Sim-Firma": "v1=00"},
        {},
    ):
        with pytest.raises(FirmaInvalida):
            p.verificar_aviso(cabeceras=cabeceras, cuerpo=cuerpo)


def test_aviso_bien_firmado_pero_ilegible_no_se_acepta() -> None:
    p = _pasarela(httpx.MockTransport(lambda _: httpx.Response(500)), reloj=1_000_000)
    for cuerpo in (
        b"no json",
        b'{"id":"e"}',
        b'{"id":"e","tipo":"cargo.aprobado","datos":{"x":1}}',
    ):
        with pytest.raises(FirmaInvalida):
            p.verificar_aviso(cabeceras=_firmado(cuerpo, 1_000_000), cuerpo=cuerpo)


def test_aviso_de_reembolso() -> None:
    datos = {
        "id": "ree_1",
        "cargo_id": "car_1",
        "estado": "completado",
        "monto_centimos": 5,
        "clave_idempotencia": "k",
    }
    cuerpo = json.dumps({"id": "evt_2", "tipo": "reembolso.completado", "datos": datos}).encode()
    p = _pasarela(httpx.MockTransport(lambda _: httpx.Response(500)), reloj=10_000)
    aviso = p.verificar_aviso(cabeceras=_firmado(cuerpo, 10_000), cuerpo=cuerpo)
    assert aviso.cargo is None and aviso.reembolso is not None
    assert aviso.reembolso.referencia_cargo == "car_1"
