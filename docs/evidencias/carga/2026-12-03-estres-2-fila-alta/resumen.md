# Resumen de la corrida

- Peticiones/s en régimen: 970.5
- Errores en régimen: 957 de 1746889 (0.055 %); 4xx inesperados: 176

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 770232 | 0.7 | 6.9 | 20.1 | 200 / 500 | True |
| Mapa de asientos | 31278 | 96.4 | 3132.5 | 6652.1 | 300 / 800 | False |
| Apartar | 4770 | 129.9 | 3138.5 | 6543.5 | 300 / 1000 | False |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 4611 | 404.2 | 9838.2 | 13763.6 | 1000 / 2000 | False |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 388358 | 0.7 | 2.6 | 7.0 | 7118.7 | 0 | 0.0 | {} |
| GET /compras/{id} | 4611 | 123.5 | 2840.7 | 5736.3 | 14488.9 | 22 | 0.477 | {'502': 21, '504 ERROR_INTERNO': 1} |
| GET /eventos | 4620 | 28.6 | 1693.6 | 5481.9 | 16202.6 | 66 | 1.429 | {'502': 66} |
| GET /filas/{ambito}/estado | 856291 | 0.5 | 1.9 | 5.5 | 7590.4 | 0 | 0.0 | {} |
| GET /filas/{ambito}/turnos/mio | 2801 | 189.9 | 3685.9 | 7399.2 | 14652.2 | 97 | 3.463 | {'502': 93, '504 ERROR_INTERNO': 4} |
| GET /funciones/{id} | 166487 | 0.7 | 11.0 | 360.0 | 15002.0 | 0 | 0.0 | {} |
| GET /funciones/{id}/mapa | 31582 | 96.4 | 3132.5 | 6652.1 | 14503.2 | 304 | 0.963 | {'502': 293, '403 PASE_REQUERIDO': 176, '504 ERROR_INTERNO': 11} |
| GET /peliculas/{id} | 166639 | 0.7 | 3.0 | 11.3 | 15003.7 | 0 | 0.0 | {} |
| GET /sedes | 48748 | 4.7 | 14.8 | 32.7 | 309.9 | 0 | 0.0 | {} |
| GET /yo/entradas | 4589 | 87.3 | 2610.4 | 5621.7 | 13736.3 | 15 | 0.327 | {'502': 15} |
| POST /apartados | 4790 | 129.9 | 3138.5 | 6543.5 | 14723.9 | 20 | 0.418 | {'409 ASIENTO_NO_DISPONIBLE': 91, '502': 19, '504 ERROR_INTERNO': 1} |
| POST /compras | 4801 | 128.6 | 3222.3 | 6865.4 | 13608.8 | 33 | 0.687 | {'502': 31, '504 ERROR_INTERNO': 2} |
| POST /compras/{id}/pagos | 4779 | 404.2 | 9838.2 | 13763.6 | 15000.3 | 168 | 3.515 | {'504 ERROR_INTERNO': 131, '502': 37} |
| POST /filas/{ambito}/turnos | 48152 | 7.3 | 406.2 | 3037.0 | 14292.0 | 194 | 0.403 | {'502': 189, '504 ERROR_INTERNO': 5} |
| POST /funciones/{id}/sugerencias | 4862 | 94.9 | 3185.2 | 6868.4 | 14377.6 | 38 | 0.782 | {'502': 37, '504 ERROR_INTERNO': 1} |
| POST simulador /pasarela/v1/tokens | 4779 | 7.4 | 30.1 | 75.1 | 279.1 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 49250,
  "por_resultado": {
    "completada": 4574,
    "sin_funcion": 70,
    "sin_asientos": 34,
    "error": 44572
  },
  "detalle_no_completadas": {
    "error:fila": 44276,
    "error:POST /compras/{id}/pagos": 168,
    "sin_funcion": 70,
    "error:POST /funciones/{id}/sugerencias": 38,
    "sin_asientos:SIN_BLOQUE": 34,
    "error:POST /compras": 33,
    "error:GET /compras/{id}": 22,
    "error:POST /apartados": 20,
    "error:GET /yo/entradas": 15
  },
  "llegaron_a_pagar": 4779,
  "completadas": 4611,
  "completadas_pct_de_los_que_pagaron": 96.48,
  "completadas_terminadas_en_los_15_min": 4611,
  "compras_por_estado_final": {
    "completada": 4611,
    "": 168
  },
  "peticiones_por_recorrido_media": 37.4,
  "duracion_recorrido_completado_s": {
    "p50": 231.7,
    "p95": 333.5
  },
  "medios": {
    "tarjeta": 2402,
    "yape": 2377
  }
}
```

## SSE

```json
{
  "simultaneas_max": 1567,
  "simultaneas_regimen_p50": 0.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 1567,
  "usuarios_activos_regimen_p50": 3837.5,
  "usuarios_activos_max": 6513,
  "conexiones_abiertas_total": 4904,
  "cierres_por_motivo": {
    "cliente": 4784,
    "fin_pase_vencido": 120
  },
  "reconexiones_por_motivo": {
    "http_502": 66
  },
  "resincronizar_por_motivo": {
    "conexion": 4904
  },
  "fin_por_motivo": {
    "pase_vencido": 120
  }
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 12027,
  "entregas_medidas": 109613,
  "desde_respuesta_ms": {
    "p50": 496.0,
    "p95": 511.0,
    "p99": 774.0,
    "max": 14694.0
  },
  "desde_envio_ms": {
    "p50": 631.0,
    "p95": 3531.0,
    "p99": 6742.3,
    "max": 19605.0
  },
  "receptores_esperados": 108238,
  "recibidos_en_2s_pct": 99.606,
  "p99_contando_no_recibidos_ms": 782.6,
  "cambios_por_mensaje": {
    "max": 9,
    "pct_mensajes_con_mas_de_3": 10.153
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 20.0,
      "p95": 33.0,
      "max": 45.8
    },
    "1": {
      "p50": 20.0,
      "p95": 33.0,
      "max": 43.9
    },
    "2": {
      "p50": 20.0,
      "p95": 33.0,
      "max": 44.9
    },
    "3": {
      "p50": 20.0,
      "p95": 33.8,
      "max": 43.9
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 23.2,
    "p95": 89.8,
    "max": 97.3
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 62.5 | 190.0 | 213.9 | 317.3 |
| kuntur-api-2-1 | 60.3 | 187.8 | 213.2 | 342.2 |
| kuntur-correo-1 | 2.4 | 11.8 | 19.4 | 49.3 |
| kuntur-db-1 | 45.1 | 153.4 | 238.4 | 632.0 |
| kuntur-proxy-1 | 28.6 | 52.0 | 57.7 | 303.1 |
| kuntur-redis-1 | 7.4 | 19.0 | 21.4 | 27.7 |
| kuntur-simulador-1 | 9.2 | 33.8 | 66.6 | 69.4 |
| kuntur-worker-1 | 29.5 | 94.7 | 98.9 | 192.7 |

## Al terminar: invariantes y cuadre

- `make invariantes`: 17 sin filas, 0 lineas que no son `ok` (`invariantes-al-terminar.txt`).
- Invariantes por la API de apoyo: `{'ok': True}`
- Cuadre de dinero: `{"ok":true,"cobros_sin_destino":[],"cargos_duplicados":[],"reembolsos_duplicados":[]}`
- Bandeja de salida: `{"pendientes":0,"con_error":0}`
