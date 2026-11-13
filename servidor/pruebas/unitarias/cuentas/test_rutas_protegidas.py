"""E10 §3 regla 4: **toda** ruta de ``openapi.json`` es publica o declara que exige.

Se recorre el esquema que genera la app (con y sin la API de pruebas) y tambien el
``docs/api/openapi.json`` versionado. Debe seguir pasando en todas las tareas siguientes:
una ruta nueva sin ``Cliente``, ``ConSesion``, ``requiere(...)`` o ``openapi_extra=PUBLICA``
la hace fallar.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter, Depends, FastAPI

from kuntur.cuentas import permisos
from kuntur.cuentas.acceso import PUBLICA, ConSesion, acceso_de, requiere, rutas_api
from kuntur.plataforma.config import obtener_config
from kuntur.principal import crear_app

OPENAPI = Path(__file__).resolve().parents[4] / "docs" / "api" / "openapi.json"
SIMPLES = {"publico", "sesion", "sesion_sin_mfa", "cliente", "clave_prueba"}
METODOS = {"get", "post", "put", "patch", "delete"}


def _valido(acceso: object) -> bool:
    if not isinstance(acceso, str):
        return False
    if acceso in SIMPLES:
        return True
    partes = acceso.split()
    return all(p.startswith("permiso:") and p[8:] in permisos.PERMISOS for p in partes)


def _sin_declarar(esquema: dict[str, Any]) -> list[str]:
    faltan = []
    for ruta, operaciones in esquema["paths"].items():
        for metodo, operacion in operaciones.items():
            if metodo in METODOS and not _valido(operacion.get("x-kc-acceso")):
                faltan.append(f"{metodo.upper()} {ruta}: {operacion.get('x-kc-acceso')!r}")
    return faltan


@pytest.mark.parametrize("entorno", ["prueba", "demo"])
def test_toda_ruta_de_la_app_es_publica_o_declara_permiso(entorno: str) -> None:
    app = crear_app(obtener_config().model_copy(update={"entorno": entorno}))
    esquema = app.openapi()
    assert esquema["paths"], "el esquema no tiene rutas"
    assert _sin_declarar(esquema) == []


def test_el_openapi_versionado_tambien() -> None:
    esquema = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert _sin_declarar(esquema) == []


def test_las_rutas_de_personal_y_parametros_exigen_su_permiso() -> None:
    esquema = crear_app(obtener_config()).openapi()
    rutas = esquema["paths"]
    assert rutas["/api/v1/admin/personal"]["post"]["x-kc-acceso"] == "permiso:personal.administrar"
    assert rutas["/api/v1/admin/parametros"]["get"]["x-kc-acceso"] == (
        "permiso:parametro.administrar"
    )
    assert rutas["/api/v1/admin/parametros/{clave}"]["put"]["x-kc-acceso"] == (
        "permiso:parametro.administrar"
    )
    assert rutas["/api/v1/autenticacion/codigos"]["post"]["x-kc-acceso"] == "publico"
    assert rutas["/api/v1/yo/consentimientos"]["get"]["x-kc-acceso"] == "cliente"
    assert rutas["/api/v1/autenticacion/personal/totp/verificacion"]["post"]["x-kc-acceso"] == (
        "sesion_sin_mfa"
    )


def _ruta(app: FastAPI) -> Any:
    return next(r for r in rutas_api(app) if r.path == "/x")


def test_una_ruta_sin_proteccion_no_se_anota() -> None:
    app = FastAPI()

    @app.get("/x")
    async def x() -> None: ...

    assert acceso_de(_ruta(app)) is None


def test_publica_que_exige_sesion_es_un_error() -> None:
    app = FastAPI()

    @app.get("/x", openapi_extra=PUBLICA)
    async def x(_: ConSesion) -> None: ...

    with pytest.raises(RuntimeError):
        acceso_de(_ruta(app))


def test_permiso_puesto_al_incluir_el_router_se_detecta() -> None:
    router = APIRouter()

    @router.get("/x")
    async def x() -> None: ...

    app = FastAPI()
    app.include_router(router, dependencies=[Depends(requiere("panel.ver"))])
    assert acceso_de(_ruta(app)) == "permiso:panel.ver"
