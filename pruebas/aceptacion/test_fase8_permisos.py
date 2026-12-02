"""Fase 8, T-054: matriz de permisos (CA-RF-ADM-01-1, V01 §6) y CA-RNF-SEG-04-2.

La matriz se deriva sola de dos fuentes del diseño, sin escribir a mano lo esperado de cada ruta:

- `docs/api/openapi.json`: cada operación declara su acceso en `x-kc-acceso`
  (`publico`, `sesion`, `cliente`, `sesion_sin_mfa` o `permiso:<permiso>`; E10 §3 regla 4).
- E10 §4: qué roles tienen cada permiso y con qué alcance (`sede` o todas). Se copia abajo
  (`MATRIZ`); una prueba comprueba que todo permiso de `openapi.json` está en la tabla.

Cada operación se llama con 13 identidades: anónimo, un cliente y las 11 cuentas de personal de
V03 §3.5 (con el segundo factor ya verificado). Para que una petición **permitida** no cambie
nada, toda ruta que modifica recibe como cuerpo campos de tarjeta (`numero`, `cvv`): con
`extra = 'forbid'` (E10 §9) la única respuesta correcta es `VALIDACION`, que además es lo que
pide CA-RNF-SEG-04-2. Los identificadores de la ruta son UUID inventados (no existen).

Qué se exige (lo conservador cuando E10 no lo fija; dudas 102 y 103):

| Acceso | Anónimo | Cliente | Personal con el permiso | Personal sin el permiso |
|---|---|---|---|---|
| `publico` | no `401`/`403` | ídem | ídem | ídem |
| `sesion`, `sesion_sin_mfa` | `NO_AUTENTICADO` | no `401`, no `MFA_REQUERIDO` | ídem | ídem |
| `cliente` | `NO_AUTENTICADO` | no `401`/`403` | — | `SIN_PERMISO` |
| `permiso:P` | `NO_AUTENTICADO` | `SIN_PERMISO` | no `401`, no `MFA_REQUERIDO`, no `SIN_PERMISO`(*) | `SIN_PERMISO` |

(*) Un rol con alcance `sede` y un recurso inventado en la ruta puede recibir `SIN_PERMISO` o
`NO_ENCONTRADO` (no hay sede con qué comparar): se acepta. La sede propia y la ajena con
recursos reales están en `test_E10_4_sede_ajena_*`.

Este archivo cambia cosas del escenario (cierra sesiones a propósito al final): va solo y
reinicia al empezar, como todos.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import timedelta
from typing import Any

import httpx
import pytest

from kc import config
from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.flujos import LIMA, ahora_prueba
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado

pytestmark = [pytest.mark.fase8]

OPENAPI = json.loads((config.RAIZ_REPO / "docs" / "api" / "openapi.json").read_text(encoding="utf-8"))
METODOS = ("get", "post", "put", "patch", "delete")

# E10 §4: permiso -> {rol: alcance}. "sede" = solo recursos de su sede; "todas" = ✓.
MATRIZ: dict[str, dict[str, str]] = {
    "taquilla.vender": {"cajero": "sede"},
    "caja.operar": {"cajero": "sede"},
    "ingreso.validar": {"personal_ingreso": "sede", "supervisor_sede": "sede"},
    "aforo.ver": {"supervisor_sede": "sede", "operaciones": "sede", "gerencia_comercial": "todas"},
    "lectores.ver": {"supervisor_sede": "sede"},
    "catalogo.administrar": {"operaciones": "sede"},
    "sede.administrar": {"operaciones": "todas"},
    "pelicula.administrar": {"operaciones": "todas"},
    "funcion.cancelar": {"operaciones": "sede"},
    "asiento.bloquear": {"operaciones": "sede"},
    "pronostico.ver": {"operaciones": "sede", "gerencia_comercial": "todas"},
    "precio.administrar": {"gerencia_comercial": "todas"},
    "preventa.administrar": {"gerencia_comercial": "todas"},
    "parametro.administrar": {"gerencia_comercial": "todas"},
    "panel.ver": {"gerencia_comercial": "todas"},
    "cortesia.emitir": {"supervisor_sede": "sede", "gerencia_comercial": "todas"},
    "aprobacion.resolver": {"gerencia_comercial": "todas"},
    "reembolso.manual": {"finanzas": "todas"},
    "conciliacion.gestionar": {"finanzas": "todas"},
    "reporte.exportar": {"finanzas": "todas"},
    "reclamo.gestionar": {"supervisor_sede": "sede", "finanzas": "todas"},
    "auditoria.ver": {"gerencia_comercial": "todas", "finanzas": "todas", "admin_ti": "todas"},
    "antifraude.ver": {"finanzas": "todas", "admin_ti": "todas"},
    "personal.administrar": {"admin_ti": "todas"},
}

# V03 §3.5: correo -> rol
PERSONAL = {
    "cajero.lol@prueba.kuntur": "cajero",
    "cajero.cus@prueba.kuntur": "cajero",
    "ingreso.lol@prueba.kuntur": "personal_ingreso",
    "ingreso2.lol@prueba.kuntur": "personal_ingreso",
    "supervisor.lol@prueba.kuntur": "supervisor_sede",
    "supervisor.cus@prueba.kuntur": "supervisor_sede",
    "operaciones.lol@prueba.kuntur": "operaciones",
    "operaciones.cus@prueba.kuntur": "operaciones",
    "gerente1@prueba.kuntur": "gerencia_comercial",
    "finanzas@prueba.kuntur": "finanzas",
    "admin@prueba.kuntur": "admin_ti",
}

# Cuerpo de toda ruta que modifica: campos de tarjeta (CA-RNF-SEG-04-2). Con `extra='forbid'`
# no puede tener efecto; un rol autorizado solo puede recibir VALIDACION.
CUERPO_TARJETA = {"numero": "4111111111111111", "cvv": "123"}

# Operaciones que se prueban aparte porque su efecto es sobre la propia sesión.
CIERRAN_LA_SESION = {("DELETE", "/api/v1/autenticacion/sesiones/actual")}
# Los avisos de la pasarela se autentican con la firma del cuerpo crudo, antes de leer el JSON
# (E09 §5.5, trampa de T-024): con cualquier cuerpo sin firma la respuesta es 401.
WEBHOOK = "/api/v1/webhooks/pasarela/{pasarela}"


def _operaciones() -> list[tuple[str, str, dict[str, Any]]]:
    ops = []
    for ruta, metodos in OPENAPI["paths"].items():
        for m, op in metodos.items():
            if m in METODOS:
                ops.append((m.upper(), ruta, op))
    return ops


OPERACIONES = _operaciones()


def _id_op(o: tuple[str, str, dict[str, Any]]) -> str:
    return f"{o[0]} {o[1].removeprefix('/api/v1')}"


# --- armado de la petición --------------------------------------------------------------------
def _valor_param(nombre: str, esquema: dict[str, Any], ctx: dict[str, str]) -> str:
    fmt = esquema.get("format", "")
    if nombre == "sede_id":
        return ctx["sede_propia"]
    if nombre == "canal":
        return f"funcion:{uuid.uuid4()}"  # formato valido (E08 §3): el permiso se mira despues
    if nombre == "ambito":
        return "general"
    if nombre == "pasarela":
        return "simulada"
    if nombre == "tipo":
        return "ventas"
    if nombre == "codigo":
        return "adulto"
    if nombre == "clave":
        return "apartado_duracion_seg"
    if nombre == "numero":
        return "LR-2026-999999"
    if nombre.endswith("_id") or fmt == "uuid":
        return str(uuid.uuid4())
    if fmt == "date" or nombre in ("fecha", "desde", "hasta", "semana_inicio"):
        return ctx["hoy"]
    if nombre == "correo":
        return "nadie@prueba.kuntur"
    return "1"


def _peticion(metodo: str, ruta: str, op: dict[str, Any], ctx: dict[str, str]) -> tuple[str, dict[str, Any]]:
    camino = ruta.removeprefix("/api/v1")
    params: dict[str, str] = {}
    for p in op.get("parameters", []):
        esquema = p.get("schema", {})
        if p.get("in") == "path":
            camino = camino.replace("{" + p["name"] + "}", _valor_param(p["name"], esquema, ctx))
        elif p.get("in") == "query" and (p.get("required") or p["name"] == "sede_id"):
            params[p["name"]] = _valor_param(p["name"], esquema, ctx)
    kw: dict[str, Any] = {"params": params, "timeout": 15.0}
    if metodo != "GET":
        kw["json"] = CUERPO_TARJETA
        kw["headers"] = {"Idempotency-Key": str(uuid.uuid4())}
    return camino, kw


def _llamar(u: Usuario, metodo: str, camino: str, kw: dict[str, Any]) -> httpx.Response | None:
    """Pide y, si el límite de peticiones responde 429, espera `Retry-After` y repite (el límite
    no es lo que se prueba aquí). `None` = la respuesta no terminó en 15 s: un flujo SSE abierto."""
    for _ in range(4):
        try:
            r = u.pedir(metodo, camino, **kw)
        except httpx.ReadTimeout:
            return None
        if r.status_code != 429:
            return r
        time.sleep(float(r.headers.get("Retry-After", "1") or 1) + 0.2)
    return r


# --- identidades -----------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ctx(base: Apoyo) -> dict[str, Any]:
    hoy = ahora_prueba(base).astimezone(LIMA).date()
    return {"sede_lol": base.sede_id("LOL"), "sede_cus": base.sede_id("CUS"), "sede_propia": base.sede_id("LOL"),
            "hoy": hoy.isoformat(),
            "jueves": (hoy + timedelta(days=(3 - hoy.weekday()) % 7)).isoformat()}


@pytest.fixture(scope="module")
def identidades(base: Apoyo) -> dict[str, tuple[str, Usuario]]:
    """etiqueta -> (rol, Usuario). Todas comparten un origen simulado: el ritmo de `kc/http.py`
    las frena juntas por debajo del límite por origen (E11 §2.2)."""
    ids: dict[str, tuple[str, Usuario]] = {"anonimo": ("anonimo", Usuario(etiqueta="anonimo", origen="matriz"))}
    cli = base.cliente_nuevo("matriz")
    cli.origen = "matriz"
    ids["cliente"] = ("cliente", cli)
    for correo, rol in PERSONAL.items():
        u = base.personal(correo)
        u.origen = "matriz"
        ids[correo] = (rol, u)
    return ids


def test_E10_3_toda_ruta_declara_un_acceso_conocido() -> None:
    """E10 §3 regla 4 y V01 §6 ("ninguna ruta sin permiso declarado"): cada operación de
    `openapi.json` es pública, de sesión o declara un permiso de la tabla de E10 §4."""
    conocidos = {"publico", "sesion", "cliente", "sesion_sin_mfa"} | {f"permiso:{p}" for p in MATRIZ}
    malas = [(_id_op(o), o[2].get("x-kc-acceso")) for o in OPERACIONES if o[2].get("x-kc-acceso") not in conocidos]
    assert not malas, f"operaciones sin acceso declarado o con un permiso fuera de E10 §4: {malas}"
    assert len(OPERACIONES) >= 100, "openapi.json parece incompleto"


def _esperado(acceso: str, rol: str, metodo: str, ruta: str) -> tuple[str, set[str] | None]:
    """(clase, codigos). clase: 'codigo' (uno de `codigos`), 'no' (ninguno de `codigos`)."""
    if acceso == "publico":
        return "no", {"NO_AUTENTICADO", "SIN_PERMISO", "MFA_REQUERIDO"}
    if rol == "anonimo":
        return "codigo", {"NO_AUTENTICADO"}
    if acceso in ("sesion", "sesion_sin_mfa"):
        return "no", {"NO_AUTENTICADO", "MFA_REQUERIDO"}
    if acceso == "cliente":
        return ("no", {"NO_AUTENTICADO", "SIN_PERMISO", "MFA_REQUERIDO"}) if rol == "cliente" \
            else ("codigo", {"SIN_PERMISO"})
    permiso = acceso.removeprefix("permiso:")
    alcance = MATRIZ[permiso].get(rol)
    if alcance is None:
        return "codigo", {"SIN_PERMISO"}
    if alcance == "sede" and "{" in ruta:
        return "no", {"NO_AUTENTICADO", "MFA_REQUERIDO"}  # (*) del docstring
    return "no", {"NO_AUTENTICADO", "SIN_PERMISO", "MFA_REQUERIDO"}


@pytest.mark.lento
@pytest.mark.parametrize("op", [o for o in OPERACIONES if (o[0], o[1]) not in CIERRAN_LA_SESION], ids=_id_op)
def test_CA_RF_ADM_01_1_matriz_de_permisos(op: tuple[str, str, dict[str, Any]], ctx: dict[str, Any],
                                           identidades: dict[str, tuple[str, Usuario]]) -> None:
    metodo, ruta, definicion = op
    acceso = definicion["x-kc-acceso"]
    fallos: list[str] = []
    for etiqueta, (rol, u) in identidades.items():
        # Cada cuenta pide con `sede_id` de su propia sede: la ajena se prueba aparte.
        propia = ctx["sede_cus"] if etiqueta.endswith(".cus@prueba.kuntur") else ctx["sede_lol"]
        camino, kw = _peticion(metodo, ruta, definicion, {**ctx, "sede_propia": propia})
        r = _llamar(u, metodo, camino, kw)
        if r is None:  # flujo abierto (SSE): hubo acceso
            if acceso != "publico" and (rol == "anonimo" or _esperado(acceso, rol, metodo, ruta)[0] == "codigo"):
                fallos.append(f"{etiqueta} ({rol}): el flujo quedo abierto y se esperaba un rechazo")
            continue
        if r.status_code >= 500:
            fallos.append(f"{etiqueta} ({rol}): {r.status_code}{describir(r)}")
            continue
        clase, codigos = _esperado(acceso, rol, metodo, ruta)
        c = codigo(r)
        if clase == "codigo" and c not in codigos:
            fallos.append(f"{etiqueta} ({rol}): se esperaba {codigos} y llego {r.status_code} {c}{describir(r)}")
        elif clase == "no" and c in codigos:
            fallos.append(f"{etiqueta} ({rol}): no se esperaba {c}{describir(r)}")
        # Un rol autorizado (o cualquiera en una ruta pública) con el cuerpo de tarjeta solo puede
        # recibir VALIDACION (o 401 en el aviso de la pasarela) y nunca un 2xx: CA-RNF-SEG-04-2.
        # (Una ruta sin cuerpo en `openapi.json` lo ignora: no "acepta" los campos.)
        if metodo != "GET" and "requestBody" in definicion and clase == "no" and r.status_code < 400:
            fallos.append(f"{etiqueta} ({rol}): una ruta acepto campos de tarjeta{describir(r)}")
    assert not fallos, f"{metodo} {ruta} [{acceso}]:\n" + "\n".join(fallos[:6])


# --- CA-RNF-SEG-04-2 --------------------------------------------------------------------------
def _quien_puede(acceso: str, identidades: dict[str, tuple[str, Usuario]]) -> Usuario:
    if acceso == "publico":
        return identidades["anonimo"][1]
    if acceso in ("sesion", "cliente"):
        return identidades["cliente"][1]
    if acceso == "sesion_sin_mfa":
        return identidades["gerente1@prueba.kuntur"][1]
    permiso = acceso.removeprefix("permiso:")
    roles = MATRIZ[permiso]
    rol = next((r for r, a in roles.items() if a == "todas"), next(iter(roles)))
    return next(u for _, (rr, u) in identidades.items() if rr == rol)


@pytest.mark.parametrize("op", [o for o in OPERACIONES if o[0] != "GET" and "requestBody" in o[2]
                                and (o[0], o[1]) not in CIERRAN_LA_SESION], ids=_id_op)
def test_CA_RNF_SEG_04_2_ninguna_ruta_acepta_campos_de_tarjeta(op: tuple[str, str, dict[str, Any]], ctx: dict[str, Any],
                                                             identidades: dict[str, tuple[str, Usuario]]) -> None:
    metodo, ruta, definicion = op
    u = _quien_puede(definicion["x-kc-acceso"], identidades)
    camino, kw = _peticion(metodo, ruta, definicion, ctx)
    r = _llamar(u, metodo, camino, kw)
    assert r is not None
    if ruta == WEBHOOK:
        assert r.status_code == 401, f"aviso sin firma{describir(r)}"
        return
    esperar_error(r, "VALIDACION")


# --- sede propia y sede ajena (E10 §3 regla 2, CB-72) ---------------------------------------------
@pytest.fixture(scope="module")
def recursos(base: Apoyo) -> dict[str, Any]:
    fn_lol = base.funcion_id("fn_normal")
    fn_cus = base.funcion_id("fn_cusco")
    mapa_cus = esperar_estado(base.personal("operaciones.cus@prueba.kuntur").get(f"/funciones/{fn_cus}/mapa"), 200)
    asientos_cus = [a for a in mapa_cus.get("asientos", []) if a.get("estado") == "libre"]
    return {"fn_lol": fn_lol, "fn_cus": fn_cus, "asiento_cus": (asientos_cus[0].get("asiento_id") or asientos_cus[0]["id"]) if asientos_cus else None}


SEDE_AJENA = [
    # (correo LOL, metodo, ruta con {sede}/{fn}/{asiento}, cuerpo)
    ("supervisor.lol@prueba.kuntur", "GET", "/sedes/{sede}/aforo", None),
    ("supervisor.lol@prueba.kuntur", "GET", "/sedes/{sede}/lectores", None),
    ("operaciones.lol@prueba.kuntur", "GET", "/sedes/{sede}/aforo", None),
    ("operaciones.lol@prueba.kuntur", "POST", "/admin/funciones/{fn}/cancelacion",
     {"motivo": "Prueba de alcance por sede: no debe tener efecto"}),
    ("operaciones.lol@prueba.kuntur", "POST", "/admin/funciones/{fn}/bloqueos",
     {"asiento_ids": ["{asiento}"], "motivo": "Prueba de alcance por sede"}),
    ("operaciones.lol@prueba.kuntur", "PATCH", "/admin/funciones/{fn}", {"idioma": "subtitulada"}),
]


@pytest.mark.parametrize("correo,metodo,ruta,cuerpo", SEDE_AJENA, ids=[f"{c.split('@')[0]} {m} {r}" for c, m, r, _ in SEDE_AJENA])
def test_E10_4_sede_ajena_responde_SIN_PERMISO_y_no_cambia_nada(base: Apoyo, ctx: dict[str, Any], recursos: dict[str, Any],
                                                               correo: str, metodo: str, ruta: str, cuerpo: Any) -> None:
    u = base.personal(correo)
    camino = ruta.format(sede=ctx["sede_cus"], fn=recursos["fn_cus"], asiento="")
    if cuerpo is not None:
        cuerpo = json.loads(json.dumps(cuerpo).replace("{asiento}", str(recursos["asiento_cus"])))
    r = u.pedir(metodo, camino, json=cuerpo) if cuerpo is not None else u.pedir(metodo, camino)
    esperar_error(r, "SIN_PERMISO")
    estado = esperar_estado(Usuario().get(f"/funciones/{recursos['fn_cus']}"), 200)
    assert estado.get("estado") == "en_venta", f"fn_cusco cambio tras un rechazo: {estado}"


@pytest.mark.parametrize("correo,ruta", [
    ("supervisor.lol@prueba.kuntur", "/sedes/{sede}/aforo"),
    ("supervisor.lol@prueba.kuntur", "/sedes/{sede}/lectores"),
    ("operaciones.lol@prueba.kuntur", "/sedes/{sede}/aforo"),
    ("gerente1@prueba.kuntur", "/sedes/{sede}/aforo"),
])
def test_E10_4_sede_propia_si_responde(base: Apoyo, ctx: dict[str, Any], correo: str, ruta: str) -> None:
    esperar_estado(base.personal(correo).get(ruta.format(sede=ctx["sede_lol"])), 200)


def test_E10_4_gerencia_ve_el_aforo_de_todas_las_sedes(base: Apoyo, ctx: dict[str, Any]) -> None:
    esperar_estado(base.personal("gerente1@prueba.kuntur").get(f"/sedes/{ctx['sede_cus']}/aforo"), 200)


def test_E10_4_pronostico_de_otra_sede_para_operaciones(base: Apoyo, ctx: dict[str, Any]) -> None:
    u = base.personal("operaciones.lol@prueba.kuntur")
    r = u.get("/admin/pronosticos/funciones", params={"semana_inicio": ctx["jueves"], "sede_id": ctx["sede_cus"]})
    esperar_error(r, "SIN_PERMISO")


# --- V01 §6 "Segundo factor" ----------------------------------------------------------------------
@pytest.mark.lento
def test_V01_6_personal_sin_totp_recibe_MFA_REQUERIDO_en_toda_ruta_protegida(base: Apoyo, ctx: dict[str, Any]) -> None:
    """Personal con contraseña correcta y sin TOTP. Se usa `gerente1` (el rol con más permisos).
    En las rutas de un permiso que su rol no tiene se acepta también `SIN_PERMISO`: E10 §3
    comprueba el permiso (paso 1) antes que el segundo factor (paso 3), y V01 §6 dice
    "cualquier ruta protegida" (duda 104)."""
    from kc.flujos import ingresar_personal_sin_mfa

    u, cuerpo = ingresar_personal_sin_mfa("gerente1@prueba.kuntur")
    assert cuerpo.get("mfa") == "verificar", cuerpo
    u.origen = "matriz"
    fallos = []
    for metodo, ruta, op in OPERACIONES:
        acceso = op["x-kc-acceso"]
        if acceso in ("publico", "sesion_sin_mfa") or (metodo, ruta) in CIERRAN_LA_SESION:
            continue
        camino, kw = _peticion(metodo, ruta, op, ctx)
        r = _llamar(u, metodo, camino, kw)
        if r is None:
            fallos.append(f"{metodo} {ruta}: el flujo quedo abierto sin segundo factor")
            continue
        permitido = acceso.startswith("permiso:") and "gerencia_comercial" in MATRIZ[acceso.removeprefix("permiso:")]
        aceptados = {"MFA_REQUERIDO"} if (permitido or acceso == "sesion") else {"MFA_REQUERIDO", "SIN_PERMISO"}
        if codigo(r) not in aceptados:
            fallos.append(f"{metodo} {ruta} [{acceso}]: {r.status_code} {codigo(r)}")
    assert not fallos, "sin segundo factor:\n" + "\n".join(fallos[:30])


# --- V01 §6 "Recursos ajenos" ---------------------------------------------------------------------
def test_V01_6_recursos_de_otro_cliente_responden_404(base: Apoyo) -> None:
    """Cliente A pide compras, entradas, apartados, ofertas y comprobantes de B → 404 en todos."""
    from kc.compras import completada
    from kc.reventa import publicar_ok

    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, cantidad=2, prefijo="ajeno")
    compra = completada(base, b, fid, ["E-1", "E-2"], None, "yape")
    entrada = compra["entradas"][0]
    from kc.asientos import apartar_ok, ids

    (b2,) = con_pase(base, fid, prefijo="ajeno-ap")
    apartado = apartar_ok(b2, fid, ids(fn, ["F-1", "F-2"]))
    comprobantes = esperar_estado(b.get(f"/compras/{compra['id']}/comprobantes"), 200)
    lista = comprobantes.get("items", comprobantes) if isinstance(comprobantes, dict) else comprobantes
    rutas = [
        f"/compras/{compra['id']}",
        f"/compras/{compra['id']}/comprobantes",
        f"/entradas/{entrada['id']}",
        f"/apartados/{apartado['id']}",
    ]
    if lista:
        rutas += [f"/comprobantes/{lista[0]['id']}", f"/comprobantes/{lista[0]['id']}/pdf"]
    fallos = [f"{ruta}: {a.get(ruta).status_code}" for ruta in rutas if a.get(ruta).status_code != 404]
    try:
        oferta = publicar_ok(b, entrada["id"], str(entrada.get("precio")))
    except Exception:  # noqa: BLE001 - la reventa puede no admitir esta entrada; se prueba lo demas
        oferta = None
    if oferta:
        r = a.delete(f"/reventas/{oferta['id']}")
        if r.status_code != 404:
            fallos.append(f"DELETE /reventas/{{oferta de B}}: {r.status_code}")
    assert not fallos, "recursos de otro cliente visibles:\n" + "\n".join(fallos)


# --- V01 §6 "Manipulación de precio y estado" ------------------------------------------------------
def test_V01_6_precio_estado_y_cuenta_en_el_cuerpo_dan_VALIDACION(base: Apoyo) -> None:
    from kc.asientos import apartar_ok, ids
    from kc.compras import cuerpo_compra

    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="manip")
    ajena = str(uuid.uuid4())
    for extra in ({"precio": "1.00"}, {"estado": "vendido"}, {"cuenta_id": ajena}):
        esperar_error(u.post("/apartados", json={"funcion_id": fid, "asiento_ids": ids(fn, ["G-1"]), **extra}), "VALIDACION")
    ap = apartar_ok(u, fid, ids(fn, ["G-1", "G-2"]))
    c = cuerpo_compra(ap)
    for extra in ({"total": "1.00"}, {"estado": "completada"}, {"cuenta_id": ajena}, {"precio": "1.00"}):
        esperar_error(u.post("/compras", json={**c, **extra}), "VALIDACION")
    item_con_precio = {**c, "items": [{**c["items"][0], "precio": "1.00"}, c["items"][1]]}
    esperar_error(u.post("/compras", json=item_con_precio), "VALIDACION")
    compra = esperar_estado(u.post("/compras", json=c), 201)
    compra_id = compra.get("compra", compra)["id"]
    for extra in ({"estado": "aprobado"}, {"monto": "1.00"}, {"resultado": "aprobado"}):
        r = u.post(f"/compras/{compra_id}/pagos", json={"medio": "yape", "token": "tok_x", **extra},
                   headers={"Idempotency-Key": str(uuid.uuid4())})
        esperar_error(r, "VALIDACION")
    for extra in ({"rol": "admin_ti"}, {"estado": "activa"}, {"cuenta_id": ajena}):
        esperar_error(u.patch("/yo", json=extra), "VALIDACION")


# --- al final: cerrar la sesión (la única operación que se prueba aparte) ---------------------------
def test_CA_RF_ADM_01_1_cerrar_la_sesion_actual(base: Apoyo) -> None:
    esperar_error(Usuario().delete("/autenticacion/sesiones/actual"), "NO_AUTENTICADO")
    u = base.cliente_nuevo("matriz-salir")
    esperar_estado(u.delete("/autenticacion/sesiones/actual"), 200, 204)
    esperar_error(u.get("/yo"), "NO_AUTENTICADO")
