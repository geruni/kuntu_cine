"""Cliente HTTP con sesion por cookies y CSRF (E07 §1, E10 §2.3).

Las cookies se manejan a mano: el almacen de httpx descarta las de dominio
"localhost" en algunos casos, y aqui importa saber exactamente que cookie
manda cada usuario.
"""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx

from kc import config

METODOS_QUE_MODIFICAN = {"POST", "PUT", "PATCH", "DELETE"}
CABECERA_ORIGEN = "X-KC-Origen-Simulado"  # E11 §2.2

# E02 §11: codigo -> estado HTTP
HTTP_DE_CODIGO = {
    "VALIDACION": 422,
    "NO_AUTENTICADO": 401,
    "MFA_REQUERIDO": 403,
    "SIN_PERMISO": 403,
    "NO_ENCONTRADO": 404,
    "ESTADO_INVALIDO": 409,
    "LIMITE_DE_PETICIONES": 429,
    "CUENTA_BLOQUEADA": 423,
    "CODIGO_INVALIDO": 401,
    "PASE_REQUERIDO": 403,
    "VENTA_CERRADA": 409,
    "ASIENTO_NO_DISPONIBLE": 409,
    "APARTADO_ACTIVO_EXISTENTE": 409,
    "FUNCION_SE_CRUZA": 409,
    "SALA_SIN_3D": 422,
    "FILA_AGOTADA": 409,
    "LIMITE_ASIENTOS": 422,
}


# --- ritmo de las pruebas (dudas 232 de la implementadora y 74) -----------------------
# Un navegador real no pasa de los limites de E11 §2.2 (10 peticiones/s por origen, rafaga
# 20) ni de los de E09 §13 por cuenta (`limite_cuenta_por_seg` = 5/s con rafaga 10 en
# rutas que modifican; 10 `POST /apartados` y 6 `POST /filas/*/turnos` por minuto). Las
# pruebas encadenan peticiones sin pausa: cada `Usuario` se frena solo, con margen, para
# que el limite del sistema no tumbe pruebas que no lo estan probando. Una prueba que SI
# busca el limite crea su `Usuario` con `ritmo=False`.
RITMO_ORIGEN = (8.0, 16)  # (fichas por segundo, rafaga); E11 §2.2: 10 y 20
RITMO_CUENTA = (4.0, 8)  # E02 §10 `limite_cuenta_por_seg` = 5; E09 §13 rafaga 10
VENTANAS_CUENTA = [  # (metodo, ruta, maximo, segundos); E09 §13
    ("POST", re.compile(r"^/apartados/?$"), 9, 61.0),
    ("POST", re.compile(r"^/filas/[^/]+/turnos/?$"), 5, 61.0),
]


class _Cubeta:
    """Cubeta de fichas que se puede compartir entre hilos. `tomar` reserva una
    ficha y devuelve cuanto hay que esperar antes de usarla."""

    def __init__(self, ritmo: float, rafaga: int) -> None:
        self.ritmo, self.rafaga = ritmo, float(rafaga)
        self.fichas, self.t = float(rafaga), time.monotonic()
        self.cerrojo = threading.Lock()

    def tomar(self) -> float:
        with self.cerrojo:
            ahora = time.monotonic()
            self.fichas = min(self.rafaga, self.fichas + (ahora - self.t) * self.ritmo)
            self.t = ahora
            self.fichas -= 1
            return 0.0 if self.fichas >= 0 else -self.fichas / self.ritmo


class _Ventana:
    """A lo sumo `maximo` usos en cualquier ventana de `segundos` (reloj real)."""

    def __init__(self, maximo: int, segundos: float) -> None:
        self.maximo, self.segundos = maximo, segundos
        self.usos: list[float] = []
        self.cerrojo = threading.Lock()

    def tomar(self) -> float:
        with self.cerrojo:
            ahora = time.monotonic()
            self.usos = [u for u in self.usos if u > ahora - self.segundos]
            turno = ahora if len(self.usos) < self.maximo else self.usos[-self.maximo] + self.segundos
            self.usos.append(turno)
            return max(0.0, turno - ahora)


_cubetas: dict[tuple[str, str], Any] = {}
_cerrojo_cubetas = threading.Lock()


def _cubeta(clave: tuple[str, str], fabrica: Callable[[], Any]) -> Any:
    with _cerrojo_cubetas:
        if clave not in _cubetas:
            _cubetas[clave] = fabrica()
        return _cubetas[clave]


def _limpiar_cookie(valor: str, nombre: str) -> str:
    # V03 no dice si "cookie_sesion" trae "kc_sesion=<token>" o solo el token.
    valor = valor.strip()
    if valor.startswith(f"{nombre}="):
        valor = valor.split("=", 1)[1]
    return valor.split(";", 1)[0]


class Usuario:
    """Un navegador: guarda sus cookies y manda X-KC-CSRF y Origin al modificar."""

    def __init__(
        self,
        cookie_sesion: str | None = None,
        csrf: str | None = None,
        base: str = config.API,
        etiqueta: str = "",
        origen: str | None = "aleatorio",
        ritmo: bool = True,
    ) -> None:
        self.etiqueta = etiqueta
        # Cada Usuario es un navegador distinto: con `docker-compose.carga.yml` el proxy
        # toma `X-KC-Origen-Simulado` como origen (E11 §2.2). Sin ese perfil se ignora.
        # `origen=None` manda las peticiones sin la cabecera (CA-RNF-SEG-09-1).
        self.origen = uuid.uuid4().hex if origen == "aleatorio" else origen
        self.ritmo = ritmo
        self.ultima_espera_s = 0.0  # lo que `pedir` espero por el ritmo (se resta al medir)
        self.cookies: dict[str, str] = {}
        if cookie_sesion:
            self.cookies["kc_sesion"] = _limpiar_cookie(cookie_sesion, "kc_sesion")
        if csrf:
            self.cookies["kc_csrf"] = _limpiar_cookie(csrf, "kc_csrf")
        self.http = httpx.Client(
            base_url=base, verify=config.verificar_tls(), timeout=60.0, follow_redirects=False
        )
        self.ultima: httpx.Response | None = None
        self.datos: dict[str, Any] = {}  # lo que la prueba quiera recordar (cuenta_id, correo…)

    # --- peticiones -------------------------------------------------------
    def _esperar_ritmo(self, metodo: str, ruta: str) -> None:
        self.ultima_espera_s = 0.0
        if not self.ritmo or os.environ.get("KC_PRUEBAS_SIN_RITMO") == "1":  # para comparar (duda 232)
            return
        esperas = [_cubeta(("origen", self.origen or "ip"), lambda: _Cubeta(*RITMO_ORIGEN)).tomar()]
        cuenta = self.datos.get("cuenta_id") or self.cookies.get("kc_sesion")
        if cuenta and metodo.upper() in METODOS_QUE_MODIFICAN:
            esperas.append(_cubeta(("cuenta", str(cuenta)), lambda: _Cubeta(*RITMO_CUENTA)).tomar())
            camino = ruta.split("?", 1)[0]
            # Las ventanas por minuto solo frenan a clientes: E09 §13 no dice si el limite de
            # `POST /apartados` alcanza al cajero (duda 75); si lo alcanza, la regresion lo mostrara.
            es_personal = self.datos.get("rol") not in (None, "cliente")
            for m, patron, maximo, segundos in ([] if es_personal else VENTANAS_CUENTA):
                if metodo.upper() == m and patron.match(camino):
                    clave = (f"ventana {patron.pattern}", str(cuenta))
                    esperas.append(_cubeta(clave, lambda: _Ventana(maximo, segundos)).tomar())
        espera = max(esperas)
        if espera > 0:
            time.sleep(espera)  # tiempo real: ritmo de un navegador, no del sistema
            self.ultima_espera_s = espera

    def pedir(self, metodo: str, ruta: str, **kw: Any) -> httpx.Response:
        self._esperar_ritmo(metodo, ruta)
        cabeceras = dict(kw.pop("headers", None) or {})
        cabeceras.setdefault("Origin", config.BASE)
        if self.origen:
            cabeceras.setdefault(CABECERA_ORIGEN, self.origen)
        if metodo.upper() in METODOS_QUE_MODIFICAN and "kc_csrf" in self.cookies:
            cabeceras.setdefault("X-KC-CSRF", self.cookies["kc_csrf"])
        if self.cookies:
            cabeceras["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        self.http.cookies.clear()
        r = self.http.request(metodo, ruta, headers=cabeceras, **kw)
        self.http.cookies.clear()
        self._guardar_cookies(r)
        self.ultima = r
        return r

    def get(self, ruta: str, **kw: Any) -> httpx.Response:
        return self.pedir("GET", ruta, **kw)

    def post(self, ruta: str, **kw: Any) -> httpx.Response:
        return self.pedir("POST", ruta, **kw)

    def put(self, ruta: str, **kw: Any) -> httpx.Response:
        return self.pedir("PUT", ruta, **kw)

    def patch(self, ruta: str, **kw: Any) -> httpx.Response:
        return self.pedir("PATCH", ruta, **kw)

    def delete(self, ruta: str, **kw: Any) -> httpx.Response:
        return self.pedir("DELETE", ruta, **kw)

    def _guardar_cookies(self, r: httpx.Response) -> None:
        for linea in r.headers.get_list("set-cookie"):
            par = linea.split(";", 1)[0]
            if "=" not in par:
                continue
            nombre, valor = par.split("=", 1)
            nombre = nombre.strip()
            atributos = linea.lower()
            borrar = valor == "" or "max-age=0" in atributos or "1970" in atributos
            if borrar:
                self.cookies.pop(nombre, None)
            else:
                self.cookies[nombre] = valor.strip()

    def cerrar(self) -> None:
        self.http.close()


# --- comprobaciones -------------------------------------------------------
def codigo(r: httpx.Response) -> str | None:
    try:
        cuerpo = r.json()
    except ValueError:
        return None
    return cuerpo.get("codigo") if isinstance(cuerpo, dict) else None


def describir(r: httpx.Response) -> str:
    """Peticion y respuesta, para que un fallo se pueda reportar (V03 §1 regla 4)."""
    pet = r.request
    cuerpo_pet = pet.content.decode("utf-8", "replace")[:500] if pet.content else ""
    return (
        f"\n  {pet.method} {pet.url}\n  cuerpo: {cuerpo_pet}\n"
        f"  -> {r.status_code} {r.text[:800]}\n  traza: {r.headers.get('X-Traza-Id')}"
    )


def esperar_error(r: httpx.Response, esperado: str) -> None:
    """Compara solo el campo `codigo` (E07 §2); el estado HTTP va en el mensaje."""
    assert codigo(r) == esperado, f"se esperaba codigo {esperado}{describir(r)}"


def esperar_estado(r: httpx.Response, *estados: int) -> Any:
    assert r.status_code in estados, f"se esperaba HTTP {estados}{describir(r)}"
    if r.content and "json" in r.headers.get("content-type", ""):
        return r.json()
    return None


def hasta(
    condicion: Callable[[], Any], maximo_s: float, cada_s: float = 0.25, mensaje: str = ""
) -> Any:
    """Consulta hasta que `condicion` devuelva algo verdadero (V03 §1 regla 6)."""
    limite = time.monotonic() + maximo_s
    ultimo: Any = None
    while True:
        ultimo = condicion()
        if ultimo:
            return ultimo
        if time.monotonic() >= limite:
            raise AssertionError(f"no se cumplio en {maximo_s} s: {mensaje} (ultimo: {ultimo!r})")
        time.sleep(cada_s)


def items(cuerpo: Any) -> list[Any]:
    if isinstance(cuerpo, list):
        return cuerpo
    if isinstance(cuerpo, dict) and "items" in cuerpo:
        return list(cuerpo["items"])
    raise AssertionError(f"respuesta sin lista 'items': {cuerpo!r}"[:500])


def todas_las_paginas(usuario: Usuario, ruta: str, params: dict[str, Any]) -> list[Any]:
    """Recorre `cursor_siguiente` (E07 §1, paginacion)."""
    resultado: list[Any] = []
    params = dict(params)
    for _ in range(100):
        cuerpo = esperar_estado(usuario.get(ruta, params=params), 200)
        resultado.extend(items(cuerpo))
        siguiente = cuerpo.get("cursor_siguiente") if isinstance(cuerpo, dict) else None
        if not siguiente:
            return resultado
        params["cursor"] = siguiente
    raise AssertionError("mas de 100 paginas")
