# Simulacro de recuperación (T-056): CA-RNF-FIA-04-1 (E11 §7, V01 §10)

**Destruye el volumen de datos de `db`.** Hacerlo solo en la PC de pruebas, nunca con datos
que importen. Necesita `infra/postgres/respaldar.sh` y `restaurar.sh` (T-056).

```bash
F=docs/evidencias/respaldo/$(date +%F)
# 0. Carga ligera (en otra terminal), para que haya compras durante el simulacro:
cd pruebas/carga && uv run python -m generador --tasa 30 --duracion 1200 --rampa 0 --rafaga-cada 0 --salida /tmp/carga-ligera
# 1. Foto de antes (compras completadas con su hora; solo lectura):
cd pruebas && uv run python -m caos.simulacro_respaldo antes --salida ../$F && cd ..
#    Anotar t (ahora, en ISO 8601 con zona) y esperar unos minutos con la carga corriendo.
# 2. Destruir el volumen (anotar la hora de inicio):
INICIO=$(date -Is); docker compose stop db && docker volume rm <proyecto>_datos
# 3. Restaurar hasta t:
infra/postgres/restaurar.sh --hasta "<t>"
# 4. Verificar y medir (escribe simulacro.md con "Tiempo total" y "Pérdida"):
cd pruebas && uv run python -m caos.simulacro_respaldo despues --salida ../$F --t "<t>" --inicio "$INICIO"
```

Agregar a `simulacro.md` los pasos y la salida de `restaurar.sh`. Criterio: recuperación < 60 min,
pérdida ≤ 15 min (en la PC, ≤ 5 min por `archive_timeout`), invariantes correctos.
