# CA-RNF-OPE-01-1: la traza de una compra, de la petición al `worker`

Hecha el 2026-12-02 (21:39 hora de Lima) con `make levantar-obs` (imagen `grafana/otel-lgtm:0.41.0`), siguiendo `pruebas/guiones/observabilidad.md`.

**X-Traza-Id** de `POST /compras/{id}/pagos` (pago con tarjeta, compra `completada`): `6550fd8e19025b4a00655fc053ecf3af`

Cómo se hizo: `cd pruebas && uv run python ../guiones/compra_para_traza.py` (compra por la API y espera a que el `worker` despache sus eventos), luego `KC_TRAZA=<id> node ../../guiones/capturas_observabilidad.mjs trazas` desde `pruebas/e2e`.

## Qué se ve

- `ope-01-1-traza.png`: Grafana → Explorar → Tempo, buscando ese id. 105 tramos en 2 servicios: la petición (`POST /api/v1/compras/{compra_id}/pagos`, atributos `http.route`, `http.status_code`…), las consultas SQL (`SELECT`, `INSERT`, `UPDATE`), Redis, `compra.pagar`, `pasarela.crear_cargo` (con su `POST` `httpx` al simulador), `compra.emitir` y, en `kuntur-worker`, cuatro `outbox.despachar` (`compra.cobrada`, `compra.completada` y dos `entrada.emitida`).
- `ope-01-1-tramos-de-negocio.png`: la misma traza filtrada por TraceQL a los tramos de negocio.
- `ope-01-1-registros.png`: el salto de la traza a sus registros (Loki, `trace_id = "6550fd8e19025b4a00655fc053ecf3af"`): el registro `peticion` y la llamada a la pasarela, con `traza_id`.

## Notas honestas

- El `outbox.despachar` queda en la **misma traza** pero como raíz huérfana: `outbox_evento` guarda el `traza_id` y no el `span_id` (E06 §11). Tempo lo muestra al final, sin colgar de `compra.emitir`.
- Solo se ven 2 registros: son los que llevan `trace_id`. Los del `worker` llevan el `traza_id` del evento en el campo, no la traza activa de la petición.
- Las capturas se revisaron: sin correos, tokens, cookies ni datos personales. La clave de Grafana se escribió en el formulario de ingreso y ninguna captura lo muestra.
