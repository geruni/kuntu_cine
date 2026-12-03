# Llegada masiva (V01 §4.2)

| Criterio | Valor | Cumple |
|---|---|---|
| REN-06 errores visibles (= 0) | 766 | no |
| REN-06 activos maximos (<= 2000) | 2000 | si |
| ESP-02 admisiones por minuto (± 10 %) | min 0: 549.2/500 cumple; min 1: 499.2/500 cumple; min 2: 498.8/500 cumple; min 3: 493.6/500 cumple; min 4: 527.5/500 cumple; min 6: 305.8/300 cumple; min 7: 183.9/300 sin cupo; min 8: 0.0/300 sin cupo; min 9: 0.0/300 sin cupo; min 10: 30.5/300 sin cupo; min 11: 37.6/300 sin cupo; min 12: 196.1/300 sin cupo; min 13: 331.1/300 sin cupo; min 14: 303.7/300 cumple; min 15: 298.6/300 cumple; min 16: 298.6/300 cumple; min 17: 302.7/300 cumple; min 18: 226.5/300 sin cupo; min 19: 0.0/300 sin cupo; min 20: 21.3/300 sin cupo; min 21: 33.3/300 sin cupo | si |
| ESP-02 cambio de ritmo efectivo (<= 2 s) | 3.643 | no |
| RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99) | 0.6776 | no |
| RN-40 sala previa: orden aleatorio (\|rho\| < 0,05) | 0.0091 | si |
| ESP-03 estado nuevo cada <= 30 s | 31.0 | no |
| ESP-05 sin pase: 100 % PASE_REQUERIDO | 986/1000 | no |
| ESP-04 aviso de agotado (<= 10 s) | None | sin dato |
| FIA-03-1 peticiones sin 5xx (>= 99,9 %) | 98.8904 | no |

CPU del generador (máximo por proceso, % de un núcleo): 0: 93, 1: 92, 2: 98, 3: 95. **Pasa de 80 %: repetir con el generador en otra máquina (V01 §4.2).**

Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`).
