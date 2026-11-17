"""Fase 6, T-043: antifraude y limites por cuenta y por ruta (E09 §13; RF-ADM-04; RNF-SEG-09).

Criterios: CA-RF-ADM-04-1 a 3; CA-RNF-SEG-09-2; CB-26; CB-67; reglas R4 a R6 de E09 §13
(sin CA propio); limites `limite_cuenta_por_seg` y `POST /filas/*/turnos`; falla abierta
de los limites por cuenta con Redis caido. El cuarto codigo de CA-RNF-SEG-09-1 esta en
`test_fase5_proxy.py`.

Los `Usuario` de las pruebas se frenan solos por debajo de estos limites (kc.http); las
pruebas que buscan el limite usan `kc.antifraude.sin_ritmo`.

Reloj (V03 §2): las ventanas de R1 a R6 son "en 15 min", "en 30 min", "en 1 h" y "en 7
dias". El diseno no dice si los contadores en Redis siguen el reloj de negocio o el real
(duda 81): ninguna prueba depende de que una ventana se cierre. Los bloqueos (`bloqueo.hasta`)
si se vencen moviendo el reloj, y esas dos pruebas van al final del archivo.
"""

from __future__ import annotations

import subprocess
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from kc import antifraude as af
from kc import compras, config, reventa
from kc.apoyo import Apoyo
from kc.asientos import apartar, con_pase, estados, ids
from kc.compras import completada
from kc.http import Usuario, codigo, describir, esperar_error, esperar_estado, hasta, items
from kc.simulador import TARJETA_APROBADA, TARJETA_FONDOS, TARJETA_FRAUDE, YAPE_INVALIDO, Simulador

pytestmark = pytest.mark.fase6


@pytest.fixture(scope="module")
def admin(base: Apoyo) -> Usuario:
    return base.personal(af.ADMIN)


def _sin_alerta(apoyo: Apoyo, admin: Usuario, cuenta_id: str, regla: str) -> None:
    af.outbox_vacio(apoyo)
    assert af.alertas_de(admin, cuenta_id, regla) == [], f"alerta {regla} antes de tiempo"


# --- CA-RNF-SEG-09-2 y limites por ruta (E09 §13) ---------------------------------------------
def test_CA_RNF_SEG_09_2_11_apartados_de_una_cuenta_en_1_min_dan_LIMITE_DE_PETICIONES(base: Apoyo) -> None:
    """Separadas 0,3 s: por debajo de `limite_cuenta_por_seg` (5/s), asi el `429` es del
    limite de `POST /apartados` (10 por minuto). Desde la 2.a la respuesta normal es
    `APARTADO_ACTIVO_EXISTENTE` (RN-12): tambien cuenta."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="limite-apartados")
    rapido = af.sin_ritmo(u)
    rs = []
    for _ in range(11):
        rs.append(apartar(rapido, fid, ids(fn, ["A-1"])))
        time.sleep(0.3)  # tiempo real: ritmo de la prueba
    assert not [r for r in rs[:10] if r.status_code == 429], [r.status_code for r in rs]
    assert af.es_limite(rs[10]) and rs[10].headers.get("retry-after"), describir(rs[10])


def test_E09_13_7_turnos_de_una_cuenta_en_1_min_dan_LIMITE_DE_PETICIONES(base: Apoyo) -> None:
    rapido = af.sin_ritmo(base.cliente_nuevo("limite-turnos"))
    rs = []
    for _ in range(7):
        rs.append(rapido.post("/filas/general/turnos"))
        time.sleep(0.3)
    assert [r.status_code for r in rs[:6]] == [200] * 6, [describir(r) for r in rs[:6]]
    assert af.es_limite(rs[6]) and rs[6].headers.get("retry-after"), describir(rs[6])


def test_E09_13_limite_por_cuenta_en_rutas_que_modifican(base: Apoyo) -> None:
    """`limite_cuenta_por_seg` = 5/s, rafaga 10. Cada peticion sale con otro origen
    (`X-KC-Origen-Simulado`, duda 225) para que el limite por origen del proxy no la tape."""
    rapido = af.sin_ritmo(base.cliente_nuevo("limite-cuenta"), origen_por_peticion=True)
    rs = [rapido.delete(f"/apartados/{uuid.uuid4()}") for _ in range(30)]
    resumen = " ".join(str(r.status_code) for r in rs)
    assert not [r for r in rs[:10] if r.status_code == 429], resumen
    limitadas = [r for r in rs if r.status_code == 429]
    assert limitadas, f"ningun 429 en 30 peticiones seguidas de una cuenta: {resumen}"
    assert all(af.es_limite(r) and r.headers.get("retry-after") for r in limitadas), describir(limitadas[0])
    assert all(codigo(r) == "NO_ENCONTRADO" for r in rs if r.status_code != 429), resumen


def test_E09_13_las_lecturas_no_cuentan_para_el_limite_por_cuenta(base: Apoyo) -> None:
    u = base.cliente_nuevo("lecturas")
    rapido = af.sin_ritmo(u, origen_por_peticion=True)
    rs = [rapido.get("/yo/notificaciones") for _ in range(20)]
    assert all(r.status_code == 200 for r in rs), " ".join(str(r.status_code) for r in rs)
    # Control: la misma cuenta, escribiendo igual de rapido, si recibe 429.
    escrituras = [rapido.delete(f"/apartados/{uuid.uuid4()}") for _ in range(20)]
    assert [r for r in escrituras if af.es_limite(r)], "control: sin 429 en 20 escrituras seguidas"


# --- CA-RF-ADM-04-3 (R3) y E07 §14 ------------------------------------------------------------------
def test_CA_RF_ADM_04_3_seis_compras_en_1_h_crean_alerta_y_avisan_a_admin_ti(base: Apoyo, admin: Usuario) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="r3")
    cuenta = str(u.datos["cuenta_id"])
    asientos = ["A-1", "A-15", "B-1", "B-15", "C-1", "C-15"]  # bordes: ninguno queda aislado
    for e in asientos[:5]:
        completada(base, u, fid, [e])
    _sin_alerta(base, admin, cuenta, "velocidad_compras")  # "mas de 5"
    completada(base, u, fid, [asientos[5]])
    alerta = af.esperar_alerta(base, admin, cuenta, "velocidad_compras")

    # El aviso nace de `antifraude.alerta_creada`, otro evento del outbox: se espera (V03 §1
    # regla 6) en lugar de leer la bandeja una sola vez (duda 283).
    def avisada() -> set[str] | None:
        base.trabajo("despachar_outbox")
        notifs = items(esperar_estado(admin.get("/yo/notificaciones", params={"limite": 200}), 200))
        return {str(n.get("tipo")) for n in notifs} & af.TIPOS_NOTIF_ALERTA or None

    hasta(avisada, 30, cada_s=1, mensaje="aviso de la alerta en la bandeja de admin_ti")

    # E07 §14: `admin_ti` la revisa.
    esperar_estado(admin.post(f"/admin/alertas-antifraude/{alerta['id']}/revision"), 200)
    revisadas = af.alertas(admin, "revisada")
    assert str(alerta["id"]) in {str(a["id"]) for a in revisadas}


def test_E10_4_alertas_antifraude_solo_finanzas_y_admin_ti(base: Apoyo) -> None:
    for correo in (af.FINANZAS, af.ADMIN):
        esperar_estado(base.personal(correo).get("/admin/alertas-antifraude"), 200)
    for correo in ("gerente1@prueba.kuntur", "supervisor.lol@prueba.kuntur", "cajero.lol@prueba.kuntur"):
        esperar_error(base.personal(correo).get("/admin/alertas-antifraude"), "SIN_PERMISO")
    esperar_error(base.cliente_nuevo("alertas").get("/admin/alertas-antifraude"), "SIN_PERMISO")


# --- R4, R5 y R6 (alerta sin bloquear) ------------------------------------------------------------
def test_E09_13_R4_mas_de_10_entradas_en_una_funcion_crean_alerta(base: Apoyo, admin: Usuario) -> None:
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="r4")
    cuenta = str(u.datos["cuenta_id"])
    completada(base, u, fid, ["B-1", "B-2", "B-3", "B-4", "B-12", "B-13", "B-14", "B-15", "C-1", "C-2"])
    _sin_alerta(base, admin, cuenta, "acaparamiento")
    completada(base, u, fid, ["C-15"])  # la 11.a
    af.esperar_alerta(base, admin, cuenta, "acaparamiento")
    completada(base, u, fid, ["D-15"])  # no bloquea


def test_E09_13_R5_tres_medios_rechazados_crean_alerta(base: Apoyo, admin: Usuario, sim: Simulador) -> None:
    """Dos tarjetas y un Yape rechazados. E09 §13 no dice como se distinguen los medios
    (el servidor solo ve tokens; el token trae `ultimos4`): duda 82."""
    fn = base.funcion()
    (u,) = con_pase(base, str(fn["funcion_id"]), prefijo="r5")
    c = af.compra_iniciada(base, u, fn, ["A-1"])
    for medio, valor in (("tarjeta", TARJETA_FONDOS), ("yape", YAPE_INVALIDO), ("tarjeta", TARJETA_FRAUDE)):
        r = af.pagar_con(u, c["id"], medio, valor, sim)
        esperar_error(r, "PAGO_RECHAZADO")
    af.esperar_alerta(base, admin, str(u.datos["cuenta_id"]), "tarjetas_distintas")


def test_E09_13_R6_mas_de_8_ofertas_en_7_dias_crean_alerta(base: Apoyo, admin: Usuario) -> None:
    fns = [base.funcion() for _ in range(3)]
    (u,) = con_pase(base, str(fns[0]["funcion_id"]), prefijo="r6")
    cuenta = str(u.datos["cuenta_id"])
    entradas: list[dict[str, Any]] = []
    for fn in fns:
        entradas += completada(base, u, str(fn["funcion_id"]), ["A-5", "A-6", "A-7"])["entradas"]  # sin aislar (RN-11)
    for e in entradas[:8]:
        reventa.publicar_ok(u, e["id"], e["precio"])
    _sin_alerta(base, admin, cuenta, "reventa_intensiva")
    reventa.publicar_ok(u, entradas[8]["id"], entradas[8]["precio"])  # la 9.a: no se bloquea
    af.esperar_alerta(base, admin, cuenta, "reventa_intensiva")


# --- CA-RF-ADM-04-2 / CB-26 (R2): primera mitad --------------------------------------------------------
@pytest.fixture(scope="module")
def bloqueado(base: Apoyo) -> SimpleNamespace:
    """Una cuenta con 3 pagos rechazados en una compra: la tercera la deja `fallida`."""
    fn = base.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(base, fid, prefijo="r2")
    sim = Simulador()
    c = af.compra_iniciada(base, u, fn, ["A-1", "A-2"])
    rs = [af.pagar_con(u, c["id"], "tarjeta", TARJETA_FONDOS, sim) for _ in range(3)]
    sim.cerrar()
    return SimpleNamespace(u=u, fn=fn, fid=fid, compra=c, respuestas=rs)


def test_CA_RF_ADM_04_2_tres_rechazos_dejan_la_compra_fallida_y_los_pagos_bloqueados(
    base: Apoyo, bloqueado: SimpleNamespace, sim: Simulador
) -> None:
    b = bloqueado
    for r in b.respuestas:
        esperar_error(r, "PAGO_RECHAZADO")
    assert compras.obtener(b.u, b.compra["id"])["estado"] == "fallida"
    assert estados(b.u, b.fid, ["A-1", "A-2"]) == {"A-1": "libre", "A-2": "libre"}  # CB-26
    af.outbox_vacio(base)  # R2 se evalua con `compra.fallida` (E08 §1.2)

    c = af.compra_iniciada(base, b.u, b.fn, ["B-1", "B-2"])
    r = af.pagar_con(b.u, c["id"], "tarjeta", TARJETA_APROBADA, sim)
    esperar_error(r, "PAGOS_BLOQUEADOS")
    assert r.status_code == 423, describir(r)
    assert sim.cargos_de(c["codigo"]) == [], "con los pagos bloqueados no se llama a la pasarela"
    # El apartado de esta compra vence solo (8 min) con el reloj que mueven las ultimas pruebas.


# --- CA-RF-ADM-04-1 / CB-67 (R1): primera mitad ---------------------------------------------------------
@pytest.fixture(scope="module")
def acceso(base: Apoyo) -> SimpleNamespace:
    (cuenta,) = base.sesiones(correos=[f"r1-{uuid.uuid4().hex[:10]}@prueba.kuntur"])
    correo = str(cuenta.datos["correo"])
    u = Usuario(etiqueta=correo)
    esperar_estado(u.post("/autenticacion/codigos", json={"correo": correo}), 202)
    bueno = base.ultimo_codigo(correo)
    malos = [af.intentar_codigo(u, correo, af.codigo_incorrecto(bueno)) for _ in range(af.ACCESO_MAX_INTENTOS)]
    sexto = af.intentar_codigo(u, correo, bueno)
    return SimpleNamespace(u=u, correo=correo, malos=malos, sexto=sexto)


def test_CA_RF_ADM_04_1_cinco_codigos_incorrectos_y_el_sexto_aun_correcto_da_CUENTA_BLOQUEADA(
    acceso: SimpleNamespace,
) -> None:
    for r in acceso.malos:
        esperar_error(r, "CODIGO_INVALIDO")
    esperar_error(acceso.sexto, "CUENTA_BLOQUEADA")
    assert acceso.sexto.status_code == 423 and "kc_sesion" not in acceso.u.cookies, describir(acceso.sexto)


# --- Redis caido: los limites por cuenta fallan abiertos (E09 §13) -------------------------------------------
def _compose(*args: str) -> None:
    subprocess.run(["docker", "compose", *args], cwd=config.RAIZ_REPO, check=True, capture_output=True, timeout=60)


@pytest.mark.lento
def test_E09_13_con_redis_caido_los_limites_por_cuenta_fallan_abiertos(base: Apoyo) -> None:
    """15 peticiones a la vez de una cuenta (otros 15 origenes): con Redis sano, el limite
    de 5/s con rafaga 10 rechaza algunas; con Redis en pausa no rechaza ninguna. Con Redis
    caido cada peticion tarda varios segundos (duda 202 de la implementadora)."""
    u = base.cliente_nuevo("redis-limite")
    # Control con Redis sano: el limite existe (si no, la prueba pasaria en vacio).
    sanos = compras.a_la_vez([lambda r=r: r.delete(f"/apartados/{uuid.uuid4()}")
                              for r in [af.sin_ritmo(u) for _ in range(15)]])
    assert [r for r in sanos if not isinstance(r, Exception) and af.es_limite(r)], (
        "control: con Redis sano, 15 peticiones a la vez de una cuenta deben recibir algun 429")
    time.sleep(3)  # tiempo real: se rellena la cubeta de la cuenta (5/s)
    rapidos = [af.sin_ritmo(u) for _ in range(15)]
    _compose("pause", "redis")
    try:
        rs = compras.a_la_vez([lambda r=r: r.delete(f"/apartados/{uuid.uuid4()}") for r in rapidos])
    finally:
        _compose("unpause", "redis")
        compras.esperar_listo()
    errores = [x for x in rs if isinstance(x, Exception)]
    assert not errores, errores
    resumen = " ".join(f"{r.status_code}:{codigo(r)}" for r in rs)
    assert not [r for r in rs if r.status_code == 429], f"con Redis caido el limite por cuenta debe fallar abierto: {resumen}"


# --- con el reloj adelantado (al final) -------------------------------------------------------------------
def test_CA_RF_ADM_04_1_tras_15_min_el_codigo_correcto_funciona(base: Apoyo, acceso: SimpleNamespace) -> None:
    """`acceso_bloqueo_min` = 15 (reloj de negocio). A los 14 min sigue bloqueada."""
    base.avanzar(14 * 60)
    esperar_estado(acceso.u.post("/autenticacion/codigos", json={"correo": acceso.correo}), 202)
    esperar_error(af.intentar_codigo(acceso.u, acceso.correo, base.ultimo_codigo(acceso.correo)), "CUENTA_BLOQUEADA")
    base.avanzar(61)
    esperar_estado(acceso.u.post("/autenticacion/codigos", json={"correo": acceso.correo}), 202)
    r = af.intentar_codigo(acceso.u, acceso.correo, base.ultimo_codigo(acceso.correo))
    esperar_estado(r, 200)
    assert "kc_sesion" in acceso.u.cookies, describir(r)


def test_CA_RF_ADM_04_2_los_pagos_se_desbloquean_a_los_30_min(
    base: Apoyo, bloqueado: SimpleNamespace, sim: Simulador
) -> None:
    """`pago_bloqueo_min` = 30 (reloj de negocio). El pase vence con el reloj (600 s): se
    pide otro para cada compra."""
    b = bloqueado
    # La prueba anterior adelanto 15 min; si se corre sola, el bloqueo lleva solo segundos.
    # Se adelanta hasta 29 min desde el bloqueo como mucho: debe seguir bloqueado.
    base.avanzar(14 * 60)
    # V03 §2 (notas): tras mover el reloj se fuerza el trabajo. El apartado de B-1 y B-2 ya
    # vencio, pero sigue `activo` hasta `expirar_apartados` (RN-12; duda 287).
    base.trabajo("expirar_apartados")
    base.pases("general", [str(b.u.datos["cuenta_id"])])
    c = af.compra_iniciada(base, b.u, b.fn, ["C-1", "C-2"])
    esperar_error(af.pagar_con(b.u, c["id"], "tarjeta", TARJETA_APROBADA, sim), "PAGOS_BLOQUEADOS")
    base.avanzar(17 * 60)  # 31 min o mas desde el bloqueo; el apartado (8 min) vencio
    base.trabajo("expirar_apartados")  # RN-12: un apartado activo por funcion y cuenta
    base.pases("general", [str(b.u.datos["cuenta_id"])])
    c = af.compra_iniciada(base, b.u, b.fn, ["D-1", "D-2"])
    r = af.pagar_con(b.u, c["id"], "tarjeta", TARJETA_APROBADA, sim)
    final = esperar_estado(r, 200)
    assert final.get("compra", final)["estado"] == "completada", describir(r)
