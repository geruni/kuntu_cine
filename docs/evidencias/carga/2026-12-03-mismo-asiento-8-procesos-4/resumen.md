# Prueba 4.3, mismo asiento: 2026-12-03-mismo-asiento-8-procesos-4

T-053, sesión C (2026-12-03), experimento de procesos uvicorn por réplica (dudas 393 y 401). Análisis
y comparación en `../experimento-procesos.md`. Guion de la verificadora sin cambios
(`PATH="$PWD/guiones/k6:$PATH" WEB_CONCURRENCY=N guiones/con_muestreo.sh <carpeta> pruebas/carga/mismo_asiento.sh <carpeta>`).

- Configuración: `configuracion.txt` (commit) y `procesos.txt` (procesos reales por réplica y CPU de la máquina).
- Apartar (ms) y conteos de k6: `2026-12-03-mismo-asiento-8-procesos-4 p50 1067 p95 1603 p99 1794 max 2110 ganadores 23 no_disp 22977 5xx 0 otras 0 api_cpu_max 789.87 cpu_maquina: max 99.8 %, p95 96.8 %, muestras 444`
- Invariantes: INV-01, INV-03, INV-11: sin filas; `make invariantes`: 17 de 17 sin filas.
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- interbloqueos en el registro de db: 0
- k6 sale con 99 porque cruza `apartar_ms p(99)<1000` (y, donde hubo `503`, `errores_5xx count==0`).
