"""Libro de Reclamaciones con PostgreSQL y Redis reales (T-047; E07 §10, E06 §11, E08 §1.2 y §2,
E09 §12; RF-CLI-22, RNF-LEG-03). Caja blanca: se mira la base para el cifrado, la bandeja de salida
y la auditoria. Vive con ``compras`` para usar el mismo ``sistema`` con la semilla ``base``."""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text

from kuntur.plataforma.reloj import ZONA_LIMA
from kuntur.reclamos import dominio
from pruebas.integracion.compras.test_compras import _cliente
from pruebas.integracion.compras.test_comprobantes import _trabajo
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

SUP_LOL = "supervisor.lol@prueba.kuntur"
SUP_CUS = "supervisor.cus@prueba.kuntur"
FINANZAS = "finanzas@prueba.kuntur"
RESPUESTA = "Se devolvio el importe de la entrada y se reforzo el control de horarios."
DNI = "47123456"
DOMICILIO = "Jr. Las Retamas 456, Los Olivos"
TELEFONO = "987650123"
NOMBRE = "Zoraida Quispehuaman Ccori"


async def _sedes(sistema: Sistema) -> dict[str, str]:
    r = await sistema.navegador().get("/sedes")
    assert r.status_code == 200, r.text
    return {s["codigo"]: s["id"] for s in r.json()["items"]}


def _hoja(sede_id: str, correo: str, **cambios: Any) -> dict[str, Any]:
    c: dict[str, Any] = {
        "tipo": "reclamo", "sede_id": sede_id, "nombre": NOMBRE, "doc_tipo": "dni",
        "doc_numero": DNI, "domicilio": DOMICILIO, "telefono": TELEFONO, "correo": correo,
        "es_menor": False, "apoderado_nombre": None, "bien_tipo": "servicio",
        "monto_reclamado": "18.00", "descripcion": "La funcion empezo 25 minutos tarde.",
        "pedido": "Que se devuelva el importe de la entrada.", "codigo_compra": None,
    }  # fmt: skip
    c.update(cambios)
    return c


async def _filas(sistema: Sistema, sql: str, **p: Any) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        return list((await s.execute(text(sql), p)).all())


async def _presentar(n: Navegador, cuerpo: dict[str, Any]) -> dict[str, Any]:
    r = await n.post("/reclamos", json=cuerpo)
    assert r.status_code == 201, r.text
    datos: dict[str, Any] = r.json()
    return datos


async def _id(sistema: Sistema, numero: str) -> str:
    (fila,) = await _filas(sistema, "SELECT id FROM reclamo WHERE numero = :n", n=numero)
    return str(fila.id)


async def _avisos(n: Navegador, reclamo_id: str) -> list[dict[str, Any]]:
    r = await n.get("/yo/notificaciones", params={"limite": 200})
    assert r.status_code == 200, r.text
    return [x for x in r.json()["items"] if x["datos"].get("reclamo_id") == reclamo_id]


async def test_registro_cifra_numera_y_entrega_la_constancia(
    sistema: Sistema, simulador: Simulador
) -> None:
    sedes = await _sedes(sistema)
    publico = sistema.navegador()
    a = await _presentar(publico, _hoja(sedes["LOL"], "Zoraida@Ejemplo.pe"))
    b = await _presentar(publico, _hoja(sedes["LOL"], "otra@ejemplo.pe", tipo="queja"))
    m_a, m_b = dominio.NUMERO.match(a["numero"]), dominio.NUMERO.match(b["numero"])
    assert m_a and m_b and int(m_b.group(2)) == int(m_a.group(2)) + 1
    ahora: datetime = sistema.app.state.reloj.ahora()
    assert int(m_a.group(1)) == ahora.astimezone(ZONA_LIMA).year
    vence = datetime.fromisoformat(a["vence_en"]).astimezone(ZONA_LIMA)
    assert vence.date() == dominio.sumar_dias_habiles(ahora.astimezone(ZONA_LIMA).date(), 15)

    # En la base: documento, domicilio y telefono cifrados; el codigo, solo como HMAC.
    (fila,) = await _filas(sistema, "SELECT * FROM reclamo WHERE numero = :n", n=a["numero"])
    crudo = bytes(fila.doc_cifrado) + bytes(fila.domicilio_cifrado) + bytes(fila.telefono_cifrado)
    for valor in (DNI, DOMICILIO, TELEFONO, a["codigo_seguimiento"].replace("-", "")):
        assert valor.encode() not in crudo + bytes(fila.codigo_seguimiento_hash)
    assert fila.correo == "zoraida@ejemplo.pe" and fila.cuenta_id is None
    assert (fila.estado, fila.monto_reclamado_centimos) == ("registrado", 1800)

    # El evento sale en la misma transaccion, sin datos personales.
    (ev,) = await _filas(
        sistema, "SELECT datos FROM outbox_evento WHERE tipo = 'reclamo.registrado' "
        "AND agregado_id = :id", id=str(fila.id),
    )  # fmt: skip
    assert ev.datos == {"reclamo_id": str(fila.id), "sede_id": sedes["LOL"]}

    await _trabajo(sistema, "despachar_outbox")
    correos = await _filas(
        sistema, "SELECT plantilla, datos, cuenta_id FROM correo_saliente "
        "WHERE datos->>'reclamo_id' = :id", id=str(fila.id),
    )  # fmt: skip
    assert [(c.plantilla, c.cuenta_id) for c in correos] == [("reclamo_constancia", None)]
    assert set(correos[0].datos) == {"reclamo_id", "numero"}
    sup = await sistema.personal(SUP_LOL)
    assert len(await _avisos(sup, str(fila.id))) == 1
    assert not await _avisos(await sistema.personal(SUP_CUS), str(fila.id))
    await _trabajo(sistema, "despachar_outbox")  # sin eventos nuevos: nada se duplica
    assert len(await _avisos(sup, str(fila.id))) == 1


async def test_registros_a_la_vez_no_repiten_numero(sistema: Sistema, simulador: Simulador) -> None:
    sedes = await _sedes(sistema)
    n = sistema.navegador()
    creados = await asyncio.gather(
        *(_presentar(n, _hoja(sedes["CUS"], f"rc{i}@ejemplo.pe")) for i in range(6))
    )
    assert len({c["numero"] for c in creados}) == 6


async def test_seguimiento_publico_y_del_cliente(sistema: Sistema, simulador: Simulador) -> None:
    sedes = await _sedes(sistema)
    cliente, cuenta_id = await _cliente(sistema, "rc.cliente@prueba.kuntur")
    otro, _ = await _cliente(sistema, "rc.otro@prueba.kuntur")
    c = await _presentar(cliente, _hoja(sedes["LOL"], "rc.cliente@prueba.kuntur"))
    (fila,) = await _filas(
        sistema, "SELECT cuenta_id FROM reclamo WHERE numero = :n", n=c["numero"]
    )
    assert fila.cuenta_id == cuenta_id

    publico = sistema.navegador()
    r = await publico.get(
        f"/reclamos/{c['numero']}", params={"codigo_seguimiento": c["codigo_seguimiento"]}
    )
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store", r.text
    assert set(r.json()) == {"numero", "tipo", "estado", "registrado_en", "vence_en", "respuesta",
                             "respondido_en"}  # fmt: skip
    for malo in (
        {"codigo_seguimiento": "X"},
        {},
        {"codigo_seguimiento": c["codigo_seguimiento"].lower()},
    ):
        r = await publico.get(f"/reclamos/{c['numero']}", params=malo)
        assert r.json()["codigo"] == "NO_ENCONTRADO", r.text
    r = await publico.get("/reclamos/no-es-un-numero", params={"codigo_seguimiento": "x"})
    assert r.json()["codigo"] == "NO_ENCONTRADO"

    mios = (await cliente.get("/yo/reclamos")).json()["items"]
    assert [x["numero"] for x in mios] == [c["numero"]] and "nombre" not in mios[0]
    assert (await otro.get("/yo/reclamos")).json()["items"] == []
    assert (await publico.get("/yo/reclamos")).json()["codigo"] == "NO_AUTENTICADO"

    await _trabajo(sistema, "despachar_outbox")
    rid = await _id(sistema, c["numero"])
    (aviso,) = await _avisos(cliente, rid)
    assert c["numero"] in aviso["titulo"] and NOMBRE not in json.dumps(aviso)

    # Con una cookie vieja el reclamo se registra igual, sin cuenta.
    viejo = sistema.navegador()
    viejo.cookies = {"kc_sesion": "no-existe", "kc_csrf": "x"}
    v = await _presentar(viejo, _hoja(sedes["LOL"], "rc.viejo@ejemplo.pe"))
    (fila,) = await _filas(
        sistema, "SELECT cuenta_id FROM reclamo WHERE numero = :n", n=v["numero"]
    )
    assert fila.cuenta_id is None


async def test_validaciones(sistema: Sistema, simulador: Simulador) -> None:
    sedes = await _sedes(sistema)
    n = sistema.navegador()
    casos = {
        "sede_id": _hoja("00000000-0000-7000-8000-000000000000", "a@ejemplo.pe"),
        "codigo_compra": _hoja(sedes["LOL"], "a@ejemplo.pe", codigo_compra="KC-NOEXISTE"),
        "doc_numero": _hoja(sedes["LOL"], "a@ejemplo.pe", doc_numero="123"),
        "apoderado_nombre": _hoja(sedes["LOL"], "a@ejemplo.pe", es_menor=True),
        "monto_reclamado": _hoja(sedes["LOL"], "a@ejemplo.pe", monto_reclamado="18.5"),
        "nombre": _hoja(sedes["LOL"], "a@ejemplo.pe", nombre="  "),
    }
    for campo, cuerpo in casos.items():
        r = await n.post("/reclamos", json=cuerpo)
        assert r.json()["codigo"] == "VALIDACION", (campo, r.text)
        assert campo in {e["campo"] for e in r.json()["datos"]["errores"]}, (campo, r.text)
        assert DNI not in r.text and NOMBRE not in r.text
    assert (await _filas(sistema, "SELECT count(*) AS n FROM reclamo"))[0].n == 0


async def test_atencion_respuesta_y_auditoria(sistema: Sistema, simulador: Simulador) -> None:
    sedes = await _sedes(sistema)
    cliente, _ = await _cliente(sistema, "rc.atencion@prueba.kuntur")
    c = await _presentar(cliente, _hoja(sedes["LOL"], "rc.atencion@prueba.kuntur"))
    rid = await _id(sistema, c["numero"])
    sup = await sistema.personal(SUP_LOL)
    cus = await sistema.personal(SUP_CUS)
    fin = await sistema.personal(FINANZAS)

    lista = (await sup.get("/admin/reclamos", params={"estado": "registrado"})).json()["items"]
    (completo,) = [x for x in lista if x["id"] == rid]
    assert (completo["nombre"], completo["doc_numero"], completo["domicilio"]) == (
        NOMBRE,
        DNI,
        DOMICILIO,
    )
    assert completo["telefono"] == TELEFONO and completo["monto_reclamado"] == "18.00"
    assert (await cus.get("/admin/reclamos")).json()["items"] == []
    assert rid in {x["id"] for x in (await fin.get("/admin/reclamos")).json()["items"]}
    r = await sup.get("/admin/reclamos", params={"estado": "otro"})
    assert r.json()["codigo"] == "VALIDACION"

    # Responder sin atender, o desde otra sede, no se puede.
    r = await sup.post(f"/admin/reclamos/{rid}/respuesta", json={"respuesta": RESPUESTA})
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    r = await cus.post(f"/admin/reclamos/{rid}/atencion")
    assert r.json()["codigo"] == "SIN_PERMISO", r.text
    r = await sup.post(f"/admin/reclamos/{rid}/atencion")
    assert r.status_code == 200 and r.json()["estado"] == "en_atencion", r.text
    r = await sup.post(f"/admin/reclamos/{rid}/atencion")
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text
    r = await sup.post(f"/admin/reclamos/{rid}/respuesta", json={"respuesta": "Muy corta, 19 car."})
    assert r.json()["codigo"] == "VALIDACION", r.text
    r = await sup.post(f"/admin/reclamos/{rid}/respuesta", json={"respuesta": f"  {RESPUESTA} "})
    assert r.status_code == 200, r.text
    assert (r.json()["estado"], r.json()["respuesta"]) == ("respondido", RESPUESTA)
    r = await sup.post(f"/admin/reclamos/{rid}/respuesta", json={"respuesta": RESPUESTA + " Otra."})
    assert r.json()["codigo"] == "ESTADO_INVALIDO", r.text

    # En la misma transaccion: correo, bandeja y auditoria sin datos personales ni la respuesta.
    (correo,) = await _filas(
        sistema, "SELECT datos, cuenta_id FROM correo_saliente "
        "WHERE plantilla = 'reclamo_respuesta' AND datos->>'reclamo_id' = :id", id=rid,
    )  # fmt: skip
    assert set(correo.datos) == {"reclamo_id", "numero"}
    assert [a["tipo"] for a in await _avisos(cliente, rid)] == ["reclamo.respondido"]
    (reg,) = await _filas(
        sistema, "SELECT actor_id, actor_rol, datos FROM auditoria "
        "WHERE accion = 'reclamo.respondido' AND entidad_id = :id", id=rid,
    )  # fmt: skip
    texto = json.dumps(reg.datos)
    for privado in (NOMBRE, DNI, DOMICILIO, TELEFONO, "rc.atencion", RESPUESTA[:20]):
        assert privado not in texto, privado
    assert reg.actor_rol == "supervisor_sede" and reg.datos["despues"] == {"estado": "respondido"}
    seg = (await sistema.navegador().get(
        f"/reclamos/{c['numero']}", params={"codigo_seguimiento": c["codigo_seguimiento"]}
    )).json()  # fmt: skip
    assert seg["respuesta"] == RESPUESTA and seg["respondido_en"]
    r = await sup.post("/admin/reclamos/00000000-0000-7000-8000-000000000000/atencion")
    assert r.json()["codigo"] == "NO_ENCONTRADO"


async def test_vigilar_reclamos_avisa_una_vez_y_solo_a_su_sede(
    sistema: Sistema, simulador: Simulador
) -> None:
    sedes = await _sedes(sistema)
    n = sistema.navegador()
    pendiente = await _presentar(n, _hoja(sedes["LOL"], "p@ejemplo.pe"))
    respondido = await _presentar(n, _hoja(sedes["LOL"], "r@ejemplo.pe"))
    rid_p, rid_r = await _id(sistema, pendiente["numero"]), await _id(sistema, respondido["numero"])
    sup = await sistema.personal(SUP_LOL)
    assert (await sup.post(f"/admin/reclamos/{rid_r}/atencion")).status_code == 200
    r = await sup.post(f"/admin/reclamos/{rid_r}/respuesta", json={"respuesta": RESPUESTA})
    assert r.status_code == 200, r.text

    def por_vencer(avisos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [a for a in avisos if a["tipo"] == "reclamo.por_vencer"]

    # Hoy no vence nada: no avisa.
    await _trabajo(sistema, "vigilar_reclamos")
    assert por_vencer(await _avisos(sup, rid_p)) == []

    # El dia habil anterior al vencimiento, a las 08:05: avisa del pendiente, no del respondido.
    vence = datetime.fromisoformat(pendiente["vence_en"]).astimezone(ZONA_LIMA)
    dia = vence.date() - timedelta(days=1)
    while not dominio.es_habil(dia):
        dia -= timedelta(days=1)
    objetivo = datetime.combine(dia, datetime.min.time(), ZONA_LIMA).replace(hour=8, minute=5)
    ahora: datetime = sistema.app.state.reloj.ahora()
    await sistema.avanzar(int((objetivo - ahora).total_seconds()))
    await _trabajo(sistema, "vigilar_reclamos")
    await _trabajo(sistema, "vigilar_reclamos")  # dos veces: un solo aviso
    sup = await sistema.personal(SUP_LOL)  # la sesion del personal vence a las 12 h
    (aviso,) = por_vencer(await _avisos(sup, rid_p))
    assert pendiente["numero"] in aviso["titulo"] + aviso["cuerpo"]
    assert por_vencer(await _avisos(sup, rid_r)) == []
    assert por_vencer(await _avisos(await sistema.personal(SUP_CUS), rid_p)) == []
