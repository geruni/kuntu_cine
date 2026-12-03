# Informe "antes y después" (V01 §4.7)

> **Estado (2026-12-03, T-053, sesión B): incompleto.** La corrida "antes" existe; **la corrida
> "después" de 4.1 todavía no es válida**. La que se hizo midió el límite por origen del `proxy`, no
> el sistema: el generador de `pruebas/carga` manda las rutas públicas sin `X-KC-Origen-Simulado`,
> así que los 2 000 usuarios comparten un origen (10 peticiones/s) y el 71,8 % recibe `429`
> (incidencia en `2026-12-03-carga-sostenida-despues-0-invalida-origen/incidencia.md`; duda 398
> para la verificadora). No se tocó `pruebas/` ni el proxy para esquivarlo. Cuando la verificadora
> lo corrija se corre 4.1 "después" con `obs` apagado y encendido (`guiones/carga_sostenida.sh`,
> `OBS=1`) y se completan las tablas de abajo con `guiones/comparar_carga.py`.
>
> Que exista la carpeta `…-despues-0-invalida-origen` hace pasar la comprobación de
> `test_fase8_documentos.py`, pero **no es la medición "después"**: no se debe leer este informe
> como aprobado.

## Las dos configuraciones

| | Antes (T-029, 2026-11-15, `87d4a8e`) | Después (T-053, rama `t-053-rendimiento`) |
|---|---|---|
| Réplicas de `api` | 1 (2 procesos uvicorn) | 2 × 2 procesos (`docker-compose.carga.yml`) |
| Micro-caché del `proxy` | No existía | Sí (E11 §2.2), solo rutas `public` (`97d9cd9`) |
| Límite por origen | No existía | Sí, con `X-KC-Origen-Simulado` |
| Fila (`POST /filas/general/turnos`) | No existía: pase por la API de apoyo | Sí (T-036) |
| Agrupación de eventos (500 ms) | Ya estaba (no se pudo quitar; ver `antes.md`) | Sí |
| Observabilidad | Apagada | Apagada y encendida (`docker-compose.carga-obs.yml`) |

## Resultado "antes" (4.1, ventana de régimen)

Detalle en `antes.md` y `2026-11-15-carga-sostenida-antes/`.

| Grupo | Umbral p95 / p99 (ms) | p50 | p95 | p99 | Errores |
|---|---|---|---|---|---|
| Cartelera y funciones | 200 / 500 | 80 | 771 | 19 015 | |
| Mapa de asientos | 300 / 800 | 541 | 23 862 | 28 965 | 10,6 % |
| Apartar | 300 / 1 000 | 540 | 23 583 | 28 829 | 9,9 % |
| Confirmar compra (pago completo, cota superior) | 1 000 / 2 000 | 20 352 | 38 135 | 39 978 | 55,2 % |
| **Todas las rutas** | errores < 1 % | | | | **5,87 %** (244 peticiones/s) |

CPU "antes": `api-1` 193 % de media (techo ≈ 200 %), `db` 53 %, `worker` 28 %, `proxy` 22 %.
≈ 7,9 ms de CPU de `api` por petición (cota superior).

## Resultado "después" (4.1)

**Pendiente** (duda 398). La corrida inválida, solo como referencia de que el sistema no fue el que
falló: con 54 peticiones/s útiles, `api` estuvo en 3 % + 3 % de CPU, sin errores ni avisos en sus
registros, sin interbloqueos, invariantes 17 de 17 sin filas y cuadre `ok`.

| Ruta | n · p50 / p95 / p99 (ms) · errores | |
|---|---|---|
| (por completar con `python3 guiones/comparar_carga.py <antes> <despues> <despues-obs>`) | | |

## Qué cambió entre antes y después, y qué produjo cada cambio

Lo que se midió por separado (con su número) y lo que falta medir en la 4.1 completa:

| Cambio | Commit | Qué se midió |
|---|---|---|
| Segunda réplica de `api`, micro-caché y límite por origen en el `proxy` | `28a2176` (T-039) | Sin medir en 4.1 (pendiente). Hipótesis de A04 §5: la CPU de `api` era el límite "antes" (193 % sobre ≈ 200 %), así que duplicar procesos y sacar las lecturas públicas de Python debería quitar la saturación del minuto 4 |
| Fila real (Lua en Redis) en lugar del pase de prueba | `a989257` (T-036) | En 4.2: el estado de la fila sale de la micro-caché (2,4–2,8 millones de consultas, p50 0,5–0,6 ms, 0 errores). Un turno cuesta 5,3 ms de CPU de `api` (A04 suponía 1 ms; duda 401) |
| La cartelera escribe solo los filtros presentes | `fbccfe0` | Plan genérico de Q3 con su índice: de filtrar 160 funciones a leer 35 (`docs/evidencias/planes/`) |
| La cartelera cuenta libres/ocupados/bloqueados en una pasada | `bd3e2a9` | De 708 a 236 buffers y de 3,0 a 1,75 ms por consulta |
| Apartar lee solo los asientos pedidos antes de bloquear | `a451a23` | CPU por apartado perdedor de 5,90 a 4,85 ms (−18 %, cProfile) |
| El grupo de Redis espera una conexión en vez de fallar | `21ac59a` | Antes: 150 de cada 250 comandos simultáneos fallaban (`MaxConnectionsError`) y la sesión y los límites fallaban abiertos bajo carga. Después: 0 |
| uvicorn mantiene las conexiones más que nginx | `0917860` | Con `obs`, 5 `502` por `Connection reset by peer` en 4.3 → 0 |
| Por OTLP solo salen registros `WARNING` o más | `fce7c89` | ≈ −5 % de CPU por petición con `obs` encendido |
| Las rutas privadas saltan la micro-caché | `97d9cd9` | `proxy_cache_lock` serializaba entre usuarios `turnos/mio`, el mapa y `/yo/entradas`: `turnos/mio` 178/s → 738/s a igual CPU. En 4.2 esto **empeoró** los errores visibles (2 632 → 4 809), porque el candado frenaba sin querer la avalancha (ver `2026-12-03-llegada-masiva-2-sin-candado/analisis.md`) |

## Costo del perfil `obs`

Medido solo en 4.3 (mismo asiento, sesión A; `2026-12-03-mismo-asiento-5-final/resumen.md`):

| | `obs` apagado | `obs` encendido | Con `fce7c89` |
|---|---|---|---|
| CPU de `api` por apartado perdedor | 4,8 ms | 8,6 ms (+80 %) | ≈ 8,2 ms |
| p99 de apartar en 4.3 | 1,93–2,17 s | 3,16 s | — |

Lo principal es el rastreo al 100 % de `/apartados*` (≈ 12 tramos por petición; duda 394), no los
registros. En 4.1 el costo de `obs` está **pendiente** de la corrida "después" con `OBS=1`.

## Otras pruebas de la sección 4 hechas hasta ahora

| Prueba | Resultado | Dónde |
|---|---|---|
| 4.3 mismo asiento | 20 de 20 rondas con exactamente 1 ganador, 0 `5xx`, 0 interbloqueos; **p99 1,93–2,17 s sin `obs`** (meta < 1 s; duda 393) | `2026-12-0x-mismo-asiento-*` |
| 4.2 llegada masiva | **No cumple**: errores visibles 2 632 / 4 809 (meta 0), sin `5xx` 98,6 % / 97,8 % (meta 99,9 %). Saturación de `api` en la apertura y cascada `max_fails` del `proxy` (dudas 400 y 401). Invariantes y cuadre correctos | `2026-12-03-llegada-masiva-*` |

## Cómo repetir

```bash
guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues          # obs apagado
OBS=1 guiones/carga_sostenida.sh docs/evidencias/carga/<fecha>-carga-sostenida-despues-obs # obs encendido
python3 guiones/comparar_carga.py docs/evidencias/carga/2026-11-15-carga-sostenida-antes \
  docs/evidencias/carga/<fecha>-carga-sostenida-despues docs/evidencias/carga/<fecha>-carga-sostenida-despues-obs
```
