"""Fase 8, T-054: seguridad (V01 §6; V02 §9; E10 §6, §7.3, §8, §10).

Ya estaban escritos en fases anteriores y no se repiten aquí: CA-RNF-SEG-03-1 (http → https,
TLS 1.0/1.1, cabeceras; `test_fase5_proxy.py`), CA-RNF-SEG-03-2 (CSP en el navegador;
`e2e/fase3-compra.spec.ts`), CA-RNF-SEG-09-1 y 09-2 (`test_fase5_proxy.py`,
`test_fase6_antifraude.py`), QR falsificado (`test_fase3_compras.py`, `test_fase4_ingreso.py`),
avisos (`test_fase3_avisos.py`), CSRF (`test_fase1_cuentas_cliente.py`), auditoría
(`test_fase7_auditoria.py`) y la API de pruebas en `demo` (`test_fase0_plataforma.py`).
La matriz de permisos y CA-RNF-SEG-04-2 están en `test_fase8_permisos.py`.

Aquí: cifrados débiles (resto de SEG-03-1), SEG-04-1, SEG-05-1, SEG-06-1 y SEG-08-1.
"""

from __future__ import annotations

import base64
import random
import re
import shutil
import socket
import ssl
import subprocess
import uuid
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
import pytest

from kc import config
from kc import privacidad as pv
from kc import reclamos as rc
from kc.apoyo import Apoyo
from kc.asientos import ambito, apartar_ok, con_pase, ids
from kc.compras import crear_ok, esperar_estado_compra, obtener
from kc.flujos import pedir_codigo, registrar_cliente
from kc.http import Usuario, esperar_estado
from kc.simulador import TARJETA_APROBADA, YAPE_APROBADO
from kc.sql import filas, literal

pytestmark = [pytest.mark.fase8]


@pytest.fixture(scope="module")
def inicio(base: Apoyo) -> str:
    """Hora real (UTC) de inicio del archivo: los registros se leen desde aquí."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _anfitrion() -> tuple[str, int]:
    u = urlparse(config.BASE)
    return u.hostname or "localhost", u.port or 443


# --- CA-RNF-SEG-03-1: sin cifrados débiles (V01 §6 "TLS") ------------------------------------------
# OpenSSL 4 ya no trae RC4, 3DES, NULL ni EXPORT: no se pueden ofrecer. Se prueba lo que sí se
# puede ofrecer y no es "moderno" (E10 §8): intercambio RSA sin secreto hacia adelante y CBC con
# SHA-1. Qué cuenta como débil no está fijado (duda 105).
CIFRADOS_DEBILES = {
    "RSA sin secreto hacia adelante (kRSA)": "kRSA:@SECLEVEL=0",
    "CBC con SHA-1": "ECDHE+AES+SHA1:DHE+AES+SHA1:@SECLEVEL=0",
}


@pytest.mark.parametrize("nombre,cifrados", list(CIFRADOS_DEBILES.items()), ids=list(CIFRADOS_DEBILES))
def test_CA_RNF_SEG_03_1_cifrados_debiles_rechazados(base: Apoyo, nombre: str, cifrados: str) -> None:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    try:
        ctx.set_ciphers(cifrados)
    except ssl.SSLError:
        pytest.skip(f"el OpenSSL local no puede ofrecer {nombre}")
    host, puerto = _anfitrion()
    with socket.create_connection((host, puerto), timeout=10) as s:
        try:
            with ctx.wrap_socket(s, server_hostname=host) as t:
                elegido = t.cipher()
        except (ssl.SSLError, ConnectionResetError):
            return  # rechazado: correcto
    pytest.fail(f"el proxy acepto {nombre}: {elegido}")


# --- CA-RNF-SEG-04-1: nada de la tarjeta ni de Yape en tablas, registros ni correos ---------------
def _volcado_base() -> str:
    """Toda la base como texto (`pg_dump --data-only`, solo lectura), como el SQL de V03 §1."""
    r = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "pg_dump", "-U", "kuntur", "-d", "kuntur", "--data-only",
         "--exclude-table-data=historial_*"],
        cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=300,
    )
    assert r.returncode == 0, r.stderr[:500]
    return r.stdout


def _tokenizar(medio: str, datos: dict[str, str]) -> str:
    clave = config.variable("KC_PASARELA_CLAVE_PUBLICA")
    r = httpx.post(f"{config.SIMULADOR}/pasarela/v1/tokens", json={"medio": medio, **datos},
                   headers={"Authorization": f"Bearer {clave}"}, timeout=30)
    return str(esperar_estado(r, 201)["token"])


def _pagar_con(u: Usuario, compra_id: str, medio: str, token: str) -> None:
    r = u.post(f"/compras/{compra_id}/pagos", json={"medio": medio, "token": token},
               headers={"Idempotency-Key": str(uuid.uuid4())})
    esperar_estado(r, 200, 201, 202)


def _correos_que_contienen(valor: str) -> list[str]:
    r = httpx.get(f"{config.MAILPIT}/api/v1/search", params={"query": valor}, timeout=30)
    if r.status_code != 200:
        return []
    return [m.get("Subject", "") for m in r.json().get("messages", [])]


@pytest.fixture(scope="module")
def pagos_reconocibles(base: Apoyo, inicio: str) -> dict[str, str]:
    """Una compra con tarjeta y otra con Yape, con valores fáciles de buscar.
    La tarjeta debe ser la aprobada de E08 §5.1; el CVV, el vencimiento, el titular y el
    celular se eligen para que no aparezcan por casualidad."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    a, b = con_pase(base, fid, cantidad=2, prefijo="seg04")
    valores = {
        "numero de tarjeta": TARJETA_APROBADA,
        "cvv": f"{random.randint(100, 999)}",
        "titular": f"TITULAR SEGURIDAD {uuid.uuid4().hex[:6].upper()}",
        "celular de yape": f"9{random.randint(10000000, 99999999)}",
        "codigo de yape": YAPE_APROBADO,
    }
    ct = crear_ok(a, apartar_ok(a, fid, ids(fn, ["E-1", "E-2"])))
    tok = _tokenizar("tarjeta", {"numero": valores["numero de tarjeta"], "vencimiento": "11/31",
                                 "cvv": valores["cvv"], "titular": valores["titular"]})
    _pagar_con(a, ct["id"], "tarjeta", tok)
    cy = crear_ok(b, apartar_ok(b, fid, ids(fn, ["F-1", "F-2"])))
    tok = _tokenizar("yape", {"celular": valores["celular de yape"], "codigo": valores["codigo de yape"]})
    _pagar_con(b, cy["id"], "yape", tok)
    for u, c in ((a, ct), (b, cy)):
        esperar_estado_compra(base, u, c["id"], ("completada",), maximo_s=30)
    base.trabajo("despachar_outbox")
    return valores


def _aparece(texto: str, nombre: str, valor: str) -> bool:
    if nombre in ("cvv", "codigo de yape"):
        # Números cortos: solo junto a la palabra que los nombra o como valor JSON exacto.
        patron = rf"(cvv|codigo|c[oó]digo|otp)[\"'=: ]{{1,4}}{re.escape(valor)}(?!\d)"
        return re.search(patron, texto, re.IGNORECASE) is not None
    return valor.lower() in texto.lower()


def test_CA_RNF_SEG_04_1_ninguna_tabla_tiene_datos_de_pago(pagos_reconocibles: dict[str, str]) -> None:
    volcado = _volcado_base()
    hallados = [n for n, v in pagos_reconocibles.items() if _aparece(volcado, n, v)]
    assert not hallados, f"la base guarda datos de pago: {hallados}"
    columnas = filas("SELECT table_name || '.' || column_name FROM information_schema.columns "
                     "WHERE table_schema = 'public' AND column_name ~* '(cvv|pan|numero_tarjeta|tarjeta_numero|celular_yape)'")
    assert not columnas, f"columnas que parecen datos de tarjeta: {columnas}"


def test_CA_RNF_SEG_04_1_ningun_registro_tiene_datos_de_pago(pagos_reconocibles: dict[str, str], inicio: str) -> None:
    """Registros del sistema (`api`, `worker`, `proxy`, `db`). El `simulador` es la pasarela: es
    quien recibe la tarjeta y no forma parte del sistema (duda 106)."""
    registros = pv.registros_desde(inicio)
    hallados = [f"[{s}] {n}" for s, texto in registros.items() for n, v in pagos_reconocibles.items()
                if _aparece("\n".join(l for l in texto.splitlines() if "/api/prueba/" not in l), n, v)]
    assert not hallados, "datos de pago en los registros: " + ", ".join(hallados)


def test_CA_RNF_SEG_04_1_ningun_correo_tiene_datos_de_pago(pagos_reconocibles: dict[str, str]) -> None:
    hallados = {n: _correos_que_contienen(v) for n, v in pagos_reconocibles.items()
                if n not in ("cvv", "codigo de yape")}
    hallados = {n: s for n, s in hallados.items() if s}
    assert not hallados, f"correos con datos de pago: {hallados}"


# --- CA-RNF-SEG-05-1: datos sensibles cifrados en reposo ------------------------------------------
def _contiene_en_claro(tabla: str, columna: str, donde: str, valor: str) -> bool:
    f = filas(f"SELECT (position(convert_to({literal(valor)}, 'UTF8') IN {columna}) > 0)::text "
              f"FROM {tabla} WHERE {donde}")
    return any(x[0] == "true" for x in f)


def test_CA_RNF_SEG_05_1_dni_y_telefono_cifrados_y_distintos_para_el_mismo_valor(base: Apoyo) -> None:
    dni = f"4{random.randint(1000000, 9999999)}"
    telefono = f"9{random.randint(10000000, 99999999)}"
    persona = {**rc.datos_reconocibles(), "doc_numero": dni, "telefono": telefono}
    publico = Usuario()
    sede = base.sede_id("LOL")
    r1 = rc.presentar_ok(publico, rc.cuerpo(sede, persona))
    r2 = rc.presentar_ok(publico, rc.cuerpo(sede, {**persona, "correo": f"otra-{uuid.uuid4().hex[:6]}@prueba.kuntur"}))
    numeros = f"numero IN ({literal(r1['numero'])}, {literal(r2['numero'])})"
    for columna, valor in (("doc_cifrado", dni), ("telefono_cifrado", telefono), ("domicilio_cifrado", persona["domicilio"])):
        assert not _contiene_en_claro("reclamo", columna, numeros, valor), f"reclamo.{columna} guarda el valor en claro"
    cifrados = filas(f"SELECT encode(doc_cifrado, 'hex'), encode(telefono_cifrado, 'hex') FROM reclamo WHERE {numeros}")
    assert len(cifrados) == 2, cifrados
    assert cifrados[0][0] != cifrados[1][0], "el mismo DNI cifrado dos veces da lo mismo (falta el nonce aleatorio)"
    assert cifrados[0][1] != cifrados[1][1], "el mismo telefono cifrado dos veces da lo mismo"

    # La cuenta (telefono, E07 §3) y la compra (DNI de la boleta, E07 §6).
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="seg05")
    esperar_estado(u.patch("/yo", json={"telefono": telefono}), 200)
    cuenta = u.datos.get("cuenta_id")
    assert not _contiene_en_claro("cuenta", "telefono_cifrado", f"id = {literal(str(cuenta))}", telefono)
    c = crear_ok(u, apartar_ok(u, fid, ids(fn, ["H-1", "H-2"])), comprobante={"tipo": "boleta", "dni": dni})
    assert not _contiene_en_claro("compra", "receptor_doc_cifrado", f"id = {literal(c['id'])}", dni)
    claro = filas("SELECT table_name || '.' || column_name FROM information_schema.columns "
                  "WHERE table_schema = 'public' AND column_name ~ '^(dni|telefono|ruc|doc_numero|documento)$'")
    assert not claro, f"columnas de datos sensibles sin cifrar: {claro}"


# --- CA-RNF-SEG-06-1: secretos ---------------------------------------------------------------------
@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks no esta instalado (pacman -S gitleaks)")
def test_CA_RNF_SEG_06_1_gitleaks_sin_hallazgos_en_todo_el_historial() -> None:
    r = subprocess.run(["gitleaks", "git", "--no-banner", "--redact", "--exit-code", "1", str(config.RAIZ_REPO)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, f"gitleaks encontro secretos:\n{r.stdout[-3000:]}{r.stderr[-1000:]}"


def _arranca_sin(variable: str, valor: str) -> subprocess.CompletedProcess[str]:
    """Arranca una copia de `api-1` aparte (sin dependencias ni puertos) con `variable=valor`.
    Si arranca, `timeout` la corta a los 40 s y el código de salida es 124."""
    return subprocess.run(
        ["timeout", "40", "docker", "compose", "run", "--rm", "--no-deps", "-T", "-e", f"{variable}={valor}", "api-1"],
        cwd=config.RAIZ_REPO, capture_output=True, text=True, timeout=120,
    )


@pytest.mark.lento
@pytest.mark.parametrize("valor", ["", base64.b64encode(b"0123456789abcdef").decode()], ids=["vacia", "16-bytes"])
def test_CA_RNF_SEG_06_1_el_servidor_no_arranca_sin_KC_CLAVE_DATOS(valor: str) -> None:
    """E10 §10: "El arranque falla si falta una llave o si tiene menos de 32 bytes". Se toma
    "no arranca" como "la aplicacion nunca completa el arranque": el proceso termina con error,
    o sigue vivo sin llegar a `Application startup complete` (uvicorn puede quedar reintentando;
    duda 113). La llave corta va en base64 valido para probar el largo y no el formato."""
    r = _arranca_sin("KC_CLAVE_DATOS", valor)
    salida = r.stdout + r.stderr
    assert r.returncode != 0, f"el servidor salio bien con KC_CLAVE_DATOS={valor!r}"
    assert "Application startup complete" not in salida, (
        f"el servidor arranco con KC_CLAVE_DATOS={valor!r}:\n{salida[-1500:]}")
    assert re.search(r"clave_datos|KC_CLAVE_DATOS", salida, re.IGNORECASE), \
        f"el error de arranque no nombra la llave:\n{salida[-800:]}"


# --- CA-RNF-SEG-08-1: recorrido completo, registros sin datos personales ni secretos --------------
def test_CA_RNF_SEG_08_1_registros_de_api_worker_proxy_y_simulador_limpios(base: Apoyo, inicio: str) -> None:
    """Recorrido completo con correo, nombre, DNI y teléfono reconocibles: registro con código,
    datos de la cuenta, compra con boleta con DNI, entradas con `token_qr`, comprobante,
    reclamo. Ningún registro de `api`, `worker`, `proxy` ni `simulador` contiene esos valores,
    cookies de sesión, `token_qr` ni códigos de acceso (V02 §9)."""
    h = uuid.uuid4().hex[:8]
    correo = f"seg08-{h}@prueba.kuntur"
    nombre = f"Eufemia Ttito Cahuana {h}"
    dni = f"4{random.randint(1000000, 9999999)}"
    telefono = f"9{random.randint(10000000, 99999999)}"
    u = registrar_cliente(base, correo)
    # Un codigo de acceso real enviado a ese correo (el del registro ya se consumio).
    codigo_acceso = pedir_codigo(base, Usuario(), correo)
    esperar_estado(u.patch("/yo", json={"nombre": nombre, "telefono": telefono}), 200)
    u.datos["cuenta_id"] = str(u.datos["cuenta"]["id"])
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    base.pases(ambito(fid), [u.datos["cuenta_id"]])
    c = crear_ok(u, apartar_ok(u, fid, ids(fn, ["I-1", "I-2"])), comprobante={"tipo": "boleta", "dni": dni})
    _pagar_con(u, c["id"], "yape", _tokenizar("yape", {"celular": telefono, "codigo": YAPE_APROBADO}))
    compra = esperar_estado_compra(base, u, c["id"], ("completada",), maximo_s=30)
    tokens = [e.get("token_qr") for e in obtener(u, compra["id"]).get("entradas", []) if e.get("token_qr")]
    esperar_estado(u.get("/yo/entradas"), 200)
    esperar_estado(u.get(f"/compras/{c['id']}/comprobantes"), 200)
    rec = rc.presentar_ok(u, rc.cuerpo(base.sede_id("LOL"), {
        "nombre": nombre, "doc_numero": dni, "telefono": telefono, "correo": correo,
        "domicilio": f"Av. Seguridad {h}"}))
    for trabajo in ("despachar_outbox", "emitir_comprobantes", "enviar_correos"):
        base.trabajo(trabajo)
    valores = {"correo": correo, "nombre": nombre, "dni": dni, "telefono": telefono,
               "codigo de acceso": codigo_acceso, "cookie de sesion": u.cookies.get("kc_sesion", ""),
               "codigo de seguimiento": rec.get("codigo_seguimiento", "")}
    for i, t in enumerate(tokens):
        valores[f"token_qr {i}"] = t
    valores = {k: v for k, v in valores.items() if v and len(v) >= 6}
    assert {"correo", "dni", "telefono", "cookie de sesion"} <= set(valores), valores.keys()
    assert tokens, "la compra completada no trajo token_qr"
    registros = pv.registros_desde(inicio, ("api-1", "api-2", "worker", "proxy", "simulador"))
    hallados = pv.apariciones(registros, valores)
    assert not hallados, "datos personales o secretos en los registros:\n" + "\n".join(hallados[:20])

