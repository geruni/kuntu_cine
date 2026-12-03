# Estres por escalon (V01 §4.6)

Quiebre: p95 de apartar > 600 ms o errores > 1.0 %.

| Escalon | Llegadas/min | Compras/min | Peticiones/s | p95 apartar (ms) | Errores % | Quiebre |
|---|---|---|---|---|---|---|
| 0 | 500 | 95.7 | 216.2 | 52.4 | 0.0 |  |
| 1 | 750 | 482.0 | 377.9 | 620.2 | 0.0 | si |
| 2 | 1000 | 496.3 | 619.6 | 1849.5 | 0.0 | si |
| 3 | 1250 | 506.7 | 808.6 | 2872.8 | 0.0 | si |
| 4 | 1500 | 54.7 | 893.6 | None | 0.0 |  |
| 5 | 1750 | 0.0 | 1046.9 | None | 0.0 |  |
| 6 | 2000 | 0.0 | 1201.9 | None | 0.0 |  |
| 7 | 2250 | 0.0 | 1359.2 | None | 0.0 |  |
| 8 | 2500 | 0.0 | 1512.8 | None | 0.0 |  |
| 9 | 2750 | 0.0 | 1670.0 | None | 0.0 |  |

Capacidad maxima sostenida: 2750.0 llegadas/min; margen x5.5.
Primer componente saturado (por CPU): ('kuntur-api-2-1', 154.7).
