"""Derechos del titular con PostgreSQL, Redis y el simulador reales (T-048; E07 §3, E10 §2.3 y
§7.2, E08 §1.2, E14 CB-69; RF-CLI-20, RN-45). Caja blanca: se mira la base para el borrado.
Vive con ``compras`` para usar el ``sistema`` con la semilla ``base`` y la pasarela."""

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text

from kuntur.cuentas.servicio import clave_cache
from kuntur.notificaciones.suscriptores import cuenta_eliminada
from kuntur.plataforma.outbox import Evento
from pruebas.integracion.compras.test_compras import _cliente, _pagar
from pruebas.integracion.compras.test_reclamos import _hoja, _presentar, _sedes
from pruebas.integracion.cuentas.conftest import Navegador, Sistema
from pruebas.integracion.pagos.conftest import Simulador

DNI = "41234567"
TELEFONO = "987001234"


async def _filas(sistema: Sistema, sql: str, **p: Any) -> list[Any]:
    async with sistema.bd.transaccion() as s:
        return list((await s.execute(text(sql), p)).all())


async def _trabajo(sistema: Sistema, nombre: str) -> None:
    r = await sistema.http.post(f"/api/prueba/trabajos/{nombre}")
    assert r.status_code == 200, r.text


def _codigo(r: Any) -> str:
    return str(r.json().get("codigo"))


async def _comprar(
    sistema: Sistema,
    simulador: Simulador,
    n: Navegador,
    etiquetas: list[str],
    *,
    dni: str | None = None,
    pagar: bool = True,
) -> dict[str, Any]:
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
            "comprobante": {"tipo": "boleta", "dni": dni},
        },
    )
    assert r.status_code == 201, r.text
    if not pagar:
        return dict(r.json())
    r = await _pagar(n, r.json()["id"], simulador.token_tarjeta("aprobado"))
    assert r.status_code == 200 and r.json()["estado"] == "completada", r.text
    return dict(r.json())


async def _borrar(sistema: Sistema, n: Navegador, correo: str) -> Any:
    codigo = await sistema.pedir_codigo(n, correo)
    return await n.delete("/yo", json={"codigo": codigo})


# --- GET /yo/datos -----------------------------------------------------------------------


async def test_descarga_trae_todo_lo_del_titular_y_nada_mas(
    sistema: Sistema, simulador: Simulador
) -> None:
    sedes = await _sedes(sistema)
    a, _ = await _cliente(sistema, "priv.a@prueba.kuntur")
    b, _ = await _cliente(sistema, "priv.b@prueba.kuntur")
    assert (
        await a.patch("/yo", json={"nombre": "Zoraida", "telefono": TELEFONO})
    ).status_code == 200
    assert (
        await a.put("/yo/consentimientos/marketing", json={"otorgado": True})
    ).status_code == 200
    compra_a = await _comprar(sistema, simulador, a, ["E-1"], dni=DNI)
    compra_b = await _comprar(sistema, simulador, b, ["E-5"])
    reclamo_a = await _presentar(a, _hoja(sedes["LOL"], "priv.a@prueba.kuntur"))
    reclamo_b = await _presentar(
        b, _hoja(sedes["LOL"], "priv.b@prueba.kuntur", doc_numero="40000001")
    )

    r = await a.get("/yo/datos")
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"].startswith('attachment; filename="kuntur-mis-datos-')
    assert r.headers["cache-control"] == "private, no-store"
    datos = r.json()
    assert list(datos) == [
        "generado_en", "cuenta", "consentimientos", "compras", "entradas", "reclamos", "sesiones",
    ]  # fmt: skip
    cuenta = datos["cuenta"]
    assert (cuenta["correo"], cuenta["nombre"], cuenta["telefono"]) == (
        "priv.a@prueba.kuntur", "Zoraida", TELEFONO,
    )  # fmt: skip
    # Historial completo: los tres del alta y el cambio de marketing, cada uno con version y fecha.
    tipos = [(c["tipo"], c["otorgado"]) for c in datos["consentimientos"]]
    assert tipos.count(("marketing", True)) == 1 and ("terminos", True) in tipos
    assert all(c["version"] and c["registrado_en"] for c in datos["consentimientos"])
    (compra,) = datos["compras"]
    assert compra["codigo"] == compra_a["codigo"]
    assert compra["receptor"] == {"doc_tipo": "dni", "doc_numero": DNI, "nombre": None}
    assert compra["correo_entrega"] is None  # la web usa el correo de la cuenta
    (entrada,) = datos["entradas"]
    assert entrada["id"] == compra_a["entradas"][0]["id"] and entrada["estado"] == "vigente"
    (reclamo,) = datos["reclamos"]
    assert reclamo["numero"] == reclamo_a["numero"]
    assert (reclamo["doc_numero"], reclamo["telefono"]) == ("47123456", "987650123")
    assert [s["actual"] for s in datos["sesiones"]] == [True]

    texto = json.dumps(datos)
    # Nada de otro cliente.
    for ajeno in ("priv.b@prueba.kuntur", compra_b["codigo"], reclamo_b["numero"], "40000001"):
        assert ajeno not in texto, ajeno
    # Ningun secreto: ni el token de la sesion, ni hashes, ni valores cifrados, ni el QR.
    assert a.cookies["kc_sesion"] not in texto
    assert compra_a["entradas"][0]["token_qr"] not in texto
    for clave in ("token_qr", "token_hash", "codigo_hash", "codigo_seguimiento_hash"):
        assert f'"{clave}"' not in texto, clave
    assert "_cifrado" not in texto and "clave_publica" not in texto


async def test_la_descarga_es_solo_de_clientes(sistema: Sistema) -> None:
    assert _codigo(await sistema.navegador().get("/yo/datos")) == "NO_AUTENTICADO"
    finanzas = await sistema.personal("finanzas@prueba.kuntur")
    assert _codigo(await finanzas.get("/yo/datos")) == "SIN_PERMISO"
    assert _codigo(await finanzas.delete("/yo", json={"codigo": "123456"})) == "SIN_PERMISO"


# --- DELETE /yo: el codigo (E10 §2.3) ------------------------------------------------------


async def test_borrar_exige_un_codigo_reciente_y_correcto(sistema: Sistema) -> None:
    correo = "priv.codigo@prueba.kuntur"
    n, cuenta_id = await _cliente(sistema, correo)
    # Sin pedir codigo, o con el campo ausente o mal formado.
    assert _codigo(await n.delete("/yo", json={"codigo": "000000"})) == "CODIGO_INVALIDO"
    assert _codigo(await n.delete("/yo", json={})) == "VALIDACION"
    assert _codigo(await n.delete("/yo", json={"codigo": "12ab56"})) == "VALIDACION"
    # Incorrecto: el intento se suma y queda guardado aunque la peticion falle.
    codigo = await sistema.pedir_codigo(n, correo)
    otro = "000000" if codigo != "000000" else "111111"
    assert _codigo(await n.delete("/yo", json={"codigo": otro})) == "CODIGO_INVALIDO"
    (fila,) = await _filas(
        sistema,
        "SELECT intentos, usado_en FROM codigo_acceso WHERE correo = :c ORDER BY creado_en DESC "
        "LIMIT 1",
        c=correo,
    )
    assert (fila.intentos, fila.usado_en) == (1, None)
    # Vencido (mas de 10 min de negocio).
    await sistema.avanzar(601)
    assert _codigo(await n.delete("/yo", json={"codigo": codigo})) == "CODIGO_INVALIDO"
    # Un codigo ya usado para entrar no sirve para borrar.
    otra = await sistema.ingresar(correo)
    assert _codigo(await otra.delete("/yo", json={"codigo": sistema.buzon.ultimo(correo)})) == (
        "CODIGO_INVALIDO"
    )
    (estado,) = await _filas(sistema, "SELECT estado FROM cuenta WHERE id = :id", id=cuenta_id)
    assert estado.estado == "activa"
    assert (await n.get("/yo")).status_code == 200


# --- DELETE /yo: impedimentos (S-37, CB-69) ------------------------------------------------


async def test_entradas_vigentes_o_compras_en_curso_impiden_borrar(
    sistema: Sistema, simulador: Simulador
) -> None:
    correo = "priv.vigente@prueba.kuntur"
    n, cuenta_id = await _cliente(sistema, correo)
    await _comprar(sistema, simulador, n, ["E-1"])
    codigo = await sistema.pedir_codigo(n, correo)
    r = await n.delete("/yo", json={"codigo": codigo})
    assert r.status_code == 409 and _codigo(r) == "CUENTA_CON_ENTRADAS_VIGENTES", r.text
    # Se revirtio todo: el codigo no se gasto y la cuenta sigue intacta.
    r = await n.delete("/yo", json={"codigo": codigo})
    assert _codigo(r) == "CUENTA_CON_ENTRADAS_VIGENTES", r.text
    (c,) = await _filas(sistema, "SELECT estado, correo FROM cuenta WHERE id = :id", id=cuenta_id)
    assert (c.estado, c.correo) == ("activa", correo)
    assert (await n.get("/yo")).status_code == 200

    # Una compra iniciada (apartado vivo, pago por hacer) tambien lo impide (duda 328).
    correo2 = "priv.encurso@prueba.kuntur"
    n2, _ = await _cliente(sistema, correo2)
    await _comprar(sistema, simulador, n2, ["E-5"], pagar=False)
    r = await _borrar(sistema, n2, correo2)
    assert _codigo(r) == "CUENTA_CON_ENTRADAS_VIGENTES", r.text


# --- DELETE /yo: el borrado ----------------------------------------------------------------


async def test_borrar_anonimiza_cierra_sesiones_y_conserva_lo_tributario(
    sistema: Sistema, simulador: Simulador, sin_limites_de_peticiones: None
) -> None:
    correo = "priv.borra@prueba.kuntur"
    n, cuenta_id = await _cliente(sistema, correo)
    assert (await n.patch("/yo", json={"telefono": TELEFONO})).status_code == 200
    otra = await sistema.ingresar(correo)  # una segunda sesion de la misma cuenta
    sedes = await _sedes(sistema)
    reclamo = await _presentar(n, _hoja(sedes["LOL"], correo))
    compra = await _comprar(sistema, simulador, n, ["E-1", "E-2"], dni=DNI)
    await _trabajo(sistema, "emitir_comprobantes")
    assert (await n.post(f"/compras/{compra['id']}/cancelacion")).status_code == 200

    # CB-69: con el reembolso de la cancelacion aun sin completar, no se puede.
    r = await _borrar(sistema, n, correo)
    assert _codigo(r) == "CUENTA_CON_ENTRADAS_VIGENTES", r.text
    await _trabajo(sistema, "procesar_reembolsos")
    await _trabajo(sistema, "despachar_outbox")
    # Un correo que aun no salio: el borrado lo quita (E10 §7.2).
    pendientes = await _filas(
        sistema, "SELECT id FROM correo_saliente WHERE cuenta_id = :c AND estado = 'pendiente'",
        c=cuenta_id,
    )  # fmt: skip
    assert pendientes, "debia quedar algun correo pendiente para la prueba"
    hashes = [
        bytes(f.token_hash)
        for f in await _filas(
            sistema, "SELECT token_hash FROM sesion WHERE cuenta_id = :c", c=cuenta_id
        )
    ]
    assert len(hashes) == 2
    assert (await n.get("/yo")).status_code == 200  # deja la sesion en la cache de Redis

    r = await _borrar(sistema, n, correo)
    assert r.status_code == 204, r.text
    assert "kc_sesion" not in n.cookies  # la respuesta borra las cookies

    # Las dos sesiones quedan cerradas, tambien en la cache de Redis.
    assert _codigo(await otra.get("/yo")) == "NO_AUTENTICADO"
    for h in hashes:
        assert await sistema.app.state.redis.get(clave_cache(h)) is None

    (c,) = await _filas(
        sistema,
        "SELECT correo, nombre, dni_cifrado, telefono_cifrado, estado, eliminada_en IS NOT NULL "
        "AS fechada FROM cuenta WHERE id = :id",
        id=cuenta_id,
    )
    assert tuple(c) == (None, None, None, None, "eliminada", True)
    for tabla, columna in (
        ("sesion", "cuenta_id"), ("credencial_passkey", "cuenta_id"), ("notificacion", "cuenta_id"),
    ):  # fmt: skip
        assert not await _filas(sistema, f"SELECT 1 FROM {tabla} WHERE {columna} = :c", c=cuenta_id)  # noqa: S608
    assert not await _filas(sistema, "SELECT 1 FROM codigo_acceso WHERE correo = :c", c=correo)
    assert not await _filas(
        sistema,
        "SELECT 1 FROM correo_saliente WHERE cuenta_id = :c AND estado = 'pendiente'",
        c=cuenta_id,
    )
    (cp,) = await _filas(
        sistema,
        "SELECT receptor_doc_tipo, receptor_doc_cifrado, receptor_nombre, correo_entrega, estado "
        "FROM compra WHERE id = :id",
        id=UUID(compra["id"]),
    )
    assert tuple(cp) == ("dni", None, None, None, "reembolsada")
    # Se conservan: comprobantes (RN-45), consentimientos, reclamo, compra y entradas.
    comprobantes = await _filas(
        sistema, "SELECT receptor_doc_cifrado FROM comprobante WHERE compra_id = :id",
        id=UUID(compra["id"]),
    )  # fmt: skip
    assert comprobantes and any(f.receptor_doc_cifrado is not None for f in comprobantes)
    assert await _filas(sistema, "SELECT 1 FROM consentimiento WHERE cuenta_id = :c", c=cuenta_id)
    assert await _filas(sistema, "SELECT 1 FROM reclamo WHERE numero = :n", n=reclamo["numero"])
    entradas = await _filas(sistema, "SELECT estado FROM entrada WHERE cuenta_id = :c", c=cuenta_id)
    assert [e.estado for e in entradas] == ["anulada", "anulada"]

    # Auditoria sin datos personales y el evento en la bandeja de salida.
    (reg,) = await _filas(
        sistema,
        "SELECT actor_id, actor_rol, entidad, datos FROM auditoria "
        "WHERE accion = 'cuenta.eliminada' AND entidad_id = :c",
        c=str(cuenta_id),
    )
    assert (reg.actor_id, reg.actor_rol, reg.entidad) == (cuenta_id, "cliente", "cuenta")
    assert reg.datos == {"sesiones_cerradas": 2, "passkeys_borradas": 0}
    (ev,) = await _filas(
        sistema,
        "SELECT datos FROM outbox_evento WHERE tipo = 'cuenta.eliminada' AND agregado_id = :c",
        c=str(cuenta_id),
    )
    assert ev.datos == {"cuenta_id": str(cuenta_id)}

    # El mismo correo puede registrarse otra vez: es una cuenta nueva, sin compras.
    nueva = await sistema.registrar(correo)
    yo = (await nueva.get("/yo")).json()
    assert yo["id"] != str(cuenta_id) and yo["correo"] == correo
    assert (await nueva.get("/yo/compras")).json()["items"] == []


async def test_el_suscriptor_borra_lo_que_llegue_despues_y_es_idempotente(
    sistema: Sistema,
) -> None:
    correo = "priv.suscriptor@prueba.kuntur"
    n, cuenta_id = await _cliente(sistema, correo)
    r = await _borrar(sistema, n, correo)
    assert r.status_code == 204, r.text
    # Un aviso que otro suscriptor inserta despues del borrado (los eventos no llegan en orden).
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text(
                "INSERT INTO notificacion (id, cuenta_id, tipo, titulo, cuerpo, datos, "
                "clave_idempotencia, creado_en) VALUES (gen_random_uuid(), :c, 'compra.completada',"
                " 't', 'c', '{}', :k, :ahora)"
            ),
            {"c": cuenta_id, "k": f"tardio:{cuenta_id}", "ahora": sistema.app.state.reloj.ahora()},
        )
    await _trabajo(sistema, "despachar_outbox")
    assert not await _filas(sistema, "SELECT 1 FROM notificacion WHERE cuenta_id = :c", c=cuenta_id)
    # Una segunda (y tercera) entrega del mismo evento no falla ni hace nada.
    (fila,) = await _filas(
        sistema,
        "SELECT id, tipo, agregado_id, datos, traza_id, creado_en FROM outbox_evento "
        "WHERE tipo = 'cuenta.eliminada' AND agregado_id = :c",
        c=str(cuenta_id),
    )
    evento = Evento(
        id=fila.id, tipo=fila.tipo, agregado_id=fila.agregado_id, datos=fila.datos,
        traza_id=fila.traza_id, creado_en=fila.creado_en, intentos=1,
    )  # fmt: skip
    async with sistema.bd.transaccion() as s:
        await cuenta_eliminada(s, evento)
        await cuenta_eliminada(s, evento)
    assert not await _filas(sistema, "SELECT 1 FROM notificacion WHERE cuenta_id = :c", c=cuenta_id)
