"""Versiones de precios, tipos de entrada y aprobaciones de punta a punta (T-017; E07 §13,
E09 §2.5–2.7, RN-20, RN-21, S-43)."""

import asyncio
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text

from pruebas.integracion.cuentas.conftest import Navegador, Sistema

GER1 = "gerente1@prueba.kuntur"
GER2 = "gerente2@prueba.kuntur"


async def _uno(sistema: Sistema, sql: str, **p: Any) -> Any:
    async with sistema.bd.transaccion() as s:
        return (await s.execute(text(sql), p)).scalar_one()


async def _ahora(sistema: Sistema) -> datetime:
    r = await sistema.http.get("/api/prueba/reloj")
    return datetime.fromisoformat(r.json()["ahora"])


async def _en(sistema: Sistema, segundos: int = 1) -> str:
    return (await _ahora(sistema) + timedelta(seconds=segundos)).isoformat()


async def _borrador(ger: Navegador, **cuerpo: Any) -> dict[str, Any]:
    r = await ger.post("/admin/versiones-precios", json={"nota": "prueba", **cuerpo})
    assert r.status_code == 201, r.text
    v: dict[str, Any] = r.json()
    return v


def _lol_2d(v: dict[str, Any], lol: str) -> dict[str, Any]:
    pb: dict[str, Any]
    (pb,) = [
        p
        for p in v["precios_base"]
        if p["sede_id"] == lol and p["formato"] == "2D" and p["clase_precio"] == "regular"
    ]
    return pb


async def _sin_cache(sistema: Sistema) -> None:
    """El detalle de una funcion se guarda 10 s (E07 §4)."""
    claves = await sistema.app.state.redis.keys("kc:cache:*")
    if claves:
        await sistema.app.state.redis.delete(*claves)


def _codigo(r: Any) -> Any:
    return r.json().get("codigo")


async def _adulto(n: Navegador, funcion_id: str, clase: str = "regular") -> str:
    r = await n.get(f"/funciones/{funcion_id}")
    assert r.status_code == 200, r.text
    return str(r.json()["precios"][clase]["adulto"])


async def test_semilla_trae_tipos_y_version_1(sistema: Sistema) -> None:
    semilla = await sistema.semilla()
    assert semilla["version_precios_id"]
    ger = await sistema.personal(GER1)
    lista = (await ger.get("/admin/versiones-precios")).json()
    assert lista["vigente_id"] == semilla["version_precios_id"]
    v = (await ger.get(f"/admin/versiones-precios/{lista['vigente_id']}")).json()
    assert (v["numero"], v["estado"], v["tope_descuento_pct"]) == (1, "aprobada", "50.00")
    # 3 sedes de Lima con 3 combinaciones y 3 de provincia con 2 (V03 §3.1, §3.4).
    assert len(v["precios_base"]) == 15
    assert _lol_2d(v, semilla["sedes"]["LOL"]) | {"sede_id": None} == {
        "sede_id": None,
        "formato": "2D",
        "clase_precio": "regular",
        "monto": "18.00",
        "piso": "9.00",
        "techo": "27.00",
    }
    assert [r["nombre"] for r in v["reglas"]] == [
        "Lunes a miércoles",
        "Sábado noche",
        "Alta ocupación",
        "Baja demanda esperada",
    ]
    assert v["reglas"][2]["condiciones"]["ocupacion_actual_min"] == 0.8
    tipos = {t["codigo"]: t for t in (await ger.get("/admin/tipos-entrada")).json()["items"]}
    assert set(tipos) == {"adulto", "nino", "adulto_mayor", "discapacidad"}
    assert tipos["nino"]["descuento_pct"] == "30.00" and tipos["nino"]["requiere_documento"]
    assert tipos["adulto"]["revendible"] and not tipos["nino"]["revendible"]


async def test_permisos(sistema: Sistema) -> None:
    ope = await sistema.personal("operaciones.lol@prueba.kuntur")
    for ruta in ("/admin/versiones-precios", "/admin/tipos-entrada", "/admin/aprobaciones"):
        assert _codigo(await ope.get(ruta)) == "SIN_PERMISO", ruta
    assert (await sistema.navegador().get("/admin/versiones-precios")).status_code == 401


async def test_copia_conserva_reglas_y_sin_cambios_se_aprueba_directo(sistema: Sistema) -> None:
    ger = await sistema.personal(GER1)
    v1 = (await ger.get("/admin/versiones-precios")).json()["vigente_id"]
    original = (await ger.get(f"/admin/versiones-precios/{v1}")).json()
    v = await _borrador(ger)
    assert (v["numero"], v["basada_en_id"], v["estado"]) == (2, v1, "borrador")
    assert [r["id"] for r in v["reglas"]] == [r["id"] for r in original["reglas"]]
    # El PUT acepta la version tal como la da el GET (duda 11 de la verificadora).
    r = await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)
    assert r.status_code == 200, r.text
    assert r.json()["reglas"] == v["reglas"]
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={"vigente_desde": await _en(sistema)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "aprobada"
    # Una aprobada es inmutable y no se publica otra vez.
    assert _codigo(await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)) == (
        "ESTADO_INVALIDO"
    )
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={"vigente_desde": await _en(sistema)},
    )
    assert _codigo(r) == "ESTADO_INVALIDO"


async def test_validacion_devuelve_la_lista_completa(sistema: Sistema) -> None:
    semilla = await sistema.semilla()
    ger = await sistema.personal(GER1)
    v = await _borrador(ger)
    _lol_2d(v, semilla["sedes"]["LOL"]).update(monto="18.30", piso="0.00")
    v["reglas"].append(
        {
            "nombre": "Mala",
            "prioridad": 1,
            "ajuste_pct": "0.00",
            "condiciones": {"dias_semana": [9]},
        }
    )
    v["precios_base"] = [p for p in v["precios_base"] if p["clase_precio"] != "prime"]
    r = await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)
    assert _codigo(r) == "PRECIO_INVALIDO", r.text
    campos = [e["campo"] for e in r.json()["datos"]["errores"]]
    assert "reglas[4].condiciones.dias_semana" in campos
    assert "reglas[4].ajuste_pct" in campos
    assert "precios_base" in campos  # faltan los prime de Lima
    assert any(c.endswith(".monto") for c in campos) and any(c.endswith(".piso") for c in campos)
    # Nada se guardo.
    guardada = (await ger.get(f"/admin/versiones-precios/{v['id']}")).json()
    assert _lol_2d(guardada, semilla["sedes"]["LOL"])["monto"] == "18.00"
    # Formato de monto o sede inexistente: VALIDACION.
    v2 = await _borrador(ger)
    v2["precios_base"][0]["monto"] = "18.5"
    assert _codigo(await ger.put(f"/admin/versiones-precios/{v2['id']}", json=v2)) == "VALIDACION"
    v2["precios_base"][0]["monto"] = v2["precios_base"][0]["piso"]
    v2["precios_base"].append({**v2["precios_base"][0], "sede_id": semilla["version_precios_id"]})
    assert _codigo(await ger.put(f"/admin/versiones-precios/{v2['id']}", json=v2)) == "VALIDACION"


async def test_cambio_grande_rechazo_edicion_y_aprobacion(sistema: Sistema) -> None:
    semilla = await sistema.semilla()
    ger1, ger2 = await sistema.personal(GER1), await sistema.personal(GER2)
    v = await _borrador(ger1)
    _lol_2d(v, semilla["sedes"]["LOL"])["monto"] = "24.00"  # +33 %
    assert (await ger1.put(f"/admin/versiones-precios/{v['id']}", json=v)).status_code == 200
    desde = await _en(sistema, 5)
    r = await ger1.post(
        f"/admin/versiones-precios/{v['id']}/publicacion", json={"vigente_desde": desde}
    )
    assert r.status_code == 202, r.text
    assert r.json()["codigo"] == "REQUIERE_APROBACION"
    sid = r.json()["solicitud_aprobacion_id"]
    actual = (await ger1.get(f"/admin/versiones-precios/{v['id']}")).json()
    assert actual["estado"] == "pendiente_aprobacion"
    assert _codigo(await ger1.put(f"/admin/versiones-precios/{v['id']}", json=v)) == (
        "ESTADO_INVALIDO"
    )

    pendientes = (await ger2.get("/admin/aprobaciones", params={"estado": "pendiente"})).json()
    (s,) = [x for x in pendientes["items"] if x["id"] == sid]
    assert (s["tipo"], s["referencia_id"]) == ("cambio_precio", v["id"])
    assert s["resumen"]["cambios_grandes"][0]["cambio_pct"] == "33.33"
    assert (
        await _uno(
            sistema, "SELECT count(*) FROM outbox_evento WHERE tipo = 'aprobacion.solicitada'"
        )
        == 1
    )

    assert _codigo(await ger1.post(f"/admin/aprobaciones/{sid}/aprobacion", json={})) == (
        "AUTOAPROBACION_PROHIBIDA"
    )
    assert _codigo(await ger2.post(f"/admin/aprobaciones/{sid}/rechazo", json={})) == "VALIDACION"
    r = await ger2.post(f"/admin/aprobaciones/{sid}/rechazo", json={"comentario": "Muy alto"})
    assert r.status_code == 200 and r.json()["estado"] == "rechazada", r.text
    rechazada = (await ger1.get(f"/admin/versiones-precios/{v['id']}")).json()
    assert (rechazada["estado"], rechazada["vigente_desde"]) == ("rechazada", None)

    # Editarla la devuelve a borrador (E05 §3); publicarla reabre la misma solicitud.
    _lol_2d(rechazada, semilla["sedes"]["LOL"])["monto"] = "25.00"
    r = await ger1.put(f"/admin/versiones-precios/{v['id']}", json=rechazada)
    assert r.json()["estado"] == "borrador", r.text
    r = await ger1.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={"vigente_desde": await _en(sistema, 5)},
    )
    assert r.status_code == 202 and r.json()["solicitud_aprobacion_id"] == sid, r.text

    # Dos aprobaciones a la vez: gana una (bloqueo de la solicitud).
    otra = await sistema.personal(GER2)
    a, b = await asyncio.gather(
        ger2.post(f"/admin/aprobaciones/{sid}/aprobacion", json={"comentario": "ok"}),
        otra.post(f"/admin/aprobaciones/{sid}/aprobacion", json={}),
    )
    assert sorted([a.status_code, b.status_code]) == [200, 409], (a.text, b.text)
    aprobada = (await ger1.get(f"/admin/versiones-precios/{v['id']}")).json()
    assert aprobada["estado"] == "aprobada"
    assert (
        await _uno(
            sistema,
            "SELECT count(*) FROM auditoria WHERE entidad_id = :v AND accion IN "
            "('precio.version_publicada','precio.version_aprobada','precio.version_rechazada')",
            v=v["id"],
        )
        == 4
    )
    r = await sistema.http.get("/api/prueba/invariantes")
    assert r.json()["ok"] is True, r.text


async def test_vigencia_desde_y_hasta(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    semilla = await sistema.semilla()
    fn = semilla["funciones"]["fn_normal"]
    ger = await sistema.personal(GER1)
    v = await _borrador(ger)
    for p in v["precios_base"]:
        if p["formato"] == "2D" and p["clase_precio"] == "regular" and p["monto"] == "18.00":
            p["monto"] = "20.00"
    assert (await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)).status_code == 200
    ahora = await _ahora(sistema)
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={
            "vigente_desde": (ahora + timedelta(hours=1)).isoformat(),
            "vigente_hasta": (ahora + timedelta(hours=2)).isoformat(),
        },
    )
    assert r.status_code == 200, r.text
    n = sistema.navegador()
    assert await _adulto(n, fn) == "18.00"
    await sistema.avanzar(3600)
    await _sin_cache(sistema)
    assert await _adulto(n, fn) == "20.00"
    assert (await ger.get("/admin/versiones-precios")).json()["vigente_id"] == v["id"]
    await sistema.avanzar(3600)
    await _sin_cache(sistema)
    assert await _adulto(n, fn) == "18.00"  # tras vigente_hasta rige otra vez la 1

    mismo = await _en(sistema)
    r = await ger.post(
        f"/admin/versiones-precios/{(await _borrador(ger))['id']}/publicacion",
        json={"vigente_desde": mismo, "vigente_hasta": mismo},
    )
    assert _codigo(r) == "VALIDACION"


async def test_cartelera_con_reglas_tipos_y_ocupacion(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    semilla = await sistema.semilla()
    f = semilla["funciones"]
    n = sistema.navegador()
    r = (await n.get(f"/funciones/{f['fn_lunes']}")).json()
    assert r["precios"] == {
        "regular": {
            "adulto": "12.50",
            "adulto_mayor": "9.00",
            "discapacidad": "9.00",
            "nino": "9.00",
        }
    }
    assert r["precio_desde"] == "9.00"
    # 80 % ocupada (120 de 150): el sabado noche sube a 23,00 (CA-RF-GER-02-2).
    # Un apartado interno (sin cuenta) que ocupa 120 asientos: basta para la ocupacion.
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text(
                "WITH a AS (INSERT INTO apartado (id, funcion_id, canal, ambito_fila, "
                "version_precios_id, creado_en, vence_en) VALUES (gen_random_uuid(), :f, "
                "'interno', 'general', :v, now(), now() + interval '1 hour') RETURNING id) "
                "UPDATE asiento_funcion SET estado = 'apartado', apartado_id = (SELECT id FROM a) "
                "WHERE funcion_id = :f AND asiento_id IN (SELECT asiento_id FROM asiento_funcion "
                "WHERE funcion_id = :f ORDER BY asiento_id LIMIT 120)"
            ),
            {"f": f["fn_sabado_noche"], "v": semilla["version_precios_id"]},
        )
    assert await _adulto(n, f["fn_sabado_noche"]) == "23.00"

    ger = await sistema.personal(GER1)
    r = await ger.post(
        "/admin/tipos-entrada",
        json={
            "codigo": "estudiante",
            "abreviatura": "ES",
            "nombre": "Estudiante",
            "descuento_pct": "20.00",
            "documento_texto": "Carné universitario",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["revendible"] is False and r.json()["requiere_documento"] is True
    nino = {
        "nombre": "Niño",
        "descuento_pct": "30.00",
        "requiere_documento": True,
        "documento_texto": "DNI",
        "activo": False,
    }
    assert (await ger.put("/admin/tipos-entrada/nino", json=nino)).status_code == 200
    await _sin_cache(sistema)
    precios = (await n.get(f"/funciones/{f['fn_normal']}")).json()["precios"]["regular"]
    assert precios["estudiante"] == "14.50" and "nino" not in precios
    assert (
        await _uno(
            sistema,
            "SELECT count(*) FROM auditoria WHERE accion LIKE 'precio.tipo_entrada_%'",
        )
        == 2
    )


async def test_tipos_invalidos(sistema: Sistema) -> None:
    ger = await sistema.personal(GER1)
    base = {"nombre": "X", "descuento_pct": "0.00", "requiere_documento": False,
            "documento_texto": None, "activo": True}  # fmt: skip
    assert _codigo(await ger.put("/admin/tipos-entrada/discapacidad", json={
        **base, "descuento_pct": "30.00", "requiere_documento": True,
        "documento_texto": "Carné", "activo": False,
    })) == "VALIDACION"  # fmt: skip
    assert _codigo(await ger.put("/admin/tipos-entrada/adulto", json={**base, "activo": False}))
    assert _codigo(await ger.put("/admin/tipos-entrada/nada", json=base)) == "NO_ENCONTRADO"
    assert _codigo(await ger.put("/admin/tipos-entrada/nino", json={
        **base, "descuento_pct": "30.00"})) == "VALIDACION"  # fmt: skip
    # Un descuento que dejaria en 0 un precio de una version aprobada (piso 0,50).
    semilla = await sistema.semilla()
    v = await _borrador(ger)
    _lol_2d(v, semilla["sedes"]["LOL"])["piso"] = "0.50"
    assert (await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)).status_code == 200
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={"vigente_desde": await _en(sistema)},
    )
    assert r.status_code == 200, r.text
    r = await ger.post(
        "/admin/tipos-entrada",
        json={"codigo": "promo", "abreviatura": "PR", "nombre": "Promo",
              "descuento_pct": "80.00", "documento_texto": "Cupon"},
    )  # fmt: skip
    assert _codigo(r) == "PRECIO_INVALIDO", r.text


async def test_simulacion_no_cambia_nada(sistema: Sistema) -> None:
    await sistema.reinicio("base")
    semilla = await sistema.semilla()
    fn = semilla["funciones"]["fn_lunes"]
    ger = await sistema.personal(GER1)
    v = await _borrador(ger)
    _lol_2d(v, semilla["sedes"]["LOL"])["monto"] = "20.00"
    assert (await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)).status_code == 200
    inicio = datetime.fromisoformat(
        (await sistema.navegador().get(f"/funciones/{fn}")).json()["inicia_en"]
    ).date()
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/simulacion",
        json={"semana_inicio": (inicio - timedelta(days=1)).isoformat()},
    )
    assert r.status_code == 200, r.text
    sim = r.json()
    (fila,) = [d for d in sim["detalle"] if d["funcion_id"] == fn]
    assert fila == {
        "funcion_id": fn,
        "clase_precio": "regular",
        "precio_adulto_actual": "12.50",
        "precio_adulto_nuevo": "14.00",
        "reglas_aplicadas": ["Lunes a miércoles"],
        "tope_aplicado": False,
        "limite_aplicado": None,
    }
    assert sim["errores"] == [] and sim["requiere_aprobacion"] is False
    assert sim["funciones_evaluadas"] == len(sim["detalle"]) > 0
    assert (await ger.get(f"/admin/versiones-precios/{v['id']}")).json()["estado"] == "borrador"


async def test_sede_sin_precios_no_crea_funciones(sistema: Sistema) -> None:
    """S-43, CA-RF-OPE-01-5 en caja blanca."""
    ope = await sistema.personal("operaciones.lol@prueba.kuntur")
    r = await ope.post(
        "/admin/sedes",
        json={"codigo": "PIU", "nombre": "Piura", "ciudad": "Piura",
              "zona_precio": "provincia", "direccion": "Av. Grau 123"},
    )  # fmt: skip
    piu = r.json()["id"]
    lol = (await sistema.semilla())["sedes"]["LOL"]
    async with sistema.bd.transaccion() as s:
        await s.execute(
            text("UPDATE personal SET sede_id = :p WHERE sede_id = :l"), {"p": piu, "l": lol}
        )
    ope = await sistema.personal("operaciones.lol@prueba.kuntur")
    sala = await ope.post("/admin/salas", json={"sede_id": piu, "numero": 1, "tipo": "regular"})
    assert sala.status_code == 201, sala.text
    pelicula = await ope.post(
        "/admin/peliculas",
        json={"titulo": "Piura", "sinopsis": "x", "duracion_min": 90, "clasificacion": "APT",
              "poster_url": "/p.webp", "estreno_en": "2026-01-01"},
    )  # fmt: skip
    ahora = await _ahora(sistema)
    dia = (ahora + timedelta(days=3)).astimezone(ahora.tzinfo).date()
    funcion = {
        "pelicula_id": pelicula.json()["id"],
        "sala_id": sala.json()["id"],
        "inicia_en": f"{dia.isoformat()}T15:00:00-05:00",
        "formato": "2D",
        "idioma": "doblada",
    }
    r = await ope.post("/admin/funciones", json=funcion)
    assert _codigo(r) == "VALIDACION" and r.json()["datos"]["errores"][0]["campo"] == "sala_id"

    ger = await sistema.personal(GER1)
    v = await _borrador(ger)
    v["precios_base"].append({"sede_id": piu, "formato": "2D", "clase_precio": "regular",
                              "monto": "15.00", "piso": "7.50", "techo": "22.50"})  # fmt: skip
    assert (await ger.put(f"/admin/versiones-precios/{v['id']}", json=v)).status_code == 200
    r = await ger.post(
        f"/admin/versiones-precios/{v['id']}/publicacion",
        json={"vigente_desde": (await _ahora(sistema)).isoformat()},
    )
    assert r.status_code == 200, r.text  # sede nueva: sin precio anterior, no es cambio grande
    assert (await ope.post("/admin/funciones", json=funcion)).status_code == 201
