# Prueba 4.3, mismo asiento (CA-RNF-FIA-01-1): resumen

T-053, sesión A (2026-12-02 y 03). V01 §4.3: 1 000 usuarios con pase envían **a la vez** `POST /apartados` por la misma butaca de `fn_normal`, 20 rondas con butacas distintas, más 3 rondas de la variante (3 butacas en 6 órdenes distintos).

## Cómo se corrió

- Guion de la verificadora sin cambios: `PATH="$PWD/guiones/k6:$PATH" pruebas/carga/mismo_asiento.sh <carpeta>`. k6 2.3.0 en Docker (`guiones/k6/k6`: el guion entra con `docker cp` y la CA de mkcert se agrega como certificado de confianza).
- Perfil `docker-compose.carga.yml`: 2 réplicas de `api` × 2 procesos uvicorn, límite por origen con `X-KC-Origen-Simulado`, escenario `base`.
- Con `obs` encendido: `guiones/mismo_asiento_obs.sh` (los mismos pasos más `docker-compose.carga-obs.yml` y el perfil `obs`, que aquel guion apagaría).
- Generador en la misma PC (12 hilos, 11 GB), **no dedicada**: escritorio y navegador abiertos. La CPU de cada contenedor, k6 incluido, está en `cpu.csv` de cada carpeta (`guiones/muestrear_cpu.sh`, una muestra cada ≈ 2 s).
- De cada `k6-resumen.json` se quitaron las cookies y el CSRF de las 1 000 sesiones de prueba que k6 guarda en `setup_data` (duda 397).

## Resultados

| Corrida (carpeta `2026-12-0x-mismo-asiento-…`) | Código | `obs` | Ganadores por ronda (0–19) | `409 ASIENTO_NO_DISPONIBLE` por ronda | 5xx | p50 | p95 | **p99** |
|---|---|---|---|---|---|---|---|---|
| `1-inicial` | `ea83fc7` (antes de las correcciones) | apagado | 1 en las 20 | 999 en las 20 | 0 | 993 ms | 1 738 ms | **1 935 ms** |
| `2-corregido` | `21ac59a` (Redis y apartar) | apagado | 1 en las 20 | 999 en las 20 | 0 | 954 ms | 1 659 ms | **1 962 ms** |
| `3-obs` | `21ac59a` | encendido | 1 en las 20 | 995 a 999 | **5** | 1 546 ms | 2 777 ms | **3 157 ms** |
| `4-obs-keepalive` | `21ac59a` + *keep-alive* (`0917860`) | encendido | 1 en las 20 | 999 en las 20 | 0 | 1 887 ms | 2 877 ms | **3 150 ms** |
| `5-final` | `fce7c89` (todo lo de la sesión) | apagado | 1 en las 20 | 999 en las 20 | 0 | 1 255 ms | 1 981 ms | **2 174 ms** |

En **todas** las corridas: invariantes sin filas (`invariantes.json` y `make-invariantes.txt`: INV-01 a INV-18, 17 de 17), cuadre de dinero correcto (`cuadre.json`: sin cobros sin destino, sin cargos ni reembolsos duplicados) y **0 interbloqueos** en el registro de PostgreSQL (`db.log`, `resumen.txt`).

### Contra los criterios de V01 §4.3

| Criterio | Resultado |
|---|---|
| Exactamente 1 `201` por ronda | **Cumple** (20 de 20 en las 5 corridas) |
| 999 `409 ASIENTO_NO_DISPONIBLE` por ronda | **Cumple** sin `obs`. Con `obs`, antes de corregir el *keep-alive*, 5 peticiones terminaron en 502 (ver abajo) |
| Ningún `5xx` | **Cumple** sin `obs`; con `obs`, cumple desde la corrección del *keep-alive* |
| Ningún interbloqueo | **Cumple** |
| **p99 < 1 s** | **No cumple: 1,9 a 2,2 s sin `obs`** (3 corridas), 3,2 s con `obs` |
| Variante: a lo sumo 1 ganador por butaca y nunca dos apartados con una butaca en común | Cumple (0 ganadores, invariantes sin filas). El guion de k6 exige **exactamente** 1 ganador y por eso marca un umbral cruzado; además, su preparación deja un asiento aislado (duda 395) |
| INV-01, INV-03, INV-11 | **Sin filas** |

`k6 salio con 99` en todas: cruzan `apartar_ms p(99)<1000`, `otras_respuestas count==0` (los `422 ASIENTO_AISLADO` de la variante) y `ganadores{ronda:20..22} count==1`.

## Por qué el p99 no baja de 1 s

Es CPU de `api`, la hipótesis 1 de A04 §5:

- En cada ráfaga, cada réplica de `api` llega a ≈ 210 % (sus 2 procesos al 100 %). La base, a ≈ 1 núcleo; Redis, casi nada.
- Una petición perdedora cuesta ≈ 4,8 ms de CPU en un proceso (cProfile, 247 simultáneas) y ≈ 6,4 ms en el servidor de verdad (148 s de CPU de `api` para ≈ 23 000 peticiones, integrado de `cpu.csv`). Con 4 procesos, 1 000 peticiones simultáneas tardan ≈ 1,6 s en vaciarse, y eso es lo que mide el p99. A04 §3.1 suponía ≈ 3 ms por petición.
- El tiempo dentro de la aplicación es corto (p50 ≈ 105 ms, p99 ≈ 450 ms según el registro `peticion`). El resto es cola: las peticiones esperan a que el bucle de eventos de su proceso las atienda.
- El costo está repartido: ≈ 7 comandos de Redis, ≈ 5 sentencias SQL, dependencias y rutas de FastAPI, registros. Ninguna pieza sola explica la mitad.

Para cumplir habría que bajar ≈ 40 % el costo de cada petición o tener más procesos de `api`. A04 §3.1 fija 4 procesos y 4 hilos, así que no se cambió (duda 393).

## Qué se corrigió en esta prueba

| Commit | Problema | Efecto medido |
|---|---|---|
| `a451a23` | Cada perdedor leía y armaba el plano entero de la sala (150 asientos) antes de bloquear | CPU por perdedor: de 5,90 a 4,85 ms (en un proceso) |
| `21ac59a` | El grupo de Redis (100 conexiones) **fallaba** al llenarse: 150 de cada 250 llamadas a Redis fallaban en cada ráfaga, y la caché de sesión y los límites fallaban abiertos | 0 fallas de Redis (antes, 150 de 250 por proceso). La CPU por petición no cambia |
| `0917860` | uvicorn cerraba conexiones inactivas a los 5 s y nginx las reutilizaba (hasta 60 s): 5 `POST` terminaron en 502 con `obs` | 0 errores 5xx y 0 "reset by peer" con `obs` |
| `fce7c89` | Duda 388: un registro OTLP por petición | Con `obs`, de 8,6 a ≈ 8,2 ms por petición. Lo que más cuesta con `obs` es el rastreo: `/apartados*` se muestrea al 100 % con ≈ 12 tramos por petición (duda 394) |

Entre las corridas 2 y 5 (sin `obs`) el p99 subió de 1,96 a 2,17 s sin cambios que toquen este camino (el *keep-alive* y el nivel OTLP no influyen sin `obs`). Lo tomo como el ruido de una PC no dedicada: ≈ ±10 %.
