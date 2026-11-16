"""Cliente HTTP con sesion por cookies y CSRF (E07 §1, E10 §2.3).

Las cookies se manejan a mano: el almacen de httpx descarta las de dominio
"localhost" en algunos casos, y aqui importa saber exactamente que cookie
manda cada usuario.
"""

from __future__ import annotations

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
    ) -> None:
        self.etiqueta = etiqueta
        # Cada Usuario es un navegador distinto: con `docker-compose.carga.yml` el proxy
        # toma `X-KC-Origen-Simulado` como origen (E11 §2.2). Sin ese perfil se ignora.
        # `origen=None` manda las peticiones sin la cabecera (CA-RNF-SEG-09-1).
        self.origen = uuid.uuid4().hex if origen == "aleatorio" else origen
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
    def pedir(self, metodo: str, ruta: str, **kw: Any) -> httpx.Response:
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
