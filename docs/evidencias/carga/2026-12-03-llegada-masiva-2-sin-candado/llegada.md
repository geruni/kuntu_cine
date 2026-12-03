# Llegada masiva (V01 §4.2)

| Criterio | Valor | Cumple |
|---|---|---|
| REN-06 errores visibles (= 0) | 4809 | no |
| REN-06 activos maximos (<= 2000) | 2000 | si |
| ESP-02 admisiones por minuto (± 10 %) |  | no |
| ESP-02 cambio de ritmo efectivo (<= 2 s) | 4.955 | no |
| RN-40 despues de abrir: el ordinal crece con la llegada (rho >= 0,99) | 0.8821 | no |
| RN-40 sala previa: orden aleatorio (|rho| < 0,05) | 0.0175 | si |
| ESP-03 estado nuevo cada <= 30 s | 145.9 | no |
| ESP-05 sin pase: 100 % PASE_REQUERIDO | 943/1000 | no |
| ESP-04 aviso de agotado (<= 10 s) | None | sin dato |
| FIA-03-1 peticiones sin 5xx (>= 99,9 %) | 97.8295 | no |

Faltan a mano: invariantes y cuadre (`make invariantes`, `GET /api/prueba/cuadre-dinero`) y que las entradas vendidas sean los asientos de la preventa (todas sus funciones con `libres = 0`).
