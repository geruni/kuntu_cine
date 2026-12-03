# Llegada masiva (V01 §4.2)

| Criterio | Valor | Cumple |
|---|---|---|
| REN-06 errores visibles (= 0) | 4220 | no |
| REN-06 activos maximos (<= 2000) | 2000 | si |
| ESP-02 admisiones por minuto (± 10 %) | min 0: 627.3/500 no medible; min 1: 647.5/500 no; min 2: 500.8/500 cumple; min 3: 496.8/500 cumple; min 4: 502.4/500 cumple; min 6: 298.6/300 cumple; min 7: 209.3/300 sin cupo; min 8: 1.0/300 sin cupo; min 9: 0.0/300 sin cupo; min 10: 135.1/300 sin cupo; min 11: 129.0/300 sin cupo; min 12: 160.5/300 sin cupo; min 13: 294.6/300 sin cupo; min 14: 309.8/300 sin cupo; min 15: 298.7/300 cumple; min 16: 302.7/300 cumple; min 17: 297.6/300 cumple; min 18: 79.2/300 sin cupo; min 19: 0.0/300 sin cupo; min 20: 130.0/300 sin cupo; min 21: 124.5/300 sin cupo | no |
| ESP-02 cambio de ritmo efectivo (<= 2 s) | 0.632 | si |
| RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99) | 0.7597 | no |
| RN-40 sala previa: orden aleatorio (\|rho\| < 0,05) | 0.0111 | si |
| ESP-03 estado nuevo cada <= 30 s | 36.2 | no |
| ESP-05 sin pase: 100 % PASE_REQUERIDO | 974/1000 | no |
| ESP-04 aviso de agotado (<= 10 s) | None | sin dato |
| FIA-03-1 peticiones sin 5xx (>= 99,9 %) | 97.7594 | no |

CPU del generador (máximo por proceso, % de un núcleo): 0: 88, 1: 87, 2: 90, 3: 89. **Pasa de 80 %: repetir con el generador en otra máquina (V01 §4.2).**

Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`).
