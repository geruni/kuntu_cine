"""Comprobantes con PostgreSQL, Redis y el proveedor del simulador reales (T-026; E09 §17.1, E06
§9, E07 §10; RF-CLI-10, RNF-LEG-02)."""

import asyncio
import uuid
from typing import Any

import httpx
from sqlalchemy import text

from kuntur.comprobantes import servicio
from kuntur.plataforma import outbox
from pruebas.integracion.compras.test_compras import _cliente, _pagar, _sin_violaciones, _uno
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

RUC = "20100070970"  # digito verificador valido (SUNAT, modulo 11)
RAZON = "Cines del Sur de Prueba S.A.C."


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


async def _documentos(simulador: Simulador) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as c:
        datos = (await c.get("/control/documentos")).json()
    return list(datos["items"] if isinstance(datos, dict) else datos)


async def _falla_proveedor(simulador: Simulador, modo: str) -> None:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as c:
        r = await c.post("/control/fallas", json={"alcance": "comprobantes", "modo": modo})
        r.raise_for_status()


async def _completada(
    sistema: Sistema,
    simulador: Simulador,
    correo: str,
    etiquetas: list[str],
    comprobante: dict[str, Any] | None = None,
) -> tuple[Navegador, dict[str, Any]]:
    n, _ = await _cliente(sistema, correo)
    fn = (await sistema.semilla())["funciones"]["fn_normal"]
    mapa = (await n.get(f"/funciones/{fn}/mapa")).json()
    ids = [a["id"] for a in mapa["asientos"] if a["etiqueta"] in etiquetas]
    r = await n.post("/apartados", json={"funcion_id": fn, "asiento_ids": ids})
    assert r.status_code == 201, r.text
    ap = r.json()
    r = await n.post(
        "/compras",
        json={
            "apartado_id": ap["id"],
            "items": [
                {"asiento_id": a["asiento_id"], "tipo_entrada": "adulto"} for a in ap["asientos"]
            ],
            "comprobante": comprobante or {"tipo": "boleta", "dni": None},
        },
    )
    assert r.status_code == 201, r.text
    r = await _pagar(n, r.json()["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return n, r.json()


async def test_boleta_una_sola_vez_aunque_el_evento_llegue_dos_veces(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(sistema, simulador, "cpb.boleta@prueba.kuntur", ["E-1", "E-2"])
    # F19: el despachador cae despues de ejecutar el suscriptor y antes de marcar el evento.
    r = await sistema.http.post(
        "/api/prueba/fallas", json={"puntos": {"outbox_antes_de_marcar": "abortar:una_vez"}}
    )
    assert r.status_code == 200, r.text
    await _trabajo(sistema, "despachar_outbox")  # el suscriptor corrio y se revirtio
    await sistema.avanzar(3)
    await _trabajo(sistema, "despachar_outbox")
    sql = "SELECT count(*) FROM comprobante WHERE compra_id = :c"
    assert await _uno(sistema, sql, c=uuid.UUID(c["id"])) == 1
    # Y si de verdad llegara dos veces (otro despachador, o una caida tras el COMMIT):
    async with sistema.bd.transaccion() as s:
        fila = (
            await s.execute(
                text(
                    "SELECT id, tipo, agregado_id, datos, traza_id, creado_en, intentos "
                    "FROM outbox_evento WHERE tipo = 'compra.completada'"
                )
            )
        ).one()
        await servicio.al_completar_compra(s, outbox.Evento(*fila))
    assert await _uno(sistema, sql, c=uuid.UUID(c["id"])) == 1

    pendiente = (await n.get(f"/compras/{c['id']}")).json()["comprobantes"]
    assert [(x["tipo"], x["estado"], x["numero"]) for x in pendiente] == [
        ("boleta", "pendiente", None)
    ]
    await _trabajo(sistema, "emitir_comprobantes")
    await _trabajo(sistema, "emitir_comprobantes")  # repetir no envia otra vez

    (boleta,) = (await n.get(f"/compras/{c['id']}/comprobantes")).json()["items"]
    assert (boleta["tipo"], boleta["serie"], boleta["numero"], boleta["estado"]) == (
        "boleta", "B001", 1, "emitido",
    )  # fmt: skip
    assert (boleta["total"], boleta["base_imponible"], boleta["igv"]) == ("36.00", "30.51", "5.49")
    assert boleta["receptor"] == {"doc_tipo": None, "doc_numero_enmascarado": None, "nombre": None}
    (doc,) = await _documentos(simulador)
    assert (doc["serie"], doc["numero"], doc["estado"]) == ("B001", 1, "aceptado")
    assert [li["precio_centimos"] for li in doc["lineas"]] == [1800, 1800]
    assert all(li["descripcion"].startswith("Entrada adulto - ") for li in doc["lineas"])
    emitidos = "SELECT count(*) FROM outbox_evento WHERE tipo = 'comprobante.emitido'"
    assert await _uno(sistema, emitidos) == 1

    r = await n.get(f"/comprobantes/{boleta['id']}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-1.4") and r.content.rstrip().endswith(b"%%EOF")
    assert b"B001-1" in r.content
    await _sin_violaciones(sistema)


async def test_factura_guarda_el_ruc_cifrado_y_lo_muestra_enmascarado(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(
        sistema,
        simulador,
        "cpb.factura@prueba.kuntur",
        ["F-1"],
        {"tipo": "factura", "ruc": RUC, "razon_social": RAZON},
    )
    await _trabajo(sistema, "despachar_outbox")
    await _trabajo(sistema, "emitir_comprobantes")
    (f,) = (await n.get(f"/compras/{c['id']}/comprobantes")).json()["items"]
    assert (f["serie"], f["numero"], f["estado"]) == ("F001", 1, "emitido")
    assert f["receptor"] == {
        "doc_tipo": "ruc", "doc_numero_enmascarado": "********970", "nombre": RAZON,
    }  # fmt: skip
    crudo = await _uno(sistema, "SELECT receptor_doc_cifrado FROM comprobante")
    assert RUC.encode() not in bytes(crudo)
    (doc,) = await _documentos(simulador)
    assert doc["receptor"] == {"doc_tipo": "ruc", "doc_numero": RUC, "nombre": RAZON}

    # Otro cliente no la ve; finanzas (reporte.exportar) si; un cajero no.
    otro, _ = await _cliente(sistema, "cpb.otro@prueba.kuntur")
    assert (await otro.get(f"/comprobantes/{f['id']}")).status_code == 404
    assert (await otro.get(f"/compras/{c['id']}/comprobantes")).status_code == 404
    finanzas = await sistema.personal("finanzas@prueba.kuntur")
    assert (await finanzas.get(f"/comprobantes/{f['id']}")).status_code == 200
    cajero = await sistema.personal("cajero.lol@prueba.kuntur")
    assert (await cajero.get(f"/comprobantes/{f['id']}")).status_code == 403
    assert (await n.delete(f"/comprobantes/{f['id']}")).status_code in (404, 405)


async def test_proveedor_caido_reintenta_con_el_mismo_numero_y_sin_huecos(
    sistema: Sistema, simulador: Simulador
) -> None:
    _, c1 = await _completada(sistema, simulador, "cpb.caido1@prueba.kuntur", ["G-1"])
    await _trabajo(sistema, "despachar_outbox")
    await _falla_proveedor(simulador, "error_500")
    await _trabajo(sistema, "emitir_comprobantes")
    fila = "SELECT estado || ':' || numero || ':' || intentos FROM comprobante WHERE compra_id = :c"
    assert await _uno(sistema, fila, c=uuid.UUID(c1["id"])) == "pendiente:1:1"

    _, c2 = await _completada(sistema, simulador, "cpb.caido2@prueba.kuntur", ["G-2"])
    await _trabajo(sistema, "despachar_outbox")
    await _falla_proveedor(simulador, "ninguna")
    await _trabajo(sistema, "emitir_comprobantes")  # c1 espera 2 s; c2 sale ya
    assert await _uno(sistema, fila, c=uuid.UUID(c2["id"])) == "emitido:2:0"
    assert await _uno(sistema, fila, c=uuid.UUID(c1["id"])) == "pendiente:1:1"
    await sistema.avanzar(3)
    await _trabajo(sistema, "emitir_comprobantes")
    assert await _uno(sistema, fila, c=uuid.UUID(c1["id"])) == "emitido:1:1"
    assert sorted(d["numero"] for d in await _documentos(simulador)) == [1, 2]


async def test_nota_de_credito_sobre_la_boleta_espera_a_que_se_emita(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(sistema, simulador, "cpb.nota@prueba.kuntur", ["H-1", "H-2"])
    assert (await n.post(f"/compras/{c['id']}/cancelacion")).status_code == 200
    await _trabajo(sistema, "procesar_reembolsos")
    await _trabajo(sistema, "despachar_outbox")  # compra.completada y reembolso.completado
    await _trabajo(sistema, "despachar_outbox")
    tipos = "SELECT string_agg(tipo || ':' || estado, ',' ORDER BY tipo) FROM comprobante"
    assert await _uno(sistema, tipos) == "boleta:pendiente,nota_credito:pendiente"

    await _trabajo(sistema, "emitir_comprobantes")  # la boleta sale; la nota espera
    assert await _uno(sistema, tipos) == "boleta:emitido,nota_credito:pendiente"
    assert await _uno(sistema, "SELECT count(*) FROM serie_comprobante") == 1  # BC01 sin usar
    await sistema.avanzar(3)
    await _trabajo(sistema, "emitir_comprobantes")
    assert await _uno(sistema, tipos) == "boleta:emitido,nota_credito:emitido"

    items = (await n.get(f"/compras/{c['id']}/comprobantes")).json()["items"]
    boleta, nota = items
    assert (nota["tipo"], nota["serie"], nota["numero"], nota["total"]) == (
        "nota_credito", "BC01", 1, "36.00",
    )  # fmt: skip
    assert nota["comprobante_afectado"] == {
        "id": boleta["id"], "tipo": "boleta", "serie": "B001", "numero": 1,
    }  # fmt: skip
    doc = next(d for d in await _documentos(simulador) if d["serie"] == "BC01")
    assert doc["estado"] == "aceptado"
    assert doc["documento_afectado"] == {"tipo": "boleta", "serie": "B001", "numero": 1}
    # La nota no se repite aunque el reembolso se vuelva a entregar.
    await _trabajo(sistema, "despachar_outbox")
    assert await _uno(sistema, "SELECT count(*) FROM comprobante") == 2
    await _sin_violaciones(sistema)


async def test_dos_worker_a_la_vez_numeran_sin_huecos_ni_repetidos(
    sistema: Sistema, simulador: Simulador
) -> None:
    pares = [(f, n) for f in "DEF" for n in (1, 3)]
    for i, (fila, n) in enumerate(pares):
        etiquetas = [f"{fila}-{n}", f"{fila}-{n + 1}"]
        await _completada(sistema, simulador, f"cpb.par{i}@prueba.kuntur", etiquetas)
    await _trabajo(sistema, "despachar_outbox")
    r1, r2 = await asyncio.gather(
        sistema.http.post("/api/prueba/trabajos/emitir_comprobantes"),
        sistema.http.post("/api/prueba/trabajos/emitir_comprobantes"),
    )
    assert r1.status_code == r2.status_code == 200
    numeros = "SELECT array_agg(numero ORDER BY numero) FROM comprobante WHERE estado = 'emitido'"
    assert await _uno(sistema, numeros) == [1, 2, 3, 4, 5, 6]
    docs = await _documentos(simulador)
    assert sorted(d["numero"] for d in docs) == [1, 2, 3, 4, 5, 6]
