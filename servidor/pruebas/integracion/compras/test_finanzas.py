"""Finanzas con PostgreSQL, Redis y el simulador reales (T-046; E07 §14; E09 §5.7, §5.8, §12;
RF-FIN-01 a 04, RF-ADM-03). Caja blanca: se mira la base cuando hace falta."""

import uuid
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import httpx

from kuntur.plataforma.reloj import ZONA_LIMA
from pruebas.integracion.compras.test_compras import _compra, _pagar, _sin_violaciones, _uno
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

FINANZAS = "finanzas@prueba.kuntur"
MOTIVO = "Reclamo por proyeccion interrumpida"


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


async def _completada(sistema: Sistema, simulador: Simulador, correo: str) -> tuple[Navegador, Any]:
    n, c = await _compra(sistema, correo, ["E-1", "E-2"])
    r = await _pagar(n, c["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return n, r.json()


async def _manual(fin: Navegador, cuerpo: dict[str, Any], clave: str | None = None) -> Any:
    return await fin.post(
        "/admin/reembolsos-manuales",
        json=cuerpo,
        headers={"Idempotency-Key": clave or str(uuid.uuid4())},
    )


async def _hoy(sistema: Sistema) -> str:
    ahora: datetime = sistema.app.state.reloj.ahora()
    return ahora.astimezone(ZONA_LIMA).date().isoformat()


async def test_reembolso_manual_anula_libera_y_audita_con_el_actor(
    sistema: Sistema, simulador: Simulador
) -> None:
    n, c = await _completada(sistema, simulador, "fin.manual@prueba.kuntur")
    fin = await sistema.personal(FINANZAS)
    e1, e2 = sorted(c["entradas"], key=lambda e: e["asiento_etiqueta"])
    cuerpo = {"compra_id": c["id"], "entrada_ids": [e1["id"]], "motivo_texto": MOTIVO}
    clave = str(uuid.uuid4())
    r = await _manual(fin, cuerpo, clave)
    assert r.status_code == 201, r.text
    re_ = r.json()
    assert (re_["motivo"], re_["monto"], re_["estado"]) == ("manual_reclamo", "18.00", "pendiente")
    # El reintento con la misma clave devuelve el mismo; con otro cuerpo, conflicto.
    otra = await _manual(fin, cuerpo, clave)
    assert otra.status_code == 201 and otra.json()["id"] == re_["id"], otra.text
    distinto = {**cuerpo, "entrada_ids": [e2["id"]]}
    r = await _manual(fin, distinto, clave)
    assert r.json()["codigo"] == "IDEMPOTENCIA_CONFLICTO", r.text
    # La entrada anulada ya no se puede devolver otra vez; la compra sigue completada.
    r = await _manual(fin, cuerpo)
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    vista = (await n.get(f"/compras/{c['id']}")).json()
    assert {e["id"]: e["estado"] for e in vista["entradas"]} == {
        e1["id"]: "anulada",
        e2["id"]: "vigente",
    }
    assert vista["estado"] == "completada"
    libre = await _uno(
        sistema,
        "SELECT estado FROM asiento_funcion WHERE funcion_id = :f AND asiento_id = :a",
        f=UUID(c["funcion"]["id"]),
        a=UUID(next(i["asiento_id"] for i in c["items"] if i["etiqueta"] == "E-1")),
    )
    assert libre == "libre"
    # Saldo: 36.00 − 18.00 = 18.00; 18.50 no cabe (INV-07).
    r = await _manual(fin, {"compra_id": c["id"], "monto": "18.50", "motivo_texto": MOTIVO})
    assert r.json()["codigo"] == "VALIDACION", r.text
    # Auditoria con el actor de finanzas; el motivo (texto libre) no va en datos.
    reg = (await fin.get("/admin/auditoria", params={"accion": "reembolso.creado"})).json()
    (mio,) = [x for x in reg["items"] if x["entidad_id"] == re_["id"]]
    assert mio["actor_rol"] == "finanzas" and mio["actor_id"] is not None
    assert MOTIVO not in str(mio["datos"])

    await _trabajo(sistema, "procesar_reembolsos")
    lista = (await fin.get("/admin/reembolsos", params={"estado": "completado"})).json()
    assert [x["id"] for x in lista["items"]] == [re_["id"]]
    assert lista["items"][0]["motivo_texto"] == MOTIVO
    await _sin_violaciones(sistema)


async def test_reembolso_manual_valida_motivo_y_cuerpo(
    sistema: Sistema, simulador: Simulador
) -> None:
    _, c = await _completada(sistema, simulador, "fin.valida@prueba.kuntur")
    fin = await sistema.personal(FINANZAS)
    for cuerpo in (
        {"compra_id": c["id"], "monto": "1.00"},
        {"compra_id": c["id"], "monto": "1.00", "motivo_texto": "   corto   "},
        {"compra_id": c["id"], "motivo_texto": MOTIVO},  # sin entradas ni monto
        {"compra_id": c["id"], "monto": "0.00", "motivo_texto": MOTIVO},
        {"compra_id": c["id"], "entrada_ids": [str(uuid.uuid4())], "motivo_texto": MOTIVO},
    ):
        r = await _manual(fin, cuerpo)
        assert r.json()["codigo"] == "VALIDACION", (cuerpo, r.text)
    r = await _manual(
        fin, {"compra_id": str(uuid.uuid4()), "monto": "1.00", "motivo_texto": MOTIVO}
    )
    assert r.json()["codigo"] == "NO_ENCONTRADO", r.text
    sin_idem = await fin.post(
        "/admin/reembolsos-manuales",
        json={"compra_id": c["id"], "monto": "1.00", "motivo_texto": MOTIVO},
    )
    assert sin_idem.json()["codigo"] == "VALIDACION", sin_idem.text
    assert await _uno(sistema, "SELECT count(*) FROM reembolso") == 0


async def _cargo_externo(simulador: Simulador, monto: int) -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=simulador.url, timeout=5) as cli:
        r = await cli.post("/control/cargos", json={"monto_centimos": monto, "referencia": "EXT-1"})
        r.raise_for_status()
        cargo: dict[str, Any] = r.json()
        return cargo


async def test_conciliacion_del_dia_detecta_y_finanzas_resuelve(
    sistema: Sistema, simulador: Simulador
) -> None:
    _, c = await _completada(sistema, simulador, "fin.concilia@prueba.kuntur")
    cargo = await _cargo_externo(simulador, 4200)
    # monto_distinto: el sistema cree que cobro otra cosa (caja blanca).
    async with sistema.bd.transaccion() as s:
        from sqlalchemy import text

        await s.execute(
            text(
                "UPDATE intento_pago SET monto_centimos = monto_centimos + 50 "
                "WHERE compra_id = :c AND estado = 'aprobado'"
            ),
            {"c": UUID(c["id"])},
        )
    fin = await sistema.personal(FINANZAS)
    hoy = await _hoy(sistema)
    r = await fin.post("/admin/conciliacion/ejecuciones", json={"fecha": hoy})
    assert r.status_code == 202, r.text
    assert r.json()["diferencias_nuevas"] == 2, r.json()
    # Repetir no duplica (CB-71); un dia futuro no se concilia.
    r = await fin.post("/admin/conciliacion/ejecuciones", json={"fecha": hoy})
    assert r.json()["diferencias_nuevas"] == 0, r.json()
    manana = (datetime.fromisoformat(hoy) + timedelta(days=1)).date().isoformat()
    r = await fin.post("/admin/conciliacion/ejecuciones", json={"fecha": manana})
    assert r.json()["codigo"] == "VALIDACION", r.text

    difs = (await fin.get("/admin/conciliacion/diferencias")).json()["items"]
    por_tipo = {d["tipo"]: d for d in difs}
    assert set(por_tipo) == {"pago_sin_compra", "monto_distinto"}, difs
    assert por_tipo["pago_sin_compra"]["referencia_pasarela"] == cargo["id"]
    assert por_tipo["pago_sin_compra"]["monto_pasarela"] == "42.00"
    distinto = por_tipo["monto_distinto"]
    assert (distinto["compra_id"], distinto["monto_pasarela"], distinto["monto_sistema"]) == (
        c["id"], "36.00", "36.50",
    )  # fmt: skip

    r = await fin.post(
        f"/admin/conciliacion/diferencias/{distinto['id']}/resolucion",
        json={"resolucion": "Error de registro corregido con el banco"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "resuelta" and r.json()["resuelta_por"] is not None
    r = await fin.post(
        f"/admin/conciliacion/diferencias/{distinto['id']}/resolucion",
        json={"resolucion": "Otra vez"},
    )
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    r = await fin.post(
        f"/admin/conciliacion/diferencias/{uuid.uuid4()}/resolucion", json={"resolucion": "x"}
    )
    assert r.json()["codigo"] == "NO_ENCONTRADO", r.text
    abiertas = (
        await fin.get("/admin/conciliacion/diferencias", params={"estado": "abierta"})
    ).json()
    assert [d["tipo"] for d in abiertas["items"]] == ["pago_sin_compra"]
    reg = (
        await fin.get("/admin/auditoria", params={"accion": "conciliacion.diferencia_resuelta"})
    ).json()["items"]
    assert [x["entidad_id"] for x in reg] == [distinto["id"]]
    assert "banco" not in str(reg[0]["datos"])


async def test_conciliacion_ve_un_reembolso_que_la_pasarela_no_hizo(
    sistema: Sistema, simulador: Simulador
) -> None:
    _, c = await _completada(sistema, simulador, "fin.noejec@prueba.kuntur")
    fin = await sistema.personal(FINANZAS)
    ahora = sistema.app.state.reloj.ahora()
    async with sistema.bd.transaccion() as s:
        from sqlalchemy import text

        intento = (
            await s.execute(
                text(
                    "SELECT id, referencia_pasarela FROM intento_pago "
                    "WHERE compra_id = :c AND estado = 'aprobado'"
                ),
                {"c": UUID(c["id"])},
            )
        ).one()
        cuenta = (
            await s.execute(text("SELECT id FROM cuenta WHERE tipo = 'personal' LIMIT 1"))
        ).scalar_one()
        await s.execute(
            text(
                "INSERT INTO reembolso (id, compra_id, intento_pago_id, pasarela, "
                "cargo_referencia, motivo, monto_centimos, medio, estado, clave_idempotencia, "
                "solicitado_por, motivo_texto, proximo_intento_en, creado_en, completado_en) "
                "VALUES (:id, :c, :i, 'simulada', :ref, 'manual_reclamo', 500, 'tarjeta', "
                "'completado', :k, :p, 'Inventado por la prueba', :a, :a, :a)"
            ),
            {"id": uuid.uuid4(), "c": UUID(c["id"]), "i": intento.id,
             "ref": intento.referencia_pasarela, "k": f"prueba:{uuid.uuid4()}", "p": cuenta,
             "a": ahora},
        )  # fmt: skip
    r = await fin.post("/admin/conciliacion/ejecuciones", json={"fecha": await _hoy(sistema)})
    assert r.status_code == 202, r.text
    difs = (await fin.get("/admin/conciliacion/diferencias")).json()["items"]
    assert [(d["tipo"], d["monto_sistema"]) for d in difs] == [("reembolso_no_ejecutado", "5.00")]


async def test_reportes_csv_y_auditoria_paginada_e_integra(
    sistema: Sistema, simulador: Simulador
) -> None:
    _, c = await _completada(sistema, simulador, "fin.csv@prueba.kuntur")
    fin = await sistema.personal(FINANZAS)
    hoy = await _hoy(sistema)
    r = await fin.get("/admin/reportes/ventas.csv", params={"desde": hoy, "hasta": hoy})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.content.startswith("\ufeff".encode())
    lineas = r.content.decode("utf-8").lstrip("\ufeff").splitlines()
    assert lineas[0].split(";")[:3] == ["codigo", "compra_id", "fecha"]
    (fila,) = [x for x in lineas[1:] if x.startswith(c["codigo"] + ";")]
    assert ";36.00;" in fila
    assert (await fin.get("/admin/reportes/otro.csv")).json()["codigo"] == "NO_ENCONTRADO"
    r = await fin.get("/admin/reportes/ventas.csv", params={"desde": hoy, "hasta": "2000-01-01"})
    assert r.json()["codigo"] == "VALIDACION"

    # Auditoria: varias acciones (parametro) y paginacion sin repetir.
    ger = await sistema.personal("gerente1@prueba.kuntur")
    for valor in (6, 5, 6):
        r = await ger.put("/admin/parametros/max_asientos_por_compra", json={"valor": valor})
        assert r.status_code == 200, r.text
    todos = (await fin.get("/admin/auditoria", params={"limite": 200})).json()
    assert todos["cursor_siguiente"] is None and len(todos["items"]) >= 3
    vistos: list[int] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"limite": 1}
        if cursor:
            params["cursor"] = cursor
        pagina = (await fin.get("/admin/auditoria", params=params)).json()
        vistos += [x["seq"] for x in pagina["items"]]
        cursor = pagina["cursor_siguiente"]
        if cursor is None:
            break
    assert vistos == [x["seq"] for x in todos["items"]] == sorted(vistos, reverse=True)
    v = (await fin.get("/admin/auditoria/verificacion")).json()
    assert v == {
        "integra": True,
        "registros": len(vistos),
        "ultimo_hash": todos["items"][0]["hash"],
    }
    assert (await fin.get("/admin/auditoria", params={"cursor": "%%"})).json()[
        "codigo"
    ] == "VALIDACION"


async def test_ancla_cierra_el_dia_y_encola_un_correo_por_admin_ti(
    sistema: Sistema, simulador: Simulador
) -> None:
    ger = await sistema.personal("gerente1@prueba.kuntur")
    r = await ger.put("/admin/parametros/max_asientos_por_compra", json={"valor": 7})
    assert r.status_code == 200, r.text
    ahora = sistema.app.state.reloj.ahora().astimezone(ZONA_LIMA)
    cierre = (ahora + timedelta(days=1)).replace(hour=0, minute=6, second=0, microsecond=0)
    await sistema.avanzar(int((cierre - ahora).total_seconds()))
    # Un registro del dia nuevo no entra en el ancla del dia anterior (la sesion de personal
    # vence a las 12 h: se abre otra).
    ger = await sistema.personal("gerente1@prueba.kuntur")
    r = await ger.put("/admin/parametros/max_asientos_por_compra", json={"valor": 6})
    assert r.status_code == 200, r.text
    await _trabajo(sistema, "ancla_auditoria")
    await _trabajo(sistema, "ancla_auditoria")
    async with sistema.bd.transaccion() as s:
        from sqlalchemy import text

        anclas = (
            await s.execute(text("SELECT fecha, seq_hasta, publicada_en FROM auditoria_ancla"))
        ).all()
        correos = (
            await s.execute(
                text("SELECT datos FROM correo_saliente WHERE plantilla = 'ancla_auditoria'")
            )
        ).all()
        admins = (
            await s.execute(text("SELECT count(*) FROM personal WHERE rol = 'admin_ti' AND activo"))
        ).scalar_one()
        maximo = (await s.execute(text("SELECT max(seq) FROM auditoria"))).scalar_one()
    (ancla,) = anclas
    assert ancla.fecha == ahora.date() and ancla.publicada_en is not None
    assert ancla.seq_hasta == maximo - 1
    assert admins >= 1 and len(correos) == admins
    assert {c.datos["seq_hasta"] for c in correos} == {ancla.seq_hasta}
    fin = await sistema.personal(FINANZAS)
    assert (await fin.get("/admin/auditoria/verificacion")).json()["integra"] is True
