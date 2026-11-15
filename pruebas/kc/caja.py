"""Taquilla y caja (E07 §6, §11; E09 §5.3 efectivo, §17.2 arqueo, §17.3 regularizacion).

La venta en taquilla usa los mismos `POST /apartados`, `POST /compras` y
`POST /compras/{id}/pagos` que la web; el servidor deduce el canal por el rol
(E07 §11). Hay un solo cajero por sede en la semilla (V03 §3.5) y un turno
abierto por cajero: por eso `Caja` recuerda los apartados que crea y, al
cerrar, los libera, para que una prueba que falle a mitad no impida abrir el
turno de la siguiente.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import httpx

from kc.apoyo import Apoyo
from kc.asientos import apartar
from kc.compras import _compra, cuerpo_compra, forzar
from kc.http import Usuario, codigo, describir, esperar_estado
from kc.simulador import Simulador

CAJERO = {"LOL": "cajero.lol@prueba.kuntur", "CUS": "cajero.cus@prueba.kuntur"}


def soles(texto: str) -> Decimal:
    """Dinero de la API (`"18.50"`) a `Decimal` (nunca float)."""
    return Decimal(texto)


def texto(valor: Decimal) -> str:
    return f"{valor.quantize(Decimal('0.01'))}"


class Caja:
    """Sesion de cajero (`POST /api/prueba/sesiones-personal`, con segundo
    factor ya verificado) y lo que hace en su turno."""

    def __init__(self, apoyo: Apoyo, sede: str = "LOL") -> None:
        self.apoyo = apoyo
        self.sede = sede
        self.u: Usuario = apoyo.personal(CAJERO[sede])
        self.apartados: list[str] = []

    # --- turno (E07 §11) ------------------------------------------------------------
    def abrir(self, fondo: str = "200.00") -> httpx.Response:
        return self.u.post("/taquilla/turnos", json={"fondo_inicial": fondo})

    def abrir_ok(self, fondo: str = "200.00") -> dict[str, Any]:
        return esperar_estado(self.abrir(fondo), 201)

    def actual(self) -> httpx.Response:
        return self.u.get("/taquilla/turnos/actual")

    def actual_ok(self) -> dict[str, Any]:
        return esperar_estado(self.actual(), 200)

    def cerrar(self, efectivo_contado: str, motivo: str | None = None) -> httpx.Response:
        cuerpo: dict[str, Any] = {"efectivo_contado": efectivo_contado}
        if motivo is not None:
            cuerpo["motivo_diferencia"] = motivo
        return self.u.post("/taquilla/turnos/actual/cierre", json=cuerpo)

    def liberar_apartados(self) -> None:
        for ap_id in self.apartados:
            self.u.delete(f"/apartados/{ap_id}")
        self.apartados.clear()

    def cerrar_si_hay(self) -> None:
        """Deja al cajero sin turno: libera sus apartados y cierra contando
        exactamente lo esperado. No falla si no habia turno."""
        r = self.actual()
        if r.status_code != 200:
            return
        self.liberar_apartados()
        esperado = r.json()["efectivo_esperado"]
        self.cerrar(esperado, "Cierre de limpieza de la prueba")

    def turno_nuevo(self, fondo: str = "200.00") -> dict[str, Any]:
        self.cerrar_si_hay()
        return self.abrir_ok(fondo)

    # --- venta (E07 §6, §6.3) -----------------------------------------------------------
    def apartar(self, funcion_id: str, asiento_ids: list[str]) -> httpx.Response:
        r = apartar(self.u, funcion_id, asiento_ids)
        if r.status_code == 201:
            cuerpo = r.json()
            self.apartados.append(str(cuerpo.get("apartado", cuerpo)["id"]))
        return r

    def apartar_ok(self, funcion_id: str, asiento_ids: list[str]) -> dict[str, Any]:
        cuerpo = esperar_estado(self.apartar(funcion_id, asiento_ids), 201)
        return cuerpo.get("apartado", cuerpo)

    def crear(
        self,
        apartado: dict[str, Any],
        tipos: list[str] | None = None,
        comprobante: dict[str, Any] | None = None,
        correo_entrega: str | None = None,
    ) -> dict[str, Any]:
        cuerpo = cuerpo_compra(apartado, tipos, comprobante)
        cuerpo["correo_entrega"] = correo_entrega
        c = _compra(esperar_estado(self.u.post("/compras", json=cuerpo), 201))
        assert c["estado"] == "iniciada", c
        return c

    def pagar_efectivo(self, compra_id: str, monto_recibido: str, clave: str | None = None) -> httpx.Response:
        return self.u.post(
            f"/compras/{compra_id}/pagos",
            json={"medio": "efectivo", "monto_recibido": monto_recibido},
            headers={"Idempotency-Key": clave or str(uuid.uuid4())},
        )

    def pagar_con(self, compra_id: str, medio: str, valor: str | None = None) -> httpx.Response:
        """Yape o tarjeta en taquilla: el token se pide a la pasarela, como la web."""
        valor = valor or ("123456" if medio == "yape" else "4111111111111111")
        token = Simulador().tokenizar(medio, valor)
        return self.u.post(
            f"/compras/{compra_id}/pagos",
            json={"medio": medio, "token": token},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )

    def vender(
        self,
        funcion_id: str,
        asiento_ids: list[str],
        tipos: list[str] | None = None,
        medio: str = "efectivo",
        monto_recibido: str | None = None,
        correo_entrega: str | None = None,
    ) -> dict[str, Any]:
        """Apartar → comprar → pagar. Efectivo: si no se da `monto_recibido`,
        se entrega el total exacto. Devuelve la compra `completada`."""
        ap = self.apartar_ok(funcion_id, asiento_ids)
        c = self.crear(ap, tipos, correo_entrega=correo_entrega)
        if medio == "efectivo":
            r = self.pagar_efectivo(c["id"], monto_recibido or c["total"])
        else:
            r = self.pagar_con(c["id"], medio)
        pagada = _compra(esperar_estado(r, 200))
        assert pagada["estado"] == "completada", describir(r)
        self.apartados = [a for a in self.apartados if a != ap["id"]]
        return pagada

    # --- busqueda, reembolso y regularizacion -------------------------------------------
    def buscar(self, codigo_compra: str) -> httpx.Response:
        return self.u.get("/taquilla/compras", params={"codigo": codigo_compra})

    def cancelar(self, compra_id: str) -> httpx.Response:
        return self.u.post(f"/compras/{compra_id}/cancelacion")

    def reembolso_pendiente_en_taquilla(self, compra_id: str, maximo_s: float = 30) -> dict[str, Any]:
        """Tras cancelar una compra en efectivo, `procesar_reembolsos` deja el
        reembolso `pendiente_en_taquilla` (E09 §5.8)."""
        import time

        limite = time.monotonic() + maximo_s
        while True:
            forzar(self.apoyo, "procesar_reembolsos")
            c = _compra(esperar_estado(self.u.get(f"/compras/{compra_id}"), 200))
            for r in c.get("reembolsos", []):
                if r.get("estado") == "pendiente_en_taquilla":
                    return r
            assert time.monotonic() < limite, f"sin reembolso pendiente_en_taquilla: {c.get('reembolsos')}"
            time.sleep(1)

    def pagar_reembolso(self, reembolso_id: str) -> httpx.Response:
        return self.u.post(f"/taquilla/reembolsos/{reembolso_id}/pago-en-efectivo")

    def regularizar(self, entrada_id: str) -> httpx.Response:
        return self.u.post(f"/taquilla/entradas/{entrada_id}/regularizacion")

    def cerrar_sesion(self) -> None:
        self.u.cerrar()


def es(r: httpx.Response, codigo_esperado: str) -> bool:
    return codigo(r) == codigo_esperado
