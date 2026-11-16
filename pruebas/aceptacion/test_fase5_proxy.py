"""Fase 5, T-039: `proxy` completo (E10 §8, E11 §2.2 y §8, E09 §13).

No mueve el reloj. Las rafagas del limite por origen van al final: consumen el cupo
de la IP de la PC de pruebas (10/s, rafaga 20), y antes de cada una se deja que la
cubeta se llene de nuevo (2 s reales).
"""

from __future__ import annotations

import ssl
import time
import uuid
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
import pytest

from kc import config, proxy
from kc.apoyo import Apoyo
from kc.flujos import LIMA, ahora_prueba
from kc.http import Usuario, codigo, describir, esperar_estado

pytestmark = pytest.mark.fase5

RELLENO_CUBETA_S = 2.5  # 20 fichas a 10/s


# --- CA-RNF-OPE-06-1 ---------------------------------------------------------------------------------
def test_CA_RNF_OPE_06_1_cartelera_en_micro_cache_la_segunda_no_llega_al_servidor(base: Apoyo) -> None:
    dia = (ahora_prueba(base).astimezone(LIMA) + timedelta(days=5)).date().isoformat()
    params = {"sede_id": base.sede_id("CUS"), "fecha": dia}
    with proxy.cliente() as c:
        r1 = c.get("/api/v1/cartelera", params=params)
        r2 = c.get("/api/v1/cartelera", params=params)
    for r in (r1, r2):
        esperar_estado(r, 200)
        assert proxy.normalizar(r.headers.get("cache-control", "")) == "public, max-age=30", r.headers
    assert proxy.estado_cache(r2), f"falta la cabecera de estado de cache del proxy (duda 61): {dict(r2.headers)}"
    assert proxy.es_acierto(r2), f"la segunda debe salir de la micro-cache: {proxy.estado_cache(r2)}"


def test_CA_RNF_OPE_06_1_assets_inmutables_y_yo_entradas_no_store(base: Apoyo) -> None:
    with proxy.cliente() as c:
        r = c.get(proxy.un_asset(c))
    esperar_estado(r, 200)
    cc = proxy.normalizar(r.headers.get("cache-control", ""))
    assert {"public", "max-age=31536000", "immutable"} <= {p.strip() for p in cc.split(",")}, cc

    u = base.cliente_nuevo("proxy-yo")
    r = u.get("/yo/entradas")
    esperar_estado(r, 200)
    assert "no-store" in r.headers.get("cache-control", ""), r.headers


def test_E11_8_index_sin_cache_y_estado_de_la_fila_1_s(base: Apoyo) -> None:
    with proxy.cliente() as c:
        assert "no-cache" in c.get("/").headers.get("cache-control", ""), "index.html: no-cache (E11 §8)"
        r = c.get("/api/v1/filas/general/estado")
    esperar_estado(r, 200)
    assert proxy.normalizar(r.headers.get("cache-control", "")) == "public, max-age=1", r.headers


def test_E11_2_2_el_proxy_comprime_el_texto(base: Apoyo) -> None:
    """Sin criterio CA propio: es parte de T-039 (E11 §2.2, gzip y brotli)."""
    with proxy.cliente() as c:
        ruta = proxy.un_asset(c)
        r = c.get(ruta, headers={"Accept-Encoding": "gzip, br"})
    esperar_estado(r, 200)
    assert r.headers.get("content-encoding") in ("gzip", "br"), f"{ruta}: {dict(r.headers)}"


# --- CA-RNF-SEG-03-1 -----------------------------------------------------------------------------
def test_CA_RNF_SEG_03_1_http_redirige_a_https(base: Apoyo) -> None:
    with httpx.Client(timeout=10, follow_redirects=False) as c:
        r = c.get(f"{proxy.HTTP_PLANO}/cartelera?x=1")
    assert r.status_code in (301, 308), describir(r)
    destino = urlsplit(r.headers["location"])
    assert destino.scheme == "https" and destino.path == "/cartelera" and destino.query == "x=1", r.headers["location"]
    # Y el destino responde: la redireccion debe llevar al puerto HTTPS del proxy.
    with httpx.Client(verify=config.verificar_tls(), timeout=10) as c:
        assert c.get(r.headers["location"]).status_code < 500


@pytest.mark.parametrize("version", [ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1_1], ids=["TLS1.0", "TLS1.1"])
def test_CA_RNF_SEG_03_1_tls_viejo_rechazado(base: Apoyo, version: ssl.TLSVersion) -> None:
    aceptada, detalle = proxy.probar_tls(version)
    if not aceptada and any(e in detalle for e in proxy.ERRORES_DEL_CLIENTE):
        pytest.skip(f"este cliente no puede ofrecer {version.name}: {detalle}")
    assert not aceptada, f"{version.name} aceptada ({detalle})"
    assert any(a in detalle for a in proxy.ALERTAS_DEL_SERVIDOR), f"rechazo inesperado: {detalle}"


def test_CA_RNF_SEG_03_1_tls_1_2_y_1_3_aceptados(base: Apoyo) -> None:
    for v in (ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3):
        aceptada, detalle = proxy.probar_tls(v)
        assert aceptada, f"{v.name}: {detalle}"


def test_CA_RNF_SEG_03_1_toda_respuesta_trae_las_cabeceras_de_E10_8(base: Apoyo) -> None:
    """HTML, archivos, la API (200, 404, 401, 422 y 403) y el SSE sin sesion. La
    redireccion de http:// no cuenta: HSTS no se envia por HTTP (RFC 6797 §7.2)."""
    faltan: dict[str, list[str]] = {}
    with proxy.cliente() as c:
        asset = proxy.un_asset(c)
        peticiones = {
            "GET /": c.get("/"),
            f"GET {asset}": c.get(asset),
            "GET /manifest.webmanifest": c.get("/manifest.webmanifest"),
            "GET /sw.js": c.get("/sw.js"),
            "GET /api/v1/salud/vivo": c.get("/api/v1/salud/vivo"),
            "GET /api/v1/sedes": c.get("/api/v1/sedes"),
            "GET /api/v1/funciones/<inexistente> (404)": c.get(f"/api/v1/funciones/{uuid.uuid4()}"),
            "GET /api/v1/yo (401)": c.get("/api/v1/yo"),
            "GET /api/v1/eventos sin sesion": c.get("/api/v1/eventos", params={"canal": f"funcion:{uuid.uuid4()}"}),
        }
    u = base.cliente_nuevo("proxy-cab")
    peticiones["POST /api/v1/apartados invalido (422)"] = u.post("/apartados", json={"x": 1})
    peticiones["POST sin CSRF (403)"] = u.post("/apartados", json={}, headers={"X-KC-CSRF": "otro"})
    for nombre, r in peticiones.items():
        problemas = proxy.problemas_de_cabeceras(r)
        if problemas:
            faltan[f"{nombre} -> {r.status_code}"] = problemas
    assert not faltan, "cabeceras de E10 §8 que faltan:\n" + "\n".join(f"  {k}: {v}" for k, v in faltan.items())


# --- CA-RNF-SEG-09-1: un correo (antifraude) --------------------------------------------------------
def test_CA_RNF_SEG_09_1_el_cuarto_codigo_en_10_min_da_LIMITE_DE_PETICIONES(base: Apoyo) -> None:
    correo = f"limite-{uuid.uuid4().hex[:8]}@prueba.kuntur"
    u = Usuario(etiqueta="codigos")
    estados = [u.post("/autenticacion/codigos", json={"correo": correo}) for _ in range(4)]
    assert [r.status_code for r in estados[:3]] == [202, 202, 202], [describir(r) for r in estados[:3]]
    cuarto = estados[3]
    assert cuarto.status_code == 429 and codigo(cuarto) == "LIMITE_DE_PETICIONES", describir(cuarto)
    assert proxy.retry_after(cuarto), f"429 sin Retry-After{describir(cuarto)}"


# --- CA-RNF-SEG-09-1: rafagas por origen (al final) ----------------------------------------------------
def test_E09_13_el_estado_de_la_fila_no_cuenta_para_el_limite_por_origen(base: Apoyo) -> None:
    time.sleep(RELLENO_CUBETA_S)  # tiempo real: cubeta del limite por origen
    rs, s = proxy.rafaga("/api/v1/filas/general/estado", 30)
    assert all(r.status_code == 200 for r in rs), f"{proxy.describir_rafaga(rs)} en {s:.2f} s"


def test_CA_RNF_SEG_09_1_30_peticiones_en_1_s_desde_un_origen_dan_429_desde_la_21(base: Apoyo) -> None:
    time.sleep(RELLENO_CUBETA_S)
    rs, s = proxy.rafaga("/api/v1/sedes", 30)
    resumen = f"{proxy.describir_rafaga(rs)} en {s:.2f} s"
    assert s <= 1.0, f"la rafaga debe caber en 1 s: {resumen}"
    assert not [r for r in rs[:20] if r.status_code == 429], f"las primeras 20 caben en la rafaga: {resumen}"
    primera = next((i + 1 for i, r in enumerate(rs) if r.status_code == 429), None)
    assert primera is not None, f"ningun 429: {resumen}"
    # Criterio: desde la 21. Se suma lo que la cubeta repone mientras dura la rafaga (10/s).
    assert primera <= 21 + int(10 * s), f"el primer 429 fue la peticion {primera}: {resumen}"
    for r in rs[primera - 1:]:
        if r.status_code == 429:
            assert proxy.retry_after(r), f"429 sin Retry-After: {dict(r.headers)}"
            assert codigo(r) == "LIMITE_DE_PETICIONES", f"429 sin el formato de E07 §2: {r.text[:200]}"
    assert not proxy.problemas_de_cabeceras(rs[primera - 1]), proxy.problemas_de_cabeceras(rs[primera - 1])
    time.sleep(RELLENO_CUBETA_S)
