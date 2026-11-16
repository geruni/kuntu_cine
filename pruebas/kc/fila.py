"""Fila virtual: turnos, estado, admision (E07 §5; E09 §6; V03 §2).

Reglas de estas utilidades:
- El estado publico (`GET /filas/{ambito}/estado`) se consulta como pide E07 §5
  ("reglas del cliente", obligatorias tambien para las pruebas): cada
  `sondeo_seg` ± 1 s y, cuando `admitidos_hasta >= ordinal`, `GET …/turnos/mio`.
- El estado interno (`GET /api/prueba/fila/{ambito}`) sirve para medir: V03 no
  fija si `en_espera`, `activos` y `previa` son numeros o listas; se aceptan las
  dos formas.
- La fila corre con el `tick` real del trabajo `admitir_fila` (cada 1 s) y con el
  reloj de negocio (`ahora_ms` del `Reloj`, E09 §6). El reloj de prueba con
  desfase avanza a la velocidad real, asi que "60 s" de admision son 60 s reales
  mientras la prueba no lo mueva.
"""

from __future__ import annotations

import random
import time
import uuid
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.http import Usuario, codigo, describir, esperar_estado

SONDEO_MAX_SEG = 30  # CA-RNF-ESP-03-1
ESTADOS_TURNO = ("antes_de_apertura", "en_espera", "admitido")  # E07 §5
ESTADOS_FILA = ("programada", "abierta", "agotada", "cerrada")  # E07 §5, E02 §6

_publico = Usuario(etiqueta="fila-publico")


def _turno(cuerpo: Any) -> dict[str, Any]:
    if isinstance(cuerpo, dict) and isinstance(cuerpo.get("turno"), dict):
        return cuerpo["turno"]
    return cuerpo


def numero(valor: Any) -> int:
    """Cantidad de un campo del estado interno (numero, lista o conjunto)."""
    if isinstance(valor, (list, dict, set, tuple)):
        return len(valor)
    return int(valor or 0)


# --- turnos -------------------------------------------------------------------------------
def pedir_turno(u: Usuario, ambito: str) -> httpx.Response:
    return u.post(f"/filas/{ambito}/turnos")


def turno_ok(u: Usuario, ambito: str) -> dict[str, Any]:
    t = _turno(esperar_estado(pedir_turno(u, ambito), 200))
    assert t.get("estado_turno") in ESTADOS_TURNO, f"estado_turno fuera de E07 §5: {t}"
    return t


def mio(u: Usuario, ambito: str) -> httpx.Response:
    return u.get(f"/filas/{ambito}/turnos/mio")


def mio_ok(u: Usuario, ambito: str) -> dict[str, Any]:
    return _turno(esperar_estado(mio(u, ambito), 200))


def salir(u: Usuario, ambito: str) -> httpx.Response:
    return u.delete(f"/filas/{ambito}/turnos/mio")


def otra_sesion(apoyo: Apoyo, u: Usuario) -> Usuario:
    """Otra sesion de la MISMA cuenta (otro dispositivo, CB-33): `POST /sesiones`
    con el mismo correo devuelve una sesion nueva de esa cuenta."""
    correo = str(u.datos["correo"])
    (otra,) = apoyo.sesiones(correos=[correo])
    assert str(otra.datos["cuenta_id"]) == str(u.datos["cuenta_id"]), "debe ser la misma cuenta"
    return otra


# --- estado ------------------------------------------------------------------------------
def estado(ambito: str, u: Usuario | None = None) -> httpx.Response:
    return (u or _publico).get(f"/filas/{ambito}/estado")


def estado_ok(ambito: str) -> dict[str, Any]:
    est = esperar_estado(estado(ambito), 200)
    assert est.get("estado") in ESTADOS_FILA, f"estado de fila fuera de E07 §5: {est}"
    return est


def posicion(ordinal: int, est: dict[str, Any]) -> int:
    """E07 §5, regla del cliente 1."""
    return max(0, int(ordinal) - int(est["admitidos_hasta"]))


def espera_estimada_seg(ordinal: int, est: dict[str, Any]) -> float:
    return posicion(ordinal, est) / int(est["ritmo_por_min"]) * 60


def esperar_estado_fila(ambito: str, condicion: Any, maximo_s: float, cada_s: float = 0.25) -> dict[str, Any]:
    """Consulta el estado publico hasta que `condicion(estado)` se cumpla."""
    limite = time.monotonic() + maximo_s
    ultimo: Any = None
    while True:
        r = estado(ambito)
        ultimo = r.json() if r.status_code == 200 else f"HTTP {r.status_code} {r.text[:200]}"
        if r.status_code == 200 and condicion(ultimo):
            return ultimo
        if time.monotonic() >= limite:
            raise AssertionError(f"el estado de {ambito} no cumplio la condicion en {maximo_s} s: {ultimo}")
        time.sleep(cada_s)


def interno(apoyo: Apoyo, ambito: str) -> dict[str, Any]:
    """`GET /api/prueba/fila/{ambito}`: {estado, en_espera, activos, previa, fichas, admitidos_hasta, seq}."""
    return esperar_estado(apoyo.http.get(f"/fila/{ambito}"), 200)


# --- admision ------------------------------------------------------------------------------
def esperar_admision(u: Usuario, ambito: str, maximo_s: float, turno: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sigue las reglas 2 a 4 del cliente (E07 §5) hasta `admitido`."""
    t = turno or turno_ok(u, ambito)
    limite = time.monotonic() + maximo_s
    while t.get("estado_turno") != "admitido":
        resto = limite - time.monotonic()
        if resto <= 0:
            raise AssertionError(f"sin admitir en {maximo_s} s en {ambito}: {t}")
        if t.get("estado_turno") == "antes_de_apertura":
            time.sleep(min(2.0, resto))  # regla 4: reintenta a los 2 s
            t = mio_ok(u, ambito)
            continue
        est = estado_ok(ambito)
        assert est["estado"] != "agotada", f"la fila se agoto mientras se esperaba: {est}"
        sondeo = float(est["sondeo_seg"])
        assert 0 < sondeo <= SONDEO_MAX_SEG, f"sondeo_seg fuera de 1..30: {est}"
        if t.get("ordinal") is not None and int(est["admitidos_hasta"]) >= int(t["ordinal"]):
            t = mio_ok(u, ambito)  # regla 3
            continue
        time.sleep(max(0.1, min(sondeo + random.uniform(-1, 1), resto)))  # regla 2
    return t


# --- muchos clientes -------------------------------------------------------------------------
def clientes(apoyo: Apoyo, cantidad: int, prefijo: str | None = None) -> list[Usuario]:
    """`POST /api/prueba/sesiones {cantidad, prefijo}` con un prefijo unico: el mismo
    prefijo en el mismo reinicio devolveria las mismas cuentas."""
    prefijo = prefijo or f"fila{uuid.uuid4().hex[:6]}"
    usuarios = apoyo.sesiones(cantidad=cantidad, prefijo=prefijo)
    assert len(usuarios) == cantidad, f"se pidieron {cantidad} sesiones y llegaron {len(usuarios)}"
    return usuarios


def pedir_turnos(usuarios: list[Usuario], ambito: str) -> list[dict[str, Any]]:
    """Uno tras otro, en el orden de la lista: ese es el orden de llegada."""
    turnos = []
    for u in usuarios:
        r = pedir_turno(u, ambito)
        assert r.status_code == 200, f"turno de {u.etiqueta}{describir(r)}"
        turnos.append(_turno(r.json()))
    return turnos


def es_error(r: httpx.Response, esperado: str) -> bool:
    return codigo(r) == esperado


# --- medicion de admisiones ----------------------------------------------------------------------
class Medicion:
    """Admisiones entre dos lecturas del estado interno. Se cuentan por lo que
    baja `en_espera` (nadie se une ni sale durante la medicion) y, como control,
    por lo que sube `activos` (los pases duran 600 s: ninguno vence en 1 min)."""

    def __init__(self, apoyo: Apoyo, ambito: str) -> None:
        self.apoyo = apoyo
        self.ambito = ambito
        self.inicio = interno(apoyo, ambito)
        self.t0 = time.monotonic()

    def ahora(self) -> tuple[float, int, int, dict[str, Any]]:
        fin = interno(self.apoyo, self.ambito)
        segundos = time.monotonic() - self.t0
        por_espera = numero(self.inicio["en_espera"]) - numero(fin["en_espera"])
        por_activos = numero(fin["activos"]) - numero(self.inicio["activos"])
        return segundos, por_espera, por_activos, fin

    def durante(self, segundos: float) -> tuple[float, int, int, dict[str, Any]]:
        time.sleep(max(0.0, self.t0 + segundos - time.monotonic()))  # ventana de medicion, no una espera de resultado
        return self.ahora()


def spearman(xs: list[float], ys: list[float]) -> float:
    """Correlacion de rangos (sin empates: ordinales y orden de llegada son distintos)."""
    n = len(xs)
    assert n == len(ys) and n > 2

    def rangos(v: list[float]) -> list[int]:
        orden = sorted(range(n), key=lambda i: v[i])
        r = [0] * n
        for pos, i in enumerate(orden):
            r[i] = pos + 1
        return r

    rx, ry = rangos(xs), rangos(ys)
    d2 = sum((a - b) ** 2 for a, b in zip(rx, ry, strict=True))
    return 1 - 6 * d2 / (n * (n * n - 1))
