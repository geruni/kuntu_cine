"""App completa contra PostgreSQL y Redis reales, con el correo capturado en memoria."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.engine import make_url

from kuntur.plataforma.bd import BaseDatos
from kuntur.plataforma.config import obtener_config
from kuntur.plataforma.reloj import CLAVE_DESFASE
from kuntur.principal import crear_app

CLAVE = "clave-integracion"
ORIGEN = "https://localhost:8443"


@dataclass
class Buzon:
    """Hace de ServicioCorreo: guarda (destino, codigo) en vez de enviar."""

    enviados: list[tuple[str, str]] = field(default_factory=list)

    async def __call__(self, destino: str, codigo: str, minutos: int, clave: str) -> None:
        self.enviados.append((destino, codigo))

    def ultimo(self, correo: str) -> str:
        return next(c for d, c in reversed(self.enviados) if d == correo)


class Navegador:
    """Un navegador: guarda sus cookies y manda ``X-KC-CSRF`` y ``Origin`` al modificar."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.cookies: dict[str, str] = {}
        self.ultima: httpx.Response | None = None

    async def pedir(self, metodo: str, ruta: str, **kw: Any) -> httpx.Response:
        cabeceras = dict(kw.pop("headers", None) or {})
        cabeceras.setdefault("Origin", ORIGEN)
        if metodo in ("POST", "PUT", "PATCH", "DELETE") and "kc_csrf" in self.cookies:
            cabeceras.setdefault("X-KC-CSRF", self.cookies["kc_csrf"])
        if self.cookies:
            cabeceras["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        r = await self.http.request(metodo, f"/api/v1{ruta}", headers=cabeceras, **kw)
        for linea in r.headers.get_list("set-cookie"):
            nombre, _, resto = linea.partition("=")
            valor = resto.split(";", 1)[0]
            if valor in ("", '""') or "max-age=0" in linea.lower():
                self.cookies.pop(nombre, None)
            else:
                self.cookies[nombre] = valor
        self.ultima = r
        return r

    async def get(self, ruta: str, **kw: Any) -> httpx.Response:
        return await self.pedir("GET", ruta, **kw)

    async def post(self, ruta: str, **kw: Any) -> httpx.Response:
        return await self.pedir("POST", ruta, **kw)

    async def put(self, ruta: str, **kw: Any) -> httpx.Response:
        return await self.pedir("PUT", ruta, **kw)

    async def patch(self, ruta: str, **kw: Any) -> httpx.Response:
        return await self.pedir("PATCH", ruta, **kw)

    async def delete(self, ruta: str, **kw: Any) -> httpx.Response:
        return await self.pedir("DELETE", ruta, **kw)


@dataclass
class Sistema:
    app: Any
    http: httpx.AsyncClient
    buzon: Buzon

    @property
    def bd(self) -> BaseDatos:
        bd: BaseDatos = self.app.state.bd
        return bd

    def navegador(self) -> Navegador:
        return Navegador(self.http)

    async def reinicio(self, escenario: str = "vacio") -> None:
        r = await self.http.post("/api/prueba/reinicio", json={"escenario": escenario})
        assert r.status_code == 200, r.text

    async def avanzar(self, segundos: int) -> None:
        await self.app.state.redis.incrby(CLAVE_DESFASE, segundos)
        await self.app.state.reloj.sincronizar()

    async def personal(self, correo: str) -> Navegador:
        """Sesion de personal con segundo factor, por la API de apoyo (V03 §2)."""
        r = await self.http.post("/api/prueba/sesiones-personal", json={"correo": correo})
        assert r.status_code == 200, r.text
        n = self.navegador()
        n.cookies = {"kc_sesion": r.json()["cookie_sesion"], "kc_csrf": r.json()["csrf"]}
        return n

    async def semilla(self) -> dict[str, Any]:
        r = await self.http.get("/api/prueba/semilla")
        assert r.status_code == 200, r.text
        semilla: dict[str, Any] = r.json()
        return semilla

    async def registrar(self, correo: str, *, marketing: bool = False) -> Navegador:
        n = self.navegador()
        token = await self.token_registro(n, correo)
        r = await n.post("/cuentas", json=await self.cuerpo_registro(n, token, marketing))
        assert r.status_code == 201, r.text
        return n

    async def ingresar(self, correo: str) -> Navegador:
        n = self.navegador()
        codigo = await self.pedir_codigo(n, correo)
        r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo})
        assert r.status_code == 200, r.text
        return n

    async def pedir_codigo(self, n: Navegador, correo: str) -> str:
        r = await n.post("/autenticacion/codigos", json={"correo": correo})
        assert r.status_code == 202, r.text
        return self.buzon.ultimo(correo)

    async def token_registro(self, n: Navegador, correo: str) -> str:
        codigo = await self.pedir_codigo(n, correo)
        r = await n.post("/autenticacion/sesiones", json={"correo": correo, "codigo": codigo})
        assert r.status_code == 200, r.text
        assert r.json()["registro_pendiente"] is True
        return str(r.json()["token_registro"])

    async def cuerpo_registro(
        self, n: Navegador, token: str, marketing: bool = False
    ) -> dict[str, Any]:
        terminos = (await n.get("/documentos-legales/terminos")).json()["version"]
        privacidad = (await n.get("/documentos-legales/privacidad")).json()["version"]
        return {
            "token_registro": token,
            "nombre": "Persona de Prueba",
            "declara_mayor_edad": True,
            "consentimientos": {
                "terminos": terminos,
                "privacidad": privacidad,
                "marketing": marketing,
            },
        }


@pytest.fixture
async def sistema(url_bd: str, url_bd_app: str, url_redis: str) -> AsyncIterator[Sistema]:
    admin = make_url(url_bd)
    config = obtener_config().model_copy(
        update={
            "entorno": "prueba",
            "bd_url": SecretStr(url_bd_app),
            "redis_url": url_redis,
            "clave_prueba": SecretStr(CLAVE),
            "postgres_usuario": admin.username,
            "postgres_clave": SecretStr(str(admin.password)),
            "url_publica": ORIGEN,
        }
    )
    app = crear_app(config)
    buzon = Buzon()
    app.state.cuentas.enviador = buzon
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://p",
        headers={"X-KC-Clave-Prueba": CLAVE},
    ) as http:
        s = Sistema(app, http, buzon)
        await s.reinicio("vacio")
        yield s
        # La base es compartida con los demas modulos de prueba: se deja como al empezar.
        await s.reinicio("vacio")
    await app.state.bd.cerrar()
    await app.state.redis.aclose()
