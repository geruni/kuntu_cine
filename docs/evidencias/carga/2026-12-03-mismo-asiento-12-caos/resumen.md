# Prueba 4.3 con `CAOS=1` (V01 §5: matar `api-1` en el instante de mayor concurrencia)

T-053, sesión C (2026-12-03). `PATH="$PWD/guiones/k6:$PATH" CAOS=1 guiones/con_muestreo.sh <carpeta> pruebas/carga/mismo_asiento.sh <carpeta>`, 2 procesos por réplica. `kill api-1` a las 12:41:46 y `start` a las 12:42:09 (`acciones.txt`).

| Qué | Resultado |
|---|---|
| Invariantes INV-01, INV-03, INV-11 (nunca dos apartados vivos con un asiento en común) | **Sin filas**; `make invariantes` 17 de 17 sin filas |
| Cuadre de dinero | `ok` (`cuadre.json`) |
| Interbloqueos | 0 |
| `201` por ronda | 1 en las rondas 0 a 8 y 15 a 22; **5 a 25 en las rondas 9 a 14** (119 `201` y 118 `204` en total) |
| `5xx` | 1 004 (`502` al morir `api-1` y respuestas que no llegaron) |
| `429 LIMITE_DE_PETICIONES` de la API | 822 (los cuenta `otras_respuestas`) |
| p99 de apartar | 30 001 ms (tiempo límite de k6: las peticiones que estaban en `api-1`) |

**Varios `201` por ronda no es una venta doble.** Los invariantes que lo prohíben están sin filas, y cada
ganador canceló (118 `204`) antes de que ganara el siguiente. Los usuarios virtuales cuyas peticiones
quedaron colgadas en `api-1` perdieron la barrera de las rondas siguientes y dispararon tarde, cuando la
butaca de la ronda ya estaba libre otra vez: son ganadores **sucesivos**, no simultáneos. El umbral
`count<=1` del guion supone que todos disparan juntos (duda para la verificadora en
`avance/implementadora.md`).
