"""Llaves de acceso de punta a punta (T-015, CA-RF-CLI-17-4) con un autenticador de software y la
verificacion real de ``webauthn``."""

import uuid
from typing import Any

from sqlalchemy import text

from kuntur.cuentas.passkeys import DESAFIO_SEG, clave_desafio
from pruebas.integracion.cuentas.autenticador import Autenticador, b64
from pruebas.integracion.cuentas.conftest import Navegador, Sistema


def _correo(prefijo: str = "pk") -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:8]}@prueba.kuntur"


def _codigo(r: Any) -> str | None:
    return r.json().get("codigo")  # type: ignore[no-any-return]


async def _registrar_llave(n: Navegador, aut: Autenticador, nombre: str = "Mi celular") -> Any:
    opciones = (await n.post("/autenticacion/passkeys/registro/opciones", json={})).json()
    return await n.post(
        "/autenticacion/passkeys/registro", json={**aut.crear(opciones), "nombre": nombre}
    )


async def _acceder(sistema: Sistema, aut: Autenticador, **kw: Any) -> tuple[Navegador, Any]:
    n = sistema.navegador()
    opciones = (await n.post("/autenticacion/passkeys/acceso/opciones", json={})).json()
    return n, await n.post("/autenticacion/passkeys/acceso", json=aut.obtener(opciones, **kw))


async def test_registrar_y_entrar_con_la_llave_sin_codigo(sistema: Sistema) -> None:
    correo = _correo()
    n = await sistema.registrar(correo)
    aut = Autenticador()

    opciones = (await n.post("/autenticacion/passkeys/registro/opciones", json={})).json()
    # E10 §2.1: RP ID del dominio de KC_URL_PUBLICA, descubrible, UV preferred, atestacion none.
    assert opciones["rp"]["id"] == "localhost"
    assert opciones["authenticatorSelection"]["residentKey"] == "required"
    assert opciones["authenticatorSelection"]["userVerification"] == "preferred"
    assert opciones["attestation"] == "none"
    ttl = await sistema.app.state.redis.ttl(clave_desafio(opciones["challenge"]))
    assert 0 < ttl <= DESAFIO_SEG

    r = await n.post(
        "/autenticacion/passkeys/registro", json={**aut.crear(opciones), "nombre": "Mi celular"}
    )
    assert r.status_code == 201, r.text
    assert r.json()["nombre"] == "Mi celular"
    assert (await n.get("/yo")).json()["tiene_passkey"] is True
    lista = (await n.get("/yo/passkeys")).json()["items"]
    assert [p["nombre"] for p in lista] == ["Mi celular"] and lista[0]["ultimo_uso_en"] is None

    # Una segunda llave excluye la ya registrada.
    otras = (await n.post("/autenticacion/passkeys/registro/opciones", json={})).json()
    assert [c["id"] for c in otras["excludeCredentials"]] == [b64(aut.credencial_id)]

    assert (await n.delete("/autenticacion/sesiones/actual")).status_code == 204

    nueva, r = await _acceder(sistema, aut)
    assert r.status_code == 200, r.text
    assert r.json()["correo"] == correo
    assert "kc_sesion" in nueva.cookies and "kc_csrf" in nueva.cookies
    assert (await nueva.get("/yo")).status_code == 200
    async with sistema.bd.transaccion() as s:
        metodo = (
            await s.execute(text("SELECT metodo FROM sesion ORDER BY creado_en DESC LIMIT 1"))
        ).scalar_one()
        contador = (await s.execute(text("SELECT contador FROM credencial_passkey"))).scalar_one()
    assert metodo == "passkey"
    assert contador == 1
    assert (await nueva.get("/yo/passkeys")).json()["items"][0]["ultimo_uso_en"] is not None


async def test_el_desafio_sirve_una_sola_vez_y_vence(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    aut = Autenticador()
    assert (await _registrar_llave(n, aut)).status_code == 201

    otro = sistema.navegador()
    opciones = (await otro.post("/autenticacion/passkeys/acceso/opciones", json={})).json()
    respuesta = aut.obtener(opciones)
    assert (await otro.post("/autenticacion/passkeys/acceso", json=respuesta)).status_code == 200
    # Reenviar la misma respuesta (repeticion) no da otra sesion.
    repetida = await sistema.navegador().post("/autenticacion/passkeys/acceso", json=respuesta)
    assert _codigo(repetida) == "CODIGO_INVALIDO"

    # Un desafio vencido (la clave ya no esta en Redis) tampoco sirve.
    opciones = (await otro.post("/autenticacion/passkeys/acceso/opciones", json={})).json()
    await sistema.app.state.redis.delete(clave_desafio(opciones["challenge"]))
    r = await sistema.navegador().post("/autenticacion/passkeys/acceso", json=aut.obtener(opciones))
    assert _codigo(r) == "CODIGO_INVALIDO"


async def test_contador_que_no_avanza_y_origen_ajeno_se_rechazan(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    aut = Autenticador()
    assert (await _registrar_llave(n, aut)).status_code == 201
    _, r = await _acceder(sistema, aut, contador=5)
    assert r.status_code == 200, r.text
    # Una copia clonada de la llave firmaria con un contador viejo.
    _, r = await _acceder(sistema, aut, contador=5)
    assert _codigo(r) == "CODIGO_INVALIDO"
    _, r = await _acceder(sistema, aut, origen="https://otro.sitio")
    assert _codigo(r) == "CODIGO_INVALIDO"
    _, r = await _acceder(sistema, Autenticador())
    assert _codigo(r) == "CODIGO_INVALIDO"


async def test_registro_con_desafio_ajeno_o_de_acceso_es_validacion(sistema: Sistema) -> None:
    a = await sistema.registrar(_correo("pka"))
    b = await sistema.registrar(_correo("pkb"))
    opciones_a = (await a.post("/autenticacion/passkeys/registro/opciones", json={})).json()
    r = await b.post(
        "/autenticacion/passkeys/registro", json={**Autenticador().crear(opciones_a), "nombre": "x"}
    )
    assert _codigo(r) == "VALIDACION"

    acceso = (await a.post("/autenticacion/passkeys/acceso/opciones", json={})).json()
    falsas = {**acceso, "rp": {"id": "localhost"}, "user": {"id": "AAAA"}}
    r = await a.post(
        "/autenticacion/passkeys/registro", json={**Autenticador().crear(falsas), "nombre": "x"}
    )
    assert _codigo(r) == "VALIDACION"

    opciones = (await a.post("/autenticacion/passkeys/registro/opciones", json={})).json()
    r = await a.post(
        "/autenticacion/passkeys/registro",
        json={**Autenticador().crear(opciones, origen="https://otro.sitio"), "nombre": "x"},
    )
    assert _codigo(r) == "VALIDACION"

    # La misma credencial no se registra dos veces.
    aut = Autenticador()
    assert (await _registrar_llave(a, aut)).status_code == 201
    assert _codigo(await _registrar_llave(a, aut)) == "VALIDACION"


async def test_rutas_de_llaves_exigen_cliente_y_borrar_quita_el_acceso(sistema: Sistema) -> None:
    sin_sesion = sistema.navegador()
    assert (
        await sin_sesion.post("/autenticacion/passkeys/registro/opciones", json={})
    ).status_code == 401
    assert (await sin_sesion.get("/yo/passkeys")).status_code == 401
    await sistema.reinicio("base")
    personal = await sistema.personal("admin@prueba.kuntur")
    assert (
        _codigo(await personal.post("/autenticacion/passkeys/registro/opciones", json={}))
        == "SIN_PERMISO"
    )

    duena = await sistema.registrar(_correo("pkd"))
    ajena = await sistema.registrar(_correo("pke"))
    aut = Autenticador()
    assert (await _registrar_llave(duena, aut)).status_code == 201
    llave = (await duena.get("/yo/passkeys")).json()["items"][0]["id"]
    assert _codigo(await ajena.delete(f"/yo/passkeys/{llave}")) == "NO_ENCONTRADO"
    assert (await duena.delete(f"/yo/passkeys/{llave}")).status_code == 204
    assert (await duena.get("/yo")).json()["tiene_passkey"] is False
    _, r = await _acceder(sistema, aut)
    assert _codigo(r) == "CODIGO_INVALIDO"
