# Experimento: procesos uvicorn por réplica (dudas 393 y 401)

T-053, sesión C (2026-12-03). Decisión de la persona a cargo: probar 3 y 4 procesos por réplica
(además de los 2 de E03 §9 y A04 §3.1) con la 4.3 y la 4.2 completas, elegir la configuración con
mejor resultado **sin pasar el 80 % de CPU de la máquina**, y documentar los números de cada una.
No se rediseña la ruta del turno.

## Cómo se corrió

- `WEB_CONCURRENCY=N` (la variable que uvicorn lee para `--workers`; `servidor/arrancar.sh`), solo en
  `api-1` y `api-2` del perfil de carga (`docker-compose.carga.yml`). Cada réplica reparte entre sus
  procesos las mismas 30 conexiones de la base (`8eb81c8`): con el grupo fijo de 10 + 5, 4 procesos ×
  2 réplicas pedirían 120 conexiones con `max_connections` 100, y una ráfaga mediría "too many
  clients" en vez de CPU.
- `guiones/con_muestreo.sh` alrededor de cada prueba: CPU por contenedor (`cpu.csv`), CPU de **toda
  la máquina** cada 0,5 s (`cpu_maquina.csv`; las ráfagas de la 4.3 duran ≈ 1,5 s), conteo de
  procesos reales por réplica (`procesos.txt`) y estados por réplica (`estados.txt`, solo conteos).
- PC de 12 hilos y 11 GB, **no dedicada** (escritorio y navegador abiertos). k6 (4.3) y el
  generador (4.2) corren en la misma PC y compiten por la CPU con el sistema.
- Código: el de la rama con el muestreo al 10 % de `/apartados*` (`aa25f53`) y el descarte de carga
  (`7f4ec0a`, tope 600 desde `2535d94`; descarte por espera desde `5ef6c48`, solo en la 4.2: en la
  4.3 ninguna petición espera 5 s). `obs` apagado.

## 4.3, mismo asiento (1 000 usuarios virtuales, 20 rondas + 3 de la variante)

| Procesos por réplica | Carpeta (`2026-12-03-mismo-asiento-…`) | p50 | p95 | **p99** | `5xx` | CPU de `api` (máx., suma) | Máquina en las ráfagas (p95 de las muestras) |
|---|---|---|---|---|---|---|---|
| 2 | `6-procesos-2` | 1 266 | 1 909 | **2 070** | 0 | 404 % | (muestras cada 2 s: máx. 69,9 %) |
| 2 | `9-procesos-2-b` | 1 293 | 1 969 | **2 178** | 202 (tope de 300 del descarte; ver abajo) | 408 % | 65,6 % |
| 2 | `10-procesos-2-c` | 1 266 | 1 903 | **2 076** | 69 `503` (tope de 300) | 405 % | 62,6 % |
| 2 | `11-procesos-2-tope-600` | 1 302 | 1 936 | **2 089** | 0 | 413 % | 65,3 % |
| 3 | `7-procesos-3` | 1 090 | 1 654 | **1 885** | 0 | 587 % | (cada 2 s: máx. 90,1 %) |
| 3 | `9-procesos-3-b` | 1 180 | 1 751 | **1 938** | 0 | 591 % | **88,9 %** |
| 4 | `8-procesos-4` | 1 067 | 1 603 | **1 794** | 0 | 790 % | **96,8 %** |

En todas: 1 ganador en cada una de las 23 rondas, 0 interbloqueos, invariantes 17 de 17 sin filas
y cuadre correcto. La meta del p99 (< 1 s) **no se cumple con ninguna configuración**: con el doble
de procesos el p99 baja solo ≈ 13 %, porque en la ráfaga la máquina ya no tiene más núcleos libres
(k6, nginx, PostgreSQL y Redis trabajan a la vez).

Los `5xx` de `9-procesos-2-b` y `10-procesos-2-c` fueron `503` del descarte con su primer tope (300
en curso por proceso): los procesos de una réplica comparten el socket y el reparto entre ellos no es
parejo. En `10-…-2-c` se confirmó en `estados.txt` (69 `503`, todos en `api-1`); en `9-…-2-b` los
registros se perdieron al recrear los contenedores. Con el tope en 600 (`2535d94`): 0.

## 4.2, llegada masiva (20 000 usuarios)

Todas con el descarte por espera (`5ef6c48`), salvo la primera, que muestra por qué hizo falta.

| Procesos por réplica | Carpeta (`2026-12-03-llegada-masiva-…`) | Errores visibles (meta 0) | Sin `5xx` (meta 99,9 %) | `503` del descarte | `no live upstreams` | Tiempos agotados | RN-40 ρ | ESP-02 | Máquina (p95) | Generador (máx. por proceso) |
|---|---|---|---|---|---|---|---|---|---|---|
| 2, solo tope de cantidad | `3-procesos-2` | 5 629 | 97,37 % | 631 | 76 441 | 11 752 | 0,889 | no | 89,7 % | 86–94 % |
| 2 | `4-procesos-2-espera` | 1 461 | 98,56 % | 17 603 | 30 454 | 5 586 | 0,569 | **cumple** | 99,2 % | 91–95 % |
| 3 | `5-procesos-3` | **766** | **98,89 %** | 15 655 | 20 688 | 1 888 | 0,678 | no (1 min) | 99,8 % | 92–98 % |
| 4 | `5-procesos-4` | 4 220 | 97,76 % | 14 793 | 44 949 | 5 023 | 0,760 | no | 100 % | 87–90 % |

Referencia de la sesión B (2 procesos, sin descarte): 2 632 y 4 809 errores visibles; 98,59 % y
97,83 % sin `5xx`; 60 664 `no live upstreams`. En las cuatro corridas: invariantes 17 de 17 sin
filas, cuadre `ok` y bandeja de salida vacía al terminar.

**En la 4.2 ninguna configuración queda bajo el 80 % de la máquina**: el generador solo ocupa ≈ 4
núcleos al 87–98 % (V01 §4.2 pide repetir en otra máquina si pasa de 80 %, y aquí no hay otra). Con
4 procesos empeora: la API le quita CPU al generador y a PostgreSQL. La caída de ρ (RN-40) es el
precio del descarte: un turno que recibe `503` reintenta y llega después que otros.

## Elección

**2 procesos por réplica** (lo que ya fija E03 §9; `WEB_CONCURRENCY` sin definir = 2). Es la única
configuración que queda bajo el 80 % de la máquina en la 4.3 (p95 ≈ 65 % en las ráfagas; con 3,
≈ 89 %; con 4, ≈ 97 %), y en la 4.2 ninguna lo cumple. **3 procesos dieron los mejores números en
las dos pruebas** (p99 de la 4.3 ≈ −9 %; errores visibles de la 4.2 −48 %), pero pasan el 80 %; con
4 no hay mejora en la 4.2.

**Limitación documentada:** ni la 4.3 (p99 < 1 s) ni la 4.2 (0 errores visibles, 99,9 % sin `5xx`)
se cumplen en esta PC con ninguna de las tres configuraciones. Medido: el costo de CPU por petición
(≈ 5 ms un apartado perdedor o un turno, A04 suponía 1 a 3 ms) y que el generador y k6 compiten
por la misma CPU. Para T-055: en una máquina con más núcleos libres (o sin el generador), probar 3
procesos por réplica es lo primero que mejoraría ambos números.

**Nota sobre los commits de `configuracion.txt`.** Las carpetas de esta sesión anotan los commits
tal como estaban al correr. Después se reescribieron los commits de la sesión C para sacar un
archivo ajeno a la tarea que había entrado por error (`guiones/datos_presentacion.py`); el código
de cada commit es el mismo, pero cambiaron los hashes desde `1529990`: `1529990` → `8662370`,
`54a8b13` → `eb300a1`, `cf816db` → `2535d94` y `bf86007` → `5ef6c48`.
