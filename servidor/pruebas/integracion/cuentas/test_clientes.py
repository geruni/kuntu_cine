"""Cuentas de cliente de punta a punta (T-009): codigos, registro, sesiones y consentimientos."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from starlette.requests import Request

from kuntur.cuentas import fachada as cuentas
from kuntur.plataforma.cripto import Cifrador
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.vivo import IdentidadVivo
from pruebas.integracion.cuentas.conftest import Navegador, Sistema


def _correo(prefijo: str = "c") -> str:
    return f"{prefijo}-{uuid.uuid4().hex[:8]}@prueba.kuntur"


def _codigo(r: object) -> str | None:
    return r.json().get("codigo")  # type: ignore[attr-defined, no-any-return]


# --- CA-RF-CLI-17-1, 17-2, 17-3 ----------------------------------------------------------


async def test_registro_por_codigo_da_sesion_con_cookies_seguras(sistema: Sistema) -> None:
    correo = _correo()
    n = sistema.navegador()
    token = await sistema.token_registro(n, correo)
    r = await n.post("/cuentas", json=await sistema.cuerpo_registro(n, token))
    assert r.status_code == 201
    cuenta = r.json()
    assert set(cuenta) == {
        "id",
        "tipo",
        "correo",
        "nombre",
        "rol",
        "sede_id",
        "tiene_passkey",
        "creado_en",
        "permisos",
    }
    assert cuenta["permisos"] == []
    assert (cuenta["correo"], cuenta["tipo"], cuenta["rol"]) == (correo, "cliente", "cliente")
    assert cuenta["creado_en"].endswith("-05:00")
    sesion = next(c for c in r.headers.get_list("set-cookie") if c.startswith("kc_sesion="))
    assert all(a in sesion.lower() for a in ("httponly", "secure", "samesite=lax", "path=/"))
    csrf = next(c for c in r.headers.get_list("set-cookie") if c.startswith("kc_csrf="))
    assert "httponly" not in csrf.lower()
    yo = await n.get("/yo")
    assert yo.status_code == 200
    assert yo.json()["id"] == cuenta["id"]


async def test_cuenta_existente_entra_con_codigo(sistema: Sistema) -> None:
    correo = _correo()
    await sistema.registrar(correo)
    n = await sistema.ingresar(correo)
    assert n.ultima is not None and n.ultima.json()["correo"] == correo
    assert (await n.get("/yo")).status_code == 200


async def test_pedir_codigo_responde_igual_y_solo_guarda_el_hmac(sistema: Sistema) -> None:
    existente = _correo()
    await sistema.registrar(existente)
    n = sistema.navegador()
    a = await n.post("/autenticacion/codigos", json={"correo": existente})
    b = await n.post("/autenticacion/codigos", json={"correo": _correo("nadie")})
    assert (a.status_code, b.status_code) == (202, 202)
    assert a.content == b.content == b"{}"
    codigo = sistema.buzon.ultimo(existente)
    async with sistema.bd.transaccion() as s:
        hashes = (await s.execute(text("SELECT codigo_hash FROM codigo_acceso"))).scalars().all()
    assert all(codigo.encode() not in bytes(h) for h in hashes)


async def test_codigo_incorrecto_suma_intentos_y_al_quinto_el_codigo_muere(
    sistema: Sistema,
) -> None:
    correo = _correo()
    await sistema.registrar(correo)
    n = sistema.navegador()
    correcto = await sistema.pedir_codigo(n, correo)
    incorrecto = f"{(int(correcto) + 1) % 1_000_000:06d}"
    for _ in range(5):
        r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": incorrecto})
        assert (r.status_code, _codigo(r)) == (401, "CODIGO_INVALIDO")
    async with sistema.bd.transaccion() as s:
        intentos = (
            await s.execute(
                text(
                    "SELECT intentos FROM codigo_acceso WHERE correo = :c "
                    "ORDER BY creado_en DESC LIMIT 1"
                ),
                {"c": correo},
            )
        ).scalar_one()
    assert intentos == 5
    # Desde T-043, los 5 fallos tambien bloquean el correo (R1, CA-RF-ADM-04-1): el correcto ya
    # no se mira. Que el codigo murio lo dice ``intentos``.
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": correcto})
    assert _codigo(r) == "CUENTA_BLOQUEADA"
    assert "kc_sesion" not in n.cookies


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_codigo_vencido_usado_y_reemplazado(sistema: Sistema) -> None:
    correo = _correo()
    await sistema.registrar(correo)
    n = sistema.navegador()

    vencido = await sistema.pedir_codigo(n, correo)
    await sistema.avanzar(11 * 60)
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": vencido})
    assert _codigo(r) == "CODIGO_INVALIDO"

    usado = await sistema.pedir_codigo(n, correo)
    ok = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": usado})
    assert ok.status_code == 200
    otro = sistema.navegador()
    r = await otro.post("/autenticacion/sesiones", json={"correo": correo, "codigo": usado})
    assert _codigo(r) == "CODIGO_INVALIDO"

    primero = await sistema.pedir_codigo(n, correo)
    segundo = await sistema.pedir_codigo(n, correo)
    if primero != segundo:
        r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": primero})
        assert _codigo(r) == "CODIGO_INVALIDO"
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": segundo})
    assert r.status_code == 200


async def test_cuenta_bloqueada_no_entra_y_no_gasta_el_codigo(sistema: Sistema) -> None:
    correo = _correo()
    await sistema.registrar(correo)
    hasta = datetime.now(UTC) + timedelta(minutes=15)
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text("UPDATE cuenta SET bloqueada_hasta = :h WHERE correo = :c"),
            {"h": hasta, "c": correo},
        )
    n = sistema.navegador()
    codigo = await sistema.pedir_codigo(n, correo)
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo})
    assert (r.status_code, _codigo(r)) == (423, "CUENTA_BLOQUEADA")


# --- CA-RF-CLI-21-1 ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "caso",
    [
        "sin_terminos",
        "terminos_nulo",
        "version_vieja",
        "no_declara",
        "sin_declaracion",
        "campo_extra",
        "nombre_vacio",
    ],
)
async def test_registro_invalido_no_crea_cuenta(sistema: Sistema, caso: str) -> None:
    n = sistema.navegador()
    correo = _correo()
    cuerpo = await sistema.cuerpo_registro(n, await sistema.token_registro(n, correo))
    if caso == "sin_terminos":
        del cuerpo["consentimientos"]["terminos"]
    elif caso == "terminos_nulo":
        cuerpo["consentimientos"]["terminos"] = None
    elif caso == "version_vieja":
        cuerpo["consentimientos"]["privacidad"] = "0.9"
    elif caso == "no_declara":
        cuerpo["declara_mayor_edad"] = False
    elif caso == "sin_declaracion":
        del cuerpo["declara_mayor_edad"]
    elif caso == "campo_extra":
        cuerpo["rol"] = "admin_ti"
    else:
        cuerpo["nombre"] = "   "
    r = await n.post("/cuentas", json=cuerpo)
    assert (r.status_code, _codigo(r)) == (422, "VALIDACION")
    assert "kc_sesion" not in n.cookies
    async with sistema.bd.transaccion() as s:
        cuentas_creadas = (
            await s.execute(text("SELECT count(*) FROM cuenta WHERE correo = :c"), {"c": correo})
        ).scalar_one()
    assert cuentas_creadas == 0


async def test_token_de_registro_vencido_o_reusado(sistema: Sistema) -> None:
    n = sistema.navegador()
    correo = _correo()
    token = await sistema.token_registro(n, correo)
    cuerpo = await sistema.cuerpo_registro(n, token)
    assert (await n.post("/cuentas", json=cuerpo)).status_code == 201
    repetido = await sistema.navegador().post("/cuentas", json=cuerpo)
    assert _codigo(repetido) == "VALIDACION"

    otro = _correo()
    cuerpo = await sistema.cuerpo_registro(n, await sistema.token_registro(n, otro))
    await sistema.avanzar(16 * 60)
    assert _codigo(await sistema.navegador().post("/cuentas", json=cuerpo)) == "VALIDACION"


async def test_al_registrarse_quedan_los_consentimientos_vigentes(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo(), marketing=True)
    r = await n.get("/yo/consentimientos")
    assert r.status_code == 200
    c = r.json()
    assert c["terminos"]["version"] == c["privacidad"]["version"] == "1.0"
    assert c["marketing"]["otorgado"] is True
    assert c["terminos"]["registrado_en"].endswith("-05:00")


# --- CA-RF-CLI-20-1 ----------------------------------------------------------------------


async def test_retirar_marketing_no_toca_terminos_ni_privacidad(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo(), marketing=True)
    antes = (await n.get("/yo/consentimientos")).json()
    await sistema.avanzar(5)
    r = await n.put("/yo/consentimientos/marketing", json={"otorgado": False})
    assert r.status_code == 200
    assert r.json()["marketing"]["otorgado"] is False
    despues = (await n.get("/yo/consentimientos")).json()
    assert despues["marketing"]["otorgado"] is False
    assert despues["marketing"]["registrado_en"] != antes["marketing"]["registrado_en"]
    assert (despues["terminos"], despues["privacidad"]) == (antes["terminos"], antes["privacidad"])
    async with sistema.bd.transaccion() as s:
        historial = (
            await s.execute(text("SELECT count(*) FROM consentimiento WHERE tipo = 'marketing'"))
        ).scalar_one()
    assert historial == 2


# --- CA-RF-CLI-19-1 ----------------------------------------------------------------------


async def test_listar_y_cerrar_otra_sesion_corta_la_cache_al_instante(sistema: Sistema) -> None:
    correo = _correo()
    a = await sistema.registrar(correo)
    b = await sistema.ingresar(correo)
    assert (await b.get("/yo")).status_code == 200  # queda en la cache de Redis
    sesiones = (await a.get("/yo/sesiones")).json()["items"]
    assert len(sesiones) == 2
    assert [s["actual"] for s in sesiones].count(True) == 1
    otra = next(s for s in sesiones if not s["actual"])
    assert set(otra) == {"id", "dispositivo", "creado_en", "ultimo_uso_en", "actual"}

    assert (await a.delete(f"/yo/sesiones/{otra['id']}")).status_code == 204
    r = await b.get("/yo")
    assert (r.status_code, _codigo(r)) == (401, "NO_AUTENTICADO")
    assert (await a.get("/yo")).status_code == 200
    restantes = (await a.get("/yo/sesiones")).json()["items"]
    assert [s["actual"] for s in restantes] == [True]


async def test_no_cierra_la_sesion_de_otra_cuenta(sistema: Sistema) -> None:
    a = await sistema.registrar(_correo())
    b = await sistema.registrar(_correo())
    ajena = (await b.get("/yo/sesiones")).json()["items"][0]["id"]
    assert _codigo(await a.delete(f"/yo/sesiones/{ajena}")) == "NO_ENCONTRADO"
    assert _codigo(await a.delete(f"/yo/sesiones/{uuid.uuid4()}")) == "NO_ENCONTRADO"
    assert (await b.get("/yo")).status_code == 200


async def test_salir_borra_las_cookies_y_la_sesion(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    copia = dict(n.cookies)
    assert (await n.delete("/autenticacion/sesiones/actual")).status_code == 204
    assert "kc_sesion" not in n.cookies
    n.cookies = copia
    assert _codigo(await n.get("/yo")) == "NO_AUTENTICADO"


async def test_sin_cookie_no_hay_acceso(sistema: Sistema) -> None:
    n = sistema.navegador()
    assert _codigo(await n.get("/yo")) == "NO_AUTENTICADO"
    n.cookies["kc_sesion"] = "token-inventado"
    assert _codigo(await n.get("/yo")) == "NO_AUTENTICADO"


async def test_csrf_y_origen(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    csrf = n.cookies.pop("kc_csrf")
    r = await n.put("/yo/consentimientos/marketing", json={"otorgado": True})
    assert (r.status_code, _codigo(r)) == (403, "SIN_PERMISO")
    n.cookies["kc_csrf"] = csrf
    r = await n.put(
        "/yo/consentimientos/marketing", json={"otorgado": True}, headers={"X-KC-CSRF": "otro"}
    )
    assert _codigo(r) == "SIN_PERMISO"
    r = await n.put(
        "/yo/consentimientos/marketing",
        json={"otorgado": True},
        headers={"Origin": "https://atacante.example"},
    )
    assert _codigo(r) == "SIN_PERMISO"
    assert (
        await n.put("/yo/consentimientos/marketing", json={"otorgado": True})
    ).status_code == 200


async def test_sesion_de_cliente_se_renueva_con_el_uso_y_vence_sin_uso(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    await sistema.avanzar(2 * 3600)
    r = await n.get("/yo")
    assert r.status_code == 200
    assert any(c.startswith("kc_sesion=") for c in r.headers.get_list("set-cookie"))
    await sistema.avanzar(29 * 24 * 3600)
    assert (await n.get("/yo")).status_code == 200  # 29 dias desde el ultimo uso: sigue
    await sistema.avanzar(31 * 24 * 3600)
    assert _codigo(await n.get("/yo")) == "NO_AUTENTICADO"


# --- cuenta y documentos legales ---------------------------------------------------------


async def test_cambiar_nombre_y_telefono_cifrado(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    r = await n.patch("/yo", json={"nombre": "Ana", "telefono": "987654321"})
    assert r.status_code == 200
    assert r.json()["nombre"] == "Ana"
    async with sistema.bd.transaccion() as s:
        cifrado = (
            await s.execute(text("SELECT telefono_cifrado FROM cuenta WHERE nombre = 'Ana'"))
        ).scalar_one()
    assert b"987654321" not in bytes(cifrado)
    cifrador = Cifrador(sistema.app.state.config.llave_datos())
    assert cifrador.descifrar(bytes(cifrado), "cuenta.telefono_cifrado") == "987654321"
    assert _codigo(await n.patch("/yo", json={"telefono": "12345"})) == "VALIDACION"


async def test_documentos_legales_publicos_con_cache(sistema: Sistema) -> None:
    n = sistema.navegador()
    for tipo in ("terminos", "privacidad", "politica_cancelacion"):
        r = await n.get(f"/documentos-legales/{tipo}")
        assert r.status_code == 200
        assert r.headers["cache-control"] == "public, max-age=300"
        cuerpo = r.json()
        # La politica de cancelacion va en la 1.1 (T-048, migracion 0023): recoge RN-27 a RN-30.
        version = "1.1" if tipo == "politica_cancelacion" else "1.0"
        assert (cuerpo["tipo"], cuerpo["version"]) == (tipo, version)
        assert cuerpo["contenido_md"].startswith("# ")
    assert _codigo(await n.get("/documentos-legales/otro")) == "NO_ENCONTRADO"


# --- eventos en vivo: canal cuenta -------------------------------------------------------


def _peticion(sistema: Sistema, n: Navegador) -> Request:
    cookie = "; ".join(f"{k}={v}" for k, v in n.cookies.items())
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/eventos",
            "headers": [(b"cookie", cookie.encode())],
            "app": sistema.app,
        }
    )


async def test_canal_cuenta_solo_para_la_propia_cuenta(sistema: Sistema) -> None:
    n = await sistema.registrar(_correo())
    cuenta_id = (await n.get("/yo")).json()["id"]
    vivo = sistema.app.state.vivo
    identidad: IdentidadVivo = await vivo.identificar(_peticion(sistema, n))
    await vivo.autorizar(identidad, (f"cuenta:{cuenta_id}",))
    with pytest.raises(ErrorDeNegocio) as error:
        await vivo.autorizar(identidad, (f"cuenta:{uuid.uuid4()}",))
    assert error.value.codigo == "SIN_PERMISO"
    with pytest.raises(ErrorDeNegocio) as error:
        await vivo.identificar(_peticion(sistema, sistema.navegador()))
    assert error.value.codigo == "NO_AUTENTICADO"


# --- API de apoyo a pruebas --------------------------------------------------------------


async def test_api_de_prueba_crea_cuentas_y_sesiones(sistema: Sistema) -> None:
    r = await sistema.http.post(
        "/api/prueba/sesiones", json={"correos": ["Uno@Prueba.Kuntur", "dos@prueba.kuntur"]}
    )
    assert r.status_code == 200
    items = r.json()["items"]
    assert [i["correo"] for i in items] == ["uno@prueba.kuntur", "dos@prueba.kuntur"]
    n = sistema.navegador()
    n.cookies = {"kc_sesion": items[0]["cookie_sesion"], "kc_csrf": items[0]["csrf"]}
    assert (await n.get("/yo")).json()["id"] == items[0]["cuenta_id"]
    assert (
        await n.put("/yo/consentimientos/marketing", json={"otorgado": True})
    ).status_code == 200

    otra = await sistema.http.post("/api/prueba/sesiones", json={"correos": ["uno@prueba.kuntur"]})
    assert otra.json()["items"][0]["cuenta_id"] == items[0]["cuenta_id"]
    assert otra.json()["items"][0]["cookie_sesion"] != items[0]["cookie_sesion"]

    lote = await sistema.http.post(
        "/api/prueba/sesiones", json={"cantidad": 300, "prefijo": "carga"}
    )
    correos = [i["correo"] for i in lote.json()["items"]]
    assert correos[0] == "carga00001@prueba.kuntur" and len(correos) == 300

    malo = await sistema.http.post("/api/prueba/sesiones", json={"correos": ["x"], "cantidad": 1})
    assert malo.status_code == 422


async def test_reinicio_base_siembra_clientes_y_conserva_referencias(sistema: Sistema) -> None:
    await sistema.registrar(_correo())
    await sistema.reinicio("base")
    async with sistema.bd.transaccion() as s:
        clientes = (
            await s.execute(
                text("SELECT correo::text FROM cuenta WHERE tipo = 'cliente' ORDER BY correo")
            )
        ).scalars()
        assert list(clientes) == [f"cliente{i}@prueba.kuntur" for i in range(1, 6)]
        documentos = (await s.execute(text("SELECT count(*) FROM documento_legal"))).scalar_one()
        assert documentos == 4  # tres 1.0 y la politica de cancelacion 1.1
        parametros = (await s.execute(text("SELECT count(*) FROM parametro"))).scalar_one()
        assert parametros == 32
    n = await sistema.ingresar("cliente1@prueba.kuntur")
    assert (await n.get("/yo/consentimientos")).json()["terminos"]["version"] == "1.0"


async def test_asegurar_clientes_es_idempotente(sistema: Sistema) -> None:
    ahora = datetime.now(UTC)
    async with sistema.bd.transaccion() as s:
        a = await cuentas.asegurar_clientes(s, ["x@prueba.kuntur"], ahora)
        b = await cuentas.asegurar_clientes(s, ["x@prueba.kuntur", "y@prueba.kuntur"], ahora)
    assert a["x@prueba.kuntur"] == b["x@prueba.kuntur"]
    assert len(b) == 2


# --- GET /api/prueba/codigos-acceso solo da codigos que sirven (duda 64) -------------------


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_codigo_de_acceso_vigente_sigue_al_ultimo_codigo_sin_usar(sistema: Sistema) -> None:
    correo = _correo("vig")
    await sistema.registrar(correo)
    estado = sistema.app.state

    async def vigente(codigo: str) -> bool:
        return await cuentas.codigo_de_acceso_vigente(
            sistema.bd, estado.cuentas, correo, codigo, estado.reloj.ahora()
        )

    n = sistema.navegador()
    assert (await n.post("/autenticacion/codigos", json={"correo": correo})).status_code == 202
    primero = sistema.buzon.ultimo(correo)
    assert await vigente(primero)
    assert not await vigente(f"{(int(primero) + 1) % 1_000_000:06d}")

    # Pedir otro anula el anterior.
    assert (await n.post("/autenticacion/codigos", json={"correo": correo})).status_code == 202
    segundo = sistema.buzon.ultimo(correo)
    if segundo != primero:
        assert not await vigente(primero)
    assert await vigente(segundo)

    # Usado ya no sirve.
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": segundo})
    assert r.status_code == 200, r.text
    assert not await vigente(segundo)

    # Vencido tampoco.
    assert (await n.post("/autenticacion/codigos", json={"correo": correo})).status_code == 202
    tercero = sistema.buzon.ultimo(correo)
    await sistema.avanzar(11 * 60)
    assert not await vigente(tercero)
    assert not await cuentas.codigo_de_acceso_vigente(
        sistema.bd, estado.cuentas, _correo("nadie"), "123456", estado.reloj.ahora()
    )
