# Observabilidad (T-052): CA-RNF-OPE-01-1, 01-2 y 03-1

Requisito: el perfil `obs` levantado (T-052). Anotar sus direcciones y exportarlas para que las
pruebas automáticas dejen de omitirse:

```bash
export KC_URL_PROMETHEUS=http://localhost:9090   # o donde quede
export KC_URL_TEMPO=http://localhost:3200
cd pruebas && uv run pytest aceptacion/test_fase8_observabilidad.py -v
```

## CA-RNF-OPE-01-1 (traza de una compra)

1. Hacer una compra con tarjeta en la web (o `test_CA_RNF_OPE_01_1…`) y copiar el `X-Traza-Id`
   de la respuesta de `POST /compras/{id}/pagos` (pestaña Red del navegador).
2. En Grafana → Explorar → Tempo: buscar ese id. Deben verse: la petición, las consultas SQL,
   `pasarela.crear_cargo`, `compra.pagar`, `compra.emitir` y el `outbox.despachar` del `worker`.
3. Desde la traza, saltar a los registros (Loki o el que use T-052) con el mismo `traza_id`.
4. Captura de las dos vistas y una nota con el id en `docs/evidencias/observabilidad/`,
   en un `.md` que diga "CA-RNF-OPE-01-1" y el `X-Traza-Id`.

## CA-RNF-OPE-01-2 (alerta `ErroresAltos`)

1. Provocar más de 2 % de respuestas `5xx` del sistema durante 5 min. V02 dice "con el
   simulador provocando 500"; ojo: un 500 de la pasarela no siempre es un 5xx del sistema
   (duda 112). Probar primero `test_CA_RNF_OPE_01_2…` (`-m lento`); si el sistema no responde
   5xx, usar un punto de falla que sí lo haga y anotarlo.
2. Ver la alerta pasar a `firing` y el correo al contacto de `admin_ti`.
3. Captura y nota "CA-RNF-OPE-01-2 ErroresAltos" en `docs/evidencias/observabilidad/`.

## CA-RNF-OPE-03-1 (tablero de SLO)

El tablero vive en `infra/observabilidad/`; la prueba automática comprueba que nombre SLO-1 a
SLO-4 y el presupuesto de errores. Agregar una captura tras una corrida de carga.
