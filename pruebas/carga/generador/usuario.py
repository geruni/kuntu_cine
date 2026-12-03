"""Un usuario simulado: su navegador (cookies, CSRF, conexiones) y su recorrido
de compra (V01 §4.1).

Reglas que sigue, igual que la web:
- El cliente nunca envia precios, estados ni resultados de pago (E07 §6.2).
- El pago lleva `Idempotency-Key`; un reintento usa la misma clave (E07 §6.3).
- `202` o `pago.estado = en_proceso`: se consulta la compra, nunca se paga
  con otra clave.
- SSE: protocolo de E08 §3.3 (instantanea al `resincronizar`, instantanea
  cada 30 s, reconexion con espera exponencial).
"""

from __future__ import annotations

import asyncio
import json
import random
import ssl
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

from generador import config
from generador.registro import Registro

LIMA = ZoneInfo(config.ZONA_LIMA)
METODOS_QUE_MODIFICAN = {"POST", "PUT", "PATCH", "DELETE"}
FINALES = {"completada", "reembolsada", "fallida", "expirada"}

# Tiempos de pensar (s) del recorrido "real". `escala` los acorta en la corrida
# de humo. Navegacion corta y fase de mapa larga: asi un recorrido dura ~4 min,
# hace ~8 consultas del mapa (instantanea cada 30 s) y mantiene el SSE ~3,2 min
# (V01 §4.1: 2 000 usuarios y conexiones SSE con 500 llegadas/min).
PENSAR_NAVEGAR = (0.5, 2.0)
PENSAR_ELEGIR = (25.0, 55.0)
PENSAR_TIPOS = (35.0, 65.0)
PENSAR_PAGO = (70.0, 110.0)
PENSAR_ENTRADAS = (5.0, 15.0)
INSTANTANEA_SEG = 30.0


class Fallo(Exception):
    """El recorrido no puede seguir (error del sistema o respuesta inesperada)."""

    def __init__(self, paso: str, detalle: str = "") -> None:
        super().__init__(f"{paso}: {detalle}")
        self.paso = paso


@dataclass
class Respuesta:
    estado: int
    datos: Any
    cabeceras: Any

    @property
    def codigo(self) -> str | None:
        return self.datos.get("codigo") if isinstance(self.datos, dict) else None


@dataclass
class Estado:
    """Contadores compartidos del proceso (para las muestras de cada segundo)."""

    sse_abiertas: int = 0
    usuarios_activos: int = 0
    # False si `POST /filas/general/turnos` aun no existe (T-036, fase 5): se
    # pide el pase con la API de apoyo, como las pruebas de aceptacion.
    fila: bool = True
    sedes: list[dict[str, Any]] = field(default_factory=list)


def _limpiar_cookie(valor: str, nombre: str) -> str:
    valor = valor.strip()
    if valor.startswith(f"{nombre}="):
        valor = valor.split("=", 1)[1]
    return valor.split(";", 1)[0]


def clasificar(estado: int, codigo: str | None) -> str:
    """Clases de V01 §4.1: errores = 5xx, tiempos agotados y conexiones
    rechazadas; no cuentan `409 ASIENTO_NO_DISPONIBLE` ni `429` reintentado."""
    if estado >= 500:
        return "5xx"
    if estado == 429:
        return "429"
    if estado == 409 and codigo in ("ASIENTO_NO_DISPONIBLE", "ASIENTO_AISLADO"):
        return "409_asiento"
    if estado >= 400:
        return "4xx"
    return "ok"


class Usuario:
    def __init__(
        self,
        numero: int,
        sesion: dict[str, Any],
        registro: Registro,
        estado: Estado,
        tls: ssl.SSLContext | bool,
        escala: float = 1.0,
        ambito: str = "general",
        funciones: list[dict[str, Any]] | None = None,
        espera_max: float = 120.0,
    ) -> None:
        # 4.2 (llegada masiva): `ambito` de la preventa y sus funciones; el usuario pide turno
        # primero y, al ser admitido, compra en una de `funciones` sin navegar la cartelera.
        self.ambito = ambito
        self.funciones = funciones
        self.espera_max = espera_max
        self.numero = numero
        self.id = f"u{numero:05d}"
        self.reg = registro
        self.estado = estado
        self.tls = tls
        self.escala = escala
        self.cuenta_id = str(sesion.get("cuenta_id", ""))
        self.cookies: dict[str, str] = {"kc_sesion": _limpiar_cookie(sesion["cookie_sesion"], "kc_sesion")}
        if sesion.get("csrf"):
            self.cookies["kc_csrf"] = _limpiar_cookie(sesion["csrf"], "kc_csrf")
        self.peticiones = 0
        self.http: aiohttp.ClientSession | None = None
        # SSE
        self._sse_tarea: asyncio.Task[None] | None = None
        self._instantanea_tarea: asyncio.Task[None] | None = None
        self._resincronizar = asyncio.Event()
        self._sse_activa = False
        self.sse_abierta_alguna_vez = asyncio.Event()

    # --- utilidades --------------------------------------------------------
    async def pensar(self, rango: tuple[float, float]) -> None:
        await asyncio.sleep(random.uniform(*rango) * self.escala)

    def _cabeceras(self, metodo: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {
            "Origin": config.BASE,
            "Accept": "application/json",
            # Ignorada por el proxy de hoy; con docker-compose.carga.yml (T-039)
            # hace que cada usuario sea un origen distinto (E11 §2.2).
            "X-KC-Origen-Simulado": self.id,
            "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()),
        }
        if metodo in METODOS_QUE_MODIFICAN and "kc_csrf" in self.cookies:
            h["X-KC-CSRF"] = self.cookies["kc_csrf"]
        if extra:
            h.update(extra)
        return h

    def _guardar_cookies(self, r: aiohttp.ClientResponse) -> None:
        for linea in r.headers.getall("Set-Cookie", []):
            par = linea.split(";", 1)[0]
            if "=" not in par:
                continue
            nombre, valor = par.split("=", 1)
            nombre = nombre.strip()
            if nombre not in ("kc_sesion", "kc_csrf"):
                continue
            atributos = linea.lower()
            if valor == "" or "max-age=0" in atributos or "1970" in atributos:
                self.cookies.pop(nombre, None)
            else:
                self.cookies[nombre] = valor.strip()

    async def pedir(
        self,
        metodo: str,
        ruta: str,
        url: str,
        *,
        json_cuerpo: Any = None,
        params: Any = None,
        cabeceras: dict[str, str] | None = None,
        tiempo_max: float = 30.0,
        con_sesion: bool = True,
    ) -> Respuesta:
        """Una peticion medida. `ruta` es el nombre de la metrica (sin ids).
        Un `429` se reintenta tras `Retry-After` (hasta 3 veces); si el
        reintento sale bien, esos `429` no cuentan como error (V01 §4.1)."""
        assert self.http is not None
        pendientes_429: list[list[Any]] = []
        for intento in range(4):
            if con_sesion:
                h = self._cabeceras(metodo, cabeceras)
            else:
                h = dict(cabeceras or {})
                # Sin sesion el usuario sigue siendo un origen distinto: sin esto los
                # 2 000 usuarios comparten el origen del generador en las rutas publicas
                # y el limite por origen (E10 §4, E11 §2.2) los frena a todos (duda 398).
                # Al simulador no: va directo, sin el proxy de Kuntur (V03 §1).
                if not url.startswith(config.SIMULADOR):
                    h.setdefault("X-KC-Origen-Simulado", self.id)
            t = time.time()
            m = time.perf_counter()
            self.peticiones += 1
            try:
                async with self.http.request(
                    metodo, url, json=json_cuerpo, params=params, headers=h,
                    timeout=aiohttp.ClientTimeout(total=tiempo_max),
                ) as r:
                    cuerpo = await r.read()
                    ms = (time.perf_counter() - m) * 1000
                    self._guardar_cookies(r)
                    datos: Any = None
                    if cuerpo and "json" in r.headers.get("Content-Type", ""):
                        try:
                            datos = json.loads(cuerpo)
                        except ValueError:
                            datos = None
                    resp = Respuesta(r.status, datos, r.headers)
            except asyncio.TimeoutError:
                ms = (time.perf_counter() - m) * 1000
                self._volcar_429(pendientes_429, exito=False)
                self.reg.peticiones.writerow([f"{t:.3f}", ruta, f"{ms:.1f}", 0, "tiempo_agotado", "", self.id])
                raise Fallo(ruta, "tiempo agotado") from None
            except (aiohttp.ClientError, OSError) as e:
                ms = (time.perf_counter() - m) * 1000
                self._volcar_429(pendientes_429, exito=False)
                self.reg.peticiones.writerow([f"{t:.3f}", ruta, f"{ms:.1f}", 0, "conexion", type(e).__name__, self.id])
                raise Fallo(ruta, f"conexion: {type(e).__name__}") from None
            clase = clasificar(resp.estado, resp.codigo)
            fila = [f"{t:.3f}", ruta, f"{ms:.1f}", resp.estado, clase, resp.codigo or "", self.id]
            if clase == "429" and intento < 3:
                pendientes_429.append(fila)
                espera = resp.cabeceras.get("Retry-After", "1")
                try:
                    segundos = float(espera)
                except ValueError:
                    segundos = 1.0
                await asyncio.sleep(min(max(segundos, 0.2), 10.0))
                continue
            self._volcar_429(pendientes_429, exito=clase != "429")
            self.reg.peticiones.writerow(fila)
            return resp
        raise AssertionError("inalcanzable")

    def _volcar_429(self, filas: list[list[Any]], exito: bool) -> None:
        for f in filas:
            if exito:
                f[4] = "429_reintentado"
            self.reg.peticiones.writerow(f)
        filas.clear()

    async def api(self, metodo: str, ruta: str, camino: str, **kw: Any) -> Respuesta:
        return await self.pedir(metodo, ruta, f"{config.API}{camino}", **kw)

    # --- SSE (E08 §3) ------------------------------------------------------
    async def _leer_sse(self, funcion_id: str) -> None:
        """Mantiene `GET /eventos?canal=funcion:<id>` abierta y reconecta con
        espera exponencial (1, 2, 4… s, max 15 s) si se corta (E08 §3.3)."""
        assert self.http is not None
        espera = 1.0
        while self._sse_activa:
            h = self._cabeceras("GET", {"Accept": "text/event-stream"})
            t = time.time()
            m = time.perf_counter()
            abierta = False
            motivo = "cliente"
            try:
                async with self.http.get(
                    f"{config.API}/eventos",
                    params=[("canal", f"funcion:{funcion_id}")],
                    headers=h,
                    # sin limite total; el servidor manda un latido cada 15 s
                    timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=45),
                ) as r:
                    ms = (time.perf_counter() - m) * 1000
                    codigo = ""
                    if r.status != 200:
                        try:
                            codigo = (json.loads(await r.read()) or {}).get("codigo", "")
                        except ValueError:
                            codigo = ""
                    clase = clasificar(r.status, codigo)
                    self.reg.peticiones.writerow([f"{t:.3f}", "GET /eventos", f"{ms:.1f}", r.status, clase, codigo, self.id])
                    self.peticiones += 1
                    if r.status != 200:
                        motivo = f"http_{r.status}"
                        raise Fallo("GET /eventos", f"HTTP {r.status} {codigo}")
                    abierta = True
                    espera = 1.0
                    self.estado.sse_abiertas += 1
                    self.sse_abierta_alguna_vez.set()
                    t_abierta = time.time()
                    motivo = "servidor_cerro"
                    try:
                        motivo = await self._consumir(r, funcion_id)
                    except asyncio.CancelledError:
                        motivo = "cliente"
                        raise
                    finally:
                        self.estado.sse_abiertas -= 1
                        self.reg.conexiones.writerow(
                            [self.id, funcion_id, f"{t_abierta:.3f}", f"{time.time():.3f}", motivo]
                        )
            except asyncio.CancelledError:
                raise
            except asyncio.TimeoutError:
                motivo = "tiempo_agotado"
                if not abierta:
                    ms = (time.perf_counter() - m) * 1000
                    self.reg.peticiones.writerow([f"{t:.3f}", "GET /eventos", f"{ms:.1f}", 0, "tiempo_agotado", "", self.id])
                    self.peticiones += 1
            except (aiohttp.ClientError, OSError) as e:
                motivo = f"conexion_{type(e).__name__}"
                if not abierta:
                    ms = (time.perf_counter() - m) * 1000
                    self.reg.peticiones.writerow([f"{t:.3f}", "GET /eventos", f"{ms:.1f}", 0, "conexion", type(e).__name__, self.id])
                    self.peticiones += 1
            except Fallo:
                pass
            if not self._sse_activa:
                return
            if motivo == "fin_duracion_maxima":
                continue  # E08 §3.3 regla 6: reconectar de inmediato
            if motivo == "fin_pase_vencido":
                return
            self.reg.otros.writerow([f"{time.time():.3f}", self.id, "reconexion", motivo])
            await asyncio.sleep(espera * random.uniform(0.8, 1.2))
            espera = min(espera * 2, 15.0)

    async def _consumir(self, r: aiohttp.ClientResponse, funcion_id: str) -> str:
        nombre, datos = "message", []
        async for crudo in r.content:
            linea = crudo.decode("utf-8", "replace").rstrip("\r\n")
            if linea == "":
                if datos:
                    t = time.time()
                    try:
                        cuerpo = json.loads("\n".join(datos))
                    except ValueError:
                        cuerpo = {}
                    fin = self._evento(nombre, cuerpo, t, funcion_id)
                    if fin:
                        return fin
                nombre, datos = "message", []
            elif linea.startswith(":"):
                continue
            elif linea.startswith("event:"):
                nombre = linea[6:].strip()
            elif linea.startswith("data:"):
                datos.append(linea[5:].lstrip())
            if not self._sse_activa:
                return "cliente"
        return "servidor_cerro"

    def _evento(self, nombre: str, cuerpo: dict[str, Any], t: float, funcion_id: str) -> str | None:
        if nombre == "asientos.cambiados":
            cambios = cuerpo.get("cambios") or []
            n = len(cambios)
            for c in cambios:
                self.reg.eventos.writerow(
                    [self.id, funcion_id, c.get("asiento_id"), c.get("estado"), c.get("version"), f"{t:.3f}", n]
                )
        elif nombre == "resincronizar":
            self.reg.otros.writerow([f"{t:.3f}", self.id, nombre, cuerpo.get("motivo", "")])
            self._resincronizar.set()
        elif nombre == "fin":
            motivo = cuerpo.get("motivo", "")
            self.reg.otros.writerow([f"{t:.3f}", self.id, nombre, motivo])
            return f"fin_{motivo}"
        else:
            self.reg.otros.writerow([f"{t:.3f}", self.id, nombre, ""])
        return None

    async def _instantaneas(self, funcion_id: str) -> None:
        """Mapa al `resincronizar` y cada 30 s (E08 §3.3 reglas 1 y 5)."""
        ultima = 0.0
        while self._sse_activa:
            try:
                await asyncio.wait_for(self._resincronizar.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            vence = time.monotonic() - ultima >= INSTANTANEA_SEG * self.escala
            if self._resincronizar.is_set() or vence:
                self._resincronizar.clear()
                ultima = time.monotonic()
                try:
                    await self.mapa(funcion_id)
                except Fallo:
                    pass  # ya quedo registrado; la siguiente instantanea lo reintenta

    async def mapa(self, funcion_id: str) -> dict[str, Any]:
        r = await self.api("GET", "GET /funciones/{id}/mapa", f"/funciones/{funcion_id}/mapa")
        if r.estado != 200:
            raise Fallo("GET /funciones/{id}/mapa", f"HTTP {r.estado} {r.codigo}")
        return r.datos

    async def abrir_vivo(self, funcion_id: str) -> None:
        self._sse_activa = True
        self._sse_tarea = asyncio.create_task(self._leer_sse(funcion_id))
        self._instantanea_tarea = asyncio.create_task(self._instantaneas(funcion_id))

    async def cerrar_vivo(self) -> None:
        self._sse_activa = False
        for tarea in (self._instantanea_tarea, self._sse_tarea):
            if tarea is not None:
                tarea.cancel()
                try:
                    await tarea
                except (asyncio.CancelledError, Exception):
                    pass

    # --- recorrido (V01 §4.1) -----------------------------------------------
    async def recorrido(self, llegada: float, fase: str) -> None:
        info: dict[str, Any] = {
            "resultado": "en_curso", "medio": "", "compra_estado": "", "pago_estado": "",
            "asientos": 0, "intentos_apartar": 0, "funcion_id": "", "compra_id": "",
        }
        self.estado.usuarios_activos += 1
        conector = aiohttp.TCPConnector(ssl=self.tls, limit=6, ttl_dns_cache=300)
        self.http = aiohttp.ClientSession(connector=conector, cookie_jar=aiohttp.DummyCookieJar())
        try:
            await self._recorrido(info)
        except Fallo as f:
            info["resultado"] = f"error:{f.paso}"
        except asyncio.CancelledError:
            info["resultado"] = "cancelado"
        except Exception as e:  # error del generador: queda visible en el informe
            info["resultado"] = f"generador:{type(e).__name__}:{e}"[:200]
        finally:
            await self.cerrar_vivo()
            await self.http.close()
            self.estado.usuarios_activos -= 1
            self.reg.recorridos.writerow([
                self.id, f"{llegada:.3f}", f"{time.time():.3f}", fase, info["resultado"], info["medio"],
                info["compra_estado"], info["pago_estado"], self.peticiones, info["asientos"],
                info["intentos_apartar"], info["funcion_id"], info["compra_id"],
            ])

    async def _navegar(self) -> list[dict[str, Any]]:
        """Cartelera y fichas (~26 peticiones). Devuelve las funciones vistas
        que se pueden comprar en la web por el ambito `general`."""
        sedes = self.estado.sedes
        r = await self.api("GET", "GET /sedes", "/sedes", con_sesion=False)
        if r.estado == 200 and isinstance(r.datos, dict):
            todas = r.datos.get("items", [])
            preferidas = [s for s in todas if s.get("codigo") in ("LOL", "SMG")]
            sedes = preferidas or todas
        if not sedes:
            raise Fallo("GET /sedes", f"HTTP {r.estado} sin sedes")
        hoy = datetime.now(LIMA).date()
        candidatas: dict[str, dict[str, Any]] = {}
        for vuelta in range(12):
            if vuelta >= 8 and candidatas:
                break
            await self.pensar(PENSAR_NAVEGAR)
            sede = random.choice(sedes)
            fecha = (hoy + timedelta(days=random.randint(0, 6))).isoformat()
            r = await self.api("GET", "GET /cartelera", "/cartelera",
                               params={"sede_id": sede["id"], "fecha": fecha}, con_sesion=False)
            if r.estado != 200:
                raise Fallo("GET /cartelera", f"HTTP {r.estado} {r.codigo}")
            peliculas = [p for p in (r.datos or {}).get("peliculas", []) if p.get("funciones")]
            if not peliculas:
                continue
            p = random.choice(peliculas)
            await self.pensar(PENSAR_NAVEGAR)
            pid = p["pelicula"]["id"]
            r = await self.api("GET", "GET /peliculas/{id}", f"/peliculas/{pid}",
                               params={"sede_id": sede["id"], "fecha": fecha}, con_sesion=False)
            if r.estado != 200:
                raise Fallo("GET /peliculas/{id}", f"HTTP {r.estado} {r.codigo}")
            funciones = (r.datos or {}).get("funciones") or p.get("funciones") or []
            vendibles = [f for f in funciones if f.get("estado") == "en_venta" and f.get("venta_web_abierta")]
            if not vendibles:
                continue
            f = random.choice(vendibles)
            await self.pensar(PENSAR_NAVEGAR)
            r = await self.api("GET", "GET /funciones/{id}", f"/funciones/{f['id']}", con_sesion=False)
            if r.estado != 200:
                raise Fallo("GET /funciones/{id}", f"HTTP {r.estado} {r.codigo}")
            d = r.datos or {}
            libres = (d.get("disponibilidad") or {}).get("libres", 0) or 0
            if d.get("ambito_fila", "general") == "general" and d.get("venta_web_abierta") and libres >= 3:
                candidatas[d["id"]] = d
        return list(candidatas.values())

    async def _fila(self, metodo: str, ruta: str, camino: str, t: dict[str, Any]) -> Respuesta:
        """Peticion de fila con hasta 5 reintentos automaticos con espera (V01 §4.2: un error
        visible es una peticion que sigue fallando tras ellos). Un 429 ya lo reintenta `pedir`."""
        espera = 1.0
        for intento in range(6):
            try:
                r = await self.api(metodo, ruta, camino)
                if r.estado < 500:
                    return r
            except Fallo:
                pass
            if intento == 5:
                break
            t["reintentos"] += 1
            await asyncio.sleep(espera + random.uniform(0, 0.5))
            espera = min(espera * 2, 8.0)
        t["error_visible"] = ruta
        raise Fallo(ruta, "error visible tras 5 reintentos")

    async def _turno(self) -> bool:
        """Turno en `self.ambito` y espera hasta ser admitido (E07 §5, reglas 1 a 5).
        Devuelve False si la fila se agoto. En `general` normalmente es inmediato."""
        if not self.estado.fila:
            r = await self.pedir(
                "POST", "POST /api/prueba/pases (en lugar del turno)", f"{config.PRUEBA}/pases",
                json_cuerpo={"ambito": self.ambito, "cuenta_ids": [self.cuenta_id]}, con_sesion=False,
                cabeceras={"X-KC-Clave-Prueba": config.clave_prueba()},
            )
            if r.estado not in (200, 201, 204):
                raise Fallo("POST /api/prueba/pases", f"HTTP {r.estado} {r.codigo}")
            return True
        t: dict[str, Any] = {"llegada": time.time(), "t_turno": "", "inicial": "", "ordinal": "", "t_admitido": "",
                             "t_agotada": "", "reintentos": 0, "error_visible": "", "max_hueco": 0.0, "sondeos": 0}
        base = f"/filas/{self.ambito}"
        try:
            r = await self._fila("POST", "POST /filas/{ambito}/turnos", f"{base}/turnos", t)
            if r.estado == 409 and r.codigo == "FILA_AGOTADA":
                t["t_agotada"] = time.time()
                return False
            if r.estado != 200:
                raise Fallo("POST /filas/{ambito}/turnos", f"HTTP {r.estado} {r.codigo}")
            turno = r.datos or {}
            t["t_turno"], t["inicial"], t["ordinal"] = time.time(), turno.get("estado_turno"), turno.get("ordinal") or ""
            limite = time.monotonic() + self.espera_max
            ultimo_generado, t_ultimo = None, time.time()
            while turno.get("estado_turno") != "admitido":
                if time.monotonic() > limite:
                    raise Fallo("fila", f"sin admitir en {self.espera_max:.0f} s")
                fila = turno.get("fila") or {}
                if fila.get("estado") == "agotada":  # regla 5
                    t["t_agotada"] = time.time()
                    return False
                if turno.get("estado_turno") == "antes_de_apertura":  # regla 4
                    abre = fila.get("abre_en")
                    falta = (datetime.fromisoformat(abre).timestamp() - time.time()) if abre else 2.0
                    await asyncio.sleep(max(falta, 0) + random.uniform(0, 10) if falta > 0 else 2.0)
                    r = await self._fila("GET", "GET /filas/{ambito}/turnos/mio", f"{base}/turnos/mio", t)
                    turno = r.datos or {}
                    t["ordinal"] = turno.get("ordinal") or t["ordinal"]
                    # ESP-03 mide la antiguedad de la posicion mostrada (G04, RNF-ESP-03) y en
                    # `antes_de_apertura` no hay posicion (`ordinal` null, E07 §5): el cliente
                    # solo muestra `abre_en`, que no envejece. El hueco empieza al conocer el
                    # ordinal, no al pedir el turno (duda 399).
                    t_ultimo = time.time()
                    continue
                # reglas 2 y 3: estado publico cada `sondeo_seg` ± 1 s; turnos/mio al llegar el turno
                await asyncio.sleep(float(fila.get("sondeo_seg") or 6) + random.uniform(-1, 1))
                r = await self._fila("GET", "GET /filas/{ambito}/estado", f"{base}/estado", t)
                estado_fila = r.datos or {}
                t["sondeos"] += 1
                if estado_fila.get("generado_en") != ultimo_generado:
                    ahora = time.time()
                    t["max_hueco"] = max(t["max_hueco"], ahora - t_ultimo)
                    ultimo_generado, t_ultimo = estado_fila.get("generado_en"), ahora
                turno = {**turno, "fila": estado_fila}
                if estado_fila.get("estado") == "agotada":
                    continue
                if (estado_fila.get("admitidos_hasta") or 0) >= (turno.get("ordinal") or 10**12):
                    r = await self._fila("GET", "GET /filas/{ambito}/turnos/mio", f"{base}/turnos/mio", t)
                    turno = {**(r.datos or {}), "fila": estado_fila}
            t["t_admitido"] = time.time()
            return True
        finally:
            self.reg.turnos.writerow([
                self.id, self.ambito, f"{t['llegada']:.3f}", f"{t['t_turno']:.3f}" if t["t_turno"] else "",
                t["inicial"], t["ordinal"], f"{t['t_admitido']:.3f}" if t["t_admitido"] else "",
                f"{t['t_agotada']:.3f}" if t["t_agotada"] else "", t["reintentos"], t["error_visible"],
                f"{t['max_hueco']:.1f}", t["sondeos"],
            ])

    async def _apartar(self, funcion_id: str, info: dict[str, Any]) -> dict[str, Any] | None:
        """Sugerencia de 2 o 3 y apartar; si 409, otra sugerencia (max 3 veces)."""
        cantidad = random.choice((2, 3))
        for intento in range(1, 4):
            info["intentos_apartar"] = intento
            r = await self.api("POST", "POST /funciones/{id}/sugerencias", f"/funciones/{funcion_id}/sugerencias",
                               json_cuerpo={"cantidad": cantidad, "preferencia": "centro"})
            if r.estado != 200:
                raise Fallo("POST /funciones/{id}/sugerencias", f"HTTP {r.estado} {r.codigo}")
            ids = (r.datos or {}).get("asiento_ids") or []
            if not ids:
                info["resultado"] = f"sin_asientos:{(r.datos or {}).get('motivo')}"
                return None
            t_envio = time.time()
            r = await self.api("POST", "POST /apartados", "/apartados",
                               json_cuerpo={"funcion_id": funcion_id, "asiento_ids": ids})
            t_resp = time.time()
            if r.estado == 201:
                ap = r.datos.get("apartado", r.datos) if isinstance(r.datos, dict) else r.datos
                for a in ap.get("asientos", []):
                    self.reg.apartados.writerow(
                        [self.id, funcion_id, a.get("asiento_id"), f"{t_envio:.3f}", f"{t_resp:.3f}"]
                    )
                return ap
            if r.estado == 409 and r.codigo in ("ASIENTO_NO_DISPONIBLE", "ASIENTO_AISLADO"):
                continue
            raise Fallo("POST /apartados", f"HTTP {r.estado} {r.codigo}")
        info["resultado"] = "sin_asientos:409_x3"
        return None

    async def _pagar(self, compra_id: str, info: dict[str, Any]) -> dict[str, Any]:
        medio = random.choice(("yape", "tarjeta"))
        info["medio"] = medio
        if medio == "yape":
            cuerpo_tok = {"medio": "yape", "celular": "987654321", "codigo": "123456"}
        else:
            cuerpo_tok = {"medio": "tarjeta", "numero": "4111111111111111", "vencimiento": "12/30",
                          "cvv": "123", "titular": "PERSONA DE CARGA"}
        r = await self.pedir("POST", "POST simulador /pasarela/v1/tokens", f"{config.SIMULADOR}/pasarela/v1/tokens",
                             json_cuerpo=cuerpo_tok, con_sesion=False,
                             cabeceras={"Authorization": f"Bearer {config.clave_pasarela()}"})
        if r.estado != 201:
            raise Fallo("POST simulador /pasarela/v1/tokens", f"HTTP {r.estado}")
        token = r.datos["token"]
        clave = str(uuid.uuid4())
        compra: dict[str, Any] = {}
        for intento in range(4):
            r = await self.api("POST", "POST /compras/{id}/pagos", f"/compras/{compra_id}/pagos",
                               json_cuerpo={"medio": medio, "token": token},
                               cabeceras={"Idempotency-Key": clave}, tiempo_max=40.0)
            if r.estado in (200, 202):
                compra = r.datos.get("compra", r.datos) if isinstance(r.datos, dict) else {}
                break
            # misma clave en ambos casos: el reintento nunca cobra dos veces (RN-24)
            if r.estado == 409 and r.codigo == "IDEMPOTENCIA_EN_CURSO" and intento < 3:
                await asyncio.sleep(1.0)
                continue
            if r.estado == 503 and r.codigo == "PASARELA_NO_DISPONIBLE" and intento < 3:
                await asyncio.sleep(float(r.cabeceras.get("Retry-After", "5") or 5))
                continue
            raise Fallo("POST /compras/{id}/pagos", f"HTTP {r.estado} {r.codigo}")
        return compra

    async def _recorrido(self, info: dict[str, Any]) -> None:
        if self.funciones is not None:
            # 4.2: primero la fila de la preventa; al ser admitido, una de sus funciones.
            if not await self._turno():
                info["resultado"] = "agotada"
                return
            fn = random.choice(self.funciones)
        else:
            candidatas = await self._navegar()
            if not candidatas:
                info["resultado"] = "sin_funcion"
                return
            pesos = [max(1, (c.get("disponibilidad") or {}).get("libres", 1)) for c in candidatas]
            fn = random.choices(candidatas, weights=pesos)[0]
            await self._turno()
        funcion_id = fn["id"]
        info["funcion_id"] = funcion_id

        await self.abrir_vivo(funcion_id)  # la primera instantanea la pide el `resincronizar`
        try:
            await asyncio.wait_for(self.sse_abierta_alguna_vez.wait(), timeout=15)
        except asyncio.TimeoutError:
            pass  # sigue sin SSE (queda registrado); la web tambien seguiria
        await self.pensar(PENSAR_ELEGIR)

        ap = await self._apartar(funcion_id, info)
        if ap is None:
            return
        info["asientos"] = len(ap.get("asientos", []))
        await self.pensar(PENSAR_TIPOS)

        cuerpo = {
            "apartado_id": ap["id"],
            "items": [{"asiento_id": a["asiento_id"], "tipo_entrada": "adulto"} for a in ap["asientos"]],
            "comprobante": {"tipo": "boleta", "dni": None},
            "correo_entrega": None,
        }
        r = await self.api("POST", "POST /compras", "/compras", json_cuerpo=cuerpo)
        if r.estado != 201:
            raise Fallo("POST /compras", f"HTTP {r.estado} {r.codigo}")
        compra = r.datos.get("compra", r.datos)
        compra_id = compra["id"]
        info["compra_id"] = compra_id
        await self.pensar(PENSAR_PAGO)

        compra = await self._pagar(compra_id, info)
        info["compra_estado"] = compra.get("estado", "")
        info["pago_estado"] = (compra.get("pago") or {}).get("estado", "")

        # consultar la compra; si aun no termina, como la web: consultar hasta 60 s
        limite = time.monotonic() + 60
        while True:
            r = await self.api("GET", "GET /compras/{id}", f"/compras/{compra_id}")
            if r.estado != 200:
                raise Fallo("GET /compras/{id}", f"HTTP {r.estado} {r.codigo}")
            compra = r.datos.get("compra", r.datos)
            info["compra_estado"] = compra.get("estado", "")
            info["pago_estado"] = (compra.get("pago") or {}).get("estado", "")
            if info["compra_estado"] in FINALES or time.monotonic() > limite:
                break
            await asyncio.sleep(2.0)
        if info["compra_estado"] in FINALES:
            # E08 §3.3 regla 6: compra en estado final -> el pase se consumio
            # (S-40); la web cierra el canal `funcion` y deja de pedir el mapa.
            await self.cerrar_vivo()

        await self.pensar(PENSAR_ENTRADAS)
        r = await self.api("GET", "GET /yo/entradas", "/yo/entradas")
        if r.estado != 200:
            raise Fallo("GET /yo/entradas", f"HTTP {r.estado} {r.codigo}")
        info["resultado"] = "completada" if info["compra_estado"] == "completada" else f"no_completada:{info['compra_estado']}"
