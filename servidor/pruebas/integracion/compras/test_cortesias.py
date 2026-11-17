"""Cortesias y bloqueos con PostgreSQL, Redis y el simulador reales (T-042; E09 §16; RN-20;
CB-63, CB-64; INV-14).

Lo que importa aqui es la concurrencia: varias cortesias a la vez no pasan el cupo de la funcion;
dos resoluciones de la misma masiva a la vez dejan una sola; y una funcion cancelada con
cortesias las anula y suelta sus asientos (``entradas.al_cancelar_funcion``, duda 260).
"""

import asyncio
from typing import Any
from uuid import UUID

from sqlalchemy import text

from kuntur.cortesias import fachada as cortesias
from kuntur.entradas import fachada as entradas
from kuntur.plataforma import outbox
from pruebas.integracion.compras.test_compras import _cliente, _sin_violaciones
from pruebas.integracion.compras.test_compras import _uno as uno
from pruebas.integracion.compras.test_comprobantes import _trabajo
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

SUPERVISOR = "supervisor.lol@prueba.kuntur"
GERENTE1 = "gerente1@prueba.kuntur"
GERENTE2 = "gerente2@prueba.kuntur"
OPERACIONES = "operaciones.lol@prueba.kuntur"
MOTIVO = "Invitacion a la prensa local"
_contador = 0


async def _funcion(sistema: Sistema) -> tuple[str, dict[str, str]]:
    """Funcion nueva y vacia de LOL (sala regular de 150: cupo 7), sin cruzarse con otra."""
    global _contador
    k = _contador
    _contador += 1
    r = await sistema.http.post(
        "/api/prueba/funciones",
        json={
            "pelicula": "andes",
            "sede_codigo": "LOL",
            "sala_numero": 1 + k % 7,
            "inicia_en_seg": (20 + k // 7) * 86400 + 3600,
            "estado": "en_venta",
        },
    )
    assert r.status_code == 200, r.text
    datos = r.json()
    return datos["funcion_id"], {a["etiqueta"]: a["id"] for a in datos["asientos"]}


def _cuerpo(items: list[tuple[str, list[str]]], destinatario: str | None = None) -> dict[str, Any]:
    c: dict[str, Any] = {
        "motivo": MOTIVO,
        "items": [{"funcion_id": f, "asiento_ids": a} for f, a in items],
    }
    if destinatario:
        c["destinatario_correo"] = destinatario
    return c


async def _estados(sistema: Sistema, fid: str, asiento_ids: list[str]) -> set[str]:
    async with sistema.bd.transaccion() as s:
        filas = await s.execute(
            text(
                "SELECT estado FROM asiento_funcion WHERE funcion_id = :f "
                "AND asiento_id = ANY(CAST(:a AS uuid[]))"
            ),
            {"f": fid, "a": asiento_ids},
        )
        return set(filas.scalars())


def _siete(fila: str) -> list[str]:
    return [f"{fila}-{n}" for n in range(5, 12)]


async def test_varias_cortesias_a_la_vez_no_pasan_el_cupo(sistema: Sistema) -> None:
    """CB-64 a la vez: 5 operaciones de 2 asientos sobre un cupo de 7 → pasan 3 (6 asientos)."""
    fid, asientos = await _funcion(sistema)
    sup = await sistema.personal(SUPERVISOR)
    filas = "ABCDE"
    rs = await asyncio.gather(
        *(
            sup.post(
                "/admin/cortesias",
                json=_cuerpo([(fid, [asientos[f"{f}-1"], asientos[f"{f}-2"]])]),
            )
            for f in filas
        )
    )
    assert sorted(r.status_code for r in rs) == [201, 201, 201, 409, 409], [r.text for r in rs]
    assert {r.json()["codigo"] for r in rs if r.status_code == 409} == {"CUPO_CORTESIA_EXCEDIDO"}
    vivas = await uno(
        sistema,
        "SELECT count(*) FROM cortesia_asiento ca JOIN cortesia c ON c.id = ca.cortesia_id "
        "WHERE ca.funcion_id = :f AND c.estado IN ('emitida','pendiente_aprobacion')",
        f=fid,
    )
    assert vivas == 6
    # Las que fallaron no dejaron nada: ni cortesia, ni asientos tomados, ni entradas.
    assert await uno(sistema, "SELECT count(*) FROM cortesia") == 3
    assert (
        await uno(
            sistema, "SELECT count(*) FROM entrada WHERE funcion_id = :f AND es_cortesia", f=fid
        )
        == 6
    )
    # La septima cabe; la octava no (sumando operaciones distintas).
    r = await sup.post("/admin/cortesias", json=_cuerpo([(fid, [asientos["F-1"]])]))
    assert r.status_code == 201, r.text
    r = await sup.post("/admin/cortesias", json=_cuerpo([(fid, [asientos["F-2"]])]))
    assert r.json()["codigo"] == "CUPO_CORTESIA_EXCEDIDO", r.text
    # CA-RF-GER-09-1: cada emision queda en la auditoria (la ruta de lectura es de T-046).
    emitidas = await uno(
        sistema, "SELECT count(*) FROM auditoria WHERE accion = 'cortesia.emitida'"
    )
    assert emitidas == 4
    await _sin_violaciones(sistema)


async def _masiva(sistema: Sistema, sol: Navegador, fila: str) -> tuple[dict[str, Any], list[Any]]:
    """21 cortesias (7 en cada una de 3 funciones): ``202 REQUIERE_APROBACION``."""
    funciones = [await _funcion(sistema) for _ in range(3)]
    items = [(fid, [a[e] for e in _siete(fila)]) for fid, a in funciones]
    r = await sol.post("/admin/cortesias", json=_cuerpo(items, "invitada.masiva@prueba.kuntur"))
    assert r.status_code == 202 and r.json()["codigo"] == "REQUIERE_APROBACION", r.text
    for fid, ids in items:
        assert await _estados(sistema, fid, ids) == {"bloqueado"}
    return r.json(), items


async def test_dos_gerentes_resuelven_la_misma_masiva_a_la_vez(sistema: Sistema) -> None:
    """CB-63: aprobar y rechazar a la vez la misma solicitud → uno ``200``, el otro
    ``ESTADO_INVALIDO``; el resultado es entero (todo emitido o todo libre)."""
    sup = await sistema.personal(SUPERVISOR)
    g1, g2 = await sistema.personal(GERENTE1), await sistema.personal(GERENTE2)
    sol, items = await _masiva(sistema, sup, "E")
    sid = sol["solicitud_aprobacion_id"]
    rs = await asyncio.gather(
        g1.post(f"/admin/aprobaciones/{sid}/aprobacion", json={}),
        g2.post(f"/admin/aprobaciones/{sid}/rechazo", json={"comentario": "No corresponde"}),
    )
    assert sorted(r.status_code for r in rs) == [200, 409], [r.text for r in rs]
    perdedora = next(r for r in rs if r.status_code == 409)
    assert perdedora.json()["codigo"] == "ESTADO_INVALIDO"
    aprobada = rs[0].status_code == 200
    estado = await uno(sistema, "SELECT estado FROM cortesia WHERE id = :c", c=sol["cortesia_id"])
    assert estado == ("emitida" if aprobada else "rechazada")
    for fid, ids in items:
        assert await _estados(sistema, fid, ids) == {"vendido" if aprobada else "libre"}
    n_entradas = await uno(
        sistema, "SELECT count(*) FROM entrada WHERE cortesia_id = :c", c=sol["cortesia_id"]
    )
    comprobantes = await uno(
        sistema,
        "SELECT count(*) FROM comprobante WHERE cortesia_id = :c AND es_gratuita "
        "AND total_centimos = 0",
        c=sol["cortesia_id"],
    )
    correos = await uno(
        sistema,
        "SELECT count(*) FROM correo_saliente WHERE plantilla = 'cortesia_emitida' "
        "AND clave_idempotencia = :k",
        k=f"cortesia:{sol['cortesia_id']}",
    )
    assert (n_entradas, comprobantes, correos) == ((21, 1, 1) if aprobada else (0, 0, 0))
    acciones = await uno(
        sistema,
        "SELECT array_agg(accion ORDER BY seq) FROM auditoria WHERE entidad = 'cortesia' "
        "AND entidad_id = :c",
        c=sol["cortesia_id"],
    )
    assert acciones == [
        "cortesia.solicitada",
        "cortesia.emitida" if aprobada else "cortesia.rechazada",
    ]
    # Dos aprobaciones a la vez de otra masiva: una sola emision.
    sol2, items2 = await _masiva(sistema, sup, "G")
    sid2 = sol2["solicitud_aprobacion_id"]
    rs = await asyncio.gather(
        g1.post(f"/admin/aprobaciones/{sid2}/aprobacion", json={}),
        g2.post(f"/admin/aprobaciones/{sid2}/aprobacion", json={}),
    )
    assert sorted(r.status_code for r in rs) == [200, 409], [r.text for r in rs]
    assert (
        await uno(
            sistema, "SELECT count(*) FROM entrada WHERE cortesia_id = :c", c=sol2["cortesia_id"]
        )
        == 21
    )
    for fid, ids in items2:
        assert await _estados(sistema, fid, ids) == {"vendido"}
    await _sin_violaciones(sistema)


async def test_funcion_cancelada_anula_sus_cortesias_y_suelta_los_asientos(
    sistema: Sistema,
) -> None:
    """E08 §1.2 (``entradas``, duda 260): las cortesias vigentes pasan a ``anulada``
    (``funcion_cancelada``) y sus asientos a ``libre``; entregar el evento otra vez no hace nada.
    Una masiva pendiente con esa funcion ya no se aprueba (``ESTADO_INVALIDO``) y al rechazarla
    sus asientos vuelven a ``libre``."""
    sup = await sistema.personal(SUPERVISOR)
    g1 = await sistema.personal(GERENTE1)
    fid, asientos = await _funcion(sistema)
    ids = [asientos[e] for e in ("A-1", "A-2", "A-3")]
    r = await sup.post("/admin/cortesias", json=_cuerpo([(fid, ids)]))
    assert r.status_code == 201, r.text
    cortesia_id = r.json()["id"]
    sol, items = await _masiva(sistema, sup, "E")
    cancelada, ids_masiva = items[0]

    ope = await sistema.personal(OPERACIONES)
    for f in (fid, cancelada):
        r = await ope.post(f"/admin/funciones/{f}/cancelacion", json={"motivo": "Sin luz"})
        assert r.status_code == 202, r.text
    await _trabajo(sistema, "despachar_outbox")

    estados = await uno(
        sistema,
        "SELECT array_agg(DISTINCT estado || ':' || coalesce(motivo_anulacion, '')) "
        "FROM entrada WHERE cortesia_id = :c",
        c=cortesia_id,
    )
    assert estados == ["anulada:funcion_cancelada"]
    assert await _estados(sistema, fid, ids) == {"libre"}
    # Otra entrega del mismo evento (al menos una vez): idempotente.
    async with sistema.bd.transaccion() as s:
        f = (
            await s.execute(
                text(
                    "SELECT id, tipo, agregado_id, datos, traza_id, creado_en, intentos "
                    "FROM outbox_evento WHERE tipo = 'funcion.cancelada' AND agregado_id = :f"
                ),
                {"f": fid},
            )
        ).one()
        evento = outbox.Evento(
            f.id, f.tipo, f.agregado_id, f.datos, f.traza_id, f.creado_en, f.intentos
        )
        await entradas.al_cancelar_funcion(s, evento)
    assert await _estados(sistema, fid, ids) == {"libre"}

    sid = sol["solicitud_aprobacion_id"]
    r = await g1.post(f"/admin/aprobaciones/{sid}/aprobacion", json={})
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    assert await _estados(sistema, cancelada, ids_masiva) == {"bloqueado"}
    r = await g1.post(f"/admin/aprobaciones/{sid}/rechazo", json={"comentario": "Se cancelo"})
    assert r.status_code == 200, r.text
    for f, a in items:
        assert await _estados(sistema, f, a) == {"libre"}
    await _sin_violaciones(sistema)


async def test_cortesia_a_un_cliente_es_suya_y_trae_correo_y_comprobante(
    sistema: Sistema, simulador: Simulador
) -> None:
    """Duda 234: la entrada es de la cuenta del destinatario; no se revende (RN-31). El correo
    ``cortesia_emitida`` y la boleta gratuita (AV-04) quedan encolados en la misma transaccion."""
    del simulador  # el proveedor de comprobantes de la sesion
    cliente, cuenta_id = await _cliente(sistema, "invitada.cuenta@prueba.kuntur")
    fid, asientos = await _funcion(sistema)
    sup = await sistema.personal(SUPERVISOR)
    r = await sup.post(
        "/admin/cortesias",
        json=_cuerpo([(fid, [asientos["J-5"], asientos["J-6"]])], "Invitada.Cuenta@prueba.kuntur"),
    )
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["estado"] == "emitida" and len(c["entradas"]) == 2
    assert all(e["token_qr"] and e["precio"] == "0.00" for e in c["entradas"])
    duenos = await uno(
        sistema, "SELECT array_agg(DISTINCT cuenta_id) FROM entrada WHERE cortesia_id = :c",
        c=c["id"],
    )  # fmt: skip
    assert duenos == [cuenta_id]
    mias = (await cliente.get("/yo/entradas")).json()["items"]
    assert {e["id"] for e in mias} >= {e["id"] for e in c["entradas"]}
    r = await cliente.post(
        "/reventas", json={"entrada_id": c["entradas"][0]["id"], "precio": "5.00"}
    )
    assert r.json()["codigo"] == "NO_REVENDIBLE" and r.json()["datos"]["motivo"] == "cortesia"

    # El contexto del correo trae los asientos y el codigo de cada entrada.
    async with sistema.bd.transaccion() as s:
        aportado = await cortesias.contexto_correo(sistema.app.state.reloj)(s, UUID(c["id"]))
    assert aportado is not None
    valores, _ = aportado
    assert valores["cantidad"] == "2"
    assert "J-5" in valores["entradas"] and "J-6" in valores["entradas"]
    assert all(e["token_qr"] in valores["entradas"] for e in c["entradas"])

    # La boleta gratuita sale por emitir_comprobantes.
    await _trabajo(sistema, "emitir_comprobantes")
    fila = await uno(
        sistema,
        "SELECT estado || ':' || serie || ':' || total_centimos FROM comprobante "
        "WHERE clave_idempotencia = :k AND es_gratuita",
        k=f"cortesia:{c['id']}",
    )
    assert fila == "emitido:B001:0"
    await _sin_violaciones(sistema)


async def test_bloqueo_y_desbloqueo_no_tocan_los_de_una_cortesia(sistema: Sistema) -> None:
    """RF-OPE-03: operaciones solo suelta lo que bloqueo; los de una masiva pendiente esperan la
    resolucion (``ESTADO_INVALIDO``)."""
    ope = await sistema.personal(OPERACIONES)
    sup = await sistema.personal(SUPERVISOR)
    sol, items = await _masiva(sistema, sup, "H")
    fid, ids = items[0]
    r = await ope.delete(f"/admin/funciones/{fid}/bloqueos", json={"asiento_ids": ids})
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    assert await _estados(sistema, fid, ids) == {"bloqueado"}
    del sol
    # Dos bloqueos a la vez sobre los mismos asientos: uno gana, el otro ASIENTO_NO_DISPONIBLE.
    fid2, asientos = await _funcion(sistema)
    par = [asientos["A-1"], asientos["A-2"]]
    rs = await asyncio.gather(
        *(
            ope.post(f"/admin/funciones/{fid2}/bloqueos", json={"asiento_ids": par, "motivo": m})
            for m in ("Respaldo roto", "Butaca floja")
        )
    )
    assert sorted(r.status_code for r in rs) == [200, 409], [r.text for r in rs]
    motivos = await uno(
        sistema,
        "SELECT array_agg(DISTINCT motivo_bloqueo) FROM asiento_funcion WHERE funcion_id = :f "
        "AND asiento_id = ANY(CAST(:a AS uuid[]))",
        f=fid2,
        a=par,
    )
    assert len(motivos) == 1
    r = await ope.delete(f"/admin/funciones/{fid2}/bloqueos", json={"asiento_ids": par})
    assert r.status_code == 200, r.text
    assert await _estados(sistema, fid2, par) == {"libre"}
    auditados = await uno(
        sistema,
        "SELECT array_agg(accion ORDER BY seq) FROM auditoria WHERE entidad = 'funcion' "
        "AND entidad_id = :f AND accion LIKE 'asiento.%'",
        f=fid2,
    )
    assert auditados == ["asiento.bloqueado", "asiento.desbloqueado"]
    await _sin_violaciones(sistema)
