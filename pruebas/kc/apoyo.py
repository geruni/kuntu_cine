"""API de apoyo a pruebas (`/api/prueba/*`, V03 §2) y datos semilla (V03 §3)."""

from __future__ import annotations

import re
import uuid
from typing import Any

import httpx

from kc import config
from kc.http import Usuario, describir, esperar_estado, hasta

ALIAS_FUNCION_SALA = {
    # alias de V03 §3.6 -> (sede, sala); sirve para hallar ids de salas por la API publica
    "fn_normal": ("LOL", 1),
    "fn_segunda": ("LOL", 2),
    "fn_lunes": ("LOL", 3),
    "fn_pronto": ("LOL", 4),
    "fn_ingreso": ("LOL", 5),
    "fn_m18": ("LOL", 6),
    "fn_empezada": ("LOL", 7),
    "fn_3d": ("LOL", 8),
    "fn_prime": ("LOL", 9),
    "fn_cusco": ("CUS", 1),
    "fn_tardia": ("CUS", 2),
}


def _id(valor: Any) -> str:
    if isinstance(valor, str):
        return valor
    if isinstance(valor, dict):
        for clave in ("id", "funcion_id", "cuenta_id", "sede_id", "sala_id", "pelicula_id"):
            if clave in valor:
                return str(valor[clave])
    raise AssertionError(f"no se reconoce un identificador en {valor!r}")


def _buscar(coleccion: Any, alias: str, *campos: str) -> Any | None:
    """`GET /semilla` da "el identificador de cada alias"; V03 no fija si es
    un objeto alias -> id o una lista de objetos. Se aceptan ambas formas."""
    if isinstance(coleccion, dict):
        for clave in (alias, alias.lower(), alias.upper()):
            if clave in coleccion:
                return coleccion[clave]
        return None
    if isinstance(coleccion, list):
        for elem in coleccion:
            if isinstance(elem, dict):
                for campo in ("alias", "codigo", "correo", *campos):
                    if str(elem.get(campo, "")).lower() == alias.lower():
                        return elem
    return None


class Apoyo:
    def __init__(self) -> None:
        self.http = httpx.Client(
            base_url=config.PRUEBA,
            verify=config.verificar_tls(),
            timeout=600.0,
            headers={"X-KC-Clave-Prueba": config.clave_prueba(), "X-KC-Origen-Simulado": "apoyo-pruebas"},
        )
        self._semilla: dict[str, Any] | None = None
        self._publico = Usuario(etiqueta="publico")

    # --- control del entorno --------------------------------------------
    def reinicio(self, escenario: str = "base") -> dict[str, Any]:
        r = self.http.post("/reinicio", json={"escenario": escenario})
        cuerpo = esperar_estado(r, 200)
        self._semilla = None
        return cuerpo

    def semilla(self) -> dict[str, Any]:
        if self._semilla is None:
            self._semilla = esperar_estado(self.http.get("/semilla"), 200)
        return self._semilla

    def reloj(self) -> dict[str, Any]:
        return esperar_estado(self.http.get("/reloj"), 200)

    def avanzar(self, segundos: int) -> dict[str, Any]:
        return esperar_estado(self.http.post("/reloj", json={"avanzar_seg": segundos}), 200)

    def trabajo(self, nombre: str) -> dict[str, Any]:
        return esperar_estado(self.http.post(f"/trabajos/{nombre}"), 200)

    def invariantes(self) -> dict[str, Any]:
        return esperar_estado(self.http.get("/invariantes"), 200)

    # --- sesiones ---------------------------------------------------------
    def sesiones(
        self, correos: list[str] | None = None, cantidad: int | None = None, prefijo: str = ""
    ) -> list[Usuario]:
        cuerpo: dict[str, Any] = (
            {"correos": correos} if correos else {"cantidad": cantidad, "prefijo": prefijo}
        )
        datos = esperar_estado(self.http.post("/sesiones", json=cuerpo), 200)
        usuarios = []
        for item in datos["items"]:
            u = Usuario(item["cookie_sesion"], item.get("csrf"), etiqueta=item.get("correo", ""))
            u.datos.update(item)
            usuarios.append(u)
        return usuarios

    def cliente_nuevo(self, prefijo: str = "cli") -> Usuario:
        correo = f"{prefijo}-{uuid.uuid4().hex[:10]}@prueba.kuntur"
        return self.sesiones(correos=[correo])[0]

    def personal(self, correo: str) -> Usuario:
        datos = esperar_estado(self.http.post("/sesiones-personal", json={"correo": correo}), 200)
        u = Usuario(datos["cookie_sesion"], datos.get("csrf"), etiqueta=correo)
        u.datos.update(datos)
        return u

    def pases(self, ambito: str, cuenta_ids: list[str]) -> None:
        r = self.http.post("/pases", json={"ambito": ambito, "cuenta_ids": cuenta_ids})
        assert r.status_code in (200, 201, 204), describir(r)

    def ultimo_codigo(self, correo: str, maximo_s: float = 30) -> str:
        """Ultimo codigo de acceso enviado a `correo` (V03 §2). La forma de la
        respuesta no esta fijada: se toma el campo `codigo` o el primer numero
        de 6 digitos."""

        def leer() -> str | None:
            r = self.http.get("/codigos-acceso", params={"correo": correo})
            if r.status_code != 200:
                return None
            cuerpo = r.json()
            if isinstance(cuerpo, dict) and isinstance(cuerpo.get("codigo"), str):
                return cuerpo["codigo"]
            m = re.search(r"\b\d{6}\b", r.text)
            return m.group(0) if m else None

        return hasta(leer, maximo_s, mensaje=f"codigo de acceso para {correo}")

    # --- datos semilla ------------------------------------------------------
    def funcion_id(self, alias: str) -> str:
        valor = _buscar(self.semilla().get("funciones"), alias)
        assert valor is not None, f"la semilla no trae la funcion {alias}"
        return _id(valor)

    def pelicula_id(self, alias: str) -> str:
        valor = _buscar(self.semilla().get("peliculas"), alias, "titulo")
        assert valor is not None, f"la semilla no trae la pelicula {alias}"
        return _id(valor)

    def sede_id(self, codigo: str) -> str:
        valor = _buscar(self.semilla().get("sedes"), codigo)
        if valor is not None:
            return _id(valor)
        cuerpo = esperar_estado(self._publico.get("/sedes"), 200)
        for s in cuerpo["items"]:
            if s["codigo"] == codigo:
                return str(s["id"])
        raise AssertionError(f"no existe la sede {codigo}")

    def sala_id(self, sede: str, numero: int) -> str:
        salas = self.semilla().get("salas")
        for alias in (f"{sede}-{numero}", f"{sede}_{numero}", f"{sede}/{numero}", f"{sede}{numero}"):
            valor = _buscar(salas, alias)
            if valor is not None:
                return _id(valor)
        if isinstance(salas, list):
            sede_id = self.sede_id(sede)
            for s in salas:
                if (
                    isinstance(s, dict)
                    and s.get("numero") == numero
                    and (s.get("sede_codigo") == sede or str(s.get("sede_id")) == sede_id)
                ):
                    return _id(s)
        # Respaldo: la sala de una funcion con alias (funcion_resumen trae sala.id).
        for alias, (s_sede, s_num) in ALIAS_FUNCION_SALA.items():
            if (s_sede, s_num) == (sede, numero):
                det = esperar_estado(self._publico.get(f"/funciones/{self.funcion_id(alias)}"), 200)
                return str(det["sala"]["id"])
        raise AssertionError(f"no se encontro la sala {sede}-{numero} en la semilla")

    def cuenta_id(self, correo: str) -> str:
        valor = _buscar(self.semilla().get("cuentas"), correo)
        if valor is not None:
            return _id(valor)
        return str(self.personal(correo).datos["cuenta_id"])

    # --- funciones propias de una prueba (V03 §2, POST /funciones) -------------
    def funcion(
        self,
        pelicula: str = "andes",
        sede: str = "LOL",
        sala: int | None = None,
        inicia_en_seg: int | None = None,
        estado: str = "en_venta",
        **extra: Any,
    ) -> dict[str, Any]:
        """Funcion nueva y vacia. Sin sala ni inicio, reparte en las salas
        regulares 1 a 7 de LOL desde el dia 20 en adelante, un dia distinto por
        cada 7 funciones: asi nunca choca con la cartelera semilla ni con otra
        funcion de la misma prueba (RN-02). Devuelve tambien `por_etiqueta`."""
        global _contador_funciones
        if sala is None or inicia_en_seg is None:
            k = _contador_funciones
            _contador_funciones += 1
            sala = sala if sala is not None else 1 + k % 7
            inicia_en_seg = (
                inicia_en_seg if inicia_en_seg is not None else (20 + k // 7) * 86400 + 3600
            )
        cuerpo = {
            "pelicula": pelicula,
            "sede_codigo": sede,
            "sala_numero": sala,
            "inicia_en_seg": inicia_en_seg,
            "estado": estado,
            **extra,
        }
        datos = esperar_estado(self.http.post("/funciones", json=cuerpo), 200, 201)
        datos["por_etiqueta"] = {a["etiqueta"]: a for a in datos["asientos"]}
        return datos


_contador_funciones = 0
