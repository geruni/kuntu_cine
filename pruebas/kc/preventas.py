"""Preventas: administracion, funciones con preventa propia y agotado
(E07 §5; E09 §3, §6.3-6.5; E06 §6; V03 §2 `POST /funciones` con `preventa`).

Peliculas: E06 §6 permite una sola preventa viva (`programada` o `abierta`) por
pelicula (`preventa_viva_uq`), y `titicaca` ya tiene las de la semilla. Cada
prueba que crea una preventa propia usa otra pelicula de `PELICULAS_LIBRES`
(o reinicia el escenario).
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx

from kc import fila
from kc.apoyo import Apoyo
from kc.compras import completada
from kc.http import Usuario, esperar_estado, hasta

GERENTE = "gerente1@prueba.kuntur"  # gerencia_comercial: preventa.administrar (E10 §4)
PELICULAS_LIBRES = ("quipu", "kuntur", "robotito", "selva", "casona", "noche", "andes")

# V03 §3.1-3.2: la sala 9 de LOL es Prime, 60 butacas en 6 filas de 10 (segmentos 5 + 5;
# F-1 silla de ruedas con F-2 acompanante).
SALA_PRIME_LOL = 9
FILAS_PRIME = "ABCDEF"
_contador_prime = 0


def _preventa(cuerpo: Any) -> dict[str, Any]:
    return cuerpo.get("preventa", cuerpo) if isinstance(cuerpo, dict) else cuerpo


def id_de_ambito(ambito: str) -> str:
    assert ambito.startswith("preventa-"), f"no es un ambito de preventa (E02 §6): {ambito}"
    return ambito.removeprefix("preventa-")


# --- administracion (E07 §5) ----------------------------------------------------------------
def gerencia(apoyo: Apoyo) -> Usuario:
    return apoyo.personal(GERENTE)


def cuerpo_preventa(
    pelicula_id: str,
    funcion_ids: list[str],
    inicia_en: str,
    ritmo: int = 60,
    max_compra: int = 10,
    max_cuenta: int = 6,
    nombre: str | None = None,
) -> dict[str, Any]:
    return {
        "pelicula_id": pelicula_id,
        "nombre": nombre or f"Preventa de prueba {uuid.uuid4().hex[:6]}",
        "inicia_en": inicia_en,
        "ritmo_admision_por_min": ritmo,
        "max_asientos_por_compra": max_compra,
        "max_asientos_por_cuenta": max_cuenta,
        "funcion_ids": funcion_ids,
    }


def crear(ger: Usuario, cuerpo: dict[str, Any]) -> httpx.Response:
    return ger.post("/admin/preventas", json=cuerpo)


def crear_ok(ger: Usuario, cuerpo: dict[str, Any]) -> dict[str, Any]:
    return _preventa(esperar_estado(crear(ger, cuerpo), 201))


def modificar(ger: Usuario, preventa_id: str, **campos: Any) -> httpx.Response:
    return ger.patch(f"/admin/preventas/{preventa_id}", json=campos)


def cambiar_ritmo(ger: Usuario, preventa_id: str, ritmo: int) -> dict[str, Any]:
    r = ger.put(f"/admin/preventas/{preventa_id}/ritmo", json={"ritmo_admision_por_min": ritmo})
    return _preventa(esperar_estado(r, 200))


def cerrar(ger: Usuario, preventa_id: str) -> httpx.Response:
    return ger.post(f"/admin/preventas/{preventa_id}/cierre")


def listar(ger: Usuario) -> list[dict[str, Any]]:
    cuerpo = esperar_estado(ger.get("/admin/preventas"), 200)
    return list(cuerpo["items"] if isinstance(cuerpo, dict) else cuerpo)


# --- funciones con preventa propia (V03 §2) ------------------------------------------------------
def funcion_con_preventa(
    apoyo: Apoyo,
    pelicula: str,
    ritmo: int = 60,
    max_compra: int = 10,
    max_cuenta: int = 10,
    abre_en_seg: int = 0,
    **funcion: Any,
) -> dict[str, Any]:
    """`POST /api/prueba/funciones` con `preventa`. Devuelve `{funcion_id, preventa_id,
    ambito_fila, asientos, por_etiqueta}`. Con `abre_en_seg <= 0` la preventa ya
    debio abrir: la abre el primer script de la fila o el `tick` (E09 §6.3).

    V03 no dice en que `estado` se pide la funcion de una preventa. Se pide
    `programada` (E09 §6.3: `admitir_fila` la pasa a `en_preventa` al abrir)."""
    funcion.setdefault("estado", "programada")
    fn = apoyo.funcion(
        pelicula=pelicula,
        preventa={
            "inicia_en_seg": abre_en_seg,
            "ritmo_admision_por_min": ritmo,
            "max_asientos_por_compra": max_compra,
            "max_asientos_por_cuenta": max_cuenta,
        },
        **funcion,
    )
    assert str(fn.get("ambito_fila", "")).startswith("preventa-"), f"sin ambito de preventa: {fn}"
    assert fn.get("preventa_id"), f"sin preventa_id: {fn}"
    return fn


def funcion_prime(apoyo: Apoyo, pelicula: str, **kw: Any) -> dict[str, Any]:
    """Preventa de una sola funcion de 60 butacas (Prime, LOL 9) lejos de la cartelera
    semilla: dia 30 en adelante, una por dia (RN-02)."""
    global _contador_prime
    k = _contador_prime
    _contador_prime += 1
    kw.setdefault("sala", SALA_PRIME_LOL)
    kw.setdefault("inicia_en_seg", (30 + k) * 86400 + 3600)
    fn = funcion_con_preventa(apoyo, pelicula, **kw)
    assert len(fn["asientos"]) == 60, f"la sala Prime debe tener 60 butacas: {len(fn['asientos'])}"
    return fn


def esperar_abierta(fn: dict[str, Any], maximo_s: float = 10) -> dict[str, Any]:
    """Estado publico `abierta` (la cache es de 1 s; el `tick` corre cada 1 s)."""
    return fila.esperar_estado_fila(fn["ambito_fila"], lambda e: e["estado"] == "abierta", maximo_s)


def esperar_en_preventa(fn: dict[str, Any], maximo_s: float = 20) -> dict[str, Any]:
    """`GET /funciones/{id}` muestra `en_preventa` (cache de 10 s)."""
    publico = Usuario(etiqueta="preventa")

    def leer() -> dict[str, Any] | None:
        d = esperar_estado(publico.get(f"/funciones/{fn['funcion_id']}"), 200)
        return d if d.get("estado") == "en_preventa" else None

    return hasta(leer, maximo_s, cada_s=1, mensaje=f"funcion {fn['funcion_id']} en_preventa")


# --- vender ------------------------------------------------------------------------------------
def filas_prime(fila_: str) -> list[str]:
    return [f"{fila_}-{n}" for n in range(1, 11)]


def vender_filas(apoyo: Apoyo, fn: dict[str, Any], filas: str) -> list[dict[str, Any]]:
    """Vende filas enteras de la sala Prime, una cuenta por fila (10 asientos: no deja
    ninguno aislado, RN-11, e incluye la pareja de F-1, S-14). Cada cuenta recibe pase
    del ambito de la preventa (V03 §2 `pases`) y compra con el atajo de V03 §2."""
    usuarios = fila.clientes(apoyo, len(filas))
    apoyo.pases(fn["ambito_fila"], [str(u.datos["cuenta_id"]) for u in usuarios])
    return [
        completada(apoyo, u, str(fn["funcion_id"]), filas_prime(f), tipos=tipos_fila_prime(f))
        for u, f in zip(usuarios, filas, strict=True)
    ]


def tipos_fila_prime(fila_: str) -> list[str] | None:
    """F-1 es `silla_ruedas` en la sala Prime (V03 §3.2) y solo admite `discapacidad`
    (E07 §6.1); su acompanante F-2 va como `adulto` (RN-08, S-14). Duda 215."""
    if fila_ != "F":
        return None
    return ["discapacidad"] + ["adulto"] * 9
