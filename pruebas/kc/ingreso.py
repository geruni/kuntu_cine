"""Ingreso en puerta, sincronizacion, latidos y aforo (E07 §8; E09 §10).

`Lector` = una sesion de `personal_ingreso` (o supervisor) con un dispositivo
registrado. El `id` del dispositivo lo genera el lector (E07 §8). Las horas que
manda el lector (`ocurrida_en`, `hlc`) se toman del reloj de prueba, para que
sean coherentes cuando una prueba lo adelanta; el servidor decide con su
propio reloj (E09 §10.1).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.asientos import con_pase
from kc.compras import completada
from kc.flujos import ahora_prueba, iso
from kc.http import Usuario, esperar_estado, items

INGRESO = {"LOL": "ingreso.lol@prueba.kuntur", "LOL2": "ingreso2.lol@prueba.kuntur"}
SUPERVISOR = {"LOL": "supervisor.lol@prueba.kuntur", "CUS": "supervisor.cus@prueba.kuntur"}

MOTIVOS = {
    "QR_ILEGIBLE", "FIRMA_INVALIDA", "OTRA_SEDE", "OTRA_FUNCION", "FUERA_DE_HORARIO",
    "ENTRADA_ANULADA", "ENTRADA_EN_REVENTA", "ENTRADA_YA_USADA", "ENTRADA_VENCIDA",
    "ENTRADA_DESCONOCIDA", "ASIENTO_YA_INGRESADO", "ENTRADA_NO_INGRESADA", "SIN_SALIDA_REGISTRADA",
}  # E02 §11, motivos de rechazo en la puerta


class Lector:
    def __init__(self, apoyo: Apoyo, correo: str = INGRESO["LOL"], nombre: str | None = None) -> None:
        self.apoyo = apoyo
        self.correo = correo
        self.u: Usuario = apoyo.personal(correo)
        self.dispositivo_id = str(uuid.uuid4())
        self.nombre = nombre or f"Puerta prueba {self.dispositivo_id[:6]}"
        self._ms = 0
        self._contador = 0

    def renovar_sesion(self) -> None:
        """Tras adelantar el reloj mas de 12 h vence la sesion de personal (V03 §2)."""
        self.u = self.apoyo.personal(self.correo)

    # --- dispositivo y datos del dia --------------------------------------------------
    def registrar(self) -> httpx.Response:
        return self.u.post("/ingreso/dispositivos", json={"id": self.dispositivo_id, "nombre": self.nombre})

    def registrar_ok(self) -> dict[str, Any]:
        return esperar_estado(self.registrar(), 201)

    def funciones(self, sede_id: str) -> httpx.Response:
        return self.u.get("/ingreso/funciones", params={"sede_id": sede_id})

    def manifiesto(self, *funcion_ids: str) -> httpx.Response:
        return self.u.get("/ingreso/manifiesto", params=[("funcion_id", f) for f in funcion_ids])

    def manifiesto_ok(self, *funcion_ids: str) -> dict[str, Any]:
        return esperar_estado(self.manifiesto(*funcion_ids), 200)

    # --- reloj logico hibrido (E09 §10.2, E02 §14) ---------------------------------------
    def hlc(self, instante: datetime | None = None) -> str:
        ms = int((instante or ahora_prueba(self.apoyo)).timestamp() * 1000)
        if ms <= self._ms:
            self._contador += 1
        else:
            self._ms, self._contador = ms, 0
        return f"{self._ms:013d}-{self._contador:06d}-{self.dispositivo_id}"

    # --- validacion en linea (E07 §8.2) -------------------------------------------------
    def cuerpo_validacion(
        self, token_qr: str, funciones_activas: list[str], tipo: str = "ingreso", id_: str | None = None
    ) -> dict[str, Any]:
        ahora = ahora_prueba(self.apoyo)
        return {
            "id": id_ or str(uuid.uuid4()),
            "dispositivo_id": self.dispositivo_id,
            "tipo": tipo,
            "token_qr": token_qr,
            "funciones_activas": list(funciones_activas),
            "ocurrida_en": iso(ahora),
            "hlc": self.hlc(ahora),
        }

    def validar(
        self, token_qr: str, funciones_activas: list[str], tipo: str = "ingreso", id_: str | None = None
    ) -> httpx.Response:
        return self.u.post("/ingreso/validaciones", json=self.cuerpo_validacion(token_qr, funciones_activas, tipo, id_))

    def validar_ok(
        self, token_qr: str, funciones_activas: list[str], tipo: str = "ingreso", id_: str | None = None
    ) -> dict[str, Any]:
        """La respuesta es siempre `200` si la peticion es valida (E07 §8.2)."""
        return esperar_estado(self.validar(token_qr, funciones_activas, tipo, id_), 200)

    # --- sin conexion: sincronizacion y latidos (E07 §8.3) -------------------------------
    def hecha_sin_conexion(
        self,
        entrada_id: str,
        funcion_id: str,
        tipo: str = "ingreso",
        resultado: str = "aceptada",
        motivo_rechazo: str | None = None,
    ) -> dict[str, Any]:
        ahora = ahora_prueba(self.apoyo)
        return {
            "id": str(uuid.uuid4()),
            "tipo": tipo,
            "entrada_id": entrada_id,
            "funcion_id": funcion_id,
            "resultado": resultado,
            "motivo_rechazo": motivo_rechazo,
            "ocurrida_en": iso(ahora),
            "hlc": self.hlc(ahora),
        }

    def sincronizar(self, validaciones: list[dict[str, Any]]) -> httpx.Response:
        return self.u.post(
            "/ingreso/sincronizaciones", json={"dispositivo_id": self.dispositivo_id, "validaciones": validaciones}
        )

    def sincronizar_ok(self, validaciones: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Resultados por `id` de validacion."""
        cuerpo = esperar_estado(self.sincronizar(validaciones), 200)
        return {str(r["id"]): r for r in cuerpo["resultados"]}

    def latido(self, pendientes: int, funciones_activas: list[str]) -> httpx.Response:
        return self.u.post(
            "/ingreso/latidos",
            json={"dispositivo_id": self.dispositivo_id, "pendientes": pendientes, "funciones_activas": funciones_activas},
        )

    def cerrar(self) -> None:
        self.u.cerrar()


# --- supervisor (E07 §8) -------------------------------------------------------------
def aforo(sup: Usuario, sede_id: str) -> dict[str, Any]:
    return esperar_estado(sup.get(f"/sedes/{sede_id}/aforo"), 200)


def aforo_de(sup: Usuario, sede_id: str, funcion_id: str) -> dict[str, Any] | None:
    for f in items(aforo(sup, sede_id)):
        if str(f["funcion_id"]) == funcion_id:
            return f
    return None


def dentro(sup: Usuario, sede_id: str, funcion_id: str) -> int:
    """`dentro` de una funcion; 0 si aun no figura (ninguna validacion)."""
    f = aforo_de(sup, sede_id, funcion_id)
    return int(f["dentro"]) if f else 0


def lectores(sup: Usuario, sede_id: str) -> dict[str, Any]:
    return esperar_estado(sup.get(f"/sedes/{sede_id}/lectores"), 200)


def lector_en(cuerpo: dict[str, Any], dispositivo_id: str) -> dict[str, Any] | None:
    return next((x for x in items(cuerpo) if str(x["dispositivo_id"]) == dispositivo_id), None)


# --- entradas para probar ----------------------------------------------------------------
def entradas(
    apoyo: Apoyo,
    funcion_id: str,
    etiquetas: list[str],
    tipos: list[str] | None = None,
    cliente: Usuario | None = None,
) -> tuple[Usuario, dict[str, Any], list[dict[str, Any]]]:
    """Compra `completada` por el atajo de V03 §2 (cliente nuevo con pase).
    Devuelve (cliente, compra, entradas en el orden de `etiquetas`)."""
    if cliente is None:
        (cliente,) = con_pase(apoyo, funcion_id, prefijo="puerta")
    c = completada(apoyo, cliente, funcion_id, etiquetas, tipos)
    por = {e["asiento_etiqueta"]: e for e in c["entradas"]}
    return cliente, c, [por[e] for e in etiquetas]


def entrada_actual(cliente: Usuario, compra_id: str, entrada_id: str) -> dict[str, Any]:
    c = esperar_estado(cliente.get(f"/compras/{compra_id}"), 200)
    c = c.get("compra", c)
    return next(e for e in c["entradas"] if str(e["id"]) == entrada_id)


def en_manifiesto(manifiesto: dict[str, Any], entrada_id: str) -> dict[str, Any] | None:
    for f in manifiesto["funciones"]:
        for e in f["entradas"]:
            if str(e["id"]) == entrada_id:
                return e
    return None


SEGMENTOS = [(1, 4), (5, 11), (12, 15)]  # V03 §3.2, sala regular


class Almacen:
    """Entradas compradas de antemano. `fn_ingreso` y `fn_m18` inician 10 min
    despues del reinicio (V03 §3.6) y la web deja de venderlas al iniciar
    (RN-06), asi que cada archivo compra al empezar todo lo que usara.

    Compra segmentos enteros de una fila (4, 7 y 4 asientos), en una compra
    por segmento y un cliente nuevo por compra: ningun asiento queda aislado
    (RN-11) y ningun pase consumido estorba (S-40)."""

    def __init__(self, apoyo: Apoyo, funcion_id: str, filas: str, tipo: str = "adulto") -> None:
        self.funcion_id = funcion_id
        self.disponibles: list[tuple[Usuario, dict[str, Any], dict[str, Any]]] = []
        for fila in filas:
            for desde, hasta_ in SEGMENTOS:
                etiquetas = [f"{fila}-{n}" for n in range(desde, hasta_ + 1)]
                cliente, compra, ents = entradas(apoyo, funcion_id, etiquetas, [tipo] * len(etiquetas))
                self.disponibles.extend((cliente, compra, e) for e in ents)

    def tomar(self) -> tuple[Usuario, dict[str, Any], dict[str, Any]]:
        assert self.disponibles, f"se acabaron las entradas compradas de {self.funcion_id}"
        return self.disponibles.pop(0)

    def tomar_entrada(self) -> dict[str, Any]:
        return self.tomar()[2]
