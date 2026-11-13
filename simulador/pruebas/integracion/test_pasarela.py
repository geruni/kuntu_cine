"""Tokens, cargos, reembolsos y avisos (E08 §5.1–5.3), un caso por valor de prueba."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from pruebas.integracion.conftest import SECRETA, Sim, firma_valida


def _clave() -> str:
    return str(uuid.uuid4())


# --- tokens -----------------------------------------------------------------------------


async def test_token_de_tarjeta_y_de_yape(sim: Sim) -> None:
    r = await sim.http.post(
        "/pasarela/v1/tokens",
        json={
            "medio": "tarjeta",
            "numero": "4111111111111111",
            "vencimiento": "12/30",
            "cvv": "123",
            "titular": "NOMBRE APELLIDO",
        },
        headers={"Authorization": "Bearer clave-publica"},
    )
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["token"].startswith("tok_tarjeta_")
    assert cuerpo["medio"] == "tarjeta"
    assert cuerpo["ultimos4"] == "1111"
    vence = datetime.fromisoformat(cuerpo["vence_en"])
    assert timedelta(minutes=9) < vence - datetime.now(UTC) <= timedelta(minutes=10)
    assert (await sim.token(codigo="123456")).startswith("tok_yape_")


async def test_token_exige_la_clave_publica(sim: Sim) -> None:
    cuerpo = {"medio": "yape", "celular": "987654321", "codigo": "123456"}
    for cabecera in ({}, {"Authorization": f"Bearer {SECRETA}"}):
        r = await sim.http.post("/pasarela/v1/tokens", json=cuerpo, headers=cabecera)
        assert r.status_code == 401


async def test_token_invalido_no_revela_el_numero(sim: Sim) -> None:
    r = await sim.http.post(
        "/pasarela/v1/tokens",
        json={
            "medio": "tarjeta",
            "numero": "41111",
            "vencimiento": "12/30",
            "cvv": "123",
            "titular": "X",
        },
        headers={"Authorization": "Bearer clave-publica"},
    )
    assert r.status_code == 422
    assert "41111" not in r.text


async def test_un_token_sirve_para_un_solo_cargo(sim: Sim) -> None:
    token = await sim.token()
    assert (await sim.cobrar(token, _clave())).status_code == 201
    r = await sim.cobrar(token, _clave())
    assert r.status_code == 422
    assert r.json()["error"] == "token_invalido"


async def test_token_de_otro_medio_no_sirve(sim: Sim) -> None:
    token = await sim.token(codigo="123456")
    r = await sim.cobrar(token, _clave(), medio="tarjeta")
    assert r.status_code == 422


# --- cargos: valores de prueba ----------------------------------------------------------


@pytest.mark.parametrize(
    ("datos", "medio", "estado", "motivo", "reintentable"),
    [
        ({"numero": "4111111111111111"}, "tarjeta", "aprobado", None, False),
        ({"numero": "4000000000000002"}, "tarjeta", "rechazado", "fondos_insuficientes", True),
        ({"numero": "4000000000000069"}, "tarjeta", "rechazado", "sospecha_fraude", False),
        ({"codigo": "123456"}, "yape", "aprobado", None, False),
        ({"codigo": "000000"}, "yape", "rechazado", "codigo_invalido", True),
        ({"codigo": "999999"}, "yape", "rechazado", "cuenta_bloqueada", False),
    ],
)
async def test_cargo_segun_valor_de_prueba_y_su_aviso_firmado(
    sim: Sim,
    datos: dict[str, str],
    medio: str,
    estado: str,
    motivo: str | None,
    reintentable: bool,
) -> None:
    r = await sim.cobrar(await sim.token(**datos), _clave(), medio=medio)
    assert r.status_code == 201
    cargo = r.json()
    assert cargo["id"].startswith("car_")
    assert (cargo["estado"], cargo["motivo"], cargo["reintentable"]) == (
        estado,
        motivo,
        reintentable,
    )
    assert cargo["monto_centimos"] == 3750
    assert cargo["moneda"] == "PEN"
    assert cargo["reembolsado_centimos"] == 0

    avisos = await sim.receptor.esperar(1)
    assert len(avisos) == 1
    assert avisos[0]["tipo"] == f"cargo.{estado}"
    assert avisos[0]["id"].startswith("evt_")
    assert avisos[0]["datos"]["id"] == cargo["id"]
    peticion = sim.receptor.recibidos[0]
    assert str(peticion.url) == "http://kuntur.prueba/api/v1/webhooks/pasarela/simulada"
    assert firma_valida(peticion)


async def test_respuesta_500_tras_aprobar_y_el_aviso_llega(sim: Sim) -> None:
    clave = _clave()
    r = await sim.cobrar(await sim.token(numero="4000000000000127"), clave)
    assert r.status_code == 500
    items = (await sim.get("/pasarela/v1/cargos", clave_idempotencia=clave)).json()["items"]
    assert [c["estado"] for c in items] == ["aprobado"]
    avisos = await sim.receptor.esperar(1)
    assert avisos[0]["tipo"] == "cargo.aprobado"


async def test_pendiente_se_aprueba_despues_y_entonces_avisa(sim: Sim) -> None:
    r = await sim.cobrar(await sim.token(numero="4000000000000143"), _clave())
    assert r.status_code == 201
    cargo = r.json()
    assert cargo["estado"] == "pendiente"
    await asyncio.sleep(0.15)
    assert sim.receptor.recibidos == []
    avisos = await sim.receptor.esperar(1)
    assert avisos[0]["tipo"] == "cargo.aprobado"
    assert (await sim.get(f"/pasarela/v1/cargos/{cargo['id']}")).json()["estado"] == "aprobado"


async def test_respuesta_lenta_agota_el_tiempo_del_cliente_y_el_aviso_llega(
    servidor_real: Sim,
) -> None:
    clave = _clave()
    token = await servidor_real.token(numero="4000000000000119")
    with pytest.raises(httpx.ReadTimeout):
        await servidor_real.http.post(
            "/pasarela/v1/cargos",
            json={
                "monto_centimos": 3750,
                "moneda": "PEN",
                "medio": "tarjeta",
                "token": token,
                "referencia": "KC-1",
            },
            headers={"Authorization": f"Bearer {SECRETA}", "Idempotency-Key": clave},
            timeout=0.3,
        )
    avisos = await servidor_real.receptor.esperar(1)
    assert avisos[0]["tipo"] == "cargo.aprobado"
    # El reintento con la misma clave encuentra el cargo, sin esperar ni cobrar de nuevo.
    reintento = await servidor_real.cobrar("tok_ya_usado", clave)
    assert reintento.status_code == 200
    assert reintento.json()["estado"] == "aprobado"


async def test_conexion_cortada_sin_respuesta_y_sin_aviso(servidor_real: Sim) -> None:
    clave = _clave()
    with pytest.raises((httpx.RemoteProtocolError, httpx.ReadError)):
        await servidor_real.cobrar(await servidor_real.token(numero="4000000000000135"), clave)
    items = (await servidor_real.get("/pasarela/v1/cargos", clave_idempotencia=clave)).json()
    assert [c["estado"] for c in items["items"]] == ["aprobado"]
    await asyncio.sleep(0.3)
    assert servidor_real.receptor.recibidos == []


# --- idempotencia y consultas -----------------------------------------------------------


async def test_misma_clave_devuelve_el_mismo_cargo_sin_cobrar_de_nuevo(sim: Sim) -> None:
    clave = _clave()
    primero = await sim.cobrar(await sim.token(), clave)
    segundo = await sim.cobrar(await sim.token(), clave)
    assert (primero.status_code, segundo.status_code) == (201, 200)
    assert primero.json() == segundo.json()
    assert len((await sim.http.get("/control/cargos")).json()["items"]) == 1
    await asyncio.sleep(0.2)
    assert len(sim.receptor.recibidos) == 1


async def test_dos_cobros_simultaneos_con_la_misma_clave_son_un_cargo(sim: Sim) -> None:
    clave = _clave()
    tokens = [await sim.token() for _ in range(5)]
    respuestas = await asyncio.gather(*(sim.cobrar(t, clave) for t in tokens))
    assert sorted(r.status_code for r in respuestas) == [200, 200, 200, 200, 201]
    assert len({r.json()["id"] for r in respuestas}) == 1


async def test_cargos_exigen_clave_secreta_e_idempotency_key(sim: Sim) -> None:
    token = await sim.token()
    cuerpo = {
        "monto_centimos": 100,
        "moneda": "PEN",
        "medio": "tarjeta",
        "token": token,
        "referencia": "x",
    }
    sin_clave = await sim.http.post(
        "/pasarela/v1/cargos", json=cuerpo, headers={"Authorization": f"Bearer {SECRETA}"}
    )
    assert sin_clave.status_code == 422
    con_publica = await sim.http.post(
        "/pasarela/v1/cargos",
        json=cuerpo,
        headers={"Authorization": "Bearer clave-publica", "Idempotency-Key": "k"},
    )
    assert con_publica.status_code == 401


async def test_consultas_de_cargos(sim: Sim) -> None:
    antes = datetime.now(UTC)
    clave = _clave()
    cargo = (await sim.cobrar(await sim.token(), clave)).json()
    despues = datetime.now(UTC)
    assert (await sim.get(f"/pasarela/v1/cargos/{cargo['id']}")).json() == cargo
    assert (await sim.get("/pasarela/v1/cargos/car_no_existe")).status_code == 404
    por_clave = await sim.get("/pasarela/v1/cargos", clave_idempotencia=clave)
    assert por_clave.json() == {"items": [cargo]}
    vacio = await sim.get("/pasarela/v1/cargos", clave_idempotencia="otra")
    assert vacio.json() == {"items": []}
    rango = await sim.get("/pasarela/v1/cargos", desde=antes.isoformat(), hasta=despues.isoformat())
    assert rango.json() == {"items": [cargo]}
    fuera = await sim.get(
        "/pasarela/v1/cargos",
        desde=(antes - timedelta(hours=2)).isoformat(),
        hasta=(antes - timedelta(hours=1)).isoformat(),
    )
    assert fuera.json() == {"items": []}
    assert (await sim.get("/pasarela/v1/cargos")).status_code == 422


# --- reembolsos -------------------------------------------------------------------------


async def _reembolsar(sim: Sim, cargo_id: str, monto: int, clave: str) -> httpx.Response:
    return await sim.http.post(
        "/pasarela/v1/reembolsos",
        json={"cargo_id": cargo_id, "monto_centimos": monto},
        headers={"Authorization": f"Bearer {SECRETA}", "Idempotency-Key": clave},
    )


async def test_reembolsos_parciales_hasta_el_saldo(sim: Sim) -> None:
    cargo = (await sim.cobrar(await sim.token(), _clave())).json()
    clave = _clave()
    primero = await _reembolsar(sim, cargo["id"], 2000, clave)
    assert primero.status_code == 201
    r = primero.json()
    assert r["id"].startswith("ree_")
    assert (r["estado"], r["monto_centimos"], r["cargo_id"]) == ("completado", 2000, cargo["id"])
    repetido = await _reembolsar(sim, cargo["id"], 2000, clave)
    assert repetido.status_code == 200
    assert repetido.json() == r
    excede = await _reembolsar(sim, cargo["id"], 1751, _clave())
    assert excede.status_code == 422
    assert (await _reembolsar(sim, cargo["id"], 1750, _clave())).status_code == 201
    actual = (await sim.get(f"/pasarela/v1/cargos/{cargo['id']}")).json()
    assert actual["reembolsado_centimos"] == 3750
    listado = await sim.get("/pasarela/v1/reembolsos", clave_idempotencia=clave)
    assert listado.json() == {"items": [r]}
    tipos = [a["tipo"] for a in await sim.receptor.esperar(3)]
    assert sorted(tipos) == ["cargo.aprobado", "reembolso.completado", "reembolso.completado"]


async def test_no_se_reembolsa_un_cargo_rechazado_ni_uno_inexistente(sim: Sim) -> None:
    cargo = (await sim.cobrar(await sim.token(numero="4000000000000002"), _clave())).json()
    assert (await _reembolsar(sim, cargo["id"], 100, _clave())).status_code == 422
    assert (await _reembolsar(sim, "car_no", 100, _clave())).status_code == 404


# --- avisos: reintentos -----------------------------------------------------------------


async def test_aviso_sin_2xx_se_reintenta_con_el_mismo_id(sim: Sim) -> None:
    sim.receptor.codigos = [500, 503]
    await sim.cobrar(await sim.token(), _clave())
    avisos = await sim.receptor.esperar(3)
    assert len(avisos) == 3
    assert len({a["id"] for a in avisos}) == 1
    assert all(firma_valida(p) for p in sim.receptor.recibidos)
    await asyncio.sleep(0.3)
    assert len(sim.receptor.recibidos) == 3


async def test_aviso_se_abandona_tras_cuatro_reintentos(sim: Sim) -> None:
    sim.receptor.codigos = [500] * 10
    await sim.cobrar(await sim.token(), _clave())
    await sim.receptor.esperar(5)
    await asyncio.sleep(0.4)
    assert len(sim.receptor.recibidos) == 5
