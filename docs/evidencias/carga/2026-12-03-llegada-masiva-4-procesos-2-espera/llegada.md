# Llegada masiva (V01 §4.2)

| Criterio | Valor | Cumple |
|---|---|---|
| REN-06 errores visibles (= 0) | 1461 | no |
| REN-06 activos maximos (<= 2000) | 2000 | si |
| ESP-02 admisiones por minuto (± 10 %) | min 0: 491.9/500 cumple; min 1: 494.3/500 cumple; min 2: 499.8/500 cumple; min 3: 512.1/500 cumple; min 4: 489.4/500 cumple; min 6: 295.5/300 cumple; min 7: 50.8/300 sin cupo; min 8: 1.0/300 sin cupo; min 9: 0.0/300 sin cupo; min 10: 79.2/300 sin cupo; min 11: 95.5/300 sin cupo; min 12: 196.1/300 sin cupo; min 13: 334.2/300 sin cupo; min 14: 302.7/300 cumple; min 15: 300.7/300 cumple; min 16: 299.7/300 cumple; min 17: 298.6/300 cumple; min 18: 238.7/300 sin cupo; min 19: 0.0/300 sin cupo; min 20: 21.3/300 sin cupo; min 21: 15.5/300 sin cupo | si |
| ESP-02 cambio de ritmo efectivo (<= 2 s) | 9.77 | no |
| RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99) | 0.5688 | no |
| RN-40 sala previa: orden aleatorio (\|rho\| < 0,05) | 0.0011 | si |
| ESP-03 estado nuevo cada <= 30 s | 29.6 | si |
| ESP-05 sin pase: 100 % PASE_REQUERIDO | 955/1000 | no |
| ESP-04 aviso de agotado (<= 10 s) | None | sin dato |
| FIA-03-1 peticiones sin 5xx (>= 99,9 %) | 98.5635 | no |

CPU del generador (máximo por proceso, % de un núcleo): 0: 95, 1: 95, 2: 91, 3: 92. **Pasa de 80 %: repetir con el generador en otra máquina (V01 §4.2).**

Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`).
