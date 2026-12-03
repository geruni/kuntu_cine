# Resumen de la corrida

- Peticiones/s en régimen: 54.1
- Errores en régimen: 34942 de 48657 (71.813 %); 4xx inesperados: 0

## Umbrales (ventana de régimen)

| Grupo | n | p50 | p95 | p99 | Umbral p95 / p99 | Cumple |
|---|---|---|---|---|---|---|
| Cartelera y funciones | 9000 | 3.6 | 9.9 | 13.3 | 200 / 500 | True |
| Mapa de asientos | 18 | 16.1 | 18.5 | 18.8 | 300 / 800 | True |
| Apartar | 0 | sin datos | sin datos | sin datos | 300 / 1000 | sin datos |
| Confirmar compra (POST …/pagos completo, incluye la pasarela) | 5 | 56.6 | 58.5 | 58.8 | 1000 / 2000 | True |

## Por ruta (régimen)

| Ruta | n | p50 | p95 | p99 | máx | errores | % | no ok |
|---|---|---|---|---|---|---|---|---|
| GET /cartelera | 19505 | 0.9 | 9.6 | 15.4 | 18.8 | 13733 | 70.408 | {'429 LIMITE_DE_PETICIONES': 16142} |
| GET /compras/{id} | 5 | 16.6 | 17.4 | 17.5 | 17.5 | 0 | 0.0 | {} |
| GET /funciones/{id} | 2097 | 9.1 | 11.1 | 12.0 | 13.2 | 1497 | 71.388 | {'429 LIMITE_DE_PETICIONES': 1747} |
| GET /funciones/{id}/mapa | 18 | 16.1 | 18.5 | 18.8 | 18.9 | 0 | 0.0 | {} |
| GET /peliculas/{id} | 4210 | 8.7 | 11.6 | 13.2 | 16.9 | 3023 | 71.805 | {'429 LIMITE_DE_PETICIONES': 3486} |
| GET /sedes | 22803 | 4.4 | 5.8 | 6.8 | 8.5 | 16689 | 73.188 | {'429 LIMITE_DE_PETICIONES': 18240} |
| GET /yo/entradas | 5 | 13.7 | 15.4 | 15.6 | 15.6 | 0 | 0.0 | {} |
| POST /compras | 4 | 31.6 | 35.9 | 36.3 | 36.4 | 0 | 0.0 | {} |
| POST /compras/{id}/pagos | 5 | 56.6 | 58.5 | 58.8 | 58.9 | 0 | 0.0 | {} |
| POST simulador /pasarela/v1/tokens | 5 | 3.5 | 10.7 | 12.1 | 12.4 | 0 | 0.0 | {} |

## Recorridos

```json
{
  "llegadas": 9250,
  "por_resultado": {
    "error": 9230,
    "completada": 20
  },
  "detalle_no_completadas": {
    "error:GET /sedes": 4350,
    "error:GET /cartelera": 3656,
    "error:GET /peliculas/{id}": 815,
    "error:GET /funciones/{id}": 409
  },
  "llegaron_a_pagar": 20,
  "completadas": 20,
  "completadas_pct_de_los_que_pagaron": 100.0,
  "completadas_terminadas_en_los_15_min": 5,
  "compras_por_estado_final": {
    "completada": 20
  },
  "peticiones_por_recorrido_media": 5.7,
  "duracion_recorrido_completado_s": {
    "p50": 212.7,
    "p95": 234.2
  },
  "medios": {
    "yape": 9,
    "tarjeta": 11
  }
}
```

## SSE

```json
{
  "simultaneas_max": 15,
  "simultaneas_regimen_p50": 0.0,
  "simultaneas_regimen_min": 0,
  "simultaneas_regimen_max": 5,
  "usuarios_activos_regimen_p50": 44.0,
  "usuarios_activos_max": 75,
  "conexiones_abiertas_total": 20,
  "cierres_por_motivo": {
    "cliente": 20
  },
  "reconexiones_por_motivo": {},
  "resincronizar_por_motivo": {
    "conexion": 20
  },
  "fin_por_motivo": {}
}
```

## Latencia de eventos

```json
{
  "asientos_apartados": 48,
  "entregas_medidas": 0,
  "desde_respuesta_ms": {
    "p50": null,
    "p95": null,
    "p99": null,
    "max": null
  },
  "desde_envio_ms": {
    "p50": null,
    "p95": null,
    "p99": null,
    "max": null
  },
  "receptores_esperados": 0,
  "recibidos_en_2s_pct": null,
  "p99_contando_no_recibidos_ms": null,
  "cambios_por_mensaje": {
    "max": 3,
    "pct_mensajes_con_mas_de_3": 0.0
  }
}
```

## CPU del generador

```json
{
  "por_proceso_pct_de_un_nucleo": {
    "0": {
      "p50": 1.0,
      "p95": 3.0,
      "max": 4.0
    },
    "1": {
      "p50": 1.0,
      "p95": 2.0,
      "max": 4.0
    },
    "2": {
      "p50": 1.0,
      "p95": 2.0,
      "max": 3.0
    },
    "3": {
      "p50": 1.0,
      "p95": 2.0,
      "max": 4.0
    }
  },
  "segundos_con_algun_proceso_sobre_80": 0,
  "pc_entera_pct": {
    "p50": 6.0,
    "p95": 11.1,
    "max": 23.2
  },
  "supera_80": false
}
```

## Contenedores (docker stats, régimen)

| Contenedor | CPU media % | p95 % | máx % | Memoria máx MiB |
|---|---|---|---|---|
| kuntur-api-1-1 | 2.9 | 10.9 | 12.1 | 227.4 |
| kuntur-api-2-1 | 3.0 | 10.9 | 12.7 | 114.0 |
| kuntur-correo-1 | 0.2 | 0.2 | 4.3 | 36.6 |
| kuntur-db-1 | 4.0 | 12.6 | 13.8 | 343.4 |
| kuntur-proxy-1 | 2.6 | 4.4 | 4.5 | 106.0 |
| kuntur-redis-1 | 1.5 | 3.5 | 3.8 | 15.1 |
| kuntur-simulador-1 | 3.2 | 10.2 | 11.1 | 34.9 |
| kuntur-worker-1 | 1.6 | 2.0 | 3.5 | 46.6 |
