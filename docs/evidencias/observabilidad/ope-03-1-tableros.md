# CA-RNF-OPE-03-1: tableros y SLO

Cinco tableros en `infra/observabilidad/tableros/` (Compra, Preventa, Salud, Ingreso, SLO), generados por `guiones/tableros_grafana.py` y cargados al arrancar Grafana. Capturas del 2026-12-02 (21:45 hora de Lima), justo después de la provocación de 5xx de `ope-01-2-erroresaltos.md`: `tablero-compra.png`, `tablero-preventa.png`, `tablero-salud.png`, `tablero-ingreso.png`, `tablero-slo.png`.

`tablero-slo.png` muestra SLO-1 a SLO-4 con su indicador, su objetivo y el presupuesto de errores consumido. SLO-1 está en rojo (el 500 cuenta como error: 99,5 % de objetivo frente a 0,18 % de cumplimiento, porque en la provocación todos los pagos dieron 500). SLO-3 dice «No data»: no hubo validaciones en línea en la ventana. SLO-4 es aproximado (sin métrica de la hora de apertura de la preventa; duda 381).
