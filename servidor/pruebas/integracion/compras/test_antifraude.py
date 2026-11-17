"""Antifraude con PostgreSQL, Redis y el simulador reales (T-043; E09 §13, §5.1, §5.2; E07 §14).

- Concurrencia: varias peticiones a la vez de una cuenta no pasan juntas su limite (Lua atomico).
- R2: un rechazo cuenta una vez aunque su resultado o ``compra.fallida`` lleguen dos veces.
- El bloqueo de pagos vence con el reloj de negocio.
- R1 por correo, el limite de codigos y la deduplicacion de alertas.
"""

import asyncio
import uuid
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text

from kuntur.antifraude import eventos as eventos_antifraude
from kuntur.antifraude import servicio as antifraude
from kuntur.compras import fachada as compras
from kuntur.pagos import fachada as pagos
from kuntur.plataforma.errores import ErrorDeNegocio
from kuntur.plataforma.outbox import Evento
from pruebas.integracion.compras.test_compras import _cliente, _compra, _pagar, _uno
from pruebas.integracion.cuentas.conftest import Sistema
from pruebas.integracion.pagos.conftest import Simulador


async def _bloqueos_de_pago(sistema: Sistema, cuenta_id: UUID) -> int:
    return int(
        await _uno(
            sistema,
            "SELECT count(*) FROM bloqueo WHERE tipo = 'pago' AND sujeto = :s",
            s=str(cuenta_id),
        )
    )


async def _cuenta_de(sistema: Sistema, compra_id: str) -> UUID:
    return UUID(str(await _uno(sistema, "SELECT cuenta_id FROM compra WHERE id = :c", c=compra_id)))


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


async def _entregar(sistema: Sistema, evento: Evento) -> None:
    """Una entrega del despachador: el suscriptor en su propia transaccion."""
    async with sistema.bd.transaccion() as s:
        await eventos_antifraude.al_fallar_compra(s, evento)


# --- concurrencia ------------------------------------------------------------------------------


async def test_peticiones_a_la_vez_de_una_cuenta_no_pasan_su_limite(sistema: Sistema) -> None:
    """``limite_cuenta_por_seg`` = 5 con rafaga 10: de 30 escrituras a la vez pasan 10 (11 si en
    el camino se repuso una ficha) y el resto recibe 429 con Retry-After."""
    n, _ = await _cliente(sistema, "af.concurrencia@prueba.kuntur")
    rs = await asyncio.gather(*(n.delete(f"/apartados/{uuid.uuid4()}") for _ in range(30)))
    limitadas = [r for r in rs if r.status_code == 429]
    pasaron = [r for r in rs if r.status_code != 429]
    assert 10 <= len(pasaron) <= 11, [r.status_code for r in rs]
    assert all(r.json()["codigo"] == "NO_ENCONTRADO" for r in pasaron)
    assert all(r.json()["codigo"] == "LIMITE_DE_PETICIONES" for r in limitadas)
    assert all(int(r.headers["Retry-After"]) >= 1 for r in limitadas)
    # Las lecturas no cuentan (E09 §13: "en rutas que modifican").
    assert (await n.get("/yo")).status_code == 200


async def test_ventana_por_minuto_a_la_vez_deja_pasar_exactamente_el_maximo(
    sistema: Sistema,
) -> None:
    cuenta = uuid.uuid4()

    async def uno() -> bool:
        try:
            await antifraude.verificar_limite("apartar", cuenta)
        except ErrorDeNegocio as e:
            assert e.codigo == "LIMITE_DE_PETICIONES"
            return False
        return True

    resultados = await asyncio.gather(*(uno() for _ in range(25)))
    assert sum(resultados) == 10


# --- R2 --------------------------------------------------------------------------------------


async def test_un_rechazo_cuenta_una_vez_aunque_se_entregue_dos_veces(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _compra(sistema, "af.r2@prueba.kuntur", ["H-1", "H-2"])
    cuenta = await _cuenta_de(sistema, c["id"])
    for _ in range(2):
        r = await _pagar(n, c["id"], simulador.token_tarjeta("fondos_insuficientes"))
        assert r.status_code == 402, r.text
    # El mismo resultado procesado otra vez (aviso de la pasarela repetido): no suma.
    intentos = await pagos_rechazados(sistema, c["id"])
    entorno = sistema.app.state.compras
    for intento_id in intentos:
        rechazo = pagos.ResultadoCargo(
            estado="rechazado",
            referencia_pasarela=None,
            clave_idempotencia=str(intento_id),
            monto_centimos=1,
            motivo="fondos_insuficientes",
            reintentable=True,
        )
        await compras.procesar_resultado_pago(entorno, intento_id, rechazo, "aviso")
    # Y compra.fallida (de otra compra de la cuenta) entregada dos veces con el mismo id.
    ahora = sistema.app.state.reloj.ahora()
    evento = Evento(
        id=uuid.uuid4(),
        tipo="compra.fallida",
        agregado_id=str(uuid.uuid4()),
        datos={"compra_id": str(uuid.uuid4()), "cuenta_id": str(cuenta), "motivo": "x"},
        traza_id=None,
        creado_en=ahora,
        intentos=0,
    )
    await _entregar(sistema, evento)
    await _entregar(sistema, evento)
    assert await _bloqueos_de_pago(sistema, cuenta) == 0, "2 rechazos: aun sin bloqueo"

    # El tercer rechazo (distinto) si bloquea, una sola vez aunque llegue compra.fallida.
    r = await _pagar(n, c["id"], simulador.token_tarjeta("fondos_insuficientes"))
    assert r.status_code == 402 and r.json()["datos"]["compra_estado"] == "fallida", r.text
    await _trabajo(sistema, "despachar_outbox")
    await _entregar(sistema, evento)
    assert await _bloqueos_de_pago(sistema, cuenta) == 1
    hasta = await _uno(
        sistema, "SELECT hasta - creado_en FROM bloqueo WHERE sujeto = :s", s=str(cuenta)
    )
    assert hasta == timedelta(minutes=30)  # pago_bloqueo_min


async def pagos_rechazados(sistema: Sistema, compra_id: str) -> list[UUID]:
    async with sistema.bd.transaccion() as s:
        filas = await s.execute(
            text("SELECT id FROM intento_pago WHERE compra_id = :c AND estado = 'rechazado'"),
            {"c": compra_id},
        )
        return list(filas.scalars())


async def test_el_bloqueo_de_pagos_vence_con_el_reloj_de_negocio(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _compra(sistema, "af.vence@prueba.kuntur", ["C-1", "C-2"])
    cuenta = await _cuenta_de(sistema, c["id"])
    for _ in range(3):
        await _pagar(n, c["id"], simulador.token_tarjeta("fondos_insuficientes"))
    assert await _bloqueos_de_pago(sistema, cuenta) == 1

    async def nueva_compra() -> dict[str, Any]:
        r = await sistema.http.post(
            "/api/prueba/pases", json={"ambito": "general", "cuenta_ids": [str(cuenta)]}
        )
        assert r.status_code == 200, r.text
        fn = (await sistema.semilla())["funciones"]["fn_normal"]
        mapa = (await n.get(f"/funciones/{fn}/mapa")).json()
        ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] in ("D-1", "D-2")]
        ap = await n.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})
        assert ap.status_code == 201, ap.text
        r = await n.post(
            "/compras",
            json={
                "apartado_id": ap.json()["id"],
                "items": [
                    {"asiento_id": a["asiento_id"], "tipo_entrada": "adulto"}
                    for a in ap.json()["asientos"]
                ],
                "comprobante": {"tipo": "boleta", "dni": None},
            },
        )
        assert r.status_code == 201, r.text
        return dict(r.json())

    await sistema.avanzar(29 * 60)
    await _trabajo(sistema, "expirar_apartados")
    c2 = await nueva_compra()
    r = await _pagar(n, c2["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 423 and r.json()["codigo"] == "PAGOS_BLOQUEADOS", r.text
    assert not [x for x in simulador.cargos() if x["referencia"] == c2["codigo"]]
    await sistema.avanzar(61)
    r = await _pagar(n, c2["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text


# --- R1 y el limite de codigos ---------------------------------------------------------------


async def test_cinco_codigos_incorrectos_bloquean_el_correo_15_minutos(sistema: Sistema) -> None:
    correo = "af.r1@prueba.kuntur"
    await sistema.registrar(correo)
    n = sistema.navegador()
    bueno = await sistema.pedir_codigo(n, correo)
    malo = f"{(int(bueno) + 1) % 1_000_000:06d}"
    for _ in range(5):
        r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": malo})
        assert r.json()["codigo"] == "CODIGO_INVALIDO", r.text
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": bueno})
    assert r.status_code == 423 and r.json()["codigo"] == "CUENTA_BLOQUEADA", r.text
    # Sin el correo ni la cuenta en el bloqueo: su indice ciego.
    sujeto = await _uno(sistema, "SELECT sujeto FROM bloqueo WHERE tipo = 'acceso'")
    assert "@" not in sujeto and len(sujeto) == 64
    await sistema.avanzar(15 * 60 + 1)
    codigo = await sistema.pedir_codigo(n, correo)
    r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo})
    assert r.status_code == 200, r.text
    # Los fallos que bloquearon no cuentan para el siguiente bloqueo: uno mas no bloquea.
    await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": malo})
    assert await _uno(sistema, "SELECT count(*) FROM bloqueo WHERE tipo = 'acceso'") == 1


async def test_el_cuarto_codigo_de_un_correo_en_10_min_da_429(sistema: Sistema) -> None:
    n = sistema.navegador()
    rs = [
        await n.post("/autenticacion/codigos", json={"correo": "af.codigos@prueba.kuntur"})
        for _ in range(4)
    ]
    assert [r.status_code for r in rs] == [202, 202, 202, 429]
    assert rs[3].json()["codigo"] == "LIMITE_DE_PETICIONES"
    assert 1 <= int(rs[3].headers["Retry-After"]) <= 600
    # Otro correo desde el mismo origen si puede (hasta 10 por hora).
    r = await n.post("/autenticacion/codigos", json={"correo": "af.otro@prueba.kuntur"})
    assert r.status_code == 202


# --- alertas ---------------------------------------------------------------------------------


async def test_una_condicion_crea_una_sola_alerta_y_admin_ti_la_revisa(
    sistema: Sistema, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def nueve(*_: Any) -> int:
        return 9

    monkeypatch.setattr(antifraude._fuentes, "ofertas_publicadas", nueve)
    _, cuenta = await _cliente(sistema, "af.r6@prueba.kuntur")
    for _ in range(3):
        async with sistema.bd.transaccion() as s:
            await antifraude.evaluar_reventa(s, cuenta, sistema.app.state.reloj.ahora())
    assert await _uno(sistema, "SELECT count(*) FROM alerta_antifraude") == 1
    assert (
        await _uno(
            sistema, "SELECT count(*) FROM outbox_evento WHERE tipo = 'antifraude.alerta_creada'"
        )
        == 1
    )
    admin = await sistema.personal("admin@prueba.kuntur")
    (alerta,) = (await admin.get("/admin/alertas-antifraude?estado=abierta")).json()["items"]
    assert alerta["regla"] == "reventa_intensiva" and alerta["cuenta_id"] == str(cuenta)
    assert alerta["detalle"] == {"ofertas_publicadas": 9, "ventana_dias": 7}
    r = await admin.post(f"/admin/alertas-antifraude/{alerta['id']}/revision")
    assert r.status_code == 200 and r.json()["estado"] == "revisada"
    r = await admin.post(f"/admin/alertas-antifraude/{alerta['id']}/revision")  # idempotente
    assert r.status_code == 200
    assert (await admin.get("/admin/alertas-antifraude?estado=abierta")).json()["items"] == []
    # El aviso a admin_ti (bandeja, E08 §2).
    await _trabajo(sistema, "despachar_outbox")
    tipos = [x["tipo"] for x in (await admin.get("/yo/notificaciones")).json()["items"]]
    assert "antifraude.alerta_creada" in tipos
    # Pasada la ventana de 7 dias, la misma condicion es otra alerta.
    await sistema.avanzar(7 * 24 * 3600 + 1)
    async with sistema.bd.transaccion() as s:
        await antifraude.evaluar_reventa(s, cuenta, sistema.app.state.reloj.ahora())
    assert await _uno(sistema, "SELECT count(*) FROM alerta_antifraude") == 2
    gerente = await sistema.personal("gerente1@prueba.kuntur")
    assert (await gerente.get("/admin/alertas-antifraude")).status_code == 403
