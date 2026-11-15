"""Compras, pagos y reembolsos (E07 §6; E09 §5, §7; V03 §2 y §5.2).

Reglas de estas utilidades:
- El pago siempre tokeniza primero en el simulador (E08 §5.1), como la web.
- Toda espera es una consulta con tiempo maximo (V03 §1 regla 6).
- Los trabajos se fuerzan con `POST /api/prueba/trabajos/{nombre}` tolerando
  que un punto de falla `matar` tumbe el proceso a mitad (V03 §2, notas).
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.asientos import apartar_ok, con_pase, ids
from kc.http import Usuario, describir, esperar_estado, hasta
from kc.simulador import Simulador

FINALES = ("completada", "reembolsada", "fallida", "expirada")  # E05 §2.3 regla 3
DURACION_APARTADO_SEG = 480  # E02 §10
GRACIA_PAGO_SEG = 120  # E02 §10, pago_gracia_seg


def _compra(cuerpo: Any) -> dict[str, Any]:
    return cuerpo.get("compra", cuerpo) if isinstance(cuerpo, dict) else cuerpo


# --- crear -------------------------------------------------------------------
def cuerpo_compra(
    apartado: dict[str, Any], tipos: list[str] | None = None, comprobante: dict[str, Any] | None = None
) -> dict[str, Any]:
    asientos = apartado["asientos"]
    tipos = tipos or ["adulto"] * len(asientos)
    return {
        "apartado_id": apartado["id"],
        "items": [{"asiento_id": a["asiento_id"], "tipo_entrada": t} for a, t in zip(asientos, tipos, strict=True)],
        "comprobante": comprobante or {"tipo": "boleta", "dni": None},
        "correo_entrega": None,
    }


def crear(u: Usuario, apartado: dict[str, Any], tipos: list[str] | None = None,
          comprobante: dict[str, Any] | None = None) -> httpx.Response:
    return u.post("/compras", json=cuerpo_compra(apartado, tipos, comprobante))


def crear_ok(u: Usuario, apartado: dict[str, Any], tipos: list[str] | None = None,
             comprobante: dict[str, Any] | None = None) -> dict[str, Any]:
    c = _compra(esperar_estado(crear(u, apartado, tipos, comprobante), 201))
    assert c["estado"] == "iniciada", c
    return c


def nueva(
    apoyo: Apoyo,
    etiquetas: tuple[str, ...] = ("E-1", "E-2"),
    tipos: list[str] | None = None,
    comprobante: dict[str, Any] | None = None,
    fn: dict[str, Any] | None = None,
    prefijo: str = "cmp",
) -> tuple[Usuario, dict[str, Any], dict[str, Any]]:
    """Cliente con pase, apartado y compra `iniciada` en una funcion propia y
    vacia (si no se da `fn`). Los asientos por defecto (E-1, E-2) estan en
    el borde de un segmento: no dejan ninguno aislado (E09 §3.1)."""
    fn = fn or apoyo.funcion()
    fid = str(fn["funcion_id"])
    (u,) = con_pase(apoyo, fid, prefijo=prefijo)
    ap = apartar_ok(u, fid, ids(fn, list(etiquetas)))
    c = crear_ok(u, ap, tipos, comprobante)
    u.datos["apartado"] = ap
    u.datos["funcion"] = fn
    return u, c, ap


# --- pagar -------------------------------------------------------------------
def pagar(
    u: Usuario,
    compra_id: str,
    medio: str = "yape",
    valor: str | None = None,
    clave: str | None = None,
    token: str | None = None,
    sim: Simulador | None = None,
    timeout: float = 60.0,
) -> tuple[httpx.Response, str]:
    """`POST /compras/{id}/pagos` con `Idempotency-Key`. Devuelve (respuesta, clave)."""
    if token is None:
        sim = sim or Simulador()
        valor = valor or ("123456" if medio == "yape" else "4111111111111111")
        token = sim.tokenizar(medio, valor)
    clave = clave or str(uuid.uuid4())
    r = u.post(
        f"/compras/{compra_id}/pagos",
        json={"medio": medio, "token": token},
        headers={"Idempotency-Key": clave},
        timeout=timeout,
    )
    return r, clave


def pagar_tolerante(u: Usuario, compra_id: str, medio: str = "yape", valor: str | None = None,
                    clave: str | None = None, token: str | None = None) -> tuple[httpx.Response | None, str]:
    """Como `pagar`, pero si el proceso muere a mitad (punto de falla `matar`)
    devuelve `None` en lugar de la respuesta (el proxy corta o responde 5xx)."""
    sim = Simulador()
    valor = valor or ("123456" if medio == "yape" else "4111111111111111")
    token = token or sim.tokenizar(medio, valor)
    clave = clave or str(uuid.uuid4())
    try:
        r, _ = pagar(u, compra_id, medio, clave=clave, token=token)
    except httpx.HTTPError:
        return None, clave
    return r, clave


def obtener(u: Usuario, compra_id: str) -> dict[str, Any]:
    return _compra(esperar_estado(u.get(f"/compras/{compra_id}"), 200))


def compra_de(r: httpx.Response) -> dict[str, Any]:
    return _compra(r.json())


# --- trabajos y procesos ----------------------------------------------------------
# nginx (infra/nginx/nginx.conf) usa los valores por defecto del upstream:
# max_fails=1 y fail_timeout=10 s. Tras un `matar`, las conexiones keepalive
# hacia el proceso muerto fallan y nginx saca esa replica 10 s; si caen las
# dos, responde 502 "no live upstreams". Un solo 200 de /salud/listo no basta:
# nginx reintenta los GET en la otra replica y oculta la caida (duda 117 de la
# implementadora).
FAIL_TIMEOUT_PROXY_S = 10.0
_ultimo_matar: list[float] = []


def esperar_listo(maximo_s: float = 60, estable_s: float = FAIL_TIMEOUT_PROXY_S + 1) -> None:
    """`GET /salud/listo` responde 200 sin interrupcion durante `estable_s`
    (mas que el fail_timeout del proxy): asi las DOS replicas volvieron a la
    rotacion. V03 §6 da 30 s para volver; se suma la ventana de estabilidad."""
    publico = Usuario(etiqueta="salud")
    limite = time.monotonic() + maximo_s + estable_s
    desde: float | None = None
    ultimo = ""
    try:
        while True:
            ahora = time.monotonic()
            try:
                r = publico.get("/salud/listo")
                ok = r.status_code == 200
                ultimo = str(r.status_code)
            except httpx.HTTPError as e:
                ok, ultimo = False, type(e).__name__
            if ok:
                desde = desde or ahora
                if ahora - desde >= estable_s:
                    return
            else:
                desde = None
            if ahora >= limite:
                raise AssertionError(
                    f"/salud/listo no estuvo {estable_s} s seguidos en 200 en {maximo_s} s (ultimo: {ultimo})"
                )
            time.sleep(0.25)
    finally:
        publico.cerrar()


def hubo_matar() -> bool:
    """True si desde la ultima consulta se activo algun punto `matar`."""
    if _ultimo_matar:
        _ultimo_matar.clear()
        return True
    return False


def forzar(apoyo: Apoyo, nombre: str, intentos: int = 4) -> bool:
    """Ejecuta un trabajo; si el proceso cae (punto `matar`), espera a que
    vuelva y reintenta. Devuelve True si alguna ejecucion termino en 200."""
    for _ in range(intentos):
        try:
            r = apoyo.http.post(f"/trabajos/{nombre}", timeout=120)
            if r.status_code == 200:
                return True
            if r.status_code < 500:
                return False  # el trabajo no existe (aun no implementado) o se rechazo: no reintentar
        except httpx.HTTPError:
            pass
        esperar_listo(60)
        time.sleep(1)  # tiempo real: deja que docker termine de reiniciar el otro proceso
    return False


def esperar_estado_compra(
    apoyo: Apoyo,
    u: Usuario,
    compra_id: str,
    estados: tuple[str, ...] = FINALES,
    maximo_s: float = 20,
    forzar_conciliacion: bool = False,
    avanzar_seg: int = 31,
) -> dict[str, Any]:
    """Consulta la compra hasta que este en uno de `estados`.

    Con `forzar_conciliacion`, si no llega sola en 3 s: adelanta el reloj
    `avanzar_seg` (una vez; mas de 20 s para el paso A y de 30 s para el B de
    E09 §5.7) y ejecuta `conciliar_pagos` y `procesar_reembolsos` en cada vuelta.
    """
    limite = time.monotonic() + maximo_s
    inicio = time.monotonic()
    adelantado = False
    ultima: dict[str, Any] = {}
    while True:
        try:
            r = u.get(f"/compras/{compra_id}")
            if r.status_code == 200:
                ultima = _compra(r.json())
                if ultima.get("estado") in estados:
                    return ultima
        except httpx.HTTPError:
            pass
        if time.monotonic() >= limite:
            raise AssertionError(f"la compra no llego a {estados} en {maximo_s} s: {ultima}")
        if forzar_conciliacion and time.monotonic() - inicio > 3:
            if not adelantado and avanzar_seg:
                apoyo.avanzar(avanzar_seg)
                adelantado = True
            forzar(apoyo, "conciliar_pagos")
            forzar(apoyo, "procesar_reembolsos")
            forzar(apoyo, "despachar_outbox")
        time.sleep(0.5)


def completar_reembolsos(apoyo: Apoyo, u: Usuario, compra_id: str, maximo_s: float = 60) -> dict[str, Any]:
    """Ejecuta `procesar_reembolsos` hasta que la compra quede `reembolsada`
    (V03 §6: 60 s con la pasarela sana)."""
    limite = time.monotonic() + maximo_s
    while True:
        forzar(apoyo, "procesar_reembolsos")
        forzar(apoyo, "despachar_outbox")
        c = obtener(u, compra_id)
        if c["estado"] == "reembolsada":
            return c
        if time.monotonic() >= limite:
            raise AssertionError(f"la compra no quedo reembolsada en {maximo_s} s: {c}")
        time.sleep(1)


# --- atajo de la API de apoyo ---------------------------------------------------
def completada(
    apoyo: Apoyo,
    u: Usuario,
    funcion_id: str,
    etiquetas: list[str],
    tipos: list[str] | None = None,
    medio: str | None = None,
) -> dict[str, Any]:
    """`POST /api/prueba/compras-completadas` (V03 §2): flujo real y compra
    `completada` con entradas y `token_qr`."""
    cuerpo: dict[str, Any] = {"cuenta_id": u.datos["cuenta_id"], "funcion_id": funcion_id, "etiquetas": etiquetas}
    if tipos:
        cuerpo["tipos"] = tipos
    if medio:
        cuerpo["medio"] = medio
    c = _compra(esperar_estado(apoyo.http.post("/compras-completadas", json=cuerpo), 200, 201))
    assert c["estado"] == "completada", c
    return c


# --- cuadre e invariantes (V03 §5) ----------------------------------------------
INV_PAGOS = ("INV-04", "INV-05", "INV-06", "INV-07", "INV-08", "INV-09")


def cuadre_correcto(apoyo: Apoyo) -> None:
    cuerpo = esperar_estado(apoyo.http.get("/cuadre-dinero"), 200)
    assert cuerpo.get("ok") is True, f"cuadre de dinero con discrepancias: {cuerpo}"


def invariantes_de_pago(apoyo: Apoyo, cuales: tuple[str, ...] = INV_PAGOS) -> None:
    cuerpo = apoyo.invariantes()
    violadas = [v for v in cuerpo.get("violaciones", []) if v.get("id") in cuales]
    assert not violadas, f"invariantes violados: {violadas}"


def entradas_vivas(c: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in c.get("entradas", []) if e.get("estado") in ("vigente", "en_reventa", "usada")]


def describir_compra(r: httpx.Response) -> str:
    return describir(r)


def centimos(texto: str) -> int:
    """Dinero de la API (`"18.50"`, E07 §1) a centimos, sin float."""
    entero, _, dec = texto.partition(".")
    assert len(dec) == 2, f"dinero sin 2 decimales: {texto}"
    return int(entero) * 100 + int(dec)


def ruc_valido(base10: str = "2012345678") -> str:
    """RUC de 11 digitos con digito verificador de SUNAT (modulo 11)."""
    pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
    suma = sum(int(d) * p for d, p in zip(base10, pesos, strict=True))
    r = 11 - suma % 11
    dv = {10: 0, 11: 1}.get(r, r)
    return f"{base10}{dv}"


def ruc_con_dv_errado(base10: str = "2012345678") -> str:
    bueno = ruc_valido(base10)
    return bueno[:-1] + str((int(bueno[-1]) + 1) % 10)



# --- concurrencia -------------------------------------------------------------------
def clon(u: Usuario) -> Usuario:
    """Otro navegador con la misma sesion (para peticiones en paralelo: `Usuario`
    no es seguro entre hilos)."""
    c = Usuario(u.cookies.get("kc_sesion"), u.cookies.get("kc_csrf"), etiqueta=u.etiqueta)
    c.datos.update(u.datos)
    return c


def a_la_vez(tareas: list[Callable[[], Any]]) -> list[Any]:
    """Ejecuta las tareas en hilos que arrancan juntos (barrera). Una excepcion
    se devuelve en su lugar, para reportarla en la asercion."""
    barrera = threading.Barrier(len(tareas))
    resultados: list[Any] = [RuntimeError("sin respuesta")] * len(tareas)

    def correr(i: int) -> None:
        barrera.wait()
        try:
            resultados[i] = tareas[i]()
        except Exception as e:  # noqa: BLE001
            resultados[i] = e

    hilos = [threading.Thread(target=correr, args=(i,)) for i in range(len(tareas))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(180)
    return resultados


def en_segundo_plano(tarea: Callable[[], Any]) -> Callable[[float], Any]:
    """Lanza `tarea` en un hilo; devuelve una funcion que espera su resultado."""
    caja: list[Any] = []

    def correr() -> None:
        try:
            caja.append(tarea())
        except Exception as e:  # noqa: BLE001
            caja.append(e)

    h = threading.Thread(target=correr, daemon=True)
    h.start()

    def resultado(maximo_s: float) -> Any:
        h.join(maximo_s)
        assert caja, f"la tarea no termino en {maximo_s} s"
        return caja[0]

    return resultado


def fallas(apoyo: Apoyo, puntos: dict[str, str]) -> None:
    """Activa puntos de falla de E09 §5.6 (V03 §2 `POST /fallas`)."""
    if any(str(v).startswith("matar") for v in puntos.values()):
        _ultimo_matar.append(time.monotonic())
    r = apoyo.http.post("/fallas", json={"puntos": puntos})
    assert r.status_code in (200, 201, 204), describir(r)
