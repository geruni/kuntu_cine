"""Fase 0 de G01: salud (T-001, T-002) y API de apoyo a pruebas (T-007, V03 §2).

T-007 no cita criterios CA: su "hecho cuando" es "las rutas responden segun
V03 §2; con KC_ENTORNO=demo responden 404" (CS-35, V01 §6).
"""

from __future__ import annotations

import os

import httpx
import pytest

from kc import config
from kc.apoyo import Apoyo
from kc.flujos import fecha
from kc.http import Usuario, esperar_estado

pytestmark = pytest.mark.fase0


def test_T001_salud_vivo_responde_ok(publico: Usuario) -> None:
    cuerpo = esperar_estado(publico.get("/salud/vivo"), 200)
    assert cuerpo == {"estado": "ok"}


def test_T002_salud_listo_responde_200_con_bd_y_redis(publico: Usuario) -> None:
    # E07 §15: 200 si PostgreSQL y Redis responden.
    esperar_estado(publico.get("/salud/listo"), 200)


def test_E07_1_toda_respuesta_lleva_traza_id(publico: Usuario) -> None:
    r = publico.get("/salud/vivo")
    assert r.headers.get("X-Traza-Id"), "E07 §1: toda respuesta lleva X-Traza-Id"


def test_E07_2_ruta_inexistente_responde_problem_json_con_codigo(publico: Usuario) -> None:
    r = publico.get("/ruta-que-no-existe-en-kuntur")
    assert r.status_code == 404
    assert r.headers.get("content-type", "").startswith("application/problem+json")
    assert r.json().get("codigo") == "NO_ENCONTRADO"


# --- T-007: API de apoyo a pruebas ---------------------------------------------
def test_T007_reinicio_devuelve_escenario_y_generado_en(apoyo: Apoyo) -> None:
    cuerpo = apoyo.reinicio("vacio")
    assert cuerpo["escenario"] == "vacio"
    fecha(cuerpo["generado_en"])


def test_T007_reinicio_pone_el_reloj_en_desfase_cero(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    apoyo.avanzar(3600)
    assert apoyo.reloj()["desfase_seg"] >= 3600
    apoyo.reinicio("vacio")
    assert apoyo.reloj()["desfase_seg"] == 0


def test_T007_reloj_avanza_y_fija_desfase(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    antes = apoyo.reloj()
    assert antes["desfase_seg"] == 0
    apoyo.avanzar(600)
    despues = apoyo.reloj()
    assert despues["desfase_seg"] == 600
    salto = (fecha(despues["ahora"]) - fecha(antes["ahora"])).total_seconds()
    assert 600 <= salto < 660, f"el reloj no avanzo 600 s: {antes} -> {despues}"
    r = apoyo.http.post("/reloj", json={"desfase_seg": 900})
    esperar_estado(r, 200)
    assert apoyo.reloj()["desfase_seg"] == 900


def test_T007_reloj_no_retrocede_dentro_de_un_reinicio(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    apoyo.avanzar(1200)
    r = apoyo.http.post("/reloj", json={"desfase_seg": 60})
    assert r.status_code >= 400, "V03 §2: el reloj solo avanza dentro de un mismo reinicio"
    assert apoyo.reloj()["desfase_seg"] == 1200


def test_T007_sin_clave_de_prueba_no_hay_acceso(apoyo: Apoyo) -> None:
    sin_clave = httpx.Client(base_url=config.PRUEBA, verify=config.verificar_tls())
    try:
        r = sin_clave.get("/reloj")
        assert r.status_code in (401, 403, 404), f"sin X-KC-Clave-Prueba respondio {r.status_code}"
        r = sin_clave.get("/reloj", headers={"X-KC-Clave-Prueba": "clave-equivocada"})
        assert r.status_code in (401, 403, 404), f"con clave equivocada respondio {r.status_code}"
    finally:
        sin_clave.close()


def test_T007_semilla_base_trae_los_alias(apoyo: Apoyo) -> None:
    apoyo.reinicio("base")
    semilla = apoyo.semilla()
    for clave in ("sedes", "salas", "peliculas", "funciones", "cuentas", "version_precios_id"):
        assert clave in semilla, f"GET /semilla sin '{clave}' (V03 §3.6)"
    for alias in (
        "fn_normal", "fn_segunda", "fn_3d", "fn_prime", "fn_lunes", "fn_sabado_noche",
        "fn_cusco", "fn_pronto", "fn_ingreso", "fn_m18", "fn_empezada", "fn_tardia",
        "fn_programada", "fn_preventa_futura", "fn_preventa",
    ):
        assert apoyo.funcion_id(alias)
    for alias in ("andes", "kuntur", "noche", "quipu", "selva", "robotito", "casona", "titicaca"):
        assert apoyo.pelicula_id(alias)


def test_T007_sesiones_crea_cuentas_y_devuelve_sesion_usable(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    usuarios = apoyo.sesiones(cantidad=3, prefijo="t007")
    assert len(usuarios) == 3
    for u in usuarios:
        cuerpo = esperar_estado(u.get("/yo"), 200)
        cuenta = cuerpo.get("cuenta", cuerpo)
        assert cuenta["tipo"] == "cliente"
        assert cuenta["id"] == u.datos["cuenta_id"]


def test_T007_sesiones_personal_tiene_mfa_verificado(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    admin = apoyo.personal("admin@prueba.kuntur")
    assert admin.datos["rol"] == "admin_ti"
    # Con segundo factor ya verificado, una ruta de su permiso no responde MFA_REQUERIDO.
    esperar_estado(admin.get("/admin/personal"), 200)


def test_T007_trabajos_ejecuta_y_devuelve_duracion(apoyo: Apoyo) -> None:
    apoyo.reinicio("vacio")
    cuerpo = apoyo.trabajo("actualizar_estados_funcion")
    assert isinstance(cuerpo["duracion_ms"], (int, float))


def test_T007_invariantes_sin_violaciones_en_escenario_base(apoyo: Apoyo) -> None:
    apoyo.reinicio("base")
    cuerpo = apoyo.invariantes()
    assert cuerpo.get("ok") is True, cuerpo


def test_T007_outbox_informa_pendientes(apoyo: Apoyo) -> None:
    cuerpo = esperar_estado(apoyo.http.get("/outbox"), 200)
    assert {"pendientes", "con_error"} <= set(cuerpo)


@pytest.mark.demo
@pytest.mark.skipif(
    not os.environ.get("KC_URL_DEMO"),
    reason="Necesita un entorno levantado con KC_ENTORNO=demo (defina KC_URL_DEMO)",
)
def test_T007_CS35_api_de_prueba_no_existe_en_demo() -> None:
    url = os.environ["KC_URL_DEMO"].rstrip("/")
    with httpx.Client(verify=config.verificar_tls()) as c:
        r = c.post(
            f"{url}/api/prueba/reinicio",
            json={"escenario": "base"},
            headers={"X-KC-Clave-Prueba": config.clave_prueba()},
        )
        assert r.status_code == 404
        assert c.get(f"{url}/api/prueba/reloj").status_code == 404
