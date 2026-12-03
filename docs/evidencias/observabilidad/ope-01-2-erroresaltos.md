# CA-RNF-OPE-01-2: la alerta ErroresAltos pasa a `firing` y el correo llega a mailpit

Hecha el 2026-12-02 (21:26 a 21:34 hora de Lima) con `make levantar-obs`.

## Cómo se provocaron los 5xx

El 500 del simulador **no** produce un 5xx del sistema (E09 §5.4; duda 112): `test_CA_RNF_OPE_01_2…` con `error_500` termina en `xfail` porque el sistema respondió 0 errores 5xx. Se usó un **punto de falla que ya existe** (E09 §5.6, sin nombres nuevos): `antes_de_cobrar` con la acción `abortar`. `POST /compras/{id}/pagos` lanza `FallaInyectada` tras registrar el intento y responde `500 ERROR_INTERNO`.

`cd pruebas && uv run python ../guiones/provocar_errores_5xx.py --minutos 8`: **4527 pagos, 4527 respondieron 5xx** en 8 minutos (un tercio de todas las peticiones, la proporción medida en Prometheus fue 14,7 %, contra el umbral de 2 %). Al terminar quita la falla.

## Qué ocurrió

| Hora (UTC) | Hecho |
|---|---|
| 02:26:11 | `ErroresAltos` pasa a `pending` en Prometheus |
| 02:31:13 | `ErroresAltos` pasa a `firing` (5 min después, como pide E11 §6.5) |
| 02:31:21 | Llega a mailpit `[Kuntur] FIRING: ErroresAltos`, para `admin@prueba.kuntur` (la dirección inventada de la semilla, la de `admin_ti`) |

También salta `QuemaRapidaSLO1` (el 500 cuenta como error de SLO-1).

## Capturas

- `ope-01-2-prometheus-alertas.png`: `GET /alerts` de Prometheus con `ErroresAltos` y `QuemaRapidaSLO1` en FIRING.
- `ope-01-2-grafana-alertas.png`: Grafana → Alerting, filtro `state:firing`: las dos, tanto la regla de Prometheus como la de Grafana.
- `ope-01-2-correo-mailpit.png`: el correo (solo el panel del mensaje: la lista trae los correos inventados de otras pruebas). Trae el resumen y el primer paso de E11 §9.

## Nota

Prometheus guarda las reglas (ahí las lee la prueba) y **Grafana evalúa las mismas** para mandar el correo: el Alertmanager de Grafana 13.3 responde 400 al POST de alertas de Prometheus (duda 376).
