# Incidencia: 4.1 "después" no mide el sistema (el generador comparte un solo origen)

Corrida del 2026-12-03, 05:54 a 06:15 UTC, commit `dccd04a` (rama `t-053-rendimiento`), perfil
`docker-compose.carga.yml`, observabilidad apagada, con `guiones/carga_sostenida.sh`. **No vale
como medición "después"**: la conservo como evidencia del defecto (duda 398 de
`avance/implementadora.md`, para la verificadora).

| Campo | Valor |
|---|---|
| Criterio violado | CA-RNF-REN-01-1 (errores < 1 %); de paso no se pueden evaluar REN-02-1, REN-03-1 ni REN-07-1 |
| Pasos | `guiones/carga_sostenida.sh <carpeta>` (perfil de carga, reinicio `carga`, `python -m generador`) |
| Esperado | Cada usuario simulado es un origen distinto (V01 §4: "límite por origen activo usando `X-KC-Origen-Simulado`"; comentario de `generador/usuario.py`, `_cabeceras`) |
| Obtenido | 34 942 de 48 657 peticiones en régimen (71,8 %) son `429 LIMITE_DE_PETICIONES` del `proxy`. Las rutas que fallan son **solo** las que el generador pide con `con_sesion=False` (`GET /sedes`, `/cartelera`, `/peliculas/{id}`, `/funciones/{id}`): `pedir` arma las cabeceras con `_cabeceras` solo si `con_sesion`, así que esas peticiones no llevan `X-KC-Origen-Simulado` y todas comparten el origen `172.18.0.1` (la red de Docker). Se atienden **exactamente 600 por minuto** (10/s, el `rate` de `por_origen`) y el resto recibe 429; tras 3 reintentos el recorrido termina en `error`. Solo 20 de 9 250 recorridos llegaron a pagar |
| Del lado del sistema | Nada anormal: CPU de `api` 3 % + 3 %, `db` 4 %; 0 errores o avisos en `api-1`, `api-2` y `worker`; 0 interbloqueos; `make invariantes` 17 de 17 sin filas; cuadre `ok`; outbox vacío; 20 cargos aprobados con 20 claves distintas |
| `traza_id` | El registro de `proxy` tiene 1 140 líneas `limiting requests … by zone "por_origen", client: 172.18.0.1` solo entre 06:00:00 y 06:00:30. Reproducido a mano sin la cabecera (`curl https://localhost:8443/api/v1/sedes` 30 veces seguidas): `429` con `X-Traza-Id: 750f6250e18b0e14f2d70b7214c60173` |
| Por qué la de humo no lo mostró | 20 usuarios no llegan a 10 peticiones/s anónimas. Y "antes" (T-029) no lo vio porque el límite por origen llegó después (T-039) |

Arreglo sugerido (en `pruebas/carga/generador/usuario.py`, de la verificadora): mandar
`X-KC-Origen-Simulado: self.id` también cuando `con_sesion=False` (salvo hacia el simulador). No se
tocó `pruebas/` ni la configuración del sistema: cambiar el proxy para que esta corrida pase sería
medir otro sistema.

Archivos: `resumen.md` y `resumen.json` (de `generador.analisis`), `bruto.tar.xz`,
`configuracion.txt` y `configuracion.json`, `registro-errores.txt`, `invariantes-al-terminar.txt`,
`api-invariantes-al-terminar.json`, `cuadre-al-terminar.json`, `outbox-al-terminar.json`,
`simulador-al-terminar.txt`, `pg_stat_activity.csv`.
