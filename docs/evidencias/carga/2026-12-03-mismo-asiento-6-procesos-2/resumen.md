# Prueba 4.3, mismo asiento: 2026-12-03-mismo-asiento-6-procesos-2

T-053, sesión C (2026-12-03), experimento de procesos uvicorn por réplica (dudas 393 y 401). Análisis
y comparación en `../experimento-procesos.md`. Guion de la verificadora sin cambios
(`PATH="$PWD/guiones/k6:$PATH" WEB_CONCURRENCY=N guiones/con_muestreo.sh <carpeta> pruebas/carga/mismo_asiento.sh <carpeta>`).

- Configuración: `configuracion.txt` (commit) y `procesos.txt` (procesos reales por réplica y CPU de la máquina).
- Apartar (ms) y conteos de k6: `2026-12-03-mismo-asiento-6-procesos-2 p50 1266 p95 1909 p99 2070 max 2579 ganadores 23 no_disp 22977 5xx 0 otras 0 api_cpu_max 404.46000000000004 cpu_maquina: max 69.9 %, p95 57.6 %, muestras 118`
- Invariantes: INV-01, INV-03, INV-11: sin filas; `make invariantes`: 17 de 17 sin filas.
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- interbloqueos en el registro de db: 0
- k6 sale con 99 porque cruza `apartar_ms p(99)<1000` (y, donde hubo `503`, `errores_5xx count==0`).
