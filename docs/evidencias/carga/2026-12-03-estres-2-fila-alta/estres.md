# Estres por escalon (V01 §4.6)

Quiebre: p95 de apartar > 600 ms o errores > 1.0 %.

| Escalon | Llegadas/min | Compras/min | Peticiones/s | p95 apartar (ms) | Errores % | Quiebre |
|---|---|---|---|---|---|---|
| 0 | 500 | 100.3 | 217.1 | 31.8 | 0.0 |  |
| 1 | 750 | 480.7 | 378.2 | 496.8 | 0.0 |  |
| 2 | 1000 | 439.3 | 615.2 | 4414.4 | 0.831 | si |
| 3 | 1250 | 436.0 | 805.6 | 5572.8 | 0.026 | si |
| 4 | 1500 | 68.3 | 895.0 | None | 0.0 |  |
| 5 | 1750 | 0.0 | 1046.4 | None | 0.0 |  |
| 6 | 2000 | 0.0 | 1202.9 | None | 0.0 |  |
| 7 | 2250 | 0.0 | 1358.6 | None | 0.0 |  |
| 8 | 2500 | 0.0 | 1514.1 | None | 0.0 |  |
| 9 | 2750 | 0.0 | 1671.8 | None | 0.0 |  |

Capacidad maxima sostenida: 2750.0 llegadas/min; margen x5.5.
Primer componente saturado (por CPU): ('kuntur-api-1-1', 187.0).
