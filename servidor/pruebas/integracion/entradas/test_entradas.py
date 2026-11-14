"""Emision, anulacion, vistas y llaves de firma con PostgreSQL y Redis reales (T-022; E09 §9,
E06 §8, E07 §7). Las entradas se emiten llamando a la fachada: ``POST /compras`` llega con T-023."""

import asyncio
import base64
import json
from typing import Any
from uuid import UUID

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from kuntur.entradas import dominio
from kuntur.entradas import fachada as entradas
from kuntur.entradas.servicio import AAD_PRIVADA
from pruebas.integracion.cuentas.conftest import Navegador, Sistema


def _b64(t: str) -> bytes:
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


async def _cliente(sistema: Sistema, correo: str) -> tuple[Navegador, UUID]:
    r = await sistema.http.post("/api/prueba/sesiones", json={"correos": [correo]})
    assert r.status_code == 200, r.text
    (item,) = r.json()["items"]
    nav = sistema.navegador()
    nav.cookies = {"kc_sesion": item["cookie_sesion"], "kc_csrf": item["csrf"]}
    return nav, UUID(item["cuenta_id"])


async def _asientos(sistema: Sistema, funcion_id: str) -> dict[str, UUID]:
    async with sistema.bd.transaccion() as s:
        filas = await s.execute(
            text(
                "SELECT a.etiqueta, a.id FROM asiento a JOIN funcion f ON f.sala_id = a.sala_id "
                "WHERE f.id = :f"
            ),
            {"f": funcion_id},
        )
        return {f.etiqueta: f.id for f in filas}


async def _emitir(
    sistema: Sistema, funcion_id: str, cuenta: UUID, pedidos: list[tuple[str, str, int]]
) -> list[UUID]:
    asientos = await _asientos(sistema, funcion_id)
    items = [
        entradas.EntradaPorEmitir(UUID(funcion_id), asientos[etq], etq, tipo, precio)
        for etq, tipo, precio in pedidos
    ]
    async with sistema.bd.transaccion() as s:
        ids = await entradas.emitir(
            s, sistema.app.state.cifrador_entradas, items, cuenta_id=cuenta,
            ahora=sistema.app.state.reloj.ahora(),
        )  # fmt: skip
        # Lo que hara inventario.marcar_vendidos en T3 (T-023), para que INV-02 se cumpla.
        await s.execute(
            text(
                "UPDATE asiento_funcion af SET estado = 'vendido', entrada_id = e.id, "
                "version = af.version + 1 FROM entrada e WHERE e.id = ANY(:ids) "
                "AND af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id"
            ),
            {"ids": ids},
        )
    return ids


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def test_emitir_ver_y_verificar_el_qr(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    detalle = (await sistema.http.get(f"/api/v1/funciones/{fn}")).json()
    a, cuenta_a = await _cliente(sistema, "qr.a@prueba.kuntur")
    b, _ = await _cliente(sistema, "qr.b@prueba.kuntur")
    ids = await _emitir(sistema, fn, cuenta_a, [("F-12", "adulto", 2200), ("F-13", "nino", 1550)])

    # Llaves publicas: publicas y con cache de 300 s (CA-RF-CLI-09-1).
    r = await sistema.http.get("/api/v1/entradas/llaves-publicas")
    assert r.status_code == 200, r.text
    assert r.headers["Cache-Control"] == "public, max-age=300"
    llaves = {k["kid"]: _b64(k["clave_publica"]) for k in r.json()["llaves"]}
    assert [k["algoritmo"] for k in r.json()["llaves"]] == ["Ed25519"]
    assert all("=" not in k["clave_publica"] for k in r.json()["llaves"])

    r = await a.get("/yo/entradas")
    assert r.status_code == 200, r.text
    assert r.headers["Cache-Control"] == "no-store"
    vistas = {v["id"]: v for v in r.json()["items"]}
    assert set(vistas) == {str(i) for i in ids}
    adulto = vistas[str(ids[0])]
    assert adulto["estado"] == "vigente" and adulto["precio"] == "22.00"
    assert adulto["asiento_etiqueta"] == "F-12" and adulto["tipo_entrada"] == "adulto"
    assert adulto["funcion"]["id"] == fn and adulto["funcion"]["sede"] == detalle["sede"]
    assert adulto["requiere_documento"] is False and adulto["documento_texto"] is None
    assert adulto["revendible"] is True and adulto["oferta_reventa_id"] is None
    assert adulto["emitida_en"].endswith("-05:00")
    nino = vistas[str(ids[1])]
    assert nino["requiere_documento"] is True and nino["documento_texto"]
    assert nino["revendible"] is False

    for vista, t, d_doc in ((adulto, "AD", 0), (nino, "NI", 1)):
        carga = dominio.verificar(vista["token_qr"], llaves)
        assert carga.e == UUID(vista["id"]) and carga.f == UUID(fn)
        assert (carga.s, carga.l, carga.a, carga.t) == (
            detalle["sede"]["codigo"], detalle["sala"]["numero"], vista["asiento_etiqueta"], t,
        )  # fmt: skip
        m18 = 2 if detalle["pelicula"]["clasificacion"] == "M18" else 0
        assert carga.d == d_doc + m18
        # El mismo token cada vez (Ed25519 es determinista).
    again = {v["id"]: v["token_qr"] for v in (await a.get("/yo/entradas")).json()["items"]}
    assert again[str(ids[0])] == adulto["token_qr"]

    # B no ve las de A (CA-RF-CLI-11-1, parte de entradas) y una ajena no existe para el.
    assert (await b.get("/yo/entradas")).json()["items"] == []
    r = await b.get(f"/entradas/{ids[0]}")
    assert r.status_code == 404 and r.json()["codigo"] == "NO_ENCONTRADO"
    assert (await a.get(f"/entradas/{ids[0]}")).json()["token_qr"] == adulto["token_qr"]
    r = await a.get(f"/entradas/{UUID(int=0)}")
    assert r.status_code == 404

    # Taquilla de la sede de la funcion si; la de otra sede no (la sede sale de la base).
    lol = await sistema.personal(f"cajero.{detalle['sede']['codigo'].lower()}@prueba.kuntur")
    assert (await lol.get(f"/entradas/{ids[0]}")).status_code == 200
    otra = "cus" if detalle["sede"]["codigo"] == "LOL" else "lol"
    r = await (await sistema.personal(f"cajero.{otra}@prueba.kuntur")).get(f"/entradas/{ids[0]}")
    assert r.status_code == 403 and r.json()["codigo"] == "SIN_PERMISO"
    r = await (await sistema.personal("gerente1@prueba.kuntur")).get(f"/entradas/{ids[0]}")
    assert r.status_code == 403

    # Filtro por estado; un estado que no existe es VALIDACION.
    assert len((await a.get("/yo/entradas?estado=vigente")).json()["items"]) == 2
    assert (await a.get("/yo/entradas?estado=usada")).json()["items"] == []
    r = await a.get("/yo/entradas?estado=perdida")
    assert r.status_code == 422 and r.json()["codigo"] == "VALIDACION"
    # Solo clientes.
    assert (await lol.get("/yo/entradas")).status_code == 403

    # Un asiento vivo no se emite dos veces (entrada_viva_uq, INV-01).
    with pytest.raises(IntegrityError):
        await _emitir(sistema, fn, cuenta_a, [("F-12", "adulto", 2200)])

    # Anular: vigente → anulada, sin QR; idempotente; el asiento se puede volver a emitir.
    async with sistema.bd.transaccion() as s:
        ahora = sistema.app.state.reloj.ahora()
        assert await entradas.anular(s, [ids[0], ids[0]], "reembolso", ahora) == [ids[0]]
        # Lo que hara compras al reembolsar: el asiento vuelve a estar libre.
        await s.execute(
            text(
                "UPDATE asiento_funcion SET estado = 'libre', entrada_id = NULL "
                "WHERE entrada_id = :e"
            ),
            {"e": ids[0]},
        )
    async with sistema.bd.transaccion() as s:
        assert await entradas.anular(s, [ids[0]], "reembolso", ahora) == []
        # revendida solo anula desde en_reventa (E05 §2.2): la del nino sigue vigente.
        assert await entradas.anular(s, [ids[1]], "revendida", ahora) == []
    anulada = (await a.get(f"/entradas/{ids[0]}")).json()
    assert (anulada["estado"], anulada["token_qr"], anulada["revendible"]) == (
        "anulada",
        None,
        False,
    )
    assert await _uno(sistema, "SELECT motivo_anulacion FROM entrada WHERE id = :i", i=ids[0]) == (
        "reembolso"
    )
    (nueva,) = await _emitir(sistema, fn, cuenta_a, [("F-12", "adulto", 2200)])
    por_defecto = [v["id"] for v in (await a.get("/yo/entradas")).json()["items"]]
    assert set(por_defecto) == {str(ids[0]), str(ids[1]), str(nueva)}

    # Eventos de la bandeja de salida (E08 §1.2).
    async with sistema.bd.transaccion() as s:
        eventos = list(
            await s.execute(
                text(
                    "SELECT tipo, datos FROM outbox_evento WHERE tipo LIKE 'entrada.%' "
                    "ORDER BY creado_en, id"
                )
            )
        )
    tipos = [e.tipo for e in eventos]
    assert tipos.count("entrada.emitida") == 3 and tipos.count("entrada.anulada") == 1
    anul = next(e.datos for e in eventos if e.tipo == "entrada.anulada")
    assert anul == {"entrada_id": str(ids[0]), "funcion_id": fn, "motivo": "reembolso"}
    emit = next(e.datos for e in eventos if e.tipo == "entrada.emitida")
    assert emit == {"entrada_id": str(ids[0]), "funcion_id": fn, "cuenta_id": str(cuenta_a)}

    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json()["ok"] is True, r.text


async def test_llave_privada_cifrada_unica_y_rotacion(sistema: Sistema) -> None:
    await sistema.reinicio("vacio")
    cifrador = sistema.app.state.cifrador_entradas
    ahora = sistema.app.state.reloj.ahora()

    async def asegurar() -> str:
        async with sistema.bd.transaccion() as s:
            return await entradas.asegurar_llave_activa(s, cifrador, ahora)

    # Cinco a la vez crean una sola llave activa.
    assert set(await asyncio.gather(*(asegurar() for _ in range(5)))) == {"k1"}
    assert await _uno(sistema, "SELECT count(*) FROM llave_firma") == 1

    async with sistema.bd.transaccion() as s:
        fila = (
            await s.execute(text("SELECT clave_publica, clave_privada_cifrada FROM llave_firma"))
        ).one()
    privada_cruda = cifrador.descifrar_bytes(fila.clave_privada_cifrada, AAD_PRIVADA)
    assert privada_cruda not in fila.clave_privada_cifrada  # nunca en claro
    publica = Ed25519PrivateKey.from_private_bytes(privada_cruda).public_key()
    assert publica.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ) == bytes(fila.clave_publica)
    # Otra columna (AAD distinto) no la descifra.
    from kuntur.plataforma.cripto import ErrorDescifrado

    with pytest.raises(ErrorDescifrado):
        cifrador.descifrar_bytes(fila.clave_privada_cifrada, "cuenta.dni_cifrado")

    # Rotacion: k1 pasa a solo_verificacion y la siguiente operacion crea k2; las dos se publican.
    async with sistema.bd.transaccion() as s:
        await s.execute(text("UPDATE llave_firma SET estado = 'solo_verificacion'"))
    assert await asegurar() == "k2"
    r = await sistema.http.get("/api/v1/entradas/llaves-publicas")
    assert [k["kid"] for k in r.json()["llaves"]] == ["k1", "k2"]
    async with sistema.bd.transaccion() as s:
        await s.execute(text("UPDATE llave_firma SET estado = 'retirada' WHERE kid = 'k1'"))
        assert set(await entradas.llaves_para_verificar(s)) == {"k2"}
    r = await sistema.http.get("/api/v1/entradas/llaves-publicas")
    assert [k["kid"] for k in r.json()["llaves"]] == ["k2"]
    json.dumps(r.json())  # serializable tal cual
