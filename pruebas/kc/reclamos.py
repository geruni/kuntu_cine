"""Libro de Reclamaciones (E07 §10, §10.1; E06 §11; E08 §1.2, §2; RF-CLI-22, RNF-LEG-03).

Plazo: `reclamo_plazo_dias_habiles` = 15 (E02 §10, AV-09) con el reloj de negocio (E03 §7.4).
"Dia habil" no esta definido en la especificacion; A06 (aprendizaje) dice "de lunes a viernes,
sin feriados nacionales" y que la lista de feriados es configuracion. La prueba acepta las dos
lecturas: solo lunes a viernes, o lunes a viernes sin los feriados nacionales de abajo (duda).
"""

from __future__ import annotations

import json
import random
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from kc import correo
from kc.flujos import LIMA
from kc.http import Usuario, esperar_estado, hasta, items

PLAZO_DIAS_HABILES = 15  # E02 §10
RESPUESTA_MIN = 20  # E07 §10: respuesta ≥ 20 caracteres
NUMERO = re.compile(r"^LR-(\d{4})-(\d{6})$")  # E02 §14
SUPERVISOR = {"LOL": "supervisor.lol@prueba.kuntur", "CUS": "supervisor.cus@prueba.kuntur"}
CAMPOS_SEGUIMIENTO = ("numero", "tipo", "estado", "registrado_en", "vence_en", "respuesta", "respondido_en")  # E07 §10

# Feriados nacionales del Peru (Ley 27921 y modificatorias) de 2026 y 2027. Solo se usan para
# aceptar la segunda lectura de "dia habil"; la especificacion no los fija.
FERIADOS = {
    date(2026, 1, 1), date(2026, 4, 2), date(2026, 4, 3), date(2026, 5, 1), date(2026, 6, 7),
    date(2026, 6, 29), date(2026, 7, 23), date(2026, 7, 28), date(2026, 7, 29), date(2026, 8, 6),
    date(2026, 8, 30), date(2026, 10, 8), date(2026, 11, 1), date(2026, 12, 8), date(2026, 12, 9),
    date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 3, 25), date(2027, 3, 26), date(2027, 5, 1), date(2027, 6, 7),
    date(2027, 6, 29), date(2027, 7, 23), date(2027, 7, 28), date(2027, 7, 29), date(2027, 8, 6),
    date(2027, 8, 30), date(2027, 10, 8), date(2027, 11, 1), date(2027, 12, 8), date(2027, 12, 9),
    date(2027, 12, 25),
}


def sumar_dias_habiles(desde: date, n: int, feriados: set[date] = frozenset()) -> date:  # type: ignore[assignment]
    d = desde
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in feriados:
            n -= 1
    return d


def vencimientos_aceptados(registrado_lima: datetime) -> set[date]:
    dia = registrado_lima.date()
    return {sumar_dias_habiles(dia, PLAZO_DIAS_HABILES), sumar_dias_habiles(dia, PLAZO_DIAS_HABILES, FERIADOS)}


# --- datos de un reclamo ----------------------------------------------------------------
def datos_reconocibles() -> dict[str, str]:
    """Valores faciles de buscar en registros y respuestas (V03 §4)."""
    h = uuid.uuid4().hex[:8]
    return {
        "nombre": f"Zoraida Quispehuaman {h}",
        "doc_numero": f"4{random.randint(1000000, 9999999)}",
        "telefono": f"9{random.randint(10000000, 99999999)}",
        "domicilio": f"Jr. Las Retamas {random.randint(100, 999)}, Los Olivos {h}",
        "correo": f"reclamante-{h}@prueba.kuntur",
    }


def cuerpo(sede_id: str, persona: dict[str, str] | None = None, **cambios: Any) -> dict[str, Any]:
    """Hoja de reclamacion completa (E07 §10.1)."""
    p = persona or datos_reconocibles()
    c: dict[str, Any] = {
        "tipo": "reclamo",
        "sede_id": sede_id,
        "nombre": p["nombre"], "doc_tipo": "dni", "doc_numero": p["doc_numero"],
        "domicilio": p["domicilio"], "telefono": p["telefono"], "correo": p["correo"],
        "es_menor": False, "apoderado_nombre": None,
        "bien_tipo": "servicio", "monto_reclamado": "18.00",
        "descripcion": "La funcion empezo 25 minutos tarde y no se informo a los asistentes.",
        "pedido": "Que se devuelva el importe de la entrada y se mejore la puntualidad.",
        "codigo_compra": None,
    }
    c.update(cambios)
    return c


def presentar(u: Usuario, c: dict[str, Any]) -> httpx.Response:
    return u.post("/reclamos", json=c)


def presentar_ok(u: Usuario, c: dict[str, Any]) -> dict[str, Any]:
    r = presentar(u, c)
    creado = esperar_estado(r, 201)
    creado["_correo"] = c["correo"]
    return creado


def seguimiento(u: Usuario, numero: str, codigo_seguimiento: str) -> httpx.Response:
    return u.get(f"/reclamos/{numero}", params={"codigo_seguimiento": codigo_seguimiento})


def seguimiento_ok(u: Usuario, numero: str, codigo_seguimiento: str) -> dict[str, Any]:
    return esperar_estado(seguimiento(u, numero, codigo_seguimiento), 200)


# --- atencion desde la sede ---------------------------------------------------------------
def de_sede(sup: Usuario, estado: str | None = None) -> list[dict[str, Any]]:
    params = {"estado": estado} if estado else {}
    return items(esperar_estado(sup.get("/admin/reclamos", params=params), 200))


def buscar(sup: Usuario, numero: str) -> dict[str, Any] | None:
    return next((x for x in de_sede(sup) if x.get("numero") == numero), None)


def atender(sup: Usuario, reclamo_id: str) -> httpx.Response:
    return sup.post(f"/admin/reclamos/{reclamo_id}/atencion")


def responder(sup: Usuario, reclamo_id: str, respuesta: str) -> httpx.Response:
    return sup.post(f"/admin/reclamos/{reclamo_id}/respuesta", json={"respuesta": respuesta})


# --- correos y bandeja ----------------------------------------------------------------------
def texto_de(mensaje: dict[str, Any]) -> str:
    det = correo.detalle(mensaje["ID"])
    return f"{det.get('Subject', '')}\n{det.get('Text', '')}\n{det.get('HTML', '')}"


def esperar_correo_con(destino: str, contiene: str, maximo_s: float = 30) -> dict[str, Any]:
    """Un correo a `destino` cuyo asunto o cuerpo contiene `contiene` (V03 §6: ≤ 30 s,
    sin forzar `enviar_correos`)."""

    def hay() -> dict[str, Any] | None:
        return next((m for m in correo.mensajes_a(destino) if contiene in texto_de(m)), None)

    return hasta(hay, maximo_s, cada_s=1, mensaje=f"correo a {destino} con {contiene}")


def avisos_de_reclamo(u: Usuario, numero: str, reclamo_id: str | None = None) -> list[dict[str, Any]]:
    """Notificaciones de la bandeja que nombran ese reclamo (por `numero` o por su id en
    `datos`). E08 no fija `tipo` ni `datos` de estas notificaciones (duda 30)."""
    notifs = items(esperar_estado(u.get("/yo/notificaciones", params={"limite": 200}), 200))
    return [n for n in notifs if numero in json.dumps(n) or (reclamo_id and reclamo_id in json.dumps(n))]


def lima(texto: str) -> datetime:
    return datetime.fromisoformat(texto).astimezone(LIMA)
