"""Ingreso en linea y aforo con PostgreSQL y Redis reales (T-032; E09 §10.1, §10.4; E07 §8;
RN-36 a RN-38; INV-16, INV-18)."""

import asyncio
import uuid
from datetime import datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text

from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.entradas.test_entradas import _cliente, _emitir

PORTERO = "ingreso.lol@prueba.kuntur"
PORTERO2 = "ingreso2.lol@prueba.kuntur"


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _filas(sistema: Sistema, sql: str, **p: Any) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        return list((await s.execute(text(sql), p)).scalars())


async def _invariantes(sistema: Sistema) -> None:
    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json() == {"ok": True}, r.json()


async def _fn(sistema: Sistema, alias: str = "fn_ingreso") -> str:
    return str((await sistema.semilla())["funciones"][alias])


async def _tokens(sistema: Sistema, funcion_id: str, etiquetas: list[str]) -> list[str]:
    correo = f"puerta-{uuid.uuid4().hex[:8]}@prueba.kuntur"
    nav, cuenta = await _cliente(sistema, correo)
    ids = await _emitir(sistema, funcion_id, cuenta, [(e, "adulto", 2200) for e in etiquetas])
    tokens = []
    for i in ids:
        r = await nav.get(f"/entradas/{i}")
        assert r.status_code == 200, r.text
        tokens.append(r.json()["token_qr"])
    return tokens


class Puerta:
    def __init__(self, nav: Navegador) -> None:
        self.nav = nav
        self.id = str(uuid.uuid4())

    @classmethod
    async def nueva(cls, sistema: Sistema, correo: str = PORTERO) -> "Puerta":
        p = cls(await sistema.personal(correo))
        r = await p.nav.post("/ingreso/dispositivos", json={"id": p.id, "nombre": "Puerta"})
        assert r.status_code == 201, r.text
        return p

    async def validar(
        self, token: str, funciones: list[str], tipo: str = "ingreso", id_: str | None = None
    ) -> dict[str, Any]:
        ahora = datetime.now().astimezone()
        r = await self.nav.post(
            "/ingreso/validaciones",
            json={
                "id": id_ or str(uuid.uuid4()),
                "dispositivo_id": self.id,
                "tipo": tipo,
                "token_qr": token,
                "funciones_activas": funciones,
                "ocurrida_en": ahora.isoformat(),
                "hlc": f"{int(ahora.timestamp() * 1000):013d}-000000-{self.id}",
            },
        )
        assert r.status_code == 200, r.text
        return dict(r.json())


async def test_dos_puertas_con_la_misma_entrada_a_la_vez_solo_una_la_acepta(
    sistema: Sistema,
) -> None:
    fn = await _fn(sistema)
    (token,) = await _tokens(sistema, fn, ["A-1"])
    puertas = [await Puerta.nueva(sistema, c) for c in (PORTERO, PORTERO2, PORTERO, PORTERO2)]
    resultados = await asyncio.gather(*(p.validar(token, [fn]) for p in puertas * 3))
    motivos = sorted(str(r["motivo_rechazo"]) for r in resultados)
    assert motivos == ["ENTRADA_YA_USADA"] * 11 + ["None"], motivos
    sql = "SELECT dentro FROM aforo_funcion WHERE funcion_id = :f"
    assert await _uno(sistema, sql, f=UUID(fn)) == 1
    sql = "SELECT count(*) FROM validacion WHERE funcion_id = :f"
    assert await _uno(sistema, sql, f=UUID(fn)) == 12, "los rechazos tambien se registran"
    await _invariantes(sistema)


@pytest.mark.usefixtures("sin_limites_de_peticiones")
async def test_el_mismo_id_a_la_vez_mueve_el_aforo_una_sola_vez(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    (token,) = await _tokens(sistema, fn, ["A-2"])
    puerta = await Puerta.nueva(sistema)
    id_ = str(uuid.uuid4())
    resultados = await asyncio.gather(*(puerta.validar(token, [fn], id_=id_) for _ in range(8)))
    assert {(r["id"], r["resultado"]) for r in resultados} == {(id_, "aceptada")}
    sql = "SELECT ingresos FROM aforo_funcion WHERE funcion_id = :f"
    assert await _uno(sistema, sql, f=UUID(fn)) == 1
    assert await _uno(sistema, "SELECT count(*) FROM validacion WHERE id = :v", v=UUID(id_)) == 1
    # Otro lector con ese id: no es una repeticion.
    otra = await Puerta.nueva(sistema)
    r = await otra.nav.post(
        "/ingreso/validaciones",
        json={"id": id_, "dispositivo_id": otra.id, "tipo": "ingreso", "token_qr": token,
              "funciones_activas": [fn], "ocurrida_en": "2026-11-19T19:00:00-05:00",
              "hlc": f"1795300364000-000000-{otra.id}"},
    )  # fmt: skip
    assert r.status_code == 422 and r.json()["codigo"] == "IDEMPOTENCIA_CONFLICTO", r.text


async def test_salida_y_reingreso_nunca_dejan_el_aforo_negativo(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    (token,) = await _tokens(sistema, fn, ["A-3"])
    p = await Puerta.nueva(sistema)
    assert (await p.validar(token, [fn], "salida"))["motivo_rechazo"] == "ENTRADA_NO_INGRESADA"
    assert (await p.validar(token, [fn]))["aforo"]["dentro"] == 1
    salidas = await asyncio.gather(*(p.validar(token, [fn], "salida") for _ in range(5)))
    assert sorted(str(r["motivo_rechazo"]) for r in salidas) == (
        ["ENTRADA_NO_INGRESADA"] * 4 + ["None"]
    )
    reingreso = await p.validar(token, [fn], "reingreso")
    assert reingreso["resultado"] == "aceptada" and reingreso["aforo"]["dentro"] == 1
    sql = (
        "SELECT (ingresos, salidas, reingresos, dentro)::text FROM aforo_funcion "
        "WHERE funcion_id = :f"
    )
    assert await _uno(sistema, sql, f=UUID(fn)) == "(1,1,1,1)"
    await _invariantes(sistema)


async def test_rechazos_sin_entrada_quedan_registrados(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    p = await Puerta.nueva(sistema)
    r = await p.validar("no es un token", [fn])
    assert r["motivo_rechazo"] == "QR_ILEGIBLE" and r["entrada"] is None
    sql = (
        "SELECT (entrada_id IS NULL AND motivo_rechazo = 'QR_ILEGIBLE') FROM validacion "
        "WHERE id = :v"
    )
    assert await _uno(sistema, sql, v=UUID(r["id"])) is True


async def test_la_alerta_del_90_por_ciento_sale_una_sola_vez(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    tokens = await _tokens(sistema, fn, ["B-1", "B-2", "B-3", "B-4"])
    async with sistema.bd.transaccion() as s:  # una sala de 3 para no comprar 135 entradas
        await s.execute(text("UPDATE aforo_funcion SET capacidad = 3 WHERE funcion_id = :f"),
                        {"f": UUID(fn)})  # fmt: skip
    p = await Puerta.nueva(sistema)
    sql = (
        "SELECT count(*) FROM outbox_evento WHERE tipo = 'aforo.umbral_alcanzado' "
        "AND agregado_id = :f"
    )
    for t in tokens[:2]:
        await p.validar(t, [fn])
    assert await _uno(sistema, sql, f=fn) == 0, "2 de 3 es 66 %"
    await p.validar(tokens[2], [fn])
    assert await _uno(sistema, sql, f=fn) == 1
    salida = await p.validar(tokens[2], [fn], "salida")
    assert salida["aforo"]["dentro"] == 2
    await p.validar(tokens[2], [fn], "reingreso")
    await p.validar(tokens[3], [fn])
    assert await _uno(sistema, sql, f=fn) == 1, "volver a pasar el umbral no avisa otra vez"


async def test_el_manifiesto_no_tiene_datos_personales(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    await _tokens(sistema, fn, ["C-1"])
    p = await Puerta.nueva(sistema)
    r = await p.nav.get("/ingreso/manifiesto", params={"funcion_id": fn})
    assert r.status_code == 200, r.text
    assert "@prueba.kuntur" not in r.text and "cuenta" not in r.text and "compra" not in r.text
    (entrada,) = r.json()["funciones"][0]["entradas"]
    assert set(entrada) == {"id", "asiento_etiqueta", "estado", "tipo_entrada",
                            "requiere_documento", "fuera"}  # fmt: skip
    demasiadas = [("funcion_id", str(uuid.uuid4())) for _ in range(11)]
    r = await p.nav.get("/ingreso/manifiesto", params=demasiadas)
    assert r.status_code == 422, r.text
    r = await p.nav.get("/ingreso/manifiesto", params={"funcion_id": str(uuid.uuid4())})
    assert r.status_code == 404 and r.json()["codigo"] == "NO_ENCONTRADO", r.text


async def test_vencer_entradas_por_lotes(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    usada, *_ = await _tokens(sistema, fn, ["D-1", "D-2", "D-3"])
    p = await Puerta.nueva(sistema)
    assert (await p.validar(usada, [fn]))["resultado"] == "aceptada"
    r = await sistema.http.post("/api/prueba/trabajos/vencer_entradas")
    assert r.status_code == 200, r.text
    sql = "SELECT count(*) FROM entrada WHERE funcion_id = :f AND estado = 'vigente'"
    assert await _uno(sistema, sql, f=UUID(fn)) == 2, "la funcion no termino: nada vence"
    sql_v = (
        "SELECT array_agg(af.version ORDER BY e.asiento_etiqueta) FROM entrada e "
        "JOIN asiento_funcion af ON af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id "
        "WHERE e.funcion_id = :f"
    )
    antes = await _uno(sistema, sql_v, f=UUID(fn))
    termina = await _uno(sistema, "SELECT termina_en FROM funcion WHERE id = :f", f=UUID(fn))
    await sistema.avanzar(int((termina - sistema.app.state.reloj.ahora()).total_seconds()) + 1)
    r = await sistema.http.post("/api/prueba/trabajos/vencer_entradas")
    assert r.status_code == 200, r.text
    sql = (
        "SELECT string_agg(estado, ',' ORDER BY asiento_etiqueta) FROM entrada "
        "WHERE funcion_id = :f"
    )
    assert await _uno(sistema, sql, f=UUID(fn)) == "usada,vencida,vencida"
    # Duda 159: el asiento de una entrada vencida vuelve a libre en la misma transaccion, con
    # version + 1; el de la usada sigue vendido. INV-02 queda en cero filas.
    sql = (
        "SELECT string_agg(af.estado || ':' || coalesce(af.entrada_id::text, '-') || ':' "
        "|| af.version, ',' ORDER BY e.asiento_etiqueta) FROM entrada e JOIN asiento_funcion af "
        "ON af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id WHERE e.funcion_id = :f"
    )
    estados = (await _uno(sistema, sql, f=UUID(fn))).split(",")
    assert estados[0].startswith("vendido:") and not estados[0].startswith("vendido:-")
    assert [x.rsplit(":", 1)[0] for x in estados[1:]] == ["libre:-", "libre:-"], estados
    assert await _uno(sistema, sql_v, f=UUID(fn)) == [antes[0], antes[1] + 1, antes[2] + 1]
    r = (await sistema.http.get("/api/prueba/invariantes")).json()
    assert r == {"ok": True}, r
    # Otra pasada no hace nada.
    r = await sistema.http.post("/api/prueba/trabajos/vencer_entradas")
    assert r.status_code == 200, r.text
    assert (await sistema.http.get("/api/prueba/invariantes")).json() == {"ok": True}


async def test_vencer_entradas_salta_un_asiento_bloqueado(sistema: Sistema) -> None:
    """Duda 159: si otra transaccion tiene el asiento (una devolucion en curso), el trabajo no la
    espera: deja esa entrada vigente con su asiento vendido y vence las demas."""
    fn = await _fn(sistema)
    await _tokens(sistema, fn, ["E-1", "E-2"])
    termina = await _uno(sistema, "SELECT termina_en FROM funcion WHERE id = :f", f=UUID(fn))
    await sistema.avanzar(int((termina - sistema.app.state.reloj.ahora()).total_seconds()) + 1)
    sql = (
        "SELECT string_agg(e.estado || '/' || af.estado, ',' ORDER BY e.asiento_etiqueta) "
        "FROM entrada e JOIN asiento_funcion af ON af.funcion_id = e.funcion_id "
        "AND af.asiento_id = e.asiento_id WHERE e.funcion_id = :f"
    )
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text(
                "SELECT 1 FROM asiento_funcion af JOIN entrada e ON e.funcion_id = af.funcion_id "
                "AND e.asiento_id = af.asiento_id WHERE e.funcion_id = :f "
                "AND e.asiento_etiqueta = 'E-1' FOR UPDATE OF af"
            ),
            {"f": UUID(fn)},
        )
        r = await asyncio.wait_for(
            sistema.http.post("/api/prueba/trabajos/vencer_entradas"), timeout=20
        )
        assert r.status_code == 200, r.text
    assert await _uno(sistema, sql, f=UUID(fn)) == "vigente/vendido,vencida/libre"
    r = await sistema.http.post("/api/prueba/trabajos/vencer_entradas")
    assert r.status_code == 200, r.text
    assert await _uno(sistema, sql, f=UUID(fn)) == "vencida/libre,vencida/libre"
    await _invariantes(sistema)
