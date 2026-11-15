"""Sincronizacion, latidos y ``conteo_completo`` con PostgreSQL y Redis reales (T-033; E09 §10.3,
§10.4; E07 §8.3; RN-39; S-31; INV-16, INV-18)."""

import asyncio
import uuid
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text

from pruebas.integracion.cuentas.conftest import Sistema
from pruebas.integracion.entradas.test_entradas import _cliente, _emitir
from pruebas.integracion.ingreso.test_ingreso import (
    PORTERO2,
    Puerta,
    _fn,
    _invariantes,
    _tokens,
    _uno,
)


async def _entradas(sistema: Sistema, funcion_id: str, etiquetas: list[str]) -> list[str]:
    correo = f"sinc-{uuid.uuid4().hex[:8]}@prueba.kuntur"
    _, cuenta = await _cliente(sistema, correo)
    ids = await _emitir(sistema, funcion_id, cuenta, [(e, "adulto", 2200) for e in etiquetas])
    return [str(i) for i in ids]


class Lector(Puerta):
    _contador = 0

    def hecha(
        self,
        entrada_id: str | None,
        funcion_id: str,
        tipo: str = "ingreso",
        resultado: str = "aceptada",
        motivo: str | None = None,
        id_: str | None = None,
    ) -> dict[str, Any]:
        Lector._contador += 1
        ahora = datetime.now().astimezone()
        ms = int(ahora.timestamp() * 1000)
        return {
            "id": id_ or str(uuid.uuid4()),
            "tipo": tipo,
            "entrada_id": entrada_id,
            "funcion_id": funcion_id,
            "resultado": resultado,
            "motivo_rechazo": motivo,
            "ocurrida_en": ahora.isoformat(),
            "hlc": f"{ms:013d}-{Lector._contador:06d}-{self.id}",
        }

    async def sincronizar(self, validaciones: list[dict[str, Any]]) -> Any:
        return await self.nav.post(
            "/ingreso/sincronizaciones",
            json={"dispositivo_id": self.id, "validaciones": validaciones},
        )

    async def sincronizar_ok(self, validaciones: list[dict[str, Any]]) -> list[dict[str, Any]]:
        r = await self.sincronizar(validaciones)
        assert r.status_code == 200, r.text
        return list(r.json()["resultados"])


async def _lector(sistema: Sistema, correo: str | None = None) -> Lector:
    p = await Puerta.nueva(sistema, *([correo] if correo else []))
    lector = Lector(p.nav)
    lector.id = p.id
    return lector


async def _aforo(sistema: Sistema, fn: str) -> tuple[int, int, int, int]:
    async with sistema.bd.transaccion() as s:
        f = (
            await s.execute(
                text(
                    "SELECT ingresos, salidas, reingresos, dentro FROM aforo_funcion "
                    "WHERE funcion_id = :f"
                ),
                {"f": UUID(fn)},
            )
        ).one()
    return int(f.ingresos), int(f.salidas), int(f.reingresos), int(f.dentro)


async def _estado(sistema: Sistema, entrada_id: str) -> str:
    return str(await _uno(sistema, "SELECT estado FROM entrada WHERE id = :e", e=UUID(entrada_id)))


async def _validacion(sistema: Sistema, validacion_id: str) -> Any:
    async with sistema.bd.transaccion() as s:
        return (
            await s.execute(
                text(
                    "SELECT modo, conflicto, conflicto_con_id, recibida_en, entrada_id "
                    "FROM validacion WHERE id = :v"
                ),
                {"v": UUID(validacion_id)},
            )
        ).one()


async def test_dos_lectores_sincronizan_la_misma_entrada_a_la_vez(sistema: Sistema) -> None:
    """S-31: la primera que se procesa usa la entrada; la otra es ``duplicada`` y apunta a ella.
    Las dos cuentan para el aforo."""
    fn = await _fn(sistema)
    (e,) = await _entradas(sistema, fn, ["G-1"])
    uno, dos = await _lector(sistema), await _lector(sistema, PORTERO2)
    v1, v2 = uno.hecha(e, fn), dos.hecha(e, fn)
    r1, r2 = await asyncio.gather(uno.sincronizar_ok([v1]), dos.sincronizar_ok([v2]))
    por_conflicto = {r1[0]["conflicto"]: r1[0], r2[0]["conflicto"]: r2[0]}
    assert set(por_conflicto) == {"ninguno", "duplicada"}, (r1, r2)
    assert all(r["estado"] == "registrada" for r in (r1[0], r2[0]))
    ganadora = por_conflicto["ninguno"]["id"]
    duplicada = await _validacion(sistema, por_conflicto["duplicada"]["id"])
    assert str(duplicada.conflicto_con_id) == ganadora
    assert duplicada.modo == "sin_conexion" and duplicada.recibida_en is not None
    assert await _estado(sistema, e) == "usada"
    assert await _aforo(sistema, fn) == (2, 0, 0, 2)
    await _invariantes(sistema)


async def test_el_id_repetido_no_tiene_efecto(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    a, b = await _entradas(sistema, fn, ["G-2", "G-3"])
    lector = await _lector(sistema)
    vals = [lector.hecha(a, fn), lector.hecha(b, fn)]
    # El mismo lote cuatro veces a la vez, y el mismo id dos veces en la misma peticion.
    lotes = await asyncio.gather(*(lector.sincronizar_ok(vals) for _ in range(4)))
    estados = sorted(r["estado"] for lote in lotes for r in lote)
    assert estados == ["registrada"] * 2 + ["ya_registrada"] * 6, lotes
    assert all(r["conflicto"] == "ninguno" for lote in lotes for r in lote), lotes
    assert await _aforo(sistema, fn) == (2, 0, 0, 2)
    repetido = await lector.sincronizar_ok([vals[0], vals[0]])
    assert [r["estado"] for r in repetido] == ["ya_registrada"] * 2
    nueva = lector.hecha(a, fn)
    dos_veces = await lector.sincronizar_ok([nueva, nueva])
    assert [r["estado"] for r in dos_veces] == ["registrada", "ya_registrada"], dos_veces
    assert dos_veces[0]["conflicto"] == "duplicada"
    assert await _aforo(sistema, fn) == (3, 0, 0, 3)
    # Ese id desde otro lector: ya_registrada, sin efecto y sin mostrar el conflicto ajeno.
    otro = await _lector(sistema, PORTERO2)
    ajeno = dict(nueva, hlc=nueva["hlc"][:21] + otro.id)
    (r,) = await otro.sincronizar_ok([ajeno])
    assert (r["estado"], r["conflicto"]) == ("ya_registrada", None), r
    assert await _aforo(sistema, fn) == (3, 0, 0, 3)
    await _invariantes(sistema)


async def test_duplicada_de_una_usada_en_linea_apunta_a_la_validacion_en_linea(
    sistema: Sistema,
) -> None:
    fn = await _fn(sistema)
    (token,) = await _tokens(sistema, fn, ["G-4"])
    puerta = await Puerta.nueva(sistema)
    en_linea = await puerta.validar(token, [fn])
    assert en_linea["resultado"] == "aceptada"
    e = en_linea["entrada"]["id"]
    lector = await _lector(sistema, PORTERO2)
    # Una salida en linea antes: la duplicada apunta al ingreso aceptado, no a la salida.
    await puerta.validar(token, [fn], "salida")
    v = lector.hecha(e, fn)
    (r,) = await lector.sincronizar_ok([v])
    assert (r["estado"], r["conflicto"]) == ("registrada", "duplicada"), r
    assert str((await _validacion(sistema, v["id"])).conflicto_con_id) == en_linea["id"]
    assert await _aforo(sistema, fn) == (2, 1, 0, 1)
    await _invariantes(sistema)


async def test_el_aforo_se_recalcula_y_nunca_es_negativo(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    a, b = await _entradas(sistema, fn, ["G-5", "G-6"])
    lector = await _lector(sistema)
    # Dos salidas de entradas que nunca entraron (otro lector tiene sus ingresos sin subir).
    salidas = [lector.hecha(a, fn, "salida"), lector.hecha(b, fn, "salida")]
    resultados = await lector.sincronizar_ok(salidas)
    assert [r["conflicto"] for r in resultados] == ["ninguno", "ninguno"]
    assert await _aforo(sistema, fn) == (0, 2, 0, 0), "dentro = max(0 + 0 − 2, 0)"
    assert {await _estado(sistema, a), await _estado(sistema, b)} == {"vigente"}
    # Llegan los ingresos: se recalcula de los contadores, no se acumula sobre el 0.
    otro = await _lector(sistema, PORTERO2)
    await otro.sincronizar_ok([otro.hecha(a, fn), otro.hecha(b, fn)])
    assert await _aforo(sistema, fn) == (2, 2, 0, 0)
    await lector.sincronizar_ok([lector.hecha(a, fn, "reingreso")])
    assert await _aforo(sistema, fn) == (2, 2, 1, 1)
    await _invariantes(sistema)


async def test_en_orden_de_hlc_y_resultados_en_el_orden_pedido(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    (e,) = await _entradas(sistema, fn, ["G-7"])
    lector = await _lector(sistema)
    tipos = ("ingreso", "salida", "reingreso")
    ingreso, salida, reingreso = (lector.hecha(e, fn, t) for t in tipos)
    resultados = await lector.sincronizar_ok([reingreso, salida, ingreso])
    assert [r["id"] for r in resultados] == [reingreso["id"], salida["id"], ingreso["id"]]
    assert all((r["estado"], r["conflicto"]) == ("registrada", "ninguno") for r in resultados)
    sql = "SELECT estado || '/' || fuera::text FROM entrada WHERE id = :e"
    assert await _uno(sistema, sql, e=UUID(e)) == "usada/false"
    assert await _aforo(sistema, fn) == (1, 1, 1, 1)


async def test_rechazada_solo_se_registra_y_la_anulada_marca_conflicto(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    a, b = await _entradas(sistema, fn, ["G-8", "G-9"])
    async with sistema.bd.transaccion() as s:
        # Como una cancelacion: la entrada anulada y su asiento libre (INV-02).
        await s.execute(
            text(
                "UPDATE asiento_funcion SET estado = 'libre', entrada_id = NULL "
                "WHERE entrada_id = :e"
            ),
            {"e": UUID(b)},
        )
        await s.execute(text("UPDATE entrada SET estado = 'anulada' WHERE id = :e"), {"e": UUID(b)})
    lector = await _lector(sistema)
    vals = [
        lector.hecha(a, fn, resultado="rechazada", motivo="FUERA_DE_HORARIO"),
        lector.hecha(None, fn, resultado="rechazada", motivo="QR_ILEGIBLE"),
        lector.hecha(str(uuid.uuid4()), fn, resultado="rechazada", motivo="ENTRADA_DESCONOCIDA"),
        lector.hecha(b, fn),
    ]
    resultados = await lector.sincronizar_ok(vals)
    assert [(r["estado"], r["conflicto"]) for r in resultados] == [
        ("registrada", "ninguno"),
        ("registrada", "ninguno"),
        ("registrada", "ninguno"),
        ("registrada", "entrada_no_vigente"),
    ]
    assert await _estado(sistema, a) == "vigente" and await _estado(sistema, b) == "anulada"
    assert (await _validacion(sistema, vals[2]["id"])).entrada_id is None
    assert await _aforo(sistema, fn) == (1, 0, 0, 1), "S-31: la anulada tambien entro"
    await _invariantes(sistema)


async def test_una_funcion_de_otra_sede_queda_registrada_sin_efecto(sistema: Sistema) -> None:
    cusco = await _fn(sistema, "fn_cusco")
    (e,) = await _entradas(sistema, cusco, ["A-1"])
    antes = await _aforo(sistema, cusco)
    lector = await _lector(sistema)  # de Los Olivos
    (r,) = await lector.sincronizar_ok([lector.hecha(e, cusco)])
    assert (r["estado"], r["conflicto"]) == ("registrada", "entrada_no_vigente"), r
    assert await _estado(sistema, e) == "vigente"
    assert await _aforo(sistema, cusco) == antes
    await _invariantes(sistema)


async def test_la_alerta_del_90_por_ciento_tambien_sale_al_sincronizar(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    ids = await _entradas(sistema, fn, ["G-10", "G-11", "G-12", "G-13"])
    async with sistema.bd.transaccion() as s:
        await s.execute(text("UPDATE aforo_funcion SET capacidad = 3 WHERE funcion_id = :f"),
                        {"f": UUID(fn)})  # fmt: skip
    sql = (
        "SELECT count(*) FROM outbox_evento WHERE tipo = 'aforo.umbral_alcanzado' "
        "AND agregado_id = :f"
    )
    lector = await _lector(sistema)
    await lector.sincronizar_ok([lector.hecha(i, fn) for i in ids[:2]])
    assert await _uno(sistema, sql, f=fn) == 0
    await lector.sincronizar_ok([lector.hecha(i, fn) for i in ids[2:]])
    assert await _uno(sistema, sql, f=fn) == 1, "una sola vez, aunque siga subiendo"


async def test_pedidos_invalidos(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    (e,) = await _entradas(sistema, fn, ["G-14"])
    lector = await _lector(sistema)
    otro = await _lector(sistema, PORTERO2)
    v = lector.hecha(e, fn)
    malos = [
        [v] * 501,  # E07 §8.3: maximo 500
        [dict(v, hlc=v["hlc"][:21] + otro.id)],  # el hlc es de otro lector
        [dict(v, hlc="123-1-" + lector.id)],  # sin ancho fijo
        [dict(v, motivo_rechazo="FUERA_DE_HORARIO")],  # aceptada con motivo
        [dict(v, entrada_id=None)],  # aceptada sin entrada
        [dict(v, resultado="rechazada", motivo_rechazo="INVENTADO")],
        [dict(v, resultado="rechazada")],  # rechazada sin motivo
        [dict(v, extra=1)],
    ]
    for cuerpo in malos:
        r = await lector.sincronizar(cuerpo)
        assert r.status_code == 422 and r.json()["codigo"] == "VALIDACION", r.text
    assert await _estado(sistema, e) == "vigente"
    # 500 exactos si se aceptan (todos con el mismo id: uno registrado, el resto repetidos).
    resultados = await lector.sincronizar_ok([v] * 500)
    assert sum(r["estado"] == "registrada" for r in resultados) == 1
    # Un dispositivo que no existe, y uno de otra sede.
    r = await lector.nav.post(
        "/ingreso/sincronizaciones", json={"dispositivo_id": str(uuid.uuid4()), "validaciones": []}
    )
    assert r.status_code == 404 and r.json()["codigo"] == "NO_ENCONTRADO", r.text
    r = await otro.nav.post(
        "/ingreso/latidos",
        json={"dispositivo_id": str(uuid.uuid4()), "pendientes": 0, "funciones_activas": []},
    )
    assert r.status_code == 404, r.text
    r = await lector.nav.post(
        "/ingreso/latidos",
        json={"dispositivo_id": lector.id, "pendientes": -1, "funciones_activas": []},
    )
    assert r.status_code == 422 and r.json()["codigo"] == "VALIDACION", r.text


async def test_latidos_y_conteo_completo(sistema: Sistema) -> None:
    fn = await _fn(sistema)
    sede = await _uno(sistema, "SELECT sede_id FROM funcion WHERE id = :f", f=UUID(fn))
    lector = await _lector(sistema)
    sup = await sistema.personal("supervisor.lol@prueba.kuntur")

    async def lectores() -> dict[str, Any]:
        r = await sup.get(f"/sedes/{sede}/lectores")
        assert r.status_code == 200, r.text
        return dict(r.json())

    async def latido(pendientes: int, funciones: list[str]) -> None:
        r = await lector.nav.post(
            "/ingreso/latidos",
            json={"dispositivo_id": lector.id, "pendientes": pendientes,
                  "funciones_activas": funciones},
        )  # fmt: skip
        assert r.status_code == 204 and r.content == b"", r.text

    cuerpo = await lectores()
    assert cuerpo["conteo_completo"] is True, "un lector sin latidos no tiene funciones activas"
    await latido(14, [fn, fn])
    cuerpo = await lectores()
    (yo,) = [d for d in cuerpo["items"] if d["dispositivo_id"] == lector.id]
    assert (yo["pendientes_reportados"], yo["en_linea"]) == (14, True)
    assert yo["ultima_sincronizacion_en"] is None
    assert cuerpo["conteo_completo"] is False
    sql = "SELECT funciones_activas FROM dispositivo WHERE id = :d"
    assert await _uno(sistema, sql, d=UUID(lector.id)) == [UUID(fn)], "sin repetir"
    await lector.sincronizar_ok([])
    await latido(0, [fn])
    cuerpo = await lectores()
    (yo,) = [d for d in cuerpo["items"] if d["dispositivo_id"] == lector.id]
    assert yo["ultima_sincronizacion_en"] is not None and cuerpo["conteo_completo"] is True
    await sistema.avanzar(59)
    assert (await lectores())["conteo_completo"] is True
    await sistema.avanzar(1)
    cuerpo = await lectores()
    (yo,) = [d for d in cuerpo["items"] if d["dispositivo_id"] == lector.id]
    assert yo["en_linea"] is False and cuerpo["conteo_completo"] is False, "60 s sin latido"
    # Sin funciones activas no cuenta, aunque no este en linea.
    await latido(3, [])
    await sistema.avanzar(120)
    assert (await lectores())["conteo_completo"] is True
