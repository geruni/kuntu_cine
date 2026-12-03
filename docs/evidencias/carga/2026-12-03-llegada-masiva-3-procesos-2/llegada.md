# Llegada masiva (V01 §4.2)

| Criterio | Valor | Cumple |
|---|---|---|
| REN-06 errores visibles (= 0) | 5629 | no |
| REN-06 activos maximos (<= 2000) | 2000 | si |
| ESP-02 admisiones por minuto (± 10 %) | min 0: 604.5/500 no; min 1: 558.9/500 no; min 2: 498.9/500 cumple; min 3: 499.9/500 cumple; min 4: 499.7/500 cumple; min 6: 299.7/300 cumple; min 7: 249.9/300 sin cupo; min 8: 18.3/300 sin cupo; min 9: 2.0/300 sin cupo; min 10: 201.2/300 sin cupo; min 11: 162.5/300 sin cupo; min 12: 157.4/300 sin cupo; min 13: 237.7/300 sin cupo; min 14: 343.3/300 sin cupo; min 15: 297.6/300 cumple; min 16: 303.7/300 cumple; min 17: 282.4/300 sin cupo; min 18: 18.3/300 sin cupo; min 19: 2.0/300 sin cupo; min 20: 203.6/300 sin cupo; min 21: 178.1/300 sin cupo | no |
| ESP-02 cambio de ritmo efectivo (<= 2 s) | 1.985 | si |
| RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99) | 0.8889 | no |
| RN-40 sala previa: orden aleatorio (\|rho\| < 0,05) | -0.0123 | si |
| ESP-03 estado nuevo cada <= 30 s | 44.7 | no |
| ESP-05 sin pase: 100 % PASE_REQUERIDO | 940/1000 | no |
| ESP-04 aviso de agotado (<= 10 s) | None | sin dato |
| FIA-03-1 peticiones sin 5xx (>= 99,9 %) | 97.3655 | no |

CPU del generador (máximo por proceso, % de un núcleo): 0: 86, 1: 94, 2: 94, 3: 93. **Pasa de 80 %: repetir con el generador en otra máquina (V01 §4.2).**

Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`).
