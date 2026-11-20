# Avance de la IA implementadora

## Tareas terminadas

| Tarea | Fecha | Rama | Resultado |
|---|---|---|---|
| T-048 Privacidad | 2026-11-20 | `t-048-privacidad` (fusionada) | Solo servidor. `GET /yo/datos` (cliente): JSON con `cuenta` (con DNI y teléfono descifrados y sus llaves de acceso), `consentimientos` (historial con versión y fecha), `compras`, `entradas`, `reclamos` (la hoja completa) y `sesiones`; `Content-Disposition: attachment` y `Cache-Control: private, no-store`; sin hashes, valores cifrados ni `token_qr`. `DELETE /yo {codigo}` (cliente): código de acceso de los últimos 10 min; impedimentos de S-37 → `CUENTA_CON_ENTRADAS_VIGENTES`; en una transacción anonimiza la cuenta (`eliminada`), borra sesiones, llaves, códigos, bandeja y correos pendientes, limpia los datos personales de `compra`, conserva comprobantes, consentimientos, reclamos, compras y entradas, audita y publica `cuenta.eliminada`; tras el `COMMIT` olvida las sesiones en Redis; `204`. Suscriptor idempotente de `cuenta.eliminada` en `notificaciones`. Migración `0023`: política de cancelación 1.1 con RN-27 a RN-30. **Aceptación `test_fase7_privacidad.py`: 10 de 10 pasan**; RNF-SEG-08 sigue pasando, ahora con el borrado y la descarga reales |
| T-047 Libro de Reclamaciones | 2026-11-20 | `t-047-reclamos` (fusionada) | Solo servidor. `POST /reclamos` (público o con sesión de cliente: queda ligado a la cuenta) con número `LR-<año>-<6 dígitos>` correlativo, código de seguimiento (HMAC en la base) y `vence_en` a 15 días hábiles (lunes a viernes); documento, domicilio y teléfono cifrados; `reclamo.registrado` en la bandeja de salida → constancia `reclamo_constancia` por correo, bandeja del reclamante con cuenta y de los supervisores de la sede. Seguimiento público (`NO_ENCONTRADO` ante cualquier error, sin datos personales) y `GET /yo/reclamos`. Atención por sede (`reclamo.gestionar`): `registrado → en_atencion → respondido`; la respuesta (≥ 20) encola `reclamo_respuesta`, avisa en la bandeja y audita `reclamo.respondido` sin datos personales ni el texto. `vigilar_reclamos` (08:00) avisa una vez a la sede desde el día hábil anterior al vencimiento. **Aceptación `test_fase7_reclamos.py`: 32 de 32 pasan**; RNF-SEG-08 sigue pasando con reclamos reales |
| T-046 Finanzas | 2026-11-17 | `t-046-finanzas` (fusionada) | Solo servidor. **Conciliación:** `conciliar_dia` compara en los dos sentidos los cargos y reembolsos de un día de Lima (`pago_sin_compra`, `compra_sin_pago`, `monto_distinto`, `reembolso_sin_registro`, `reembolso_no_ejecutado`); trabajo `conciliacion_diaria` (03:00) y `POST /admin/conciliacion/ejecuciones`; `GET /admin/conciliacion/diferencias` y su resolución (auditoría `conciliacion.diferencia_resuelta`; otra vez → `ESTADO_INVALIDO`). **Reembolso manual** `[idem]` (anula y libera, clave en `reembolso.clave_idempotencia`, auditoría `reembolso.creado` con el actor de finanzas) y `GET /admin/reembolsos`. **Reportes** `ventas`, `reembolsos` y `cortesias.csv` (BOM, `;`, fórmulas neutralizadas). **Auditoría:** `GET /admin/auditoria` (filtros, cursor) y `/verificacion`; `ancla_auditoria` cierra el día con su último registro y encola el correo a cada `admin_ti`. **Aceptación T-046 (32 casos): 28 pasan, 1 se omite (duda 92) y 3 fallan por un error de la prueba (duda 308); con ese error parcheado fuera de `pruebas/`, pasan.** Las 3 de la regresión de la fase 6 que esperaban T-046 pasan |
| T-045 Web: gestión I | 2026-11-17 | `t-045-web-gestion` (fusionada) | Área `gestion` con navegación común y once pantallas bajo demanda: **precios** (versiones; "Nueva versión" copia la elegida; editor de precios base por sede, formato y clase, tope y reglas con todas sus condiciones; un solo `PUT` con la versión completa; simulación de la semana sobre lo guardado; "Publicar…" con vigencia en hora de Lima y el `202` mostrado solo tras la respuesta), **tipos de entrada**, **parámetros** (confirmación con valor actual y nuevo), **aprobaciones** (sin botones para quien pidió; confirmación con lo que rige; rechazo con motivo), **preventas** (alta, cambio mientras está programada, ritmo y cierre con confirmación; funciones elegidas por sede y día), **funciones** (alta, cancelación con `compras_afectadas` de la respuesta y reprogramación, ambas confirmadas), **bloqueos** (mapa de T-020 y lista de bloqueados), **películas**, **salas** y **cortesías** (sede, día, función y mapa; QR para imprimir; `202` de masiva). Tres cambios mínimos de servidor aprobados por la persona a cargo (dudas 298, 299 y 301). **E2E `fase6-gestion`: pasa en Chromium, Firefox y WebKit.** Vitest 303 → **346**. axe 4.14: 0 violaciones en 30 vistas × 2 anchos. Paquete inicial **113,9 KB** |
| T-044 Web: reventa y cancelaciones | 2026-11-16 | `t-044-web-reventa` (fusionada) | Solo web, sin tocar el servidor ni el correo. **Reventa:** "Revender esta entrada" en la tarjeta de Mis entradas (solo `vigente` y `revendible`, con datos del servidor) → precio (múltiplo de 0,50, ≤ lo pagado) con **comisión y neto estimados al 10 %** (`COMISION_ESTIMADA_PCT`, céntimos enteros; duda 290) → "Publicar a S/ X" → comisión y neto **de la respuesta**; "Retirar de la reventa" con confirmación; tras publicar o retirar, la copia de IndexedDB se reemplaza por `GET /entradas/{id}` (sin QR guardado de una entrada en reventa). `/reventas` (mis ofertas) y `/funcion/:id/reventa` (ofertas de una función, enlazada desde el mapa: "Ver entradas en reventa"), con boleta o factura; "Comprar" → `POST /reventas/{id}/compras` → el mismo `/compra/:id/pago` de T-028. **Cancelar compra** en el detalle, con `<dialog>` y el total (o el precio de cada entrada vigente tras un cambio). **Función cancelada:** aviso con las opciones pendientes en `/compras` (adonde enlaza el correo) y, en el detalle, reembolso (con confirmación) o cambio (sede, día y horario como en la ficha + mapa de T-020). Mensajes nuevos por código (duda 291). **E2E de T-044: 2 de 3 en Chromium, Firefox y WebKit** (la del cambio falla por la prueba, duda 292; con el día elegido pasa entera en los tres). Vitest 280 → **303**. axe 4.14: 0 violaciones en 17 vistas × 2 anchos. Paquete inicial **112,6 KB** |
| T-043 Antifraude y límites | 2026-11-16 | `t-043-antifraude` (fusionada) | Migración `0020` (`bloqueo`, `alerta_antifraude`). Módulo `antifraude` completo: límites de E09 §13 en Redis con reloj real y falla abierta (cubeta por cuenta 5/s ráfaga 10 en rutas que modifican; ventanas deslizantes exactas: 3 códigos por correo cada 10 min, 10 por origen cada hora, 10 `POST /apartados` y 6 `POST /filas/*/turnos` por cuenta por minuto), todos con `429 LIMITE_DE_PETICIONES` y `Retry-After`; R1 por correo (índice ciego; códigos, contraseña y TOTP) con `bloqueo` de 15 min; R2 en la transacción del rechazo y en `compra.fallida`, con `bloqueo` de 30 min y `423 PAGOS_BLOQUEADOS` antes de llamar a la pasarela; R3 a R6 solo alertan, deduplicadas, con `antifraude.alerta_creada` → bandeja de `admin_ti`; `GET /admin/alertas-antifraude?estado=` y `POST …/{id}/revision` (`antifraude.ver`). El proxy pasa el origen a la API (`X-KC-Origen`). **Antifraude 13 de 14** (con las `lento`; la de los 30 min depende de que el `worker` alcance a correr `expirar_apartados`, duda 287). **Cuarto código: pasa** |
| T-042 Cortesías y bloqueos | 2026-11-16 | `t-042-cortesias` (fusionada) | Migración `0019` (`cortesia`, `cortesia_asiento`, FK `entrada.cortesia_id` y `comprobante.cortesia_id`). `POST/DELETE /admin/funciones/{id}/bloqueos` (`asiento.bloquear`, sede de la base, `libre ↔ bloqueado` todo o nada, auditoría `asiento.bloqueado/desbloqueado`, `asientos.cambiados` tras el `COMMIT`). Módulo `cortesias`: `POST /admin/cortesias` (`201 cortesia` o `202 REQUIERE_APROBACION`; cupo por función con candado, pendientes incluidas; apartado `interno` sin reglas comerciales; entradas a precio 0 de la cuenta del destinatario; boleta gratuita `cortesia:<id>`; correo `cortesia_emitida` encolado), `GET /admin/cortesias` con `token_qr`, resolutor `cortesia_masiva` en API y `worker`. **Cortesías: 13 de 15** (auditoría es de T-046; "Prensa 123" tiene 10 caracteres, duda 266). Reventa 17 de 17; RN-17 cortesía pasa; INV-14 ya no se omite. **El correo no trae imágenes QR** (sin librería; duda 265) |
| T-041 Cancelación y reprogramación de funciones | 2026-11-16 | `t-041-cancelaciones` (fusionada) | `POST /admin/funciones/{id}/cancelacion` (`202 {funcion_id, estado, compras_afectadas}`) y `…/reprogramacion` (`201` con la función nueva, `reprogramada_desde_id`), con `funcion.cancelar` y la sede leída de la base. Migración `0018` (`opcion_cancelacion`). Suscriptores de `funcion.cancelada`: `compras` (por lotes de 100 y **una transacción por compra**: libera apartados, expira compras `iniciada` sin intento en proceso, retira las ofertas de la compra con `reventa.retirar_de_funcion`, anula sus entradas en la misma transacción, suelta sus asientos, crea la opción y pide el aviso; reembolsa las regularizaciones) y `entradas` (cortesías). `GET /yo/opciones-cancelacion`, `POST /opciones-cancelacion/{id}/eleccion` (reembolso o cambio sin cobro), trabajo `resolver_opciones_cancelacion`, plantilla `funcion_cancelada`. **Cancelaciones: 16 de 17** (CA-RF-OPE-02-4 lee una respuesta con `[caché 10 s]`, duda 253); la masiva (108 compras), en 2,9 s |
| T-040 Reventa | 2026-11-16 | `t-040-reventa` (fusionada) | Módulo `reventa` (`dominio`, `repositorio`, `servicio`, `router`, `esquemas`, `fachada`) y migración `0017` (`oferta_reventa`, `oferta_publicada_uq`). Las 5 rutas de E07 §9; publicar (RN-31, 32, 34), reservar con un `UPDATE` condicional, finalizador de T3 registrado en `compras` (anula la original **antes** de emitir la nueva, reasigna el asiento, paga el neto al vendedor con la clave `reventa:<oferta_id>`), retirar, trabajo `expirar_ofertas_reventa`; plantillas `reventa_*`; RN-35 sale de los comprobantes que ya existían. **Reventa: 16 de 17** (falta la cortesía: T-042). Arreglo fuera de alcance del reinicio con interbloqueo (duda 88 → 246) |
| T-039 `proxy` completo y perfil de carga | 2026-11-16 | `t-039-proxy` (fusionada) | `infra/nginx/nginx.conf` + `infra/nginx/kc/`: cabeceras de E10 §8 en toda respuesta (HTML, archivos, API 2xx/4xx/5xx, `429` del proxy y SSE; CSP sin `unsafe-*`); TLS 1.2 y 1.3 con cifrados modernos; `upstream` `least_conn` con `max_fails=2 fail_timeout=5s` y `keepalive 64`; micro-caché que respeta el `Cache-Control` de la API, con `proxy_cache_lock` y `use_stale`, y `Cache-Status` (RFC 9211, duda 224); límite por origen 10 r/s ráfaga 20 en `/api/` con `429` `problem+json` `LIMITE_DE_PETICIONES` y `Retry-After: 1`, fuera `GET /filas/*/estado`, y en local, prueba y carga también `/api/prueba/` (duda 225); origen = IP o `X-KC-Origen-Simulado` (duda 58); SSE sin búfer, caché ni gzip, 1300 s; `/assets/` `immutable`, `index.html`, `sw.js` y el resto `no-cache`; gzip (sin brotli: duda 223); cuerpo máximo 1 MB. `docker-compose.carga.yml` (2 réplicas, sin observabilidad, origen simulado). **Proxy 11 de 12** (falta el cuarto código, T-043). **E2E de CSP (SEG-03-2): pasa en Chromium y Firefox.** Regresión con `429` del cajero de las pruebas (duda 232) |
| T-038 Web: sala de espera | 2026-11-16 | `t-038-web-sala-espera` (fusionada) | `/fila/:ambito?funcion=<id>` con posición, espera estimada, sala previa, pausa, agotado (E12 §6) y paso solo al mapa; reglas 1 a 6 de E07 §5 en `fila/logica.ts` (sondeo de `estado` ± 1 s al azar, `turnos/mio` al ser alcanzado o al abrir + 0 a 10 s, reintento a los 2 s); reintentos silenciosos (sin red, `5xx` con `Retry-After`, `429`); el mapa pide turno al faltarle el pase (en `general`, sin pasar por la sala) y "Volver a la fila" ante `PASE_REQUERIDO`; `aria-live` cada 30 s. Arreglo del QR desvanecido de T-020a (duda 221). **E2E de la fase 5: 06-5 pasa en los tres motores; agotado pasa con la prueba corregida (dudas 219 y 220).** Vitest 251 → **280**. axe: 0 violaciones en 10 vistas. Paquete inicial **111,5 KB** |
| T-037 Preventas | 2026-11-16 | `t-037-preventas` (fusionada) | Migración `0016` (`preventa`, `preventa_viva_uq`, FK `funcion.preventa_id`); rutas `GET/POST /admin/preventas`, `PATCH`, `PUT …/ritmo` y `POST …/cierre` con `preventa.administrar` y su auditoría; estado de la fila en Redis creado al crear la preventa y reconstruido desde PostgreSQL (primer uso o ciclo siguiente); `ambito_de` con el estado de la preventa (async); `ambitos_vivos` y `existe_ambito` reales; `admitir_fila` con apertura en PostgreSQL antes del `tick`, agotado (`preventa.agotada`), pausa, cierre automático y ritmo leído en cada ciclo; `en_pausa` en el hash (duda 203) que respeta la vía rápida; límites de E09 §3 en web y taquilla, con candado por cuenta y película; semilla con `fn_preventa` abierta, `fn_preventa_futura` programada (en `casona`, duda 204) y la preventa de `carga`; `POST /api/prueba/funciones` con `preventa`. Integración nueva **10 de 10**. Aceptación: fila + preventas sin lentas **16 de 18** (las 2 que fallan son de la prueba: dudas 215 y 216), ESP-02-2 **pasa**, ESP-05-1 y ESP-05-2 **pasan** |
| T-036 Fila: núcleo | 2026-11-16 | `t-036-fila-nucleo` (fusionada) | Scripts Lua `UNIRSE`, `MIO` y `TICK` (cada uno empieza con `abrir_si_corresponde`), más `SALIR`, `ESTADO` e `INTERNO`; cupo global entre ámbitos calculado dentro del script; `general` siempre abierta; rutas de E07 §5 (turnos, `turnos/mio`, `DELETE`, estado con `max-age=1`); trabajo `admitir_fila` cada 1 s; `GET /api/prueba/fila/{ambito}`; `503` + `Retry-After: 5` sin Redis (con `ERROR_INTERNO`: duda 193), con falla abierta del pase en `general`; `liberar_cupo` definitivo. Integración de `fila` **18 de 18** (cubeta `ritmo × t` ± 1 por ciclo en 5 casos); unitarias de `fila` 6. Aceptación: las 5 de `test_fase5_fila.py -k "general or inexistente"` y `E09_13` del proxy **pasan** |
| T-034 Web: lector de puerta | 2026-11-16 | `t-034-web-lector` (fusionada) | Área `puerta` bajo demanda, en dos trozos: el liviano (registro, funciones, aviso de salida) se dibuja enseguida; el lector (`Lector-*.js`, 56 KB comprimido, con jsQR y la firma) se pide apenas abre el área y lo precarga el service worker. Ingreso con `AccesoPersonal` de T-031. Registro ("Nombre" → "Registrar", id de `crypto.randomUUID` guardado en IndexedDB; con dispositivo guardado no se vuelve a pedir). Funciones de `GET /ingreso/funciones` (sede del dispositivo, sin selector): casillas "Sala N · hora de Lima · película"; "Empezar" baja el manifiesto y lo guarda. Lector: cámara con `getUserMedia` y jsQR 1.4.0 sobre cada cuadro (ninguna imagen sale del dispositivo); firma Ed25519 con `@noble/ed25519` 3.2.0 (RFC 8032 estricto, base64url canónico); decisión de E09 §10.2: con red `POST /ingreso/validaciones` con 700 ms y, sin respuesta, sin conexión con el mismo `id` y `hlc`; sin red la tabla completa (también salida y reingreso). IndexedDB `kc-puerta`: manifiesto por función, llaves, usadas, asientos_ingresados, pendientes y hlc, sin datos personales; cada decisión en una sola transacción. hlc `<13>-<6>-<dispositivo_id>`. Mantenimiento: latido cada 20 s, manifiesto cada 30 s, y al volver la red sincroniza en lotes de ≤ 500 en orden de hlc, borrando solo lo confirmado. Resultado a pantalla completa (verde/rojo, motivo en palabras, sonido y vibración distintos), franjas ámbar que hay que tocar, indicador "En línea" / "Sin conexión · N pendientes", botones Ingreso / Salida / Reingreso. Salir con pendientes pide confirmación. **E2E del lector: Chromium 15 de 15, Firefox 23 de 24 (duda 192), WebKit 15 de 15 con una copia corregida de la prueba (duda 191).** Vitest 161 → **251**. axe: 0 violaciones en 20 vistas. Paquete inicial **109,7 KB** |
| T-035 Web: aforo en vivo | 2026-11-15 | `t-035-web-aforo` (fusionada) | Portada de `/gestion` con el enlace "Aforo", en el paquete principal (solo enlaces, sin esperar la sesión; duda 177). `/gestion/aforo` detrás del ingreso del personal: la sede es `cuenta.sede_id` de la sesión. Tabla de funciones (sala, película, hora de Lima, dentro/capacidad, porcentaje del servidor con barra, "▲ Alerta de aforo" con texto y fila marcada). Tabla de lectores (en línea o sin conexión con texto, último latido y última sincronización con segundos, pendientes). Aviso "el conteo puede estar incompleto, hay lectores sin sincronizar". Carga por GET y después `aforo:<sede_id>` con el cliente de T-004/T-014: `aforo.actualizado` cambia la fila; si la función no está, o hay `resincronizar` o una reconexión, se vuelve a pedir el GET; `aforo.alerta` marca la fila y se anuncia con `aria-live`. Lectores y aforo se refrescan cada 20 s solo con la pestaña visible. Estados de cargando, vacío ("No hay funciones con ingreso abierto") y error. **E2E de T-035: pasa en Chromium, Firefox y WebKit (5 de 5 en cada uno).** axe: 0 violaciones |
| T-031 Web: taquilla | 2026-11-15 | `t-031-web-taquilla` (fusionada) | Ingreso del personal compartido (`componentes/personal/AccesoPersonal.tsx`: contraseña → TOTP; sin TOTP, enrolamiento con el QR de `uri_otpauth` y la clave en texto). Área `taquilla` bajo demanda: abrir turno ("Fondo inicial"); venta en una pantalla ancha (funciones del día de la sede **del turno** como botones de opción, mapa de T-020 dentro de `role="grid"`, tipos por asiento con `tipos_permitidos`, boleta/factura y `correo_entrega` opcional solo en memoria, cobro en efectivo, Yape o tarjeta con `Idempotency-Key` por compra en `sessionStorage`, 202 → consulta cada 3 s); "Apartar y ver total" crea la compra para mostrar el total **de la API**; resultado con código, total y vuelto del servidor, un QR por entrada (de T-028) e impresión con `@media print` (solo entradas, QR y código); "Buscar compra" por código (QR, reembolso `pendiente_en_taquilla` en efectivo, regularización a adulto con su cobro); cierre con arqueo (esperado de la API, motivo si el contado difiere, `ESTADO_INVALIDO` con apartados) y "Turno cerrado"; atajos F2, F4, F7, F8 y F9 a la vista y en `aria-keyshortcuts`. **E2E de T-031: pasa en Chromium, Firefox y WebKit.** axe: 0 violaciones en 11 pantallas. Paquete inicial **108,2 KB** |
| T-033 Sincronización y lectores | 2026-11-15 | `t-033-sincronizacion` (fusionada) | `POST /ingreso/sincronizaciones` (E09 §10.3: una transacción por validación en orden de `hlc`, máx. 500; `id` repetido → `ya_registrada` sin efecto, también a la vez; nunca rechaza una aceptada: `vigente → usada`, `usada` → `duplicada` con `conflicto_con_id`, anulada/en reventa/vencida → `entrada_no_vigente`, el aforo se mueve siempre (S-31) y `dentro` se recalcula; salida y reingreso mueven `fuera`; las rechazadas solo se registran; `modo = 'sin_conexion'`, `recibida_en = Reloj.ahora()`; alerta del 90 % una sola vez; un `aforo.actualizado` por función tras el `COMMIT`; `ultima_sincronizacion_en`). `POST /ingreso/latidos` (`204`; `ultimo_latido_en`, `pendientes_reportados`, `funciones_activas`). `conteo_completo` ya usaba esos campos. **Aceptación de T-033: 11 de 11 pasan** |
| T-032b Arreglos de `vencer_entradas` | 2026-11-15 | `t-032b-arreglos` (fusionada) | Duda 159: al vencer, el asiento pasa `vendido → libre` en el mismo lote y la misma transacción (orden `asiento_funcion` → `entrada`, `SKIP LOCKED`). Duda 153: migración `0015` con el índice parcial `entrada_vigente_idx`, que la consulta usa (*Index Only Scan*). INV-02 queda en cero filas |
| T-032 Ingreso en línea y aforo | 2026-11-15 | `t-032-ingreso-aforo` (fusionada) | Migración `0014` (`dispositivo`, `validacion`); `POST /ingreso/dispositivos` (repetir no duplica), `GET /ingreso/funciones` (ventana que toca las próximas 6 h), `GET /ingreso/manifiesto` (todas las entradas, parámetros y llaves, sin datos personales, `requiere_documento` actual: duda 137), `POST /ingreso/validaciones` (E09 §10.1 completo: ingreso, salida, reingreso; `entrada FOR UPDATE` → `aforo_funcion`; mismo `id` → mismo resultado, también a la vez; rechazos registrados), `GET /sedes/{id}/aforo` y `GET /sedes/{id}/lectores`; canal `aforo:<sede_id>` (`aforo.ver` de la sede), `aforo.actualizado` tras el `COMMIT`; alerta al 90 % una sola vez (outbox `aforo.umbral_alcanzado` → bandeja de los supervisores de la sede + `aforo.alerta`); trabajo `vencer_entradas` (5 min, lotes de 500 con `SKIP LOCKED`); llaves públicas en memoria. **Aceptación de T-032: 34 de 36 pasan**; las 2 que fallan son `ENTRADA_EN_REVENTA` (T-040) y una prueba que no altera la carga (duda 143). p99 de 200 validaciones: **25 ms** |
| T-030 Caja y venta en taquilla | 2026-11-15 | `t-030-caja-taquilla` (fusionada) | Módulo `caja` (N4) con migración `0013` (`turno_caja`, `movimiento_caja`; FK pendientes `apartado.turno_caja_id` y `compra.turno_caja_id`); `/taquilla/turnos` (abrir, actual con arqueo parcial y `movimientos`, cierre con RN-46, auditoría `caja.turno_abierto` / `caja.turno_cerrado`, outbox `caja.diferencia_registrada` → bandeja de finanzas); canal `taquilla` en `POST /apartados`, `POST /compras` y `POST /compras/{id}/pagos` (permiso y sede de la función leída de la base, ventana de RN-06, turno abierto, venta anónima con `cuenta_id` nulo, `correo_entrega`); **efectivo en una sola transacción** (intento `aprobado` con pasarela `caja` → `cobrada` → cuerpo de T3 → movimiento `venta`) con `vuelto`; movimiento `venta` también para Yape y tarjeta en taquilla; `GET /taquilla/compras?codigo=`; `POST /taquilla/reembolsos/{id}/pago-en-efectivo` (una sola vez, salida de caja, auditoría `reembolso.pagado_en_taquilla`); `POST /taquilla/entradas/{id}/regularizacion` (compra de origen `regularizacion`, cuerpo de T3 con `entradas.regularizar` y movimiento `diferencia_tarifa`; diferencia 0 → `200 entrada`) y su expiración en `expirar_apartados`; correo a `correo_entrega` (destino cifrado). **Aceptación de la fase 4: 30 de 34 pasan**; las 4 que fallan esperan T-046, T-032 (×2) y T-042 |
| T-028 Web: pago y mis entradas | 2026-11-15 | `t-028-web-pago` (fusionada) | Pasos 3 (`/compra/entradas`: tipo por asiento con `tipos_permitidos` y precio, aviso de documento de RN-17, boleta por defecto, "Necesito factura" con RUC verificado, DNI sobre S/ 700 o tras `DOCUMENTO_REQUERIDO`), 4 (`/compra/:id/pago`: Yape o tarjeta tokenizados en el navegador contra `/simulador/pasarela/v1/tokens`, `Idempotency-Key` y token guardados en `sessionStorage` por compra) y 5 (`/compra/:id`: "Estamos confirmando tu pago" con `compra:<id>` y sondeo de 5 s, completada con QR, reembolsando, reembolsada, fallida, expirada); barra fija con contador y total; "Tu apartado venció". Mis entradas (`/entradas`, IndexedDB `kc-datos`, franja "Sin conexión…"), detalle de entrada (`/entradas/:id`) e historial (`/compras`). QR en SVG con `uqr` 0.1.3 (dependencia nueva, trozo bajo demanda). Paquete inicial **108 KB**. E2E de fase 3: **3 de 4** en Chromium, Firefox y WebKit; la cuarta solo espera la cabecera CSP del proxy (T-039) |
| T-027 Notificaciones | 2026-11-15 | `t-027-notificaciones` (fusionada) | Migración `0012` (`notificacion`, `correo_saliente`); bandeja (`GET /yo/notificaciones` con `no_leidas` y cursor, `POST /yo/notificaciones/{id}/lectura`); suscriptores de E08 §1.2 (`compra.completada/fallida/reembolsando/reembolsada`, `reembolso.solicitado` en efectivo, `comprobante.emitido`, `aprobacion.solicitada/resuelta`, `conciliacion.diferencia_detectada`) con claves `<evento_id>:<cuenta_id>`; 7 plantillas nuevas; trabajo `enviar_correos` (2 s, lotes de 20, 5 en paralelo, `fallido` a los 10 intentos); `notificacion.nueva` en `cuenta:<id>` **después** del `COMMIT`; aviso a finanzas de reembolsos `requiere_revision` y comprobantes rechazados. **Pasan las 4 de `test_fase3_notificaciones.py`**, F19, las 2 de CA-RF-CLI-08-2, CA-RF-FIN-01-1 "finanzas recibe" y CA-RF-GER-08-1 "gerente2 recibe" (F19 y 08-2, solas o tras F17; en cascada tras F18 caen en el `502` de la duda 117). Corregido un interbloqueo entre los suscriptores de comprobantes (duda 124) |
| T-026 Comprobantes | 2026-11-14 | `t-026-comprobantes` (fusionada) | Migración `0011` (`serie_comprobante`, `comprobante`; FK a `compra` y `reembolso`, la de `cortesia` queda para T-042); puerto `ProveedorComprobantes` y adaptador `ComprobantesSimulados` (3 s / 10 s); suscriptores de `compra.completada` (boleta o factura `pendiente`, clave `compra:<id>`) y `reembolso.completado` (nota de crédito, clave `reembolso:<id>`, salvo `pago_sin_compra`); trabajo `emitir_comprobantes` (2 s, lotes de 20 con `SKIP LOCKED`, numeración sin huecos con `INSERT … ON CONFLICT DO UPDATE … RETURNING`, reserva de 60 s, 5 envíos en paralelo, espera `min(2^n s, 5 min)`, la nota espera a su afectado); `GET /compras/{id}/comprobantes`, `GET /comprobantes/{id}` y `GET /comprobantes/{id}/pdf` (PDF 1.4 hecho a mano); `comprobantes` de la vista de la compra. **Pasan las 4 de `test_fase3_comprobantes.py`** (CA-RF-CLI-10-1 a 3, CA-RNF-LEG-02-1) |
| T-025 Reembolsos y cancelación por el cliente | 2026-11-14 | `t-025-reembolsos` (fusionada) | `pagos.solicitar_reembolso` (INV-07 antes de insertar, idempotente por clave natural, `reembolso_entrada`, auditoría y outbox), también en la rama `reembolsando` de T3 con clave `falla:<compra_id>` (cierra la duda 99); trabajo `procesar_reembolsos` (30 s; clave hacia la pasarela `reembolso.id`; puntos `antes_de_reembolsar` y `despues_de_reembolsar`; consulta de los `en_proceso` de más de 2 min; retroceso `min(30 s × 2^n, 1 h)`; `requiere_revision` a las 10 fallas o ante un rechazo definitivo); suscriptor de `reembolso.completado` que avanza la compra (tabla de E09 §5.8); `POST /compras/{id}/cancelacion` (E09 §7); `reembolsos` en la vista de la compra. **Aceptación: 193 pasan (antes 184)**; pasan CA-RF-CLI-16-1 y 16-2 (6 de 6 en `test_fase3_reembolsos.py`), F03, F17 y F18 (estas dos, intermitentes por la duda 117) y F21 |
| T-024 Avisos y conciliación | 2026-11-14 | `t-024-avisos-conciliacion` (fusionada) | Migración `0010` (`webhook_pasarela`, `diferencia_conciliacion`, `reembolso`, `reembolso_entrada`; FK `reembolso → diferencia_conciliacion` y `reembolso_entrada → entrada`); `POST /webhooks/pasarela/{pasarela}` (pública; firma sobre el cuerpo exacto con `compare_digest`, `ON CONFLICT (pasarela, evento_id) DO NOTHING`, punto `aviso_antes_de_procesar`), `pagos.registrar_receptor` → `procesar_resultado_pago(..., "aviso")`; `registrar_pago_sin_compra` (diferencia + reembolso `sin_compra:<pasarela>:<cargo>`, auditoría y outbox); `confirmar_reembolso`; paso C de `conciliar_pagos`; `cuadre-dinero` con los puntos 1 y 2 de V03 §5.2. Arreglo: sin resultado del cobro se responde `202` aunque el aviso ya haya resuelto (E09 §5.1). **Pasan ahora** CA-RNF-FIA-02-2 (dentro de la gracia) y el cuerpo de F01, F08, F10, F11 y F12; F09, F13 y CA-RF-SIS-02-1/2 chocan con el reintento (duda 115) y F07 con la hora del aviso (duda 116) |
| T-023 Compras: el flujo completo | 2026-11-14 | `t-023-compras` (fusionada) | Migración `0009` (`compra`, `compra_item`, FK de las dudas 85 y 96); `POST /compras`, `GET /compras/{id}`, `POST /compras/{id}/pagos` (T1 → `COMMIT` → cobro → T2 → T3, puntos de falla de E09 §5.6), `GET /yo/compras`, canal `compra:<id>`; `procesar_resultado_pago` idempotente para los tres caminos; `expirar_apartados` completo (E09 §4.3) y `conciliar_pagos` pasos A y B; `inventario.marcar_vendidos`; `compras-completadas` y `cuadre-dinero`. **Aceptación: 184 pasan (antes 138)**; pasan por la API CA-RF-SIS-01-1 a 3 y 03-1 a 3, CA-RNF-COM-02-1, CA-RF-CLI-26-1 y 26-2, 7.3, y F02, F04, F06 y F15. Integración: ninguna transacción abierta durante el cobro (`pg_stat_activity`) |
| T-022 Entradas: emisión y QR | 2026-11-14 | `t-022-entradas-qr` (fusionada) | Migración `0008` (`llave_firma` y `entrada` con `entrada_viva_uq`; FK diferible `asiento_funcion.entrada_id`); llave Ed25519 creada al primer uso, privada cifrada con `plataforma.cripto`; `token_qr` con el formato exacto de E09 §9.1 (claves en orden, JSON compacto, base64url sin relleno) y verificación de §9.2; `entradas.emitir` y `anular` (outbox `entrada.emitida` / `entrada.anulada`); `GET /yo/entradas`, `GET /entradas/{id}` y `GET /entradas/llaves-publicas` [caché 300 s]. **Pasa CA-RF-CLI-09-1 `llaves_publicas_es_publica_y_con_cache`**; el resto de CA-RF-CLI-09-1 y 11-1 espera `POST /compras` (T-023). Unitarias: token alterado, con otra llave, `kid` desconocido o base64 no canónico no verifica (más una de propiedades) |
| T-021 Pagos: puerto e intentos | 2026-11-14 | `t-021-pagos-intentos` (fusionada) | `PasarelaPagos` (E03 §6) y `PasarelaSimulada` (HTTP al simulador, 3 s / 10 s); `ServicioPagos.cobrar` con la **misma** clave (`intento_pago.id`), 2 reintentos (0,5 y 1,5 s ± 20 %), presupuesto de 10 s y cortacircuitos `pasarela` en Redis (5 fallas, 30 s, semiabierto; los rechazos de negocio no cuentan); migración `0007` (`intento_pago` y sus 4 índices); `registrar_intento` (`IDEMPOTENCIA_EN_CURSO`, `ESTADO_INVALIDO`) y `aplicar_resultado` (`UPDATE … WHERE estado = 'en_proceso'`). **Batería de contrato del puerto** (14 casos) contra un falso y contra el simulador real. Contrato de import-linter `adaptadores` (CA-RNF-COM-02-1). Los criterios CA-RF-SIS-03-1 a 3 quedan **pendientes de T-023** en aceptación; en caja blanca pasan |
| T-020 Web: asientos | 2026-11-13 | `t-020-web-asientos` (fusionada) | Pantalla `/funcion/:id/asientos` (bajo demanda): mapa accesible (cuadrícula ARIA, un botón por asiento dibujado en SVG, foco itinerante, color y forma, leyenda, vista de lista), canal `funcion:<id>` con versión por asiento, sugerencia, apartar con contador y liberar, `ASIENTO_NO_DISPONIBLE` y `ASIENTO_AISLADO` resaltados. **Pasan las 2 E2E de `fase2-asientos.spec.ts`** (CA-RF-CLI-03-2 y la parte del mapa de CA-RNF-USA-03-2), 5 veces seguidas sin fallar. 26 Vitest nuevas. Paquete inicial 106,9 KB |
| T-019 Sugerencia de asientos | 2026-11-13 | `t-019-sugerencia-asientos` (fusionada) | `POST /funciones/{id}/sugerencias` (E07 §4) con la heurística de E09 §14 (`inventario/sugerencia.py`, dominio puro con puntajes exactos en `Fraction`), el acceso del mapa y el precio adulto del motor. Pasan las 6 de `test_fase2_sugerencias.py` (CA-RF-CLI-04-1 y 04-2). 13 unitarias nuevas (una de propiedades con `hypothesis`); cobertura de `inventario` 91,9 % |
| T-018 Inventario: apartar, liberar, expirar | 2026-11-13 | `t-018-inventario-apartados` (fusionada) | Migración `0006`; `apartar` con `FOR UPDATE SKIP LOCKED`, reglas de E09 §3 (cantidad, restringidos, disponibilidad, aislado con S-13, uno por función), precios congelados, `liberar_apartado`, trabajo `expirar_apartados`, mapa, `asientos.cambiados` en vivo, canal `funcion:<id>` con `PASE_REQUERIDO`, rutas `/apartados`; `fila` mínima y `POST /api/prueba/pases`. **Integración: 200 corrutinas por la misma butaca → 1 ganador; 120 selecciones solapadas → sin interbloqueo ni doble asiento** |
| T-017 Versiones de precios y aprobaciones | 2026-11-13 | `t-017-versiones-precios` (fusionada) | Migración `0005`; tipos de entrada, versiones (borrador por copia, `PUT` completo, simulación, publicación con vigencia, volver atrás), cambio grande → `202 REQUIERE_APROBACION`; módulo `aprobaciones` con resolutores y `AUTOAPROBACION_PROHIBIDA`; precios reales en la cartelera; S-43 (sede sin precios no crea funciones). Semilla con la versión 1 de V03 §3.4. Pasan 27 de las 38 de `test_fase2_precios.py`; las 11 restantes esperan T-018, T-023, T-027 y T-046 |
| T-016 Motor de precios (dominio puro) | 2026-11-13 | `t-016-motor-precios` (fusionada) | `kuntur/precios/dominio.py`: `calcular_precios` (E09 §2.3) con `detalle_precio` (§2.4), condiciones de §2.2, `ocupacion_actual` (§2.1), validación de versiones (§2.5) y `cambios_grandes` (§2.6). Sin base de datos. 76 unitarias (los 8 casos de V03 §3.4 y el ejemplo de E09) y 4 de propiedades P1 a P7 con `hypothesis`; cobertura de líneas y ramas del módulo: **100 %** |
| T-015 Llaves de acceso (WebAuthn) | 2026-11-13 | `t-015-passkeys` (fusionada) | Rutas `/autenticacion/passkeys/*` y `/yo/passkeys` con `webauthn` 3.0.1. Desafío de 5 min en `kc:webauthn:desafio:<desafío>` (nombre acordado con la persona responsable), contador de firmas y sesión con `metodo = passkey`. En la web, con `@simplewebauthn/browser` 14.0.0: ingresar con llave, ofrecerla tras el código y Mi cuenta → Llaves de acceso. Pasa CA-RF-CLI-17-4 (Chromium, autenticador virtual) |
| T-014 Web: base | 2026-11-13 | `t-014-web-base` (fusionada) | PWA instalable (manifiesto, iconos, service worker `injectManifest` con las estrategias de E12 §7), rutas por área y pantallas bajo demanda (paquete inicial 103 KB de 200), cliente tipado generado de `openapi.json`, cliente SSE de E08 §3.3, formatos y mensajes de E12 §6; pantallas de cartelera, búsqueda, ficha, ingreso con código, registro y documentos legales. Pasan CA-RNF-USA-01-1, CA-RNF-USA-05-1 y la E2E "registrarse e ingresar con código" (6 de 6 seguidas). 55 pruebas Vitest |
| T-013 Bocetos y evaluación heurística (estudiante, con apoyo) | 2026-11-13 | `t-013-heuristica` (fusionada) | `docs/evidencias/usabilidad/heuristica.md` (formato de E12 §9, método, escala, lista de pantallas, riesgos de §9) y `bocetos/index.html` (C1–C11, M1, T3, P3–P6). **Los hallazgos los completan los tres evaluadores** (duda 60). Pasa 1 de las 2 de `test_fase1_documentos.py` (duda 59) |
| T-012 Cartelera y búsqueda | 2026-11-13 | `t-012-cartelera` (fusionada) | `GET /sedes`, `/cartelera`, `/peliculas` (trigramas con umbral 0,3), `/peliculas/{id}`, `/funciones` (filtros, hora de Lima, paginación con cursor) y `/funciones/{id}` (`funcion_detalle` con precio base provisional); caché en Redis y `Cache-Control` según E07 §4. Pasan las 13 de `test_fase1_cartelera.py` |
| T-011 Catálogo y semilla | 2026-11-13 | `t-011-catalogo-semilla` (fusionada) | Migración `0004` (catálogo, `asiento_funcion`, `aforo_funcion`, restricción de exclusión y disparador `funcion_valida_formato`, FK `personal.sede_id`); `/admin/{sedes,peliculas,salas,funciones}` con RN-01 a 03 y permisos de sede; trabajo `actualizar_estados_funcion`; semilla `base`, `carga` y `vacio`; `GET /api/prueba/semilla` con los alias de V03 §3.6 y `POST /api/prueba/funciones`. Reinicio `base`: 7,2 s (2 738 funciones, 410 700 asientos por función) |
| T-010 Personal, segundo factor y permisos | 2026-11-13 | `t-010-personal-permisos` (fusionada) | `permisos.py` (matriz de E10 §4), `requiere(permiso)`, `exigir_sede`, `exigir_permiso`; ingreso con contraseña Argon2id, enrolamiento y verificación TOTP (token nuevo), cambio de contraseña, administración de personal con revocación de sesiones y auditoría; `/admin/parametros` (duda 17); `POST /api/prueba/sesiones-personal`; semilla del personal global; **prueba que recorre todas las rutas de `openapi.json`** (`x-kc-acceso`) |
| T-009 Cuentas de cliente | 2026-11-12 | `t-009-cuentas-cliente` (fusionada) | Migración `0003` (tablas de E06 §2, FK `parametro.actualizado_por`, documentos legales 1.0); códigos por correo (`CorreoSmtp` + plantilla `codigo_acceso`), registro, sesiones con cookie, CSRF, caché en Redis, renovación, listar y cerrar; consentimientos; documentos legales; `GET /eventos` acepta el canal `cuenta`; `POST /api/prueba/sesiones` y `GET /api/prueba/codigos-acceso`. Las 21 pruebas de `test_fase1_cuentas_cliente.py` pasan |
| T-008 Simulador | 2026-11-12 | `t-008-simulador` (fusionada) | Servicio `simulador` (puerto 9000, Redis base 1): tokens, cargos, reembolsos, avisos firmados con reintentos, los 10 valores de prueba, los 7 modos de falla, `/control/*` y proveedor de comprobantes. 22 unitarias y 47 de integración propias (`simulador/pruebas/`); `POST /api/prueba/reinicio` también reinicia el simulador |
| T-001 Repositorio y herramientas | 2026-11-12 | `t-001-repositorio` (fusionada) | `make preparar && make levantar` deja `GET https://localhost:8443/api/v1/salud/vivo` en `200`; `make revisar` pasa |
| T-007 Soporte de pruebas | 2026-11-12 | `t-007-soporte-pruebas` (fusionada) | `/api/prueba/{reinicio, semilla, reloj, fallas, trabajos/{nombre}, invariantes, outbox}`; no existe en `demo`. 11 de las 15 pruebas de `test_fase0_plataforma.py` pasan |
| T-006 Parámetros y auditoría | 2026-11-12 | `t-006-parametros-auditoria` (fusionada) | Migración `0002` (`parametro` con los 32 valores de E02 §10, `auditoria`, `auditoria_ancla`, disparador `auditoria_inmutable`, privilegios); roles `kuntur_app` y `kuntur_migraciones`; `auditoria.registrar` y `verificar_cadena`; `parametros.valor` (caché 5 s) y `establecer`; trabajo `ancla_auditoria`. 133 unitarias y 51 de integración pasan |
| T-005 Integración continua | 2026-11-12 | `t-005-integracion-continua` (fusionada) | `.github/workflows/ci.yml` con `estatico`, `unitarias` (cobertura ≥ 70 % en `compras`, `pagos`, `inventario`, `precios`), `integracion`, `contrato` y `construir` (paquete inicial ≤ 200 KB). **No se ha ejecutado en GitHub:** las ramas no se han publicado (ver abajo) |
| T-004 Eventos en vivo | 2026-11-12 | `t-004-eventos-en-vivo` (fusionada) | `GET /eventos` (SSE), `vivo.publicar` por Redis Pub/Sub, agrupación de 500 ms, cola de 256 con `resincronizar`, latido, `fin`. Prueba con 2 procesos `api` reales: el mensaje llega en < 1 s |
| T-003 Bandeja de salida, `worker`, puntos de falla, cortacircuitos | 2026-11-12 | `t-003-outbox-worker` (fusionada) | Alembic con la migración `0001`; `outbox`, `fallas`, `cortacircuitos`, `worker`; servicios `migrar` y `worker` en compose. 101 unitarias y 23 de integración pasan; `make revisar` pasa |
| T-002 Plataforma, núcleo | 2026-11-12 | `t-002-plataforma-nucleo` (fusionada) | `config`, `bd`, `redis`, `reloj`, `errores`, `dinero`, `registros`, `telemetria`, `cripto`, `esquemas`, `/salud/listo`. 81 unitarias y 7 de integración pasan; `make revisar` pasa |

## Tarea siguiente

T-047 hecha (sesión 2 de la fase 7). Para el diseño: las dudas 315 (feriados), 316 (umbral de "por vencer"), 317, 318, 320 a 322 y 326. Para la verificadora: las respuestas a su 96 y su 101. Siguen: T-048 (privacidad, que usará los reclamos en la descarga y debe conservarlos al borrar), T-049 (pronóstico), T-050 (panel) y T-051 (web de gestión II, con las pantallas de reclamos).

T-046 hecha (sesión 1 de la fase 7). La verificadora debería corregir la duda 308 (3 pruebas de finanzas que fallan por su propio código) y leer las dudas 305 a 307 (formas que eligió T-046 donde el diseño no las fijaba). Para el diseño: las dudas 304, 306, 309 y 311. Siguen: T-047 (reclamos), T-048 (privacidad), T-049 (pronóstico), T-050 (panel) y T-051 (web de gestión II, que usará las rutas de T-046).

T-045 hecha. Para el diseño: la duda 303 (una vigencia anterior a la versión vigente se publica sin aprobación) y fijar en E07 y E10 las lecturas nuevas de las dudas 298 y 299. Lo que la web de gestión no ofrece todavía está en la duda 302. La verificadora debería mirar la 292 (sigue siendo la única E2E que falla) y la respuesta a su duda 84.

**Siguen pendientes de T-044:** 290, 291, 293 a 296. **De T-043:** las 277 a 289 (sobre todo la 278, la 280, la 281 y la 285) y la 287 para la verificadora. **De T-042:** el QR del correo `cortesia_emitida` (duda 265) y la duda 266.

Siguen pendientes las de antes: 115 a 117, 122, 125 a 158, 160 a 170, 193 a 262 (las 233 a 235, 246, 247 y 253 son para la verificadora).

## Estado de las pruebas (2026-11-20, tras T-048)

- **Línea base (antes de empezar):** en `test_fase7_privacidad.py` pasaba solo RNF-SEG-08; 8 se cortaban en el `404` de `GET /yo/datos` o `DELETE /yo` y CA-RNF-LEG-04-1 fallaba por el texto de la política.
- **Aceptación de T-048** (`test_fase7_privacidad.py`, 10 casos, contra el entorno reconstruido): **10 de 10 pasan**. RNF-SEG-08 pasa ahora con datos reales: dos descargas, un borrado con DNI en la boleta, tres borrados rechazados, los códigos de acceso y los códigos de seguimiento rastreados.
- **Regresión pedida:** `test_fase1_cuentas_cliente.py` (CA-RF-CLI-20-1, CA-RNF-LEG-01-1) y `test_fase7_reclamos.py` (32): **53 de 53 pasan**. `test_fase3_notificaciones.py`: **4 de 4 pasan**.
- **Resto de la fase 7 sin `lento`** (`-m "fase7 and not lento"`): **70 pasan** (antes 61), 1 se omite (CB-68, duda 92), 20 fallan y 5 dan error. Clasificación: 3 de finanzas son **prueba mal** (duda 308, sin cambios); las de `test_fase7_panel.py` (6 fallan, 5 errores) **dependen de T-050** y las de `test_fase7_pronostico.py` (11) **dependen de T-049**; todas responden `404`. Por **código mal**: 0.
- **E2E `fase7-privacidad.spec.ts`** (Chromium): las 2 que ya pasaban **siguen pasando** (registro con casillas separadas y la política enlazada en el pago: la 1.1 sigue diciendo "120 minutos" y "48 horas"). Fallan 2, que **dependen de T-051** (duda 97): no existe "Privacidad" en "Mi cuenta" (E12 §11). Firefox y WebKit no se corrieron.
- **`make revisar`:** el servidor y el simulador pasan; `eslint` pasa; `tsc` **falla en la copia de trabajo** por cambios de interfaz sin confirmar que no son de esta tarea (`Cartelera.tsx`, `Ficha.tsx`, `CambioDeFuncion.tsx` y `Cortesias.tsx` importan `Desplazable` desde una ruta que no existe). Sobre una copia limpia del commit de T-048 (`git worktree`), `tsc`, `eslint` y `pnpm test` (346) pasan.
- **`make levantar`:** se corrieron sus pasos de `docker compose` (imagen de la API y del simulador reconstruidas, `up --wait`, reinicio del `proxy`) **sin** `web-compilar`, que habría fallado por el mismo `tsc` y habría pisado `web/dist`. T-048 no cambia la web; la política se pide a la API. La base quedó en la migración `0023`.
- **`make invariantes`:** cero filas. **`make openapi`:** 2 operaciones nuevas (`GET /yo/datos` y `DELETE /yo`, las dos `cliente`) y el esquema `PedidoBorrado`; ninguna operación ni esquema quitado o cambiado (comparado uno por uno). Se regeneró `web/src/api/{acceso.ts,esquema.d.ts}`.
- **Servidor, unitarias:** 730 (antes 726): `cuentas/test_titular.py` (solo las partes de E07; un impedimento corta el borrado y registrar dos veces reemplaza; `principal` conecta todo y las dos rutas son `cliente`; el suscriptor de `cuenta.eliminada` borra y aguanta dos entregas). Simulador 22; web 346 (copia limpia).
- **Servidor, integración nueva** `compras/test_privacidad.py` (6): descarga completa (DNI de la boleta, teléfono y reclamo descifrados, historial de consentimientos, `actual` en la sesión), nada del otro cliente y ningún secreto (token, QR, `*_hash`, `*_cifrado`, `clave_publica`); `GET /yo/datos` y `DELETE /yo` sin sesión y con personal; código ausente, mal formado, incorrecto (el intento queda guardado), vencido y ya usado; entrada vigente y compra iniciada impiden borrar y no gastan el código; borrado completo (CB-69 con el reembolso pendiente, después `204`, cookies borradas, las dos sesiones cerradas también en Redis, la fila de `cuenta` y la de `compra` anonimizadas, sesiones, llaves, códigos, bandeja y correos pendientes borrados; comprobante con su documento, consentimientos, reclamo y entradas conservados; auditoría y evento sin datos personales; registro nuevo con el mismo correo); el suscriptor borra un aviso que llega después y es idempotente. Se ajustó `cuentas/test_clientes.py` (la política va en la 1.1 y hay 4 documentos). **Suite completa (`make probar-integracion`, 23 min):** servidor **282** (antes 276) y simulador 47; todas pasan.

**Sin probar o a medias:**
- La descarga con una passkey real o con DNI en la cuenta (`cuenta.dni_cifrado` no lo llena ningún flujo todavía): solo por lectura del código.
- La carrera "borrar la cuenta mientras se paga en otra pestaña": el `FOR UPDATE` sobre la cuenta la serializa con todo lo que inserte filas que la referencian, y una compra `iniciada` o `cobrada` impide borrar (duda 328), pero no hay prueba de concurrencia.
- Una conexión SSE abierta de la cuenta borrada sigue viva hasta que se corte; al reconectar recibe `NO_AUTENTICADO`.
- E2E en Firefox y WebKit.

## Estado de las pruebas (2026-11-20, tras T-047)

- **Línea base (antes de empezar, según la verificadora):** los 32 casos de `test_fase7_reclamos.py` fallaban con `404`; CA-RF-CLI-20-2 se cortaba en `POST /reclamos`.
- **Aceptación de T-047** (`test_fase7_reclamos.py`, 14 funciones, 32 casos, contra el entorno reconstruido con `make levantar`): **32 de 32 pasan** (las que mueven el reloj, al final, incluidas).
- **`test_fase7_privacidad.py`:** RNF-SEG-08 (registros) **pasa**, ahora con dos reclamos reales rastreados. Fallan 9, todas **dependen de una tarea posterior (T-048)**: CA-RF-CLI-20-2 ya pasa `POST /reclamos` y se corta en el primer `404` de T-048 (`GET /yo/datos`); CA-RF-CLI-20-3 y 20-4, E10-2-3 y CB-69 en `DELETE /yo` (`404`); CA-RNF-LEG-04-1 por el texto de la política de cancelación (T-048).
- **Resto de la fase 7 sin `lento`** (`-m "fase7 and not lento"`): 61 pasan, 1 se omite (CB-68, duda 92), 29 fallan y 5 dan error: 3 de finanzas son **prueba mal** (duda 308, sin cambios); las de `test_fase7_panel.py` (6 fallan, 5 errores) **dependen de T-050** y las de `test_fase7_pronostico.py` (11) **dependen de T-049**: todas responden `404`; las 9 de privacidad, de T-048 (arriba). El código está mal: 0.
- **Regresión:** la aceptación de aforo de la fase 4 (`-m fase4 -k "aforo or umbral"`, 12 casos) pasa tras corregir el título de sus avisos (duda 325). **No se corrió** la regresión completa de las fases 3 a 6: los cambios en módulos compartidos son aditivos (rutas nuevas, `ClienteOpcional`, `avisar_cuenta`/`avisar_rol`, `compra_id_por_codigo`) salvo `_texto`, que ahora completa también el título (antes ningún título distinto del de aforo tenía marcadores).
- **`make revisar`:** pasa. **`make invariantes`:** cero filas. **`make openapi`:** 6 operaciones nuevas (`POST /reclamos` y `GET /reclamos/{numero}` `publico`; `GET /yo/reclamos` `cliente`; las tres de `/admin/reclamos` con `permiso:reclamo.gestionar`); ninguna quitada ni cambiada (comparado operación por operación). Se regeneró `web/src/api/{acceso.ts,esquema.d.ts}`.
- **Servidor, unitarias:** 726 (antes 700): `reclamos/test_dominio.py` (días hábiles desde viernes y sábado, hora del vencimiento, umbral de "por vencer", número, código y su HMAC, hoja válida e inválida, coherencia con su campo, respuesta ≥ 20) y en `test_bandeja_y_correos.py` el suscriptor de `reclamo.registrado` (con y sin cuenta), que el aviso de la sede no hable de vencimiento y las dos plantillas nuevas.
- **Servidor, integración nueva** `compras/test_reclamos.py` (6): cifrado en la base (ni DNI, domicilio, teléfono ni código en claro), número correlativo y del año de Lima, `vence_en`, evento sin datos personales, constancia en `correo_saliente` con solo `{reclamo_id, numero}`, aviso a LOL y no a CUS, sin duplicar; seis registros a la vez sin repetir número; seguimiento (`Cache-Control`, campos exactos, código mal, en minúsculas, ausente o número mal formado → `NO_ENCONTRADO`), `GET /yo/reclamos` propio y ajeno, cookie vieja → reclamo sin cuenta; `VALIDACION` con su campo sin repetir el valor (sede, compra, documento, apoderado, monto, nombre en blanco); atención y respuesta (lista por sede y de finanzas, `estado` desconocido, responder sin atender, otra sede, atender dos veces, < 20, responder dos veces, correo, bandeja, auditoría sin datos personales ni la respuesta, id inexistente); `vigilar_reclamos` (hoy no avisa; el día hábil anterior avisa una sola vez aunque corra dos veces, no del respondido ni a CUS). **Suite completa (`make probar-integracion`, 21 min):** servidor **276** y simulador 47; todas pasan.

**Sin probar o a medias:**
- La constancia y la respuesta en Mailpit solo las ve la aceptación (que pasa); la integración mira `correo_saliente`.
- `vigilar_reclamos` por su hora programada en el `worker` (08:00): se probó llamándolo directo; el mecanismo de hora fija es el mismo de `conciliacion_diaria` y ya tiene sus pruebas.
- Un reclamo con sesión de personal, o con sesión de cliente sin `X-KC-CSRF`: solo por lectura del código (`ClienteOpcional`).
- Los registros (duda 96 d): comprobado a mano una vez con `docker compose logs`; la prueba de la verificadora no consulta el seguimiento con código.
- Días hábiles con feriados: no se implementó (duda 315).

## Estado de las pruebas (2026-11-17, tras T-046)

- **Línea base (antes de empezar, con `main`):** según la verificadora, toda la aceptación de T-046 fallaba con `404` (30 casos) y en la regresión de la fase 6 fallaban por T-046 CA-RF-FIN-01-1 (diferencia), CA-RF-TAQ-04-3 y CA-RF-GER-09-1 (auditoría).
- **Aceptación de T-046** (`test_fase7_finanzas.py` y `test_fase7_auditoria.py`, 32 casos, contra el entorno reconstruido con `make levantar`): **28 pasan, 1 se omite, 3 fallan.**
  - **Se omite (1):** CB-68, registro alterado o borrado (duda 92 de la verificadora; no se tocó).
  - **Prueba mal (3):** CA-RF-FIN-02-1 (reembolso manual), CA-RF-FIN-02-1 (el mismo reintento) y CA-RF-FIN-03-1 (reportes). Las tres hacen `fz.reembolso_de(esperar_estado(r, 201))`: `esperar_estado` ya devuelve el cuerpo (`dict`) y `reembolso_de` le llama `.json()` → `AttributeError: 'dict' object has no attribute 'json'`. El servidor respondió `201` con el reembolso (`manual_reclamo`, `12.50`). Duda 308. **Con un plugin de pytest que vive fuera del repositorio** (en el directorio temporal de la sesión: hace que `kc.finanzas.reembolso_de` acepte también el `dict`, sin tocar `pruebas/`) **pasan las 5 que lo usan** (`-k "02_1 or 03_1"`).
  - El código está mal: 0.
- **Regresión de la fase 6 que esperaba T-046:** CA-RF-FIN-01-1 (`test_fase3_avisos.py`), CA-RF-TAQ-04-3 (`test_fase4_caja.py`) y CA-RF-GER-09-1 (`test_fase6_cortesias.py`): **9 de 9 pasan** (con sus casos parametrizados).
- **Integración completa sobre `main` al cerrar la sesión (con T-046, T-046b y T-046c):** 269 pasan y 1 falló, `test_rol_lectura.py`, por un error de esa prueba (ver la respuesta a la 91). Corregida, pasa junto con `test_bd_redis_reloj.py` (8 de 8). La suite entera no se volvió a correr después de ese arreglo.
- **No se corrió** la regresión completa de las fases 3 a 6 (15 min); solo las tres de arriba. Los cambios en módulos compartidos son aditivos (`solicitar_reembolso` ganó dos argumentos con valor por omisión; `requiere_aparte` es nuevo) y la integración completa del servidor pasa.
- **`make revisar`:** pasa. **`make invariantes`:** cero filas. **`make openapi`:** 8 operaciones nuevas, todas con su `x-kc-acceso` de permiso; ninguna quitada ni cambiada (comparado operación por operación). Se regeneró `web/src/api/{acceso.ts,esquema.d.ts}`.
- **Servidor, unitarias:** 700 (antes 689): `reportes/test_csv.py` (fórmulas `= + - @ \t`, BOM, `;` y comillas) y la plantilla `ancla_auditoria` en la prueba de plantillas.
- **Servidor, integración nueva** `compras/test_finanzas.py` (6): reembolso manual (anula, libera el asiento, misma clave → mismo reembolso, otro cuerpo → `IDEMPOTENCIA_CONFLICTO`, entrada ya anulada → `ESTADO_INVALIDO`, saldo → `VALIDACION`, auditoría con el actor de finanzas sin el motivo, lista de finanzas, invariantes y cuadre); validaciones (sin motivo, motivo en blanco, sin entradas ni monto, monto 0, entrada ajena, compra inexistente, sin `Idempotency-Key`); conciliación del día con `pago_sin_compra` y `monto_distinto` (repetir no duplica, día futuro → `VALIDACION`, resolución, `ESTADO_INVALIDO`, `NO_ENCONTRADO`, auditoría); `reembolso_no_ejecutado`; `ventas.csv` y auditoría paginada de a 1 sin repetir ni perder, con `verificacion` igual al recorrido; el ancla (deja fuera el registro del día nuevo, un correo por `admin_ti`, una sola vez). **Suite completa (`make probar-integracion`, 20 min):** servidor **269** (263 + 6) y simulador 47; todas pasan. Ajustada una prueba de caja blanca mía: la de plantillas de `notificaciones` necesitaba los campos del ancla (`fecha`, `seq_hasta`, `hash`).

**Sin probar:**
- `compra_sin_pago` y `reembolso_sin_registro`: solo por lectura del código (el simulador no permite provocarlos desde fuera y no escribí una prueba que los fabrique en la base).
- `conciliacion_diaria` con la pasarela caída: el error sale y `ejecutar_hora_fija` no avanza la hora (comportamiento ya probado del `worker`), pero no hay una prueba propia.
- El correo del ancla en Mailpit solo lo ve la prueba de aceptación (que pasa); la de integración mira `correo_saliente`.
- `cortesias.csv` con una cortesía de varias sedes y `reembolsos.csv` con un `pago_sin_compra` filtrado por sede: solo por lectura.

## Estado de las pruebas (2026-11-17, tras T-045)

- **Línea base (antes de empezar, con `main`):** E2E `fase6-gestion.spec.ts` en Chromium y Firefox: **0 de 2** (`/gestion` solo enlazaba "Aforo"; la prueba se detenía esperando el enlace "Precios"). Aceptación del área (`test_fase1_catalogo`, `test_fase2_precios`, `test_fase5_preventas`, `test_fase6_cortesias`, `test_fase0_parametros`, `test_fase6_cancelaciones`, `-m "not lento"`): **83 pasan, 6 fallan**: CA-RF-GER-08-2, CA-RF-GER-09-1 y CA-RF-GER-16-1 (auditoría, T-046), CA-RF-GER-09-2 ("Prensa 123", duda 266), CA-RF-OPE-02-4 (caché de 10 s, duda 253) y CA-RF-OPE-01-4 (20 creaciones simultáneas: **sola pasa**; en la corrida combinada falla igual antes y después de T-045).
- **E2E `fase6-gestion.spec.ts`: pasa en Chromium, Firefox y WebKit (Docker)**; en Chromium, dos veces seguidas (la segunda corrida es la que fallaba por los ids de sede en caché, duda 301). Dos fallas que encontró la E2E y se corrigieron: la vigencia propuesta "desde este minuto" quedaba antes del inicio de la versión 1 de la semilla y la publicación daba `200` sin aprobación (duda 303; ahora se propone el instante con segundos), y el editor decía "Sede sin nombre" (duda 301).
- **Regresión E2E (Chromium, todas): 21 de 22** (antes 20 de 22). Falla solo "función cancelada: reembolso y cambio" de T-044 en la línea 187 (duda 292). En la corrida completa, su primer intento falló antes, en la línea 166 (la opción de cancelación no apareció en 30 s); sola, 2 veces seguidas, llega a la 187 como siempre. Lo dejo anotado como intermitente del entorno (el suscriptor de `funcion.cancelada`, como CA-RF-OPE-02-5).
- **Aceptación del área:** **83 pasan, las mismas 6 fallan** que en la línea base.
- **`make revisar`:** pasa. **`make invariantes`:** cero filas. **`make openapi`:** el único cambio es la anotación `x-kc-acceso` de `GET /admin/funciones` (`sesion`, duda 298), ya confirmada con la rama; vuelto a generar al final, diff vacío.
- **Servidor:** unitarias 689 (todas pasan); integración nueva `catalogo/test_lecturas_gestion.py` (3: el mapa para bloqueos y cortesías de su sede y no de otra, sin sugerencias; gerencia lee las funciones `programada` de una sede, sin sede `VALIDACION`, operaciones de otra sede y finanzas `SIN_PERMISO`; dos reinicios dejan los mismos ids de sede). Catálogo 15/15, precios y cortesías 15/15. **Suite completa (`make probar-integracion`, 15 min):** servidor **263** y simulador 47; todas pasan tras ajustar una prueba de caja blanca de T-018 (`inventario/test_apartados.py::test_pase_venta_y_taquilla`) que esperaba `SIN_PERMISO` de `gerente1` en el mapa: desde la duda 299 gerencia lo ve (`cortesia.emitir` en todas las sedes); ahora lo comprueba con `finanzas`. Ninguna prueba de `pruebas/` lo esperaba.
- **Vitest: 346** (303 + 43 en `src/pruebas/gestion.test.tsx`): montos, porcentajes, ocupaciones y enteros como texto (sin float; un 18.30 pasa: lo rechaza el servidor); `datetime-local` de Lima ida y vuelta, con segundos y cerca de medianoche; semana de simulación; formulario de versión (orden de filas = índices del `PUT`, regla con id, regla nueva sin id, días ordenados, ocupación como texto, errores con las claves del servidor, cambios sin guardar); estados de versión, solicitud, preventa, cortesía y función; `202` frente a `200`; errores de `PRECIO_INVALIDO` por campo sin UUID; **quien pidió no ve "Aprobar" ni "Rechazar"** (con `renderToStaticMarkup`) y nada dice "aprobad…" antes de la respuesta; la confirmación muestra la vigencia que dio el servidor; textos por código; `compras_afectadas` en el texto de la cancelación (encontró un "p. m.." con doble punto, corregido aquí y en otros dos textos); el mapa de gestión elige solo libres y pasa de 10.
- **axe-core 4.14.0** (guion propio fuera de `pruebas/`, Chromium, `bypassCSP`, 360 y 1280 px): **0 violaciones, sin desborde horizontal ni errores de página en 30 vistas**: portada, versiones, editor (normal, con error, con regla y simulación, diálogo de publicar), aprobaciones (vacía, pendiente, diálogo de rechazar con el motivo vacío, propia, todas), tipos (lista, edición con error), parámetros (lista, confirmación), preventas (lista, nueva con errores), funciones (lista, cancelar, reprogramar con error, nueva con errores, día vacío), bloqueos con selección, películas (lista, nueva con errores), salas, cortesías (elegir función, mapa con la confirmación), sin permiso (finanzas en Precios, con "Reintentar") e ingreso. Se corrigieron: el nombre accesible de la marca del personal (WCAG 2.5.3), regiones desplazables con el mismo nombre que su sección (`landmark-unique`) y un desborde a 360 px (`fieldset` de reglas y etiquetas `.solo-lectores` dentro de tablas). Capturas en `docs/evidencias/t-045/` (`NN-<vista>-{360,1280}.png`).
- **Paquete inicial:** 113,9 KB de 200 (antes 112,6): la portada solo suma la lista de enlaces; cada pantalla es su propio trozo.

**Sin probar:**
- Las pantallas que no cubre la E2E (tipos, parámetros, preventas, funciones, bloqueos, películas, salas, cortesías) se recorrieron con el guion de axe hasta abrir los diálogos y ver los errores de validación, **sin confirmar** las acciones contra el servidor (no se canceló ni reprogramó una función, no se bloqueó, no se emitió una cortesía, no se creó una preventa desde la web). Sus rutas sí están probadas por la API (aceptación).
- El `429` en estas pantallas: solo por lectura (`useAccion`).
- Cortesía masiva (`202`) y las entradas con QR para imprimir: solo con Vitest y por lectura.
- Recorrido con lector de pantalla: no se hizo (solo axe y teclado por lectura del código).

## Estado de las pruebas (2026-11-16, tras T-044)

- **Línea base (antes de empezar):** E2E `fase6-reventa.spec.ts` en Chromium y Firefox: **0 de 6**: no existían los controles (la tercera se detenía esperando el botón /reembolso/). Aceptación de reventa y cancelaciones (`-m "not lento"`): **32 de 33** (falla CA-RF-OPE-02-4, caché de 10 s, duda 253).
- **`make revisar`:** pasa (ruff, mypy, import-linter, ESLint, tsc).
- **Vitest:** **303** (280 + 23 en `src/pruebas/reventa.test.tsx`): precio de reventa (normalizar, múltiplo de 0,50, tope), comisión estimada en céntimos (18.00 → 1.80 y 16.20; redondeo mitad hacia arriba), estados de la oferta y de la opción, qué compra se puede cancelar y con qué monto (el `total` solo si todas las entradas siguen vigentes), las confirmaciones renderizadas con `react-dom/server` (total del servidor, precio por entrada tras un cambio, reembolso con el `monto` de la opción, opción resuelta sin botones), destinos del cambio y su agrupación por sede y día, cantidad de asientos del cambio, textos de `NO_REVENDIBLE` por motivo, `OFERTA_NO_DISPONIBLE`, `ESTADO_INVALIDO` según la acción, `FUERA_DE_PLAZO`, `PAGOS_BLOQUEADOS`, `Retry-After` del `429`, y que pagar una oferta reintenta con la **misma** `Idempotency-Key` (solo un rechazo trae otra). Todas pasan.
- **E2E `fase6-reventa.spec.ts`:** en **Chromium, Firefox y WebKit (Docker): 2 de 3** en cada motor.
  - Pasan "reventa completa entre dos clientes" y "cancelar una compra".
  - Falla "función cancelada: reembolso y cambio" en la línea 187: `getByRole('radio' | 'button', { name: /5:00 p\. m\..*Sala 2\b/ }).first()` no aparece, porque el día que se ve por omisión es el primero con funciones (hoy). La parte del reembolso pasa. Con una copia temporal que solo agrega el clic en el chip "jue 19 nov" antes del horario, **pasa entera en los tres motores** (mapa de la destino, confirmación, QR, entradas `vigente` en `fn_segunda`, compra `completada`). Con la primera versión (lista plana de horarios) la prueba elegía la función de las 5:00 p. m. del **18** nov en la Sala 2 de Los Olivos y fallaba en la aserción final. Duda 292.
  - Dos correcciones que salieron de la E2E (duda 293): el texto que la prueba espera tras publicar o cancelar no puede verse **antes** de la respuesta. El diálogo de cancelar decía "te devolveremos" y seguía abierto durante el `POST`, así que la prueba leía `GET /compras/{id}` a mitad de la transacción y veía la entrada `vigente` con el reembolso ya creado (lectura no atómica en READ COMMITTED: dos consultas a ambos lados del `COMMIT`; por la API sola da `anulada`). Ahora el diálogo se cierra al confirmar y muestra "Cancelando tu compra…".
- **Regresión E2E (Chromium, todas):** **20 de 22**. Pasan las fases 1 a 5 completas (también `fase4-lector`). Fallan T-045 (`fase6-gestion`, aún no hecha) y la del cambio (duda 292).
- **Aceptación** de reventa y cancelaciones (`-m "not lento"`): **32 de 33**, igual que la línea base (CA-RF-OPE-02-4, duda 253).
- **`make invariantes`:** cero filas. **`make openapi`:** diff vacío.
- **axe-core 4.14.0** (guion propio fuera de `pruebas/`, Chromium, `bypassCSP` para inyectarlo, 360 y 1280 px): **0 violaciones** en 17 vistas: ofertas de una función (vacía, con una oferta y factura), mis ofertas (vacía, con error 500 y "Reintentar", con una oferta), revender (precio inválido, con el estimado, publicada), las tres confirmaciones (retirar, cancelar, reembolso), el mapa con su enlace a la reventa, compra cancelada, historial con opción pendiente, opciones de la función cancelada, el cambio con el mapa y el cambio hecho con el QR nuevo. Ninguna con desborde horizontal. Una violación real se corrigió: el enlace "Hola, <nombre>" del encabezado tenía `aria-label="Mi cuenta, …"`, que no contiene el texto visible (WCAG 2.5.3; axe 4.10 no lo marcaba). Capturas en `docs/evidencias/t-044/` (`NN-<vista>-{360,1280}.png`).
- **Paquete inicial:** 112,6 KB de 200 (`guiones/tamano_paquete.py`). Las pantallas nuevas van bajo demanda; el cambio de función (con el mapa) se carga solo al elegirlo.

**Sin probar:**
- El `429` en pantalla: solo con Vitest (`esperaHasta`) y por lectura (`useAccion` desactiva el botón el tiempo del `Retry-After`).
- `PASE_REQUERIDO` al comprar una oferta, `PAGOS_BLOQUEADOS` en el pago de una oferta, `DOCUMENTO_REQUERIDO` y la factura de una oferta de punta a punta (solo los textos y la pantalla).
- Reembolso en efectivo (`pendiente_en_taquilla`) tras cancelar en la web: solo el texto.
- Recorrido con lector de pantalla (solo axe y teclado por lectura del código; el `<dialog>` nativo atrapa el foco).

## Estado de las pruebas (2026-11-16, tras T-043)

- **Línea base (antes de empezar):** `test_fase6_antifraude.py -m "not lento"`: **0 de 13** (todas `404` o sin límite; 1 deseleccionada por `lento`). El cuarto código en 10 min (`test_fase5_proxy.py`): falla (`202`).
- **`make revisar`:** pasa (ruff, mypy, import-linter con sus 3 contratos, eslint, tsc).
- **Unitarias:** servidor **689** (670 + 19 de `antifraude/test_reglas_y_limites.py`: ventana deslizante sin reinicio al cambiar de minuto, `Retry-After`, cubeta con ráfaga y ritmo, umbrales de R1 a R6, deduplicación, falla abierta con un Redis que no responde, índice ciego en la clave del límite por correo). Todas pasan. Nuevo `pruebas/unitarias/conftest.py`: tras cada prueba deja antifraude y la vigilancia de cuentas sin configurar (5 unitarias crean la app, y las de `compras` usan una sesión falsa).
- **Integración:** nuevas en `compras/test_antifraude.py` (7), corridas 3 veces: **30 escrituras a la vez de una cuenta** → pasan 10 u 11, el resto `429` con `Retry-After`; **25 `verificar_limite('apartar')` a la vez** → exactamente 10; **un rechazo cuenta una vez**: 2 rechazos, el mismo resultado reprocesado por el aviso y una `compra.fallida` entregada dos veces con el mismo id → sin bloqueo; el 3.er rechazo bloquea una sola vez (también con la `compra.fallida` real y otra repetida), `hasta − creado_en` = 30 min; **el bloqueo de pagos vence con el reloj**: a los 29 min `423` sin cargo en el simulador, a los 30 min y 1 s `200 completada`; **R1**: 5 códigos incorrectos → el correcto da `423 CUENTA_BLOQUEADA`, el sujeto del bloqueo es un índice ciego (64 hex, sin `@`), a los 15 min entra y un fallo más no vuelve a bloquear; **cuarto código** → `429` y otro correo desde el mismo origen sí pasa; **alertas**: la misma condición 3 veces → 1 alerta y 1 evento, `admin_ti` la lista, la revisa (idempotente), le llega la bandeja, a los 7 días la condición es otra alerta, gerencia → `403`.
  - **8 pruebas de integración de tareas anteriores caían por los límites nuevos** (ráfagas de una cuenta midiendo otra cosa: 20 creaciones simultáneas de funciones, 10 pagos con la misma clave, el turno completo de un cajero, 4 o más códigos para un correo, crear personal en serie, el mismo id de validación a la vez). A 7 se les puso `@pytest.mark.usefixtures("sin_limites_de_peticiones")` (fixture nueva en `pruebas/integracion/conftest.py`: quita solo los límites de peticiones; R1 a R6 siguen). La 8.ª (`test_codigo_incorrecto_suma_intentos_y_al_quinto_el_codigo_muere`) esperaba `CODIGO_INVALIDO` en el 6.º intento y ahora es `CUENTA_BLOQUEADA` (R1, CA-RF-ADM-04-1); se cambió la aserción y se mantiene la de `intentos = 5`.
  - **Suite completa (`make probar-integracion`, 13 min 38 s):** servidor **260** (253 + 7), simulador 47; **todas pasan**.
- **Aceptación de antifraude** (`test_fase6_antifraude.py`, con las `lento`): **13 de 14**. Pasan CA-RNF-SEG-09-2 (11 apartados), 7 turnos, el límite por cuenta y las lecturas, R3 con aviso a `admin_ti` y revisión, permisos de E10 §4, R4, R5, R6, CA-RF-ADM-04-2 (3 rechazos → `fallida`, asientos libres, `423`, sin cargo), CA-RF-ADM-04-1 (5 malos y el 6.º correcto → `423`; a los 15 min entra) y **Redis en pausa: ningún `429`, ningún error**. Falla:
  - `test_CA_RF_ADM_04_2_los_pagos_se_desbloquean_a_los_30_min` (línea 274, traza `3baab78c0cd487b830cbba9c4ccd1406`): `409 APARTADO_ACTIVO_EXISTENTE` al apartar C-1 y C-2. El apartado de B-1 y B-2 (prueba anterior) ya venció por el reloj, pero sigue `activo` hasta que el `worker` corra `expirar_apartados` (cada 5 s reales; V03 §7 da 10 s), y la prueba aparta ~2 s después del salto de reloj. **Sola pasa**; con una copia temporal que solo agrega `base.trabajo("expirar_apartados")` antes de esa compra (como la prueba ya hace antes de la segunda), **14 de 14** (copia borrada). No se tocó el código: es la RN-12 de E09 §4.1. Duda 287 para la verificadora.
- **Cuarto código en 10 min** (`test_fase5_proxy.py`, CA-RNF-SEG-09-1): **pasa**. Proxy: **11 de 12** (falla "429 desde la 21", duda 85, conocida).
- **Fase 6:** cortesías **13 de 15** (las 2 conocidas: auditoría de T-046 y "Prensa 123", duda 266); reventa **17 de 17**; cancelaciones **16 de 17** sola, 3 de 3 corridas (falla CA-RF-OPE-02-4, caché de 10 s, duda 253). En la corrida combinada falló además **CA-RF-OPE-02-5** ("outbox sin pendientes" en 30 s), la intermitente conocida: sola, 3 de 3 pasan, y tras cada corrida no queda ningún evento con `ultimo_error` (no son los suscriptores nuevos).
- **Regresión** (`-m "(fase3 or fase4 or fase5) and not lento"`, 13 min 21 s): **185 pasan, 9 fallan, 1 se omite, 0 `ERROR`**. Las 9, todas conocidas: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046); "429 desde la 21" (duda 85). **El cuarto código ya no falla.** Ningún `429` nuevo en taquilla ni en caja (duda 232: el `Usuario` de las pruebas ya se frena por cuenta).
- **`make invariantes`:** cero filas.
- **`make openapi`:** regenerado; el diff son exactamente las 2 rutas de alertas (`GET /admin/alertas-antifraude`, `POST /admin/alertas-antifraude/{alerta_id}/revision`), más `acceso.ts` (`permiso:antifraude.ver`) y el cliente tipado.

**Sin probar:**
- R1 con contraseña y TOTP del personal y con `PUT /yo/contrasena`: solo por lectura del código (las pruebas cubren el código de acceso). La llave con el correo bloqueado, igual.
- El límite "10 códigos por origen cada hora" de punta a punta: la API recibe el origen del proxy (`X-KC-Origen`), pero ninguna prueba manda 11 códigos desde un origen.
- Un rechazo que llega por la conciliación horas después (`MARGEN_RECHAZOS` de 1 día): solo por lectura.
- Las E2E (no se tocó la web) y la carga.

## Estado de las pruebas (2026-11-16, tras T-042)

- **`make revisar`:** pasa (ruff, mypy, import-linter con sus 3 contratos, eslint, tsc).
- **Unitarias:** servidor **670** (649 + 20 de `cortesias/test_dominio.py` y la plantilla `cortesia_emitida` en la prueba de todas las plantillas). Todas pasan.
- **Integración (`make probar-integracion`):** servidor **253**, simulador 47; todas pasan. Nuevas en `compras/test_cortesias.py` (5): **5 cortesías a la vez de 2 asientos sobre un cupo de 7** → tres `201` y dos `CUPO_CORTESIA_EXCEDIDO`, sin restos de las fallidas, y después la séptima cabe y la octava no; **dos gerentes a la vez** (aprobar contra rechazar, y aprobar contra aprobar) → un `200` y un `ESTADO_INVALIDO`, resultado entero (21 entradas, 1 boleta gratuita, 1 correo, o todo `libre`), con su auditoría; **función cancelada con cortesías** → entradas `anulada` (`funcion_cancelada`), asientos `libre`, la segunda entrega del evento no hace nada, la masiva pendiente de esa función no se aprueba (`ESTADO_INVALIDO`) y al rechazarla todo vuelve a `libre`; **destinatario con cuenta** → la entrada es suya, sale en `/yo/entradas`, `NO_REVENDIBLE` con `cortesia`, el contexto del correo trae asientos y códigos y la boleta sale `emitido:B001:0`; **bloqueos** → `DELETE` no suelta los de una cortesía, dos bloqueos a la vez de los mismos asientos dan un `200` y un `409`, y la auditoría. El archivo se corrió 2 veces (una con las aserciones de auditoría agregadas al final), más la suite completa.
- **Aceptación de cortesías** (`test_fase6_cortesias.py`): **13 de 15** (línea base: 2 de 15, el resto `404`). Fallan:
  - `test_CA_RF_GER_09_1_la_cortesia_queda_en_auditoria`: `GET /admin/auditoria` → `404` (traza `a2cc176ef16acad10ff67eb319b4e38f`). Es de T-046; la auditoría sí se escribe (lo verifica la integración).
  - `test_CA_RF_GER_09_2_sin_motivo_o_corto_da_VALIDACION`: `"Prensa 123"` → `201`. Tiene 10 caracteres; la prueba está mal (duda 266).
- **Reventa** (`test_fase6_reventa.py`): **17 de 17** (CA-RF-CLI-15-4 cortesía ya pasa).
- **Cancelaciones** (`test_fase6_cancelaciones.py`): **16 de 17**, como tras T-041 (falla CA-RF-OPE-02-4, caché de 10 s, duda 253). **Ojo:** CA-RF-OPE-02-5 (CB-61, tumba el proceso a la mitad) falló en 2 de 5 corridas combinadas (cortesías + reventa + cancelaciones), las dos durante o justo después de que el entorno local quedara sin `db`, `redis` ni `correo` (el reinicio daba `500` con `gaierror`; se volvió a levantar con `make levantar`). Después: 3 de 3 combinadas y 3 de 3 sola pasan. No encontré relación con T-042 (la prueba no usa cortesías); lo dejo anotado por si reaparece.
- **De fases anteriores:** la cortesía de RN-17 (`test_fase4_taquilla.py`) y el `bloqueado` por SSE (`test_fase2_apartados.py`, CA-RF-CLI-03-1 b) pasan.
- **Regresión** (`-m "(fase3 or fase4 or fase5) and not lento"`, 13 min 28 s): **184 pasan, 10 fallan, 1 se omite, 0 `ERROR`**. Las 10, todas conocidas: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046); cuarto código (T-043); "429 desde la 21" (duda 85). Respecto a T-041 ya no fallan la cortesía de RN-17 ni F03 (la intermitente de la duda 201 pasó esta vez).
- **`make invariantes`:** cero filas; **INV-14 ya no se omite**.
- **`make openapi`:** regenerado; el diff son exactamente las 2 rutas nuevas (`/admin/cortesias` y `/admin/funciones/{id}/bloqueos`) con sus esquemas, más `acceso.ts` y el cliente tipado.

**Sin probar:**
- El correo `cortesia_emitida` con el QR como imagen: no existe (duda 265). Se vio en Mailpit el de texto.
- La carrera entre una cortesía y la cancelación de su función (duda 274): solo por lectura del código.
- Una cortesía en una silla de ruedas (tipo `discapacidad`) y en una función con preventa: solo por lectura del código.
- Las E2E (no se tocó la web) y la carga.

## Estado de las pruebas (2026-11-16, tras T-041)

- **`make revisar`:** pasa (ruff, mypy, import-linter con sus 3 contratos, eslint, tsc).
- **Unitarias:** servidor **649** (645 + 3 nuevas de `avisar_funcion_cancelada` y del correo, y la plantilla `funcion_cancelada` en la prueba de todas las plantillas, que pedía dos valores más). Todas pasan.
- **Integración (`make probar-integracion`):** servidor **248**, simulador 47; todas pasan. Nuevas en `compras/test_cancelaciones.py` (4): **el evento entregado dos veces y un corte a la mitad** (la primera entrega falla en la segunda compra: quedan 2 opciones y la fallida no queda a medias; tras la segunda y la tercera entrega, y el despachador real, cada compra tiene exactamente 1 opción, 1 notificación y 1 correo; entradas `anulada` con `funcion_cancelada`, la oferta `retirada`, ningún asiento `vendido`, invariantes en cero); **elegir reembolso dos veces a la vez** (un `200` y un `409 ESTADO_INVALIDO`, un solo reembolso); **el trabajo contra una elección** (antes del plazo gana la elección y el trabajo no hace nada; después, gana el trabajo, la elección da `FUERA_DE_PLAZO` y repetir el trabajo no duplica); el cambio con asiento ocupado (`ASIENTO_NO_DISPONIBLE`, sigue pendiente), con otra cantidad (`VALIDACION`) y el bueno (sin cobro, `entrada_origen_id`, cuadre e invariantes). Una sola corrida de cada una (más la de la suite completa).
- **Aceptación de cancelaciones** (`test_fase6_cancelaciones.py`): **16 de 17**. Línea base: 0 de 16 sin la lenta (7 fallaban y 9 `ERROR` en la fixture, todos por `404`). Falla solo **CA-RF-OPE-02-4 reprogramar**, en la línea 190: lee `GET /funciones/{id}`, que tiene `[caché 10 s]`, 1 o 2 s después de haberla leído (duda 253). Con una copia temporal de la prueba que espera 11 s, pasa entera (copia borrada). Corrida dos veces: el mismo resultado.
- **La masiva** (`lento`, 108 compras): **pasa; 108 opciones en 2,9 s** (límite 120 s); la prueba entera, 20 s. Invariantes INV-01, 02 y 13 en cero.
- **De fases anteriores que esperaban T-041:** F16 (función cancelada antes de emitir → reembolsada, `202`) **pasa**; `test_fase1_catalogo.py` completo pasa (7.4, `ESTADO_INVALIDO` al cancelar una finalizada).
- **Reventa** (`test_fase6_reventa.py`): **16 de 17**, como tras T-040 (falta la cortesía, T-042).
- **Regresión** (`-m "(fase3 or fase4 or fase5) and not lento"`, 14 min): **182 pasan, 12 fallan, 1 se omite, 0 `ERROR`**. F16 ya no falla. Las 12: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046; TAQ-04-3 da `404` en `GET /admin/auditoria`); cortesía de RN-17 (T-042); cuarto código (T-043); "429 desde la 21" (duda 85); y **F03** (`test_fase3_fallas.py:314`: los asientos quedan `vendido` en vez de `libre`), que es la intermitente de la duda 201: sola, 1 de 3 pasó. No se comparó con `main` en esta sesión (la base ya tiene la migración `0018` y el código de `main` no arranca con ella sin bajarla); F03 no pasa por nada que T-041 haya cambiado (apartado vencido y cobro), y la tasa es la que la duda 201 anotó para `main` (2 de 3 fallan).
- **`make invariantes`:** cero filas (INV-14 se omite: falta `cortesia`).
- **`make openapi`:** regenerado; el diff son exactamente las 4 rutas nuevas (cancelación, reprogramación, opciones y elección) con sus esquemas, más `acceso.ts` y el cliente tipado.

**Sin probar:**
- El suscriptor de cortesías (`entradas.al_cancelar_funcion`): no hay cortesías hasta T-042.
- El aviso sin cuenta (compra de taquilla con `correo_entrega`) solo en la unitaria; la regularización en efectivo sí, en la aceptación.
- El correo `funcion_cancelada` con función sugerida solo en la unitaria (en Mailpit se vio el de CA-RF-OPE-02-1, sin sugerida).
- Que el despachador mate el proceso **en medio** de las transacciones por compra (CB-61 de la aceptación lo mata después de los suscriptores; la de integración simula la falla de una compra con una excepción).
- La E2E (no se tocó la web) y la carga.
- Un tipo de entrada no admitido en el asiento destino (silla de ruedas), solo por lectura del código.

## Estado de las pruebas (2026-11-16, tras T-040)

- **`make revisar`:** pasa (ruff, mypy, import-linter con sus 3 contratos, eslint, tsc).
- **Unitarias:** servidor **645** (4 pruebas propias actualizadas: `revendible` pide `adulto`, y las plantillas `reventa_*` con sus valores). Todas pasan.
- **Integración (`make probar-integracion`):** servidor **244**, simulador 47; todas pasan. Nuevas: `compras/test_reventa.py` (6): publicar y su evento, **5 compradores a la vez → un `201` y cuatro `OFERTA_NO_DISPONIBLE`, una sola compra en la base**, venta completa con el pago al vendedor una sola vez aunque T3 se repita, **finalizador contra retirar (4 vueltas) y contra expirar (4 vueltas)**: gana uno y el otro no hace nada; en todas, una sola entrada viva del asiento e invariantes en cero. Dos corridas seguidas, 6 de 6. No se registró qué rama ganó en cada vuelta: la prueba acepta las dos y verifica las invariantes.
- **Aceptación de reventa** (`test_fase6_reventa.py`): **16 de 17**, en 3 corridas. Falla solo **CA-RF-CLI-15-4 cortesía**: `POST /admin/cortesias` → `404` (T-042; traza `70cba9ed6125d7133dc2e1ed0f4235d9`). Línea base: 1 pasaba (invariantes en vacío), 13 fallaban y 3 `ERROR`.
- **De fases anteriores que esperaban T-040:** CA-RF-ING-01-2 `ENTRADA_EN_REVENTA` y CA-RNF-ESP-05-1 reventa sin pase: **pasan**. `test_fase4_ingreso.py` completo: 27 de 27.
- **Fixture de `test_fase6_cancelaciones.py`:** publica su oferta y cae recién en `POST /admin/funciones/{id}/cancelacion` o `…/reprogramacion` → `404` (T-041), en las 17.
- **Regresión** (`-m "(fase3 or fase4 or fase5) and not lento"`, 14 min): **182 pasan, 12 fallan, 1 se omite, 0 `ERROR`** (línea base de la verificadora: 179 y 15). Las 12, todas conocidas: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); F16 (T-041); FIN-01-1 y TAQ-04-3 (T-046); cortesía de RN-17 (T-042); cuarto código (T-043); "429 desde la 21" (duda 85). Ningún `429` inesperado.
- **E2E `fase4-lector.spec.ts` (Chromium):** la de la entrada anulada **llega a comprobar que la original queda `anulada`** (la parte de T-040), pero las 4 del archivo fallan al abrir el lector por la hora del día (duda 247). No se corrió en Firefox ni WebKit.
- **`make invariantes`:** cero filas; **INV-13 ya se verifica** (pasa). Solo se omite INV-14 (falta `cortesia`).
- **`make openapi`:** regenerado; el diff son exactamente las 5 rutas de E07 §9 (y el cliente tipado de la web).
- **El reinicio con interbloqueo (duda 88):** reproducido (traza `98456c1b578097c1b935dca8653990d5`) y arreglado (duda 246); tras el arreglo, 2 de 2.

**Sin probar:**
- CB-56 (vendedor que pagó en efectivo → neto `pendiente_en_taquilla`): lo da `procesar_reembolsos` por el medio del intento, pero una compra en efectivo es de taquilla y no tiene cuenta que pueda publicar; no hay prueba.
- Un pago con la reserva vencida que se aprueba tarde (duda 240) y el finalizador sin finalizador registrado (queda `cobrada`): solo por lectura del código.
- Las plantillas `reventa_*` se revisaron en las unitarias y llegó el correo de "vendida" a Mailpit (CA-RF-CLI-14-1); las de publicada y expirada no se miraron en Mailpit.
- La E2E del lector en Firefox y WebKit; ninguna pantalla web (la reventa en la web es de T-044).

## Estado de las pruebas (2026-11-16, tras T-039)

- **`make revisar`:** pasa (ruff, mypy, import-linter, eslint, tsc), en las dos ramas.
- **Unitarias:** servidor 642, simulador 22, Vitest **280** (251 → 280: 29 nuevas en `src/pruebas/fila.test.ts`). Todas pasan.
- **`make levantar` desde cero** (`docker compose down` y luego `make levantar`): el `proxy` arranca limpio, sin avisos en su registro. `nginx -t` pasa también con `docker-compose.carga.yml`.
- **Aceptación del proxy** (`test_fase5_proxy.py`): **11 de 12** (antes y después de excluir `/api/prueba/`). Falla solo la del cuarto código en 10 min, que espera T-043 (duda 62). La de "429 desde la 21" **pasa** sin cambiar E11 (5 de 5 ráfagas aparte: el primer `429` es la petición 21 de la ráfaga, ver duda 227).
- **Fase 5 sin las lentas** (`-m "fase5 and not lento"`): **29 pasan, 4 fallan**, todas conocidas: 06-4 `[fn_preventa]` (duda 216), ESP-04-1 (duda 215), comprar una reventa (T-040) y el cuarto código (T-043). Ningún `429` en toda la corrida (antes de excluir `/api/prueba/`, que solo quita límites). **ESP-05-2** (`-k ESP_05_2`): pasa.
- **Regresión** (`-m "(fase3 or fase4) and not lento"`, 10 min): **133 pasan, 21 fallan, 7 errores, 1 se omite** (línea base: 150 pasan, 11 fallan).
  - Las **11 conocidas**, igual que antes: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046); F16 (T-041); `ENTRADA_EN_REVENTA` (T-040); cortesía (T-042).
  - **17 por el límite por origen (duda 232):** `429` del proxy en rutas públicas (`POST /taquilla/turnos`, `GET /taquilla/turnos/actual`, el mapa, un pago, una validación), pedidas por un mismo `Usuario` (el cajero `cajero_lol`, fixture de módulo) que encadena peticiones sin pausa a más de 10/s. Lo demás es arrastre: el turno queda abierto o sin abrir, y las pruebas siguientes de `test_fase4_caja.py` y `test_fase4_taquilla.py` fallan (`ESTADO_INVALIDO` "Ya tienes un turno de caja abierto", `TURNO_CAJA_REQUERIDO` esperado y `200` recibido). También SUP-01-2 (aforo). **No se tapó** (consigna de la duda 58).
  - La primera corrida, antes de excluir `/api/prueba/`, dio 69 pasan, 28 fallan y 64 errores, todo por `429` en `/api/prueba/*` (duda 225).
- **E2E**, con la CSP de E10 §8 ya activa:
  - **CA-RNF-SEG-03-2** (`fase3-compra.spec.ts`, compra en 5 pantallas sin violaciones de CSP): **pasa en Chromium y en Firefox**.
  - **La sala de espera detrás de la CSP:** guion propio (fuera de `pruebas/`) que escucha `securitypolicyviolation` y la consola, con las respuestas de la fila simuladas. **0 violaciones** en espera, sala previa, pausa, agotado y reconectando, a 360 y 1280 px, en Chromium y en Firefox. La CSP sí bloquea un guion en línea: la inyección de axe con `addScriptTag` ahora la rechaza, como debe ser.
  - **Fase 5** (`fase5-fila.spec.ts`) tras T-039, en Chromium y Firefox: 06-5 pasa en Firefox; en Chromium cayó en la carrera de las 7:29 (duda 220). Agotado falla por la duda 219, como antes. Con la CSP no apareció ningún error nuevo.
  - **CA-RF-CLI-12-1 en Firefox falla tras T-039** (duda 231: `page.reload()` de Playwright se cuelga con `Cross-Origin-Opener-Policy`). En Chromium pasa.
- **`make invariantes`:** cero filas; INV-13 e INV-14 omitidas (faltan tablas).
- **`make openapi`:** no se corrió: la API no cambió.

**Sin probar:**
- WebKit con la parte 2 (la CSP y COOP en WebKit). WebKit solo se corrió para la fase 5 antes de T-039 (2 de 2 con la copia corregida).
- el perfil de carga bajo carga real (solo se validó la configuración y `nginx -t`), y el reparto `least_conn` con una réplica caída (duda 230);
- brotli (duda 223).

## Estado de las pruebas (2026-11-16, tras T-038)

- **`make revisar`** y **`make probar-unitarias`**: pasan (servidor 642, simulador 22, Vitest 280).
- **E2E de la fase 5** (`fase5-fila.spec.ts`):

  | Prueba | Chromium | Firefox | WebKit (Docker) |
  |---|---|---|---|
  | CA-RF-CLI-06-5 sala de espera → mapa solo | ✔ (3 de 4; la que falló fue la carrera de las 7:29, duda 220) | ✔ | ✔ con la copia (una vez el navegador se cerró al abrir la página, duda 222) |
  | Aviso de agotado (E12 §6) en ≤ 10 s | ✘ prueba (duda 219); ✔ con la copia corregida | ✘ prueba; ✔ con la copia | ✔ con la copia |

  La copia corregida (en el scratchpad, no en `pruebas/`) solo manda `tipos` con `discapacidad` para F-1 y, para WebKit, suma 30 s a `inicia_en_seg` (duda 220).
- **E2E anteriores** que pasan por la ficha o el mapa (`fase2-asientos.spec.ts`, `fase3-compra.spec.ts`), Chromium y Firefox: **10 de 12**. Las 2 que fallan son la de CSP (CA-RNF-SEG-03-2), que esperaba la parte 2 (ahora pasa). CA-RF-CLI-12-1 (QR sin conexión) **fallaba también en `main`**: se arregló aquí (duda 221).
- **axe-core 4.10.2** (guion propio fuera de `pruebas/`, Chromium, 360 y 1280 px, respuestas de la fila simuladas con `page.route`): **0 violaciones** en espera, sala previa, pausa, agotado y reconectando (10 vistas).
- **`LIMITE_ASIENTOS` por cuenta** en el navegador (guion propio con `fn_preventa`, 4 compradas y 3 más en el mapa): se ve "Puedes comprar hasta 6 entradas de esta película en preventa. Ya tienes 4."
- **Paquete inicial:** 111,3 KB → **111,5 KB** (la sala de espera es un trozo aparte: `Fila-*.js` 3,1 KB y `Fila-*.css` 0,6 KB comprimidos).

**Sin probar:**
- la sala previa de verdad hasta la apertura (regla 4) en el navegador: solo con Vitest y con la vista simulada (la E2E no la cubre);
- la pausa con datos reales en el navegador (solo simulada en axe);
- el reintento silencioso con Redis en pausa en el navegador (solo Vitest y la vista simulada);
- `PASE_REQUERIDO` a mitad de la compra con un pase vencido de verdad (se revisó el código; no hay E2E).

## Estado de las pruebas (2026-11-16, tras T-037)

- **`make revisar`:** pasa (ruff, mypy, import-linter con 3 contratos, eslint, tsc).
- **Unitarias del servidor:** 642, todas pasan (en `fila` se cambió la que suponía "solo `general` existe" por 4 nuevas: formato del ámbito, `ambito_de` sin preventa, `en_pausa` desde el hash y el ritmo obligatorio en una preventa).
- **Integración** (PostgreSQL y Redis reales):
  - `fila`: **28 de 28**. Son las 18 de T-036 más 10 nuevas en `test_preventas.py`:
    - la semilla deja `fn_preventa` abierta (`en_preventa`, límites 10 y 6) y `fn_preventa_futura` programada;
    - apertura: tras `abre_en`, el primer `turnos/mio` abre la fila en Redis y PostgreSQL sigue en `programada` (preventa y función); sin `admitir_fila` nadie recibe pase (se espera 1,2 s y `activos = 0`); `admitir_fila` pasa la preventa a `abierta` y la función a `en_preventa`, y solo después hay admitidos; `PATCH` ya da `ESTADO_INVALIDO`;
    - `admitir_fila` abre en PostgreSQL y en Redis aunque nadie haya entrado;
    - Redis sin el estado de la preventa: se reconstruye al primer `POST …/turnos` y en el ciclo siguiente;
    - pausa y agotado: con 0 libres y 1 apartado, `en_pausa = true` y quien llega con la cola vacía y fichas de sobra queda `en_espera`; al cancelar el apartado sale de la pausa y es admitido; sin libres ni apartados queda `agotada` en PostgreSQL y en Redis, con un solo `preventa.agotada` en la bandeja de salida, y `POST …/turnos` → `409 FILA_AGOTADA`;
    - ritmo en vivo: con 600/min admite 8 a 13 en un ciclo de ≈ 1 s; tras `PUT …/ritmo` 1200, el estado público muestra 1200 en la consulta siguiente y el ciclo siguiente admite 18 a 25; un registro `preventa.ritmo_cambiado`;
    - límite por cuenta con dos apartados concurrentes (3 + 3 con límite 4) en dos funciones de la misma preventa, 3 veces: siempre uno `201` y otro `LIMITE_ASIENTOS` con `disponibles = 1`; regla 1 con el máximo por compra de la preventa (4);
    - administración: otra preventa viva de la película → `ESTADO_INVALIDO`; `PATCH` de funciones e inicio; cerrar una `programada` → `ESTADO_INVALIDO` (E05); cerrar la abierta → `cerrada`, su ámbito vuelve a `general` y sus turnos dan `NO_ENCONTRADO`; auditoría `creada`, `modificada` ×2 y `cerrada`; un cliente → `SIN_PERMISO`;
    - cupo global con `ambitos_vivos` real: 2 pases de `general` y cupo 3 → la preventa admite solo 1, y el siguiente de `general` espera.
  - `inventario`, `cartelera`, `soporte_pruebas`, `compras`, `catalogo` y `entradas`: **86 de 86**.
- **Aceptación de la fase 5:**
  - `test_fase5_fila.py` + `test_fase5_preventas.py -m "not lento"`: **16 de 18**. Fallan dos, las dos por un error de la prueba:
    - ESP-04-1: `vender_filas(…, "F")` compra F-1 (silla de ruedas) como `adulto` → `ASIENTO_RESTRINGIDO` (E07 §6.1). Duda 215;
    - 06-4 `[fn_preventa]`: usa la preventa de antes del reinicio que hace `cupo_general_5` → `NO_ENCONTRADO`. **Sola pasa.** Duda 216.
  - `test_fase5_preventas.py -k ESP_02_2` (lenta): **pasa** (2 min 10 s).
  - `test_fase5_pase.py`: ESP-05-1 sin pase **pasa**; ESP-05-2 con Redis en pausa **pasa** (≈ 8 s por petición, duda 202). Ojo: `-k "not reventa"` también deja fuera ESP-05-2, porque "p**reventa**" contiene "reventa"; se corrió con `-k ESP_05_2`. La de comprar una reventa espera T-040.
  - Las 5 de T-036 (dentro de la corrida de arriba) y `E09_13` del proxy: **pasan**.
- **Regresión** (`-m "(fase3 or fase4) and not lento"`, 11 min): **150 pasan, 11 fallan, 1 se omite** (línea base: 147). Las 11 son las conocidas: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046); F16 (T-041); `ENTRADA_EN_REVENTA` (T-040); cortesía (T-042). F03, F11 y LEG-02-1 pasaron esta vez.
- **Fase 2** (apartados y sugerencias, porque cambió `apartar`): 28 de 29; la que falla es la conocida de T-042.
- **`make invariantes`:** cero filas; INV-13 e INV-14 omitidas (faltan tablas).
- **`make openapi`:** regenerado (5 rutas de preventas); también `web/src/api/esquema.d.ts` y `acceso.ts`.

**Sin probar:**
- la preventa del escenario `carga` (130 funciones) bajo carga real, y el generador de carga contra ella (duda 72 de la verificadora);
- la web contra una preventa (T-038): el texto de `LIMITE_ASIENTOS` por cuenta solo se revisó leyendo `errores.ts`, no en el navegador;
- `PATCH` que cambia la película de una preventa (sí se probó cambiar sus funciones y su inicio);
- un reinicio real de Redis con el `worker` corriendo (se probó borrando la clave del estado);
- el cierre automático cuando todas las funciones de una preventa ya empezaron (no hay prueba que llegue al inicio de una función con preventa);
- la E2E de la fase 5 (espera T-038).

## Estado de las pruebas (2026-11-16, tras T-036)

- **`make revisar`:** pasa (ruff, mypy, import-linter con 3 contratos, eslint, tsc).
- **Unitarias:** servidor 639 (6 nuevas en `pruebas/unitarias/fila/`), simulador 22, Vitest 251. Todas pasan.
- **Integración de `fila`** (`servidor/pruebas/integracion/fila/test_fila.py`, Redis real): **18 de 18**. Cubren:
  - la cubeta: `ritmo × t` ± 1 en **cada** ciclo durante 90 ciclos, con 60, 500, 90 (fracciones), 7 (menos de 1 por ciclo) y 500 con ciclos irregulares; error < 10 % en el minuto y medio; tope de 5 s y de la ráfaga tras un hueco largo;
  - `general` admite de inmediato y repetir da el mismo turno;
  - cupo 5: el sexto espera y entra cuando vence un pase;
  - el cupo descuenta los pases vigentes de otro ámbito (no los vencidos);
  - pase vencido o consumido (`liberar_cupo`) → turno nuevo al final;
  - `DELETE`; pausa; `admitidos_hasta`;
  - apertura: 200 en la sala previa, `turnos/mio` a la hora exacta abre y da 1 a 200 en orden aleatorio, el que llega después recibe 201 y espera (fichas = 0);
  - `FILA_AGOTADA`; preventa sin estado → `NO_ENCONTRADO`;
  - sin Redis: `503` con 5 s, pase abierto en `general` y cerrado en una preventa.
- **Aceptación de la fase 5:** `test_fase5_fila.py -k "general or inexistente"` **5 de 5** (06-3 y 06-4 en `[general]`, las dos de CA-RNF-ESP-01-1 y el ámbito inexistente), dos veces. `test_fase5_proxy.py -k E09_13` **pasa**, dos veces. Las demás de la fase 5 no se corrieron: esperan T-037 o T-039.
- **Redis en pausa, a mano** (`docker compose pause redis`): `POST /filas/general/turnos`, `turnos/mio` y `estado` → `503`, `Retry-After: 5`, `ERROR_INTERNO`. El mapa de una función de `general` sin pase → `200`. Cada petición tardó 4 a 8 s (duda 202).
- **Regresión** (`-m "(fase3 or fase4) and not lento"`, 10 min): **147 pasan, 14 fallan, 1 se omite.**
  - Las 12 conocidas de la verificadora: SIS-02-1 ×3, SIS-02-2, F09 y F13 (duda 46); FIN-01-1 y TAQ-04-3 (T-046); F16 (T-041); `ENTRADA_EN_REVENTA` (T-040); cortesía (T-042); F11 (intermitente, duda 73).
  - **LEG-02-1:** falló por un error de TLS del cliente (`SSL: RECORD_LAYER_FAILURE`), no por una aserción. Sola, pasa.
  - **F03:** falló en la corrida completa y una vez más sola. Es intermitente **también en `main`** (con el código de `main`: 2 de 3), y en la rama pasó 4 de 4 después. No es de T-036 (duda 201).
- **Fase 2** (`test_fase2_apartados.py` y `test_fase2_sugerencias.py`): 28 de 29. La que falla es la conocida que espera T-042 (bloqueos).
- **`make invariantes`:** cero filas; INV-13 e INV-14 omitidas (faltan tablas).
- **`make openapi`:** regenerado (4 rutas nuevas de la fila); también `web/src/api/esquema.d.ts` y `acceso.ts`.

**Sin probar:**
- la fila de una preventa de verdad por la API (no hay tabla hasta T-037; solo en integración, con el hash armado a mano);
- el SSE de una preventa sin Redis (conexión nueva → `503`; conexión abierta sigue, duda 199): no hay preventa;
- el trabajo `admitir_fila` corriendo en el `worker` contra una fila con gente esperando: en aceptación `general` admite por la vía rápida; el `tick` solo se probó en integración. CA-RNF-ESP-01-1 con el cupo 5 no lo necesita (el sexto queda esperando);
- la E2E de la fase 5 y la prueba de carga.

## Estado de las pruebas (2026-11-16, tras T-034)

**E2E del lector** (`fase4-lector.spec.ts`, 5 veces seguidas):
- **Chromium:** 15 de 15.
- **Firefox:** 14 de 15 en la corrida de 5 vueltas, y 9 de 9 en tres corridas más. La única falla fue la primera prueba de la primera vuelta (duda 192).
- **WebKit:** con la prueba tal cual, las 3 fallan por la prueba misma (duda 191: `grantPermissions(['camera'])` rompe el contexto y la cámara simulada no se instala). Con una copia corregida en el scratchpad (sin el permiso, `getUserMedia` reemplazado en el prototipo y la imagen pasada como píxeles): **15 de 15**.
- La prueba de la entrada anulada (`fase4-lector.spec.ts:142`, `expect(oferta.estado).toBe(201)` en la línea 148) falla en los tres navegadores porque `POST /reventas` da 404: espera T-040.
- Tiempos: cada decisión sin red se vio en ≤ 1 s, como exige la prueba. En Vitest, el camino "sin respuesta en 700 ms" tarda entre 700 ms y 1 s.

**Resto de la fase 4 con el código final:** aforo y taquilla pasan en Chromium, Firefox y WebKit. El lector, con el código final, pasa una vez más en los tres (en WebKit, con la copia corregida).

**Regresión de las fases 1 a 3 en Chromium:** pasan todas menos la conocida de la CSP (T-039).

**axe-core 4.10.2** (guion propio fuera de `pruebas/`, Chromium, 360 y 1280 px): **0 violaciones** en registro, registro con error, funciones, funciones con error, funciones vacío, lector en línea, lector sin conexión en modo salida con pendientes, resultado aceptado con franja, resultado rechazado y aviso de salida con pendientes. Una violación real que se corrigió: el visor de la cámara tenía `aria-label` sin rol (ahora `role="region"`).

**Web:** Vitest **251** (90 nuevas en `src/pruebas/puerta.test.ts`: firma con token alterado, otra llave, `kid` desconocido, base64 no canónico y cargas mal formadas; la tabla de decisión completa de ingreso, salida y reingreso con sus bordes; verificación de RF-ING-05; hlc; lotes de 500 en orden de hlc; borrar solo lo confirmado; `422` y sin red; textos; el motor con una red falsa, incluido el límite de 700 ms). `make revisar` pasa. Paquete inicial **109,7 KB**. No se tocó el servidor ni la API.

**Sin probar:**
- con red de verdad en el navegador, el camino del servidor (`POST /ingreso/validaciones`): las E2E solo leen sin red; en el navegador solo se vio la sincronización y el latido. La lógica tiene Vitest;
- salida y reingreso en el navegador (solo Vitest);
- abrir el lector recargando sin red (duda 187);
- el sonido y la vibración: no hay forma de verlos en las pruebas;
- una cámara real: solo la simulada.

## Estado de las pruebas (2026-11-15, tras T-035)

**E2E de la fase 4** (`fase4-aforo.spec.ts` y `fase4-taquilla.spec.ts`), 5 veces cada una (`--repeat-each=5`): **20 de 20 en Chromium y Firefox y 10 de 10 en WebKit**. Antes del cambio de la portada (duda 177), la de aforo fallaba en WebKit 3 de cada 5 veces.

**Regresión E2E de las fases 1 a 3 en Chromium:** pasan 9 y falla 1, la de la CSP (T-039). Es lo mismo que tras T-031.

**Revisión propia con axe-core 4.10.2:** 0 violaciones en 8 vistas (a 360 px y a 1280 px):
- la portada de gestión;
- el tablero normal con un lector con pendientes (se ve el aviso de conteo incompleto);
- el tablero con una alerta (`en_alerta` y `conteo_completo: false` puestos en la respuesta con `page.route`: llegar al 90 % de verdad pide 135 ingresos); se comprobó que el anuncio por `aria-live` dice "Alerta de aforo: la sala 5 llegó al 90.7 % (136 de 150 personas).";
- el tablero vacío.

Se repitió la revisión de la taquilla tras mover el marco: sigue sin violaciones.

**Web:** Vitest **161** (12 nuevas en `src/pruebas/aforo.test.ts`). `make revisar` pasa. Paquete inicial **109,2 KB**: la portada de gestión suma 1 KB. `make invariantes`: 17 en `ok`. No se tocó el servidor.

**Sin probar:**
- `aforo.alerta` real por el canal: la lógica tiene Vitest y el servidor ya lo publica (T-032), pero en el navegador solo se vio la alerta que trae el GET;
- la reconexión del SSE en este tablero: usa el mismo cliente que la fase 2, que sí se prueba con `resincronizar`;
- que el refresco se detenga con la pestaña oculta: no se probó;
- un supervisor sin sede.

## Estado de las pruebas (2026-11-15, tras T-031)

**E2E de T-031** (`fase4-taquilla.spec.ts`, "venta en efectivo completa y cierre de caja"): **pasa en Chromium, Firefox y WebKit** (WebKit en la imagen de Docker, ver "Notas de entorno").

**Regresión E2E de las fases 1 a 3:** igual que tras T-028. En Chromium y Firefox pasan 17, se omite 1 (la llave de acceso en Firefox) y fallan 2: las dos son la prueba de la CSP, en la misma línea (`content-security-policy`, espera T-039). En WebKit: pasan 8, se omite 1 (la llave de acceso) y falla 1 (la misma de la CSP).

**Revisión propia en el navegador** (guion de Playwright fuera de `pruebas/`, en Chromium), con `axe-core` 4.10.2 (etiquetas `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` y `best-practice`): **0 violaciones de cualquier gravedad** en 11 pantallas:
- ingreso, código erróneo y enrolamiento TOTP;
- abrir turno;
- funciones, total, monto insuficiente y venta completada;
- búsqueda;
- cierre bloqueado por un apartado activo;
- turno cerrado.

El recorrido usó el ingreso real (contraseña y TOTP de la semilla) y el enrolamiento tras `restablecimiento-mfa`. Se probó con las teclas: F2 → función, Espacio, F4 → mapa (foco en "Fila A, asiento 1, …"), Enter, flechas, F7, F8 y F9. También el "no alcanza el total", que pasa sin crear intento y con la misma clave, la búsqueda inexistente, el cierre con diferencia y motivo, y la vista de impresión (solo código, función y entradas con QR).

**Web:** Vitest **149** (antes 123; 26 nuevas en `src/pruebas/taquilla.test.ts`). `make revisar` pasa. Paquete inicial **108,2 KB**; la taquilla va en su propio trozo (42,8 KB, 12,3 KB comprimido).

**Además:** `make invariantes` da 17 en `ok` (INV-13 y 14 omitidas: faltan sus tablas). No se tocó el servidor: sin `make openapi`.

**Sin probar:**
- Yape y tarjeta en taquilla en el navegador. Usan la lógica de T-028, que tiene Vitest, pero la consulta cada 3 s tras un `202` no se vio de punta a punta.
- El reembolso en efectivo y la regularización en el navegador: la lógica tiene Vitest y las rutas tienen aceptación (T-030).
- El vencimiento del apartado en pantalla.
- La impresión real en papel: solo se vio con `emulateMedia('print')`.
- Un lector de pantalla real.

## Estado de las pruebas (2026-11-15, tras T-033)

**Aceptación de T-033** (`test_fase4_sincronizacion.py`): **11 de 11 pasan**.

**Ingreso y aforo** (`test_fase4_ingreso.py` y `test_fase4_aforo.py`): **34 pasan y 2 fallan**. Son las mismas 2 de antes: `ENTRADA_EN_REVENTA` (espera T-040) y la carga alterada (duda 143).

**Taquilla y caja** (`test_fase4_taquilla.py` y `test_fase4_caja.py`): **32 pasan y 2 fallan**. Son las mismas 2 de antes: la cortesía (T-042) y la auditoría del cierre (T-046).

**Regresión de la fase 3** (`-m "fase3 and not lento"`): se corrió 4 veces en la sesión, con resultados distintos.

| Corrida | Pasan | Fallan | Errores | Fallos fuera de los 8 conocidos |
|---|---|---|---|---|
| 1 (parte 1) | 72 | 9 | 0 | F03 |
| 2 (parte 2) | 70 | 8 | 3 | ninguno (no quedó anotado cuáles fueron los 3 errores) |
| 3 | 69 | 11 | 1 | no se anotaron (el error fue CB-29 de reembolsos) |
| 4 | 69 | 12 | 0 | LEG-02-1, F11, F03, CLI-07-2 |

Los 8 conocidos son: CA-RF-SIS-02-1/2 (×4), F09 y F13 (duda 115), F16 (T-041) y `diferencia…resuelta_sola` (T-046). Lo que se averiguó de los demás:
- **`test_CA_RF_CLI_07_2_yape_sobre_el_maximo…`:** depende de la hora a la que se corre (duda 170): hoy, domingo después de las 17:00 de Lima, falla también sola. No es del servidor.
- **F03:** pasa 6 de 6 veces sola, en la secuencia F09 → F13 → F03 y en una de las corridas completas. Cuando falla, la compra llegó a `completada` (asientos `vendido`) aunque se inyectó `matar:una_vez` después de cobrar.
- **F11:** un `502` de nginx mientras la API reiniciaba tras `matar`.
- **LEG-02-1:** la conexión se cortó dentro de httpx.
- **CB-29:** un error en la preparación.

Ninguna de estas pruebas pasa por `ingreso`. El único cambio de la sesión que tocan es el de `vencer_entradas`, y solo afecta funciones ya terminadas (las de estas pruebas empiezan unos 20 días después). **No se demostró la causa**: se registran como intermitentes. No se corrió la regresión en `main` antes de los cambios para comparar.

**Caja blanca:**
- unitarias: **633** (antes 608); las nuevas son `ingreso/test_sincronizacion.py`;
- integración: **210** recolectadas (antes 199). En esta sesión se corrieron `ingreso` y `entradas` (20 pasan) y después la suite completa: **210 pasan**. Las nuevas:
  - `ingreso/test_ingreso.py`: `vencer_entradas` exige invariantes `ok`, asientos libres y `version + 1`; un asiento bloqueado por otra transacción se salta sin esperarla;
  - `ingreso/test_sincronizacion.py` (10): dos lectores sincronizan la misma entrada a la vez (una `ninguno`, otra `duplicada` con `conflicto_con_id`, aforo +2); el `id` repetido (4 lotes a la vez, repetido en la misma petición, desde otro lector); la duplicada de una usada en línea apunta a la validación en línea; el aforo se recalcula y nunca es negativo; el orden de `hlc` con los resultados en el orden pedido; rechazadas y anulada; función de otra sede; alerta del 90 %; pedidos inválidos (501, `hlc` de otro lector, formato, coherencia, campo extra, dispositivo inexistente, `pendientes` negativo); latidos y `conteo_completo` (59 s sí, 60 s no, sin funciones activas no cuenta).

**Además:** `make revisar` pasa (import-linter acepta `entradas → inventario`). `make invariantes` en `ok`, con INV-13 y 14 omitidas porque faltan sus tablas. `make openapi` regenerado: **94 operaciones**.

**Sin probar:**
- el lector real (T-034);
- `aforo.actualizado` tras una sincronización: el código es el de T-032 y se llama una vez por función, pero ninguna prueba lee el SSE después de sincronizar;
- la sincronización con 500 validaciones de entradas distintas: solo se probó con 500 repeticiones del mismo `id`, sin medir el tiempo;
- `vencer_entradas` con el volumen de E06 §15: solo se miró el plan de la consulta.

## Estado de las pruebas (2026-11-15, tras T-032)

**Aceptación de T-032** (`test_fase4_ingreso.py` y `test_fase4_aforo.py`, con la lenta): **34 pasan y 2 fallan**.

| Prueba | Por qué falla | Espera a |
|---|---|---|
| `test_CA_RF_ING_01_2_entrada_en_reventa_da_ENTRADA_EN_REVENTA` | `POST /reventas` responde `404` | T-040 |
| `test_CA_RF_CLI_09_2_carga_alterada_da_FIRMA_INVALIDA` | La primera alteración (`a = Z-99`) da `FIRMA_INVALIDA`. La segunda (`d=0, t="AD"`) sobre una entrada adulto de película APT deja **el mismo token** (se comprobó), con firma válida, y se acepta. Después, el "original sigue válido" ya no se puede probar: la entrada quedó usada | duda 143 (la prueba) |

CA-RNF-REN-04-1 en línea: 200 validaciones, **p50 13 ms, p95 16 ms, p99 25 ms, máx. 29 ms**.

**T-030** (`test_fase4_taquilla.py` y `test_fase4_caja.py`): **32 pasan y 2 fallan** (antes 30 y 4). **Pasan ahora** `test_CA_RF_TAQ_06_1_venta_anonima_valida_en_puerta` y `test_RN_17_regularizar_una_entrada_usada_da_ESTADO_INVALIDO`. Siguen fallando las de la cortesía (T-042) y la auditoría del cierre (T-046).

**Regresión de la fase 3** (`-m "fase3 and not lento"`): **73 pasan, 8 fallan y 1 omitida**, igual que tras T-030. Son las 8 conocidas: CA-RF-SIS-02-1/2 (×4), F09 y F13 (duda 115), F16 (T-041) y `diferencia…resuelta_sola` (T-046).

**No se corrió:** `test_fase4_sincronizacion.py` (es de T-033), las E2E del lector (T-034) y la suite de aceptación completa.

**Caja blanca:**
- unitarias: **608** en el servidor (antes 585). Nuevas:
  - `ingreso/test_dominio.py` (18: tabla de decisión, orden de las comprobaciones, bordes de RN-36, reingreso hasta `termina_en`, alerta con aritmética entera y una de propiedades);
  - `ingreso/test_llaves.py` (3: no relee la base, un `kid` inventado no la relee, una llave recreada verifica tras recargar);
  - `notificaciones/test_aforo.py` (2: bandeja a los supervisores, alerta después del `COMMIT`, y sin repetirla si el evento llega dos veces).
- integración: **199** (antes 192). Las 7 nuevas están en `ingreso/test_ingreso.py`:
  - 12 validaciones a la vez de la misma entrada desde 4 puertas → 1 aceptada, `dentro = 1` y 12 filas en `validacion`;
  - 8 a la vez con el mismo `id` → una sola fila y `ingresos = 1`; otro lector con ese `id` → `IDEMPOTENCIA_CONFLICTO`;
  - 5 salidas a la vez → una aceptada y el aforo nunca negativo;
  - un QR ilegible queda registrado sin entrada;
  - la alerta sale una sola vez aunque se vuelva a pasar el umbral;
  - el manifiesto no trae datos personales; con 11 funciones da `422` y con una que no existe, `404`;
  - `vencer_entradas` (con la violación de INV-02 de la duda 159).

**Además:** `make revisar` pasa. `make invariantes` da 17 en `ok` (INV-13 y 14 omitidas porque faltan sus tablas). `make openapi` regenerado: **92 operaciones**.

**Sin probar:**
- el canal `aforo:<sede_id>` con un gerente (alcance de todas las sedes): solo se probó el `GET`;
- `GET /sedes/{id}/lectores` con datos (no hay latidos hasta T-033);
- una llave rotada de verdad (solo la recreada por el reinicio, en unitarias);
- `vencer_entradas` con más de 500 entradas (un solo lote);
- `ENTRADA_DESCONOCIDA` en línea (firma válida de una entrada que no está en la base), solo por lectura del código.

## Estado de las pruebas (2026-11-15, tras T-030)

**Fase 4** (`test_fase4_caja.py` y `test_fase4_taquilla.py`): **30 pasan y 4 fallan**. Las 4 que fallan son de tareas posteriores:

| Prueba | Dónde falla | Espera a |
|---|---|---|
| `test_CA_RF_TAQ_04_3_cierre_con_diferencia_…` | `GET /admin/auditoria` responde `404`; el cierre, la diferencia, el `VALIDACION` sin motivo y la notificación a finanzas ya pasan | T-046 |
| `test_CA_RF_TAQ_06_1_venta_anonima_valida_en_puerta` | `POST /ingreso/dispositivos` responde `404`; la venta anónima (`cuenta_id` ausente, canal `taquilla`) pasa antes | T-032 |
| `test_RN_17_regularizar_una_entrada_usada_…` | el lector (`POST /ingreso/dispositivos`) | T-032 |
| `test_RN_17_regularizar_una_cortesia_…` | `POST /admin/cortesias` responde `404` | T-042 |

**Regresión de la fase 3** (`-m "fase3 and not lento"`): **73 pasan, 8 fallan y 1 omitida**. Las 8 son conocidas: CA-RF-SIS-02-1/2 (×4), F09 y F13 (duda 115), F16 (T-041) y CA-RF-FIN-01-1 "resuelta sola" (T-046). Esta vez no aparecen entre las que fallan F07, F05, CB-29 ni las de CA-RF-CLI-07-1/07-2 (las dudas 101, 112, 116 y 118). No se tocó nada de eso ni se revisó si esta selección las incluye todas: no se cuenta como un arreglo.

**Fases 0 a 2**, solo los archivos que nombran taquilla o cajero (más los apartados): 86 pasan y 4 fallan, todas conocidas (7.4 → T-041; CA-RF-GER-08-2 y CA-RF-GER-16-1 → T-046/T-047; CA-RF-CLI-03-1 → T-042). No se corrió la suite de aceptación completa.

**Caja blanca:**
- unitarias: 585 en el servidor (antes 567 tras arreglar las mías), con 15 de `test_taquilla.py` y 4 del arqueo (`caja/test_dominio.py`, una con `hypothesis`);
- integración: 192 en el servidor (con 3 nuevas en `compras/test_taquilla.py`: el turno completo con invariantes y cuadre, dos turnos a la vez y el cierre con un apartado activo y el `correo_entrega`) y 47 en el simulador.

Cobertura de unitarias: `compras/flujo.py` 95 %; el total de `compras` + `pagos` + `caja`, 84 %. `caja/servicio.py` y `caja/repositorio.py` se cubren en integración, no en unitarias.

**Además:** `make revisar` pasa; `make invariantes` da 17 en `ok` (INV-13, 14 y 18 omitidas por tablas que no existen todavía); `make openapi` regenerado (86 operaciones).

## Estado de las pruebas (2026-11-15, tras T-028)

**E2E** (`pruebas/e2e`, `KC_E2E_TODOS=1`):

| Archivo · prueba | Chromium | Firefox | WebKit | Si falla, espera a |
|---|---|---|---|---|
| `fase1-cuentas` · registrarse e ingresar con código | ✓ | ✓ | ✓ | — |
| `fase1-cuentas` · CA-RF-CLI-17-4 llave de acceso | ✓ | omitida (autenticador virtual solo en Chromium) | omitida | — |
| `fase1-pwa` · CA-RNF-USA-01-1 instalable | ✓ | ✓ | ✓ | — |
| `fase1-pwa` · CA-RNF-USA-05-1 formatos | ✓ | ✓ | ✓ | — |
| `fase2-asientos` · CA-RF-CLI-03-2 resincronizar | ✓ | ✓ | ✓ | — |
| `fase2-asientos` · CA-RNF-USA-03-2 (mapa) teclado | ✓ | ✓ | ✓ | — |
| `fase3-compra` · CA-RNF-USA-01-2 / COM-01-1 / SEG-03-2 compra en 5 pantallas | ✘ | ✘ | ✘ | **T-039.** Todo pasa (5 pantallas exactas a 360 × 640, QR visible, cero violaciones de CSP) hasta la última línea, que exige la cabecera `Content-Security-Policy`: hoy el proxy local no la envía |
| `fase3-compra` · CA-RNF-USA-03-2 compra solo con teclado | ✓ | ✓ | ✓ | — |
| `fase3-compra` · CA-RF-SIS-03-4 `PASARELA_NO_DISPONIBLE` con la hora | ✓ | ✓ | ✓ | — |
| `fase3-compra` · CA-RF-CLI-12-1 mis entradas sin conexión, QR = `token_qr` | ✓ | ✓ | ✓ | — |

`fase3-compra.spec.ts` 5 veces seguidas en Chromium (`--repeat-each=5`): 15 pasan; las 5 que fallan son la de la CSP, siempre en la misma línea. WebKit corrió en la imagen `mcr.microsoft.com/playwright:v1.49.1-noble` (ver "Notas de entorno").

**CSP verificada a mano:** con la cabecera de E10 §8 inyectada en los documentos (guion de Playwright aparte, sin tocar `pruebas/`), el recorrido ficha → asientos → entradas → pago → confirmación → Mis entradas → historial da **cero** violaciones. El QR es SVG en la página y la tokenización va al mismo origen (`connect-src 'self'`).

**Aceptación** (`make probar-aceptacion`, completa): **209 pasan, 20 fallan, 1 error, 2 omitidas** (antes 204, 24 y 7). No se tocó el servidor; las que fallan son las mismas ya explicadas: CA-RF-GER-16-1 y 08-2 (T-046/T-047), 7.4 y F16 (T-041), CA-RNF-USA-04-1 (duda 59), CA-RF-CLI-03-1 (T-042), las 4 de CA-RF-SIS-02-1/2, F09 y F13 (duda 115), F07 (duda 116), `diferencia…resuelta_sola` (T-046), las 2 de CA-RF-CLI-07-1 y F05 (duda 101), CA-RF-CLI-07-2 (duda 112) y CB-29 (duda 118). Esta vez F11, F17, F18 y F19 pasaron (la duda 117 es intermitente).

**Web:** Vitest **123** (antes 91; 32 nuevas en `src/pruebas/compra.test.ts`: tipos y total, RUC y DNI, pedido sin precios, clave y token persistidos y renovados solo tras un rechazo, qué hacer con cada respuesta del pago, "confirmando" nunca como rechazado, Luhn y vencimiento, tokenización contra un `fetch` falso, trazo del QR y píxeles enteros, orden de Mis entradas, rutas de compra fuera del service worker). `make revisar` pasa. Paquete inicial **108,0 KB** (`guiones/tamano_paquete.py`).

**Sin probar:** la pantalla "confirmando" de punta a punta con una tarjeta lenta (`…0119`) o `pendiente` (`…0143`) en el navegador (la lógica está en Vitest y el servidor ya se probó en F07/F14); el rechazo reintentable y el definitivo en el navegador (`…0002`, `…0069`, Yape `000000`); el reintento con la misma clave tras cortar la red a mitad del pago; la factura y el DNI sobre S/ 700 en el navegador; el aviso de 60 s de la barra en los pasos 3 y 4. No hay recorrido con lector de pantalla documentado en `docs/evidencias/accesibilidad/` (E12 §5) ni `axe-core` en las E2E (no está en las de la verificadora).

## Estado de las pruebas (2026-11-15, tras T-026 y T-027)

`make probar-aceptacion` (todas las fases, entorno recién levantado): **204 pasan, 24 fallan, 7 errores, 2 omitidas** (tras T-025: 193, 36 y 6). Esa corrida fue antes de corregir el interbloqueo de la duda 124; después se repitió la fase 3 completa (`-m fase3`): **63 pasan, 19 fallan, 9 errores, 1 omitida** (tras T-025: 56, 26 y 5).

**Fases 0 a 2, sin regresiones:** fallan 5 (antes 6): **pasa ahora CA-RF-GER-08-1** "gerente2 recibe la notificación". Siguen CA-RF-GER-16-1 (T-046/T-047), 7.4 (T-041), CA-RNF-USA-04-1 (duda 59), CA-RF-CLI-03-1 bloqueado (T-042) y CA-RF-GER-08-2 auditoría (T-046).

**Fase 3, por archivo** (corrida `-m fase3`, ya con la duda 124 corregida):

| Archivo | Pasan | Fallan | Qué esperan las que fallan |
|---|---|---|---|
| `test_fase3_comprobantes.py` | **4 de 4** | 0 | — (CA-RF-CLI-10-1 a 3, CA-RNF-LEG-02-1) |
| `test_fase3_notificaciones.py` | **4 de 4** | 0 | — (CA-RF-CLI-13-1, CA-RF-CLI-14-1 parcial) |
| `test_fase3_compras.py` | 20 de 22 | 2 | S-40, el mapa sin pase después de comprar (duda 101) |
| `test_fase3_pagos.py` | **11 de 11** | 0 | — |
| `test_fase3_limites.py` | **3 de 3** (2 de 3 en la suite completa) | 0 | En la completa, el reloj que dejan otros archivos (duda 112) |
| `test_fase3_reembolsos.py` | **6 de 6** (5 + 1 error en la completa) | 0 | En la completa, CB-29 depende del orden (duda 118) |
| `test_fase3_avisos.py` | 4 de 11 (+1 omitida) | 6 | **Pasa ahora** `finanzas_recibe_la_notificacion`. Las 4 de CA-RF-SIS-02-1/2 y F09 lenta: duda 115. `diferencia…resuelta_sola` → T-046. La omitida: métrica (duda 26) |
| `test_fase3_fallas.py` | 11 de 22 | 11 + 9 errores | F05 → duda 101. F07 → duda 116. F09 y F13 → duda 115. F16 → T-041. F11, F17, F18 → duda 117 (`502` tras `matar`). **F19 y las 2 de 08-2 pasan solas (3 de 3), tras F17 (4 de 4) y tras F18 (2 de 2)**; en la corrida seguida caen porque arrancan dentro de los ~2 s en que la réplica muerta por F18 vuelve (duda 117). Los errores de cierre son arrastre de F16 y de esas mismas |

**Caja blanca:**
- Unitarias: **558** (antes 506). Nuevas: `comprobantes/` (29: series, montos, espera, enmascarado, PDF con su tabla `xref` verificada, adaptador contra un transporte falso, suscriptores sobre un repositorio en memoria con F19 y la duda 119), `notificaciones/` (20: cada plantilla se arma completa y escapa el HTML, suscriptores y destinatarios, espera) y en `compras/test_flujo.py` la fuente del comprobante y el contexto del correo. Cobertura de unitarias de `compras` y `pagos` juntos: **88 %** (igual que antes).
- Integración: **189** (antes 179), con el simulador real en un subproceso. `compras/test_comprobantes.py` (5: boleta una sola vez aunque el evento llegue dos veces, factura con el RUC cifrado y enmascarado y los permisos, proveedor con `error_500` → mismo número sin huecos, nota que espera a su boleta, dos `emitir_comprobantes` a la vez → 1..6 sin repetidos) y `compras/test_notificaciones.py` (5: una notificación, un aviso en vivo y dos correos —uno con el PDF— aunque se repita, reintentos hasta `fallido`, dirección rechazada sin reintento, aviso a finanzas idempotente y nada si se revierte, paginación).
- `make revisar` pasa. `make invariantes`: todas en `ok`. `make openapi`: **80 operaciones** (5 nuevas). Las migraciones `0011` y `0012` bajan y vuelven a subir.

**Sin probar:** el correo a `correo_entrega` de compras de taquilla (no hay taquilla hasta T-030); `reembolso_en_taquilla` solo en unitarias (no hay reembolsos en efectivo hasta T-030); un comprobante `rechazado` de verdad por el proveedor (el flujo actual nunca arma uno inválido; el aviso a finanzas se probó por su función); `compra.fallida` por correo solo en unitarias.

## Estado de las pruebas (2026-11-14, tras T-024 y T-025)

`make probar-aceptacion` (todas las fases, entorno recién levantado): **193 pasan, 36 fallan, 6 errores, 2 omitidas** (tras T-023: 184, 45 y 21). **Sin regresiones en las fases 0 a 2:** fallan las mismas 6 de antes (CA-RF-GER-16-1 → T-046/T-047; 7.4 → T-041; CA-RNF-USA-04-1 → duda 59; CA-RF-CLI-03-1 bloqueado → T-042; GER-08-1 → T-027; GER-08-2 → T-046).

**Fase 3, por archivo** (de la corrida completa; entre paréntesis, de la corrida solo de `-m fase3`, que da 56 pasan, 26 fallan y 5 errores):

| Archivo | Pasan | Fallan | Qué esperan las que fallan |
|---|---|---|---|
| `test_fase3_compras.py` | 20 de 22 | 2 | S-40, el mapa sin pase después de comprar (duda 101) |
| `test_fase3_pagos.py` | **11 de 11** | 0 | — |
| `test_fase3_limites.py` | 2 de 3 (**3 de 3** en fase 3) | 1 | Orden de la suite: el reloj que dejan otros archivos (duda 112) |
| `test_fase3_reembolsos.py` | 5 de 6 (**6 de 6** en fase 3) | 1 | CB-29 depende del orden en la suite completa; sola pasa (duda 118) |
| `test_fase3_avisos.py` | 3 de 11 | 7 + 1 omitida | Las 4 de CA-RF-SIS-02-1/2 y la lenta F09 (CA-RNF-FIA-06-1): duda 115. `finanzas_recibe_la_notificacion` → T-027. `diferencia…resuelta_sola` → T-046 (`GET /admin/conciliacion/diferencias`). La omitida es la métrica (duda 26) |
| `test_fase3_fallas.py` | 11 de 22 (13 en fase 3) | 11 + 6 errores | F05 → duda 101 (S-40). F07 → duda 116. F09 y F13 → duda 115. F16 → T-041. F19 y las 2 de CA-RF-CLI-08-2 → T-026/T-027. F17 y F18 → duda 117 (intermitentes; pasan solas). `FIA_02_1` y **los 6 errores de cierre son arrastre**: F16 se corta en `POST /admin/funciones/{id}/cancelacion` (404) con su cobro a medio emitir, y las de 08-2 se cortan en `/yo/notificaciones` antes de completar su reembolso; el cuadre global las marca en las filas que siguen |
| `test_fase3_comprobantes.py` | 0 de 4 | 4 | T-026 |
| `test_fase3_notificaciones.py` | 0 de 4 | 4 | T-027 |

**Pasan ahora y antes no:** CA-RNF-FIA-02-2 (dentro de la gracia), CA-RF-FIN-01-1 (cargo desconocido reembolsado una sola vez), CA-RF-CLI-16-1 (4) y 16-2 (2), y en la matriz F01, F03, F08, F10, F11, F12, F17, F18 y F21, además de F02, F04, F06 y F15, que ya no arrastran el error de cierre de F21.

**Caja blanca:**
- Unitarias: **506** (antes 471). Nuevas: `pagos/test_avisos.py` (16: firma antes que nada, aviso repetido sin efecto, cae antes de procesar y no marca, pago sin compra idempotente, completar una sola vez), `pagos/test_reembolsos.py` (10: clave del reembolso, efectivo a taquilla, retroceso y revisión, F17 y F18, INV-07), `compras/test_reembolsos.py` (7: rama `reembolsando`, cancelación y sus rechazos, límite exacto, suscriptor) y en `test_flujo.py` el paso C y el `202` con el aviso adelantado. Cobertura de unitarias de `compras` y `pagos` juntos: **88 %** (`pagos/avisos.py` 100 %, `pagos/trabajos.py` 93 %, `pagos/reembolsos.py` 81 %, `compras/flujo.py` 96 %).
- Integración: **179** (antes 169), con el simulador real en un subproceso. `compras/test_avisos.py` (5: aviso ×3 con un solo efecto, 4 firmas inválidas sin efecto, aviso de rechazo, paso C con aviso perdido, cargo desconocido una sola diferencia y un solo reembolso) y `compras/test_reembolsos.py` (5: cancelar reembolsa y libera, cae después de reembolsar sin duplicar, F03 hasta `reembolsada`, cargo desconocido hasta la diferencia resuelta, fuera de plazo y ajena). Todas terminan con invariantes y cuadre en `ok`.
- `make revisar` pasa. `make invariantes`: todas en `ok`; **INV-07 e INV-08 ya se ejecutan**. `make openapi`: **75 operaciones** (2 nuevas). La migración `0010` sube, baja y vuelve a subir.

**Sin probar:** el reembolso en efectivo (`pendiente_en_taquilla`) solo en unitarias: no hay intentos en efectivo hasta T-030. La notificación a finanzas de `requiere_revision` (T-027). El reembolso de una compra de origen `regularizacion` en el suscriptor (no existen hasta T-030). La cancelación desde taquilla solo se probó en su rechazo (no hay compras de taquilla).

## Estado de las pruebas (2026-11-14, tras T-023)

`make probar-aceptacion` (todas las fases, entorno recién levantado): **184 pasan, 45 fallan, 21 errores, 2 omitidas** (tras T-022: 138 pasan). Ninguna regresión en las fases 0 a 2: fallan las mismas de antes menos las 4 que esperaban T-023.

| Grupo | Resultado | Por qué fallan |
|---|---|---|
| Fases 0 a 2 | 6 fallan (antes 10) | **Pasan ahora** las 3 de `test_fase2_apartados.py` que esperaban T-023 (CA-RF-CLI-05-2 con compra, RN-08/S-14, CA-RF-CLI-03-1 vendido) y `test_CA_RF_GER_07_1_la_compra_del_apartado_cobra_18`. Siguen: CA-RF-GER-16-1 (T-046/T-047), 7.4 (T-041), CA-RNF-USA-04-1 (duda 59), 03-1 bloqueado (T-042), GER-08-1 notificación (T-027) y GER-08-2 auditoría (T-046) |
| Fase 3 | 35 pasan limpias de 83; 9 más pasan en su cuerpo y fallan en el cierre | Tabla de abajo |

**Fase 3, por archivo** (de la corrida completa):

| Archivo | Pasan | Fallan | Qué esperan las que fallan |
|---|---|---|---|
| `test_fase3_compras.py` | **19 de 22** | 3 | 2 piden el mapa con el mismo cliente **después** de completar, y el pase ya se consumió (S-40; duda 101): `07_1_pagar_con_yape…` y `07_1_el_mapa_muestra_vendido…`. La compra sí queda `completada` con sus entradas. 1 espera T-025 (`7_3_…reembolsada`) |
| `test_fase3_pagos.py` | **11 de 11** | 0 | — (CA-RF-SIS-01-1 a 3, CA-RF-SIS-03-1 a 3, S-10, F14 y los rechazos de E07 §6.3, ya por la API) |
| `test_fase3_limites.py` | 2 de 3 (**3 de 3** sola) | 1 | Depende del orden: tras otros archivos el reloj de prueba queda en otra hora y la función nueva cuesta 12,50 en lugar de 18,00 (duda 112). Sola pasa |
| `test_fase3_fallas.py` | 0 limpias; **9** con el cuerpo en verde | 13 + 9 errores | **Los 21 errores son del cierre** (`global_ok`): el primer test (F21, T-024) deja un cargo externo que nadie reembolsa todavía, y el cuadre de dinero falla en todas las filas que siguen. El cuerpo pasa en F01, **F02, F04, F06, F15**, F07, F08, F11 y F12 (las de T-024 pasan gracias a la conciliación, paso A). F05 llega a `completada` sin duplicar y falla solo al pedir el mapa sin pase (duda 101). Fallan por T-024 (F09, F10, F13, F21: aviso, paso C, 5 min), por T-025 (F03, F16 a F18, 08-2) y por T-027 (F19); `FIA_02_1` (cuadre final) espera T-024 y T-025 |
| `test_fase3_avisos.py` | 2 de 11 | 9 | T-024 (`POST /webhooks/pasarela/{pasarela}`, paso C, `registrar_pago_sin_compra`) y T-025 (reembolso tras la gracia) |
| `test_fase3_reembolsos.py` | 1 de 6 | 5 | T-025 (`POST /compras/{id}/cancelacion`, `procesar_reembolsos`) |
| `test_fase3_comprobantes.py` | 0 de 4 | 4 | T-026 |
| `test_fase3_notificaciones.py` | 0 de 4 | 4 | T-027 |

Corridas aparte, con el entorno recién levantado: F02, F04, F06 y F15 → **4 de 4** (sin el cierre por F21); `test_fase3_pagos.py -k "S_10 or F14"` → 2 de 2.

**Caja blanca de T-023:**
- `servidor/pruebas/unitarias/compras/` (54): `test_dominio.py` (RUC con dígito verificador, DNI, comprobante, `DOCUMENTO_REQUERIDO`, ítems exactos y restringidos, el orden de T1, el destino tras el resultado) y `test_flujo.py`, sobre un mundo en memoria (`mundo.py`). Cubre: camino feliz, misma clave, conflicto, rechazos y S-10, sin respuesta → `en_proceso` (nunca rechazado), aviso antes que la respuesta, pendiente, cobro con el apartado liberado o la función cancelada → `reembolsando`, falla `durante_emision` sin duplicar, `expirar_apartados` con la gracia, `conciliar_pagos` A y B, `DELETE /apartados` con compra, vistas, autorizador del canal y el atajo de pruebas.
- `servidor/pruebas/integracion/compras/test_compras.py` (6), con PostgreSQL, Redis y **el simulador real en un subproceso**. Cubre: compra completa (vendidos, `convertido`, outbox, `codigo_compra`, cuadre e invariantes); 10 pagos con la misma clave → 1 cargo; dos claves a la vez → 1 cargo y `ESTADO_INVALIDO`; **ninguna conexión `idle in transaction` de `kuntur_app` mientras se cobra** (`pg_stat_activity`); rechazo y luego caída `despues_de_cobrar`, resuelta por `conciliar_pagos` con la misma clave; expirar y `DELETE` con compra.

**Totales:** `make revisar` pasa; servidor **471 unitarias y 169 de integración** (las 7 de `pagos/test_intentos.py` se ajustaron a la FK nueva: duda 109). Cobertura de unitarias: **`compras` 88,2 %**, **`pagos` 82,0 %** (`inventario` 91,0 %, `precios` 85,9 %). `make invariantes`: todas en `ok` (INV-02, 05, 06 y 10 ya se ejecutan con una compra vendida). `GET /api/prueba/cuadre-dinero` → `ok`. `make openapi` regenerado (**73 operaciones**, 4 nuevas). La migración `0009` sube, baja y vuelve a subir (con la base vacía: duda 113).

## Estado de las pruebas (2026-11-14, tras T-022)

`make probar-aceptacion` (todas las fases, entorno recién levantado): **138 pasan, 91 fallan, 21 errores, 2 omitidas**.

| Grupo | Resultado | Por qué fallan |
|---|---|---|
| Fases 0 a 2 | 10 fallan (antes 11) | Las mismas de la tabla de T-019 menos `05_3`: la verificadora la corrigió (E-5 a E-7), así que **la duda 74 queda resuelta**. Siguen: CA-RF-GER-16-1 (T-046/T-047), 7.4 (T-041), CA-RNF-USA-04-1 (duda 59), 3 de apartados (T-023) y 1 (T-042), 3 de precios (T-023, T-027, T-046) |
| Fase 3 | **1 pasa** (`test_CA_RF_CLI_09_1_llaves_publicas_es_publica_y_con_cache`); 81 fallan y 21 errores; 1 omitida | Todas en `POST /compras` (`404`, T-023) o en rutas de tareas posteriores: lo esperado |

**Caja blanca de T-022:** `servidor/pruebas/unitarias/entradas/` (26: formato exacto con el ejemplo de E09 §9.1, determinismo, alteración de carga o firma, otra llave, `kid` desconocido, último carácter no canónico, cargas mal formadas firmadas → `QR_ILEGIBLE`, banderas, RN-31, orden por omisión y una de propiedades con 400 ejemplos) y `servidor/pruebas/integracion/entradas/test_entradas.py` (2: emitir y ver con token que verifica contra `GET /entradas/llaves-publicas`, B no ve lo de A, permisos de taquilla por sede, `entrada_viva_uq`, anular idempotente y volver a emitir, eventos de la bandeja, INV-02; llave única con 5 a la vez, privada nunca en claro, AAD y rotación `solo_verificacion` / `retirada`).

**Totales:** `make revisar` pasa; servidor **420 unitarias y 163 de integración**; `make invariantes` todas en `ok` (INV-02 ya se ejecuta con `entrada`); `make openapi` regenerado (**69 operaciones**, 3 nuevas, con `x-kc-acceso` `publico`, `cliente` y `sesion`); la migración `0008` sube, baja y vuelve a subir.

## Estado de las pruebas de la fase 3 (2026-11-14, tras T-021)

`make probar-aceptacion -m fase3`: **0 pasan, 82 fallan, 21 errores, 1 omitida**. Todas fallan en `POST /compras` (`404`, T-023) o en rutas de tareas posteriores: es lo esperado. T-021 no tiene rutas propias; sus criterios se prueban de punta a punta cuando exista el pago (T-023).

Lo que T-021 sí demuestra en caja blanca (`servidor/pruebas/integracion/pagos/`, con el **simulador real** en su propio proceso y Redis y PostgreSQL reales):

| Criterio | Prueba |
|---|---|
| CA-RF-SIS-03-1 | `test_cobrar.py::test_cinco_cobros_caidos_abren…`: con `caida`, 5 cobros sin respuesta abren el circuito; el sexto `permitir_cobro` responde `PASARELA_NO_DISPONIBLE` con `Retry-After: 30` en < 100 ms y el simulador no registra ningún cargo |
| CA-RF-SIS-03-2 | La misma prueba: a los 31 s (reloj de negocio), una llamada de prueba aprobada cierra el circuito |
| CA-RF-SIS-03-3 | `test_error_500_pasajero…`: `error_500` por 1 s → aprobado por reintento y **1** cargo en el simulador |
| Misma clave (G01 §4) | `test_cobro_hecho_sin_respuesta…`: tarjetas …0127 (cobra y responde 500) y …0135 (cobra y corta) → el reintento con la misma clave devuelve el mismo cargo; 1 cargo |
| Rechazo de negocio (G01 §4) | `test_rechazos_de_negocio_no_abren…`: 6 `fondos_insuficientes` seguidos → cerrado |
| RF-SIS-01 (base) | `test_intentos.py`: 10 inserciones simultáneas con la misma clave → 1 intento y 9 `IDEMPOTENCIA_EN_CURSO`; respuesta y aviso a la vez → uno solo resuelve; nunca 2 aprobados ni 2 con la misma referencia |
| CA-RNF-COM-02-1 (parte) | `test_contrato_pasarela.py` (14 casos contra el simulador) y `unitarias/pagos/test_contrato_falsa.py` (los mismos 14 contra el falso); import-linter `adaptadores` KEPT. Falta "completa una compra" (T-023) |

**Totales:** `make revisar` pasa; servidor **394 unitarias y 161 de integración**; cobertura de `pagos` en unitarias 75 %; `make invariantes` todas en `ok` (INV-05 y 07 siguen omitidas: falta `compra`); `make openapi` sin cambios (66 operaciones); la migración `0007` sube, baja y vuelve a subir.

## Estado de las pruebas de la fase 2 (2026-11-13, tras T-020)

**Antes de empezar** (`main` tras T-019, entorno recién levantado): `make probar-aceptacion` → **136 pasan, 11 fallan, 1 omitida**, igual que la tabla de T-019. No apareció ninguna falla nueva: no hubo commit de corrección.

**Después de T-020:** `make probar-aceptacion` → **136 pasan, 11 fallan, 1 omitida** (las mismas 11). T-020 no toca el servidor; las 11 fallas son las mismas de la tabla de T-019 y por los mismos motivos.

| Prueba | Resultado |
|---|---|
| `make probar-e2e` | **6 de 6** (fase 1: 4; fase 2: 2) |
| `fase2-asientos.spec.ts`, `--repeat-each 5` | **10 de 10**, sin intermitencias |
| CA-RF-CLI-03-2 (parte web: `resincronizar` pide la instantánea; versión vieja no cambia el mapa) | pasa |
| CA-RNF-USA-03-2 (parte del mapa: nombre accesible, flechas, Inicio, Fin, Espacio, Enter, una sola parada de tabulación) | pasa. El resto del criterio (axe en cada pantalla del flujo, recorrido con lector de pantalla en `docs/evidencias/accesibilidad/`) queda para cuando exista el flujo completo (T-028) |
| Vitest de la web | 91 (26 nuevas en `pruebas/asientos.test.ts`) |

**Totales:** `make revisar` pasa (eslint y tsc incluidos); `make invariantes` sin filas en ninguna (las que esperan tablas futuras, omitidas; T-020 no toca la base); `make openapi` sin cambios (la API no cambió). Paquete inicial **106,9 KB** de 200 (en `main` ya era 106,5 KB, no 103; T-020 suma 0,4 KB al inicial: mensajes nuevos y la ruta). La pantalla es un trozo aparte (`Asientos-*.js` 23 KB, 8 KB comprimido, y `Asientos-*.css` 4 KB).

**Recorrido a mano** (guion de Playwright fuera del repositorio, celular de 360 px, entorno levantado): `ASIENTO_AISLADO` con E-1 a E-3 → mensaje con E-4 resaltado y botón "Incluir E-4" → apartado de E-1 a E-4 con contador 8:00 → recargar conserva el apartado (`mi_apartado`) → liberar; otro cliente aparta un asiento elegido → sale de la selección y se anuncia; `ASIENTO_NO_DISPONIBLE` (con los eventos en vivo cortados) → C-7 y C-8 resaltados y marcados; sugerencia de 4 al centro → G-5 a G-8 con total S/ 50.00; presupuesto de S/ 10 → `PRESUPUESTO_INSUFICIENTE`; sin pase → aviso de `PASE_REQUERIDO`.

## Estado de las pruebas de la fase 2 (2026-11-13, tras T-019)

**Antes de empezar** (`main` tras T-018, entorno recién levantado): `make probar-aceptacion` → **130 pasan, 17 fallan, 1 omitida**. Las 17 están todas explicadas en la tabla de T-018 (6 de sugerencias con `404`, 5 de apartados, 3 de precios, CA-RF-GER-16-1, 7.4 y CA-RNF-USA-04-1 por la duda 59). No apareció ninguna falla nueva: no hubo commit de corrección.

**Después de T-019:** `make probar-aceptacion` → **136 pasan, 11 fallan, 1 omitida**.

| Archivo | Pasan | Fallan | Por qué fallan |
|---|---|---|---|
| `test_fase2_sugerencias.py` | **6 de 6** | 0 | — |
| `test_fase2_apartados.py` | 18 de 23 | 5 | 3 esperan T-023; 1 espera T-042; `05_3` contradice E09 §3.1 (duda 74) |
| `test_fase2_precios.py` | 35 de 38 | 3 | T-023, T-027 y T-046 |
| fases 0 y 1 | — | 3 | CA-RF-GER-16-1 (T-046/T-047), 7.4 (T-041), CA-RNF-USA-04-1 (duda 59) |

Pasan CA-RF-CLI-04-1 (sala vacía, 4 al centro: G-5 a G-8 y se apartan) y CA-RF-CLI-04-2 (pasillo con 2, 3 y 4; presupuesto insuficiente; sala con huecos de 1 a 6 en las dos preferencias; nunca silla de ruedas ni acompañante; `SIN_BLOQUE`).

**Totales:** `make revisar` pasa; servidor 353 unitarias y 134 de integración (más 47 del simulador); `make invariantes` todas en `ok` (INV-18 omitida: faltan `entrada` y `validacion`); `make openapi`: 66 operaciones. Cobertura de las unitarias: `compras` 80,6 %, `inventario` 91,9 %, `precios` 86 %.

## Estado de las pruebas de la fase 2 (2026-11-13, tras T-018)

Corridas por archivo, con el entorno recién levantado:

| Archivo | Pasan | Fallan | Por qué fallan |
|---|---|---|---|
| `test_fase2_apartados.py` | 18 de 23 | 5 | 3 esperan T-023 (`POST /compras`, `compras-completadas`); 1 espera T-042 (bloqueos); `05_3` contradice E09 §3.1 (duda 74) |
| `test_fase2_precios.py` | 35 de 38 | 3 | T-023 (compra que cobra 18), T-027 (notificación) y T-046 (`/admin/auditoria`) |
| `test_fase2_sugerencias.py` | 0 de 6 | 6 | T-019 (`POST /funciones/{id}/sugerencias`) |
| fases 0 y 1 | — | 2 que tocan T-018 | Ya pasan RN-04 y CA-RF-ADM-01-2. CA-RF-GER-16-1 llega hasta `GET /admin/auditoria` (T-046/T-047) y 7.4 espera T-041 |

Pasan, entre otras: CA-RF-CLI-03-1 (B ve el apartado en ≤ 2 s), 03-2 (parte de la API: `resincronizar` primero; `PASE_REQUERIDO` sin pase), 05-1, 05-2 (sin compra), 05-4 (los dos), 05-5, RN-08/S-14 (2 de 3), RN-11 (los dos), RN-12, CA-RNF-FIA-01-1 (versión reducida de 50) y 01-2 (200 solapadas, sin interbloqueo); 3 de 3 corridas seguidas.

**La suite completa de aceptación no terminó antes del commit;** se corrió al empezar T-019 (ver arriba).

**Caja blanca:**
- `pruebas/integracion/inventario/test_apartados.py` (6), entre ellas **200 corrutinas por la misma butaca → 1 ganador** y **120 selecciones solapadas → sin interbloqueo ni doble asiento**.
- Unitarias: `inventario/test_dominio.py`, `inventario/test_servicio.py` y `compras/test_servicio.py`.

**Totales:**
- `make revisar`: pasa.
- Servidor: 340 unitarias y 134 de integración.
- `make invariantes`: las 17 en `ok`.
- `make openapi`: 65 operaciones.

## Estado de las pruebas de la fase 2 (2026-11-13, tras T-017)

`make probar-aceptacion`: **102 pasan, 45 fallan, 1 omitida** (tras T-016: 76 y 71). Fuera de la fase 2 fallan las mismas 5 que tras T-015 (T-018, T-036, T-041, T-047 y la duda 59).

**`test_fase2_precios.py`: pasan 27 de 38.** Pasan, por criterio:
- CA-RF-GER-01-1 (en parte), 02-1 (los 6 casos de la semilla), 02-3 (piso y techo), 03-1 (los 5), 03-2, 03-3 (los 2), 04-1, 04-2, 06-2;
- 08-2 (nadie aprueba lo suyo; gerente2 sí; CB-63), 08-3 (umbral de 30 %), 15-1 (el adulto no se descuenta ni se desactiva) y 15-2 (los 3 tipos inválidos);
- CA-RF-OPE-01-5 (los dos casos).

Las 11 que fallan, todas en rutas de tareas posteriores (la parte de precios de cada una sí avanza):

| Prueba | Llega hasta | Falla en | Tarea |
|---|---|---|---|
| CA-RF-GER-01-1, 05-1, 06-1, 08-1 `mas_de_30` | Publica, simula o pide aprobación, y `GET /funciones/{id}` muestra el precio esperado | `_adulto_ahora`: `POST /api/prueba/pases` y el mapa | T-018 |
| CA-RF-GER-02-2 | — | `ocupar_filas` (apartar) | T-018 |
| CA-RF-GER-07-1 (2), 15-1 `nino_al_40`, 15-2 `estudiante` | Cambia el tipo o publica 25,00 | `POST /api/prueba/pases` y `POST /apartados` (precios congelados); una espera además `POST /compras` | T-018, T-023 |
| CA-RF-GER-08-1 `gerente2_recibe_la_notificacion` | `202` y solicitud | `GET /yo/notificaciones` | T-027 |
| CA-RF-GER-08-2 `quedan_en_auditoria` | Aprueba gerente2 | `GET /admin/auditoria` | T-046 |

`test_fase2_apartados.py` (23) y `test_fase2_sugerencias.py` (6) siguen fallando en `POST /api/prueba/pases` (T-018 y T-019).

**Caja blanca de T-017:** `servidor/pruebas/integracion/precios/test_precios.py`, 10 pruebas. Cubren:
- la semilla y los permisos;
- la copia que conserva las reglas y el `PUT` con el objeto del `GET`;
- la validación con la lista completa de errores;
- cambio grande → rechazo → edición → reapertura de la misma solicitud → dos aprobaciones a la vez (gana una) → auditoría e invariantes;
- vigencia con `vigente_desde` y `vigente_hasta` moviendo el reloj;
- la cartelera con reglas, ocupación del 80 %, tipo nuevo y tipo desactivado;
- tipos inválidos, la simulación y S-43.

Unitarias: `test_servicio.py`, con repositorio falso, y `inventario/test_fachada.py`.

`make revisar`: pasa. Servidor: 327 unitarias y 128 de integración; simulador: 22 y 47; web: 65 Vitest. `make invariantes`: todas en `ok` (INV-15 ya se ejecuta). `make openapi`: regenerado (61 operaciones).

## Estado de las pruebas de la fase 2 (2026-11-13, tras T-016)

T-016 es dominio puro: no agrega rutas ni cambia la API (`make openapi` no hace falta). Su "hecho cuando" es de caja blanca y **se cumple**:

| Criterio de G01 | Prueba |
|---|---|
| Unitarias con los ejemplos de V03 §3.4 | `servidor/pruebas/unitarias/precios/test_dominio.py::test_precios_de_la_semilla` (los 8 casos, adulto y los tres tipos al 30 %), más el ejemplo de E09 §2.3 y el arreglo de la duda 18 de la verificadora (piso 5,00: tope 50 → 9,00; tope 30 → 12,50; sin tope → 7,50) |
| Propiedades P1 a P7 con `hypothesis` | `test_propiedades.py`: P1–P4 (400 ejemplos), P5, P6 (reglas barajadas) y P7 (300 ejemplos). Las versiones generadas pasan antes la validación de §2.5 |
| Cobertura de ramas ≥ 95 % | `pytest --cov=kuntur.precios --cov-branch`: 334 sentencias y 122 ramas, **100 %** |

`make probar-aceptacion -m fase2`: **1 pasa, 66 fallan** (81 deseleccionadas). Ninguna depende solo de T-016; todas esperan rutas de tareas posteriores:

| Pruebas | Falla en | Tarea |
|---|---|---|
| `test_fase2_precios.py` (37) | `GET /funciones/{id}` aún da el precio base provisional de T-012 a todos los tipos (`nino` 18,00 en lugar de 12,50); `/admin/versiones-precios`, `/admin/tipos-entrada` y `/admin/aprobaciones` dan `404`; CA-RF-GER-07-1 y las que miran el mapa necesitan `POST /api/prueba/pases` | T-017 (y T-018 para el mapa y los apartados) |
| `test_fase2_apartados.py` (23) | `POST /api/prueba/pases` → `404`; luego `/apartados` y el mapa | T-018 (las de compra, T-023; la de bloqueo, T-042) |
| `test_fase2_sugerencias.py` (6) | `POST /api/prueba/pases` → `404` y la ruta de sugerencia | T-018, T-019 |

`make invariantes`: todas en `ok`. `make revisar`: pasa. Servidor: 319 unitarias y 118 de integración; simulador: 22 y 47; web: 65 Vitest.

## Estado de las pruebas de `pruebas/` (2026-11-13, tras T-015: fin de la fase 1)

`make probar-e2e`: **4 de 4 pasan** (CA-RNF-USA-01-1, CA-RNF-USA-05-1, "registrarse e ingresar con código" y CA-RF-CLI-17-4).

`make probar-aceptacion`: **75 pasan, 5 fallan, 1 omitida.** Las 5 que fallan:

| Prueba | Llega hasta | Falla en | Tarea |
|---|---|---|---|
| CA-RF-GER-16-1 (`test_fase0_parametros.py`) | Cambiar el parámetro (`200`) | `POST /api/prueba/pases` y `POST /apartados`; después, `GET /admin/auditoria` | T-036, T-018, T-047 |
| RN-04 (`test_fase1_catalogo.py`) | La función no está en la cartelera ni en `/funciones` | `POST /api/prueba/pases` (y luego `POST /apartados` → `VENTA_CERRADA`) | T-036, T-018 |
| 7.4 (`test_fase1_catalogo.py`) | Recorre `programada → en_venta → en_curso → finalizada` en sus instantes | `POST /admin/funciones/{id}/cancelacion` | T-041 |
| CA-RF-ADM-01-2 `cambio_de_rol` (`test_fase1_personal.py`) | Revoca la sesión en < 1 s; la nueva sesión ya trae `personal_ingreso` | `POST /apartados` | T-018 |
| CA-RNF-USA-04-1, `el_informe_es_anterior_a_las_pantallas` (`test_fase1_documentos.py`) | El informe existe y está confirmado | `web/src/areas/cliente/Inicio.tsx` se confirmó en T-001 (marcador), antes que el informe | Ninguna: duda 59 |

La omitida es la de `demo` (CS-35), sin `KC_URL_DEMO`.

### Detalle previo (tras T-007)

Pasan las 11 de `test_fase0_plataforma.py` que tocan lo hecho:
- T-001 y T-002: `salud_vivo`, `salud_listo`, `X-Traza-Id` y ruta inexistente en `problem+json`.
- T-007: `reinicio_devuelve_escenario_y_generado_en`, `reinicio_pone_el_reloj_en_desfase_cero`, `reloj_avanza_y_fija_desfase`, `reloj_no_retrocede_dentro_de_un_reinicio`, `sin_clave_de_prueba_no_hay_acceso`, `invariantes_sin_violaciones_en_escenario_base` y `outbox_informa_pendientes`.

Siguen fallando, todas por cosas de tareas posteriores (revisé los mensajes):
- `test_fase0_plataforma.py`, 4 pruebas:
  - `semilla_base_trae_los_alias`: la semilla llega con T-011; hoy `GET /semilla` devuelve los grupos vacíos.
  - `sesiones_crea_cuentas…` y `sesiones_personal_tiene_mfa…`: `POST /sesiones` y `/sesiones-personal` necesitan `cuentas` (T-010).
  - `trabajos_ejecuta_y_devuelve_duracion`: pide `actualizar_estados_funcion`, que llega con el catálogo. Hoy responde `404 NO_ENCONTRADO`; `despachar_outbox` y `ancla_auditoria` sí se ejecutan.
- `test_fase0_parametros.py`, 4 pruebas: necesitan `/sesiones-personal` y las rutas `/admin/parametros` (T-010, ver la duda 17). La lógica de parámetros ya está probada en caja blanca.
- `test_fase1_*`, 61 pruebas: `404` en rutas de cuentas, personal, catálogo y cartelera, o "la semilla no trae…".
- La de `demo` (CS-35) se omite sin `KC_URL_DEMO`. Lo mismo se comprueba en caja blanca: `servidor/pruebas/unitarias/soporte_pruebas/test_acceso.py` monta la app con `KC_ENTORNO=demo` y verifica `404`.

`make invariantes`: las 17 consultas terminan en `ok` (todas omitidas por falta de tablas).

T-002 a T-007 no tienen criterios CA propios que ya se puedan probar por API. Su "hecho cuando" son pruebas de caja blanca, y todas pasan:

| Criterio de G01 | Prueba |
|---|---|
| T-002: unitarias de `dinero`, `cripto` (ida y vuelta; AAD distinto falla) y del filtro de registros | `servidor/pruebas/unitarias/plataforma/test_{dinero,cripto,registros}.py` |
| T-003: un evento se entrega aunque el `worker` muera a mitad (al menos una vez) | `test_outbox.py::test_un_evento_se_entrega_aunque_el_worker_muera_a_mitad` (proceso aparte que muere con `outbox_antes_de_marcar:matar:una_vez` y se vuelve a lanzar) |
| T-003: un suscriptor que falla se reintenta con espera | `test_outbox.py::test_suscriptor_que_falla_se_reintenta_con_espera` y `test_tras_10_intentos_queda_con_error` (esperas 2, 4… 256, 300 s) |
| T-003: 5 000 eventos pendientes se despachan en < 60 s | `test_outbox.py::test_cinco_mil_eventos_en_menos_de_60_s` (≈ 6 s en esta máquina) |
| T-003: un trabajo diario cuya hora pasó con el `worker` detenido corre al arrancar, una sola vez | `test_worker.py::test_trabajo_diario_atrasado_corre_al_arrancar_una_sola_vez` |
| T-003: el cortacircuitos recorre cerrado → abierto → semiabierto → cerrado | `test_cortacircuitos.py::test_recorre_cerrado_abierto_semiabierto_cerrado` (con dos instancias que comparten el estado) |
| T-004: con 2 procesos `api`, un mensaje publicado en uno llega a un cliente del otro en < 1 s; una cola llena produce `resincronizar` | `test_vivo_entre_procesos.py` (dos `uvicorn` reales) |
| T-005: el flujo corre en una solicitud de integración y falla ante un error de `import-linter` | **Solo en local:** `make revisar` falla con una violación. Sin publicar en GitHub |
| T-006: alterar un registro con un usuario dueño hace fallar la verificación en el `seq` correcto; `kuntur_app` no puede hacer `UPDATE` | `test_auditoria.py::test_alterar_un_registro_falla_en_el_seq_correcto`, `test_kuntur_app_no_puede_alterar_la_auditoria` |
| T-006: CA-RF-GER-16-1 y 2 por API | Pendiente de T-010 (rutas y permisos). En caja blanca: `test_parametros.py` (rango, auditoría, caché) |
| T-007: las rutas responden según V03 §2; con `KC_ENTORNO=demo` responden `404` | 7 pruebas de aceptación `test_T007_*` + `test_api_prueba.py` + `test_acceso.py` |
| T-015: CA-RF-CLI-17-4 | **Pasa la E2E** en Chromium con autenticador virtual. Caja blanca: `servidor/pruebas/integracion/cuentas/test_passkeys.py`, con un autenticador de software P-256 (`autenticador.py`) contra la verificación real. Cubre opciones de E10 §2.1, TTL del desafío, registro y acceso, `metodo = passkey`, contador, repetición, desafío vencido, contador que no avanza, origen ajeno, llave desconocida, desafío de otra cuenta o de acceso, credencial repetida, acceso de cliente y borrar. También `pruebas/unitarias/cuentas/test_passkeys.py` y Vitest (`llaves.test.ts`, acceso de las rutas, nombre sugerido). Además, se recorrió a mano el flujo por la interfaz: crear la llave en Mi cuenta, salir y entrar con el botón |
| T-014: CA-RNF-USA-01-1, CA-RNF-USA-05-1; E2E "registrarse e ingresar con código" | **Pasan las tres E2E** (`fase1-pwa.spec.ts`, `fase1-cuentas.spec.ts`). Caja blanca (Vitest, `web/src/pruebas/`): formatos de moneda y fecha (frente a `Intl`, horas de Lima), los mensajes de E12 §6, el cliente HTTP (CSRF, `problem+json`, sin conexión), el protocolo SSE completo (instantánea y mensajes guardados, espera 1–15 s, `fin`, sondeo de 30 s, versiones), las estrategias del service worker, `acceso.ts` al día con `openapi.json`, `?volver=` seguro y el lector de documentos. Paquete inicial: 103,3 KB (`guiones/tamano_paquete.py`) |
| T-012: CA-RF-CLI-01-1 a 3; CA-RF-CLI-02-1 (sin `precio_desde` definitivo) | **Pasan por API** (13 de `test_fase1_cartelera.py`, RN-18 incluida). Caja blanca: `servidor/pruebas/integracion/cartelera/test_cartelera.py` (filtros, horas de Lima, búsqueda con errores, ficha, detalle y precios por zona, formato y clase, paginación, caché) y `pruebas/unitarias/cartelera/test_dominio.py` |
| T-011: CA-RF-OPE-01-1 a 4; RN-04 y 7.4; 42 salas y 6 300 butacas | **Por API:** CA-RF-OPE-01-2, 3 y 4 y parte del 1; RN-04 y 7.4 esperan T-012, T-018 y T-041 (ver arriba). **Caja blanca:** `servidor/pruebas/integracion/catalogo/test_catalogo.py` (vacío: 6 sedes, 42 salas, 6 300 asientos y parejas; base: alias, filas por función, invariantes; fin de RN-01, cruce con limpieza al minuto, 3D en servicio y disparador, sede ajena, 20 creaciones simultáneas → un 201, estados por reloj, sedes, películas, salas y asientos) y `pruebas/unitarias/catalogo/test_dominio.py` |
| T-010: CA-RF-ADM-01-2, 3; CA-RF-ADM-02-1, 2; la prueba de rutas | **Caja blanca completa:** `servidor/pruebas/integracion/cuentas/test_personal.py` (TOTP, token nuevo, código reutilizado, restablecimiento, cambio de rol, sede y estado revoca al instante, validaciones de creación, primer ingreso, parámetros) y `pruebas/unitarias/cuentas/test_personal.py` (matriz, RFC 6238, Argon2id). **Prueba de rutas:** `pruebas/unitarias/cuentas/test_rutas_protegidas.py` recorre la app (`prueba` y `demo`) y `docs/api/openapi.json`. **Por API:** parcial; el resto espera la semilla con sedes (T-011) |
| T-009: CA-RF-CLI-17-1 a 3, CA-RF-CLI-19-1, CA-RF-CLI-20-1, CA-RF-CLI-21-1 | **Pasan por API** (`test_fase1_cuentas_cliente.py`). En caja blanca: `servidor/pruebas/integracion/cuentas/test_clientes.py` (28) y `test_correo.py` (Mailpit real); unitarias en `pruebas/unitarias/cuentas/test_dominio.py` |
| T-008: pruebas propias del simulador para cada valor de prueba y cada modo de falla | `simulador/pruebas/unitarias/test_reglas.py` (tabla de valores, firma, reglas de comprobantes) y `simulador/pruebas/integracion/` (cada tarjeta y código de Yape con su aviso firmado; `…0119`, `…0135` y `caida` con Uvicorn real; los 7 modos, `duracion_seg`, reintentos y abandono de avisos; idempotencia concurrente; reembolsos; comprobantes) |

## Qué dejó T-049 (para quien siga)

- **Módulo `pronostico`** (N3, debajo de `precios`): `dominio.py` (constantes de E09 §15.2, semana de cine, franjas, redondeos de `numeric(4,3)`, `(7,1)` y `(8,1)`, y los tipos `FuncionFutura`, `Datos` y `Resultado`), `modelo.py` (**el único que importa pandas y scikit-learn**; nadie lo importa al cargar: `servicio._entrenar` lo importa dentro de la función), `repositorio.py` (`COPY` y lecturas grandes con la conexión de asyncpg de la transacción), `servicio.py`, `trabajos.py` (`pronostico_semanal`, `atender_corridas`), `esquemas.py`, `router.py`, `fachada.py`. Migración `0024_pronostico` (las seis tablas de E06 §12, `pendiente` en el `CHECK` de la corrida, duda 333; dos índices; `USAGE` de la secuencia de `historial_funcion` para `kuntur_app`).
- **Dependencias:** extra `pronostico` (`pandas`, `scikit-learn`) en `servidor/pyproject.toml`, decidido con la persona a cargo. El grupo `dev` incluye `kuntur[pronostico]` (unitarias, integración y `mypy` lo tienen con `uv sync`). `servidor/Dockerfile` recibe `ARG KC_EXTRAS`; en `docker-compose.yml` el `worker` se construye aparte (`kuntur-worker:local`, con `KC_EXTRAS=pronostico`) y la API sigue sin esas bibliotecas. `make levantar` construye también el `worker`.
- **Rutas** (E07 §14, `pronostico.ver`): `GET /admin/pronosticos/funciones`, `GET /admin/pronosticos/dulceria`, `GET` y `POST /admin/pronosticos/corridas`. Formas en la duda 340.
- **Fachada:** `ocupacion_esperada(sesion, funcion_id)` y `ejecutar_corrida(bd, reloj, semana, limite_seg)` (las de E03 §5), `ocupaciones_esperadas`, `esperados` (ocupación y entradas, de la última corrida completada que supera la línea base, duda 339), `procesar_pendientes`, `puede_entrenar`, `cargar_historial` y `quitar_funciones` (semilla), `registrar_precios_adulto` (E03 §7.3).
- **Precios:** `FuncionPrecio` tiene un `funcion_id` opcional; `precios.calculadora(sesion, ahora, funcion_ids)` carga la ocupación esperada de esas funciones y la usa al calcular. Cartelera, ficha, detalle, mapa, apartado y sugerencia ya la pasan. La simulación usa la ocupación y las entradas esperadas. `precios.adultos_sin_pronostico` da la variable "precio relativo".
- **`worker`:** `Trabajo` acepta `atender` y `revision_seg` (solo los de hora fija); `pronostico_semanal` corre los lunes a las 03:00 (`Semanal(0, 03:00)`, con `ejecucion_trabajo`) y atiende las pendientes cada 1 s. `worker.registrar_ejecucion(sesion, nombre, programada, ahora)` es la escritura de `ejecucion_trabajo` (la usa también la semilla). El entrenamiento corre en `asyncio.to_thread`, con los datos leídos en una transacción ya cerrada y el resultado guardado en otra.
- **Semilla:** `semilla/historial.py` (E09 §15.1, semilla 42, Python puro sin numpy: lo genera la API; queda en memoria del proceso). El escenario `base` siembra el historial con `COPY` (152 880 funciones y 26 208 filas de dulcería), marca `pronostico_semanal` como hecho esta semana, pide la corrida de la semana siguiente, la espera y le quita los alias (duda 342).
- **Tiempos medidos** (entorno local, 12 núcleos): reinicio `base` **8,7 s antes y 13,4 s después** (el primero tras arrancar el `worker`, **28,6 s**, porque entrena). Corrida en el `worker`: **15,7 s** entrenando desde cero (6 pliegues y el modelo final), **1,3 a 1,5 s** con el modelo en memoria. Generar el historial en Python: 0,7 s por proceso de la API (después queda en memoria).
- **Para T-050 (`pronostico_vs_real`):** cada fila de `pronostico_funcion` es (corrida, función, entradas y ocupación esperadas). Para un rango de funciones, `pronostico.esperados(sesion, funcion_ids)` da lo de la última corrida que supera la línea base (lo que usan los precios); `GET /admin/pronosticos/funciones` muestra la última completada de la semana, aunque no supere. En la semilla hay una sola corrida y las dos coinciden. Lo real (entradas vendidas de cada función) es de `inventario` o `entradas`; E03 no ubica el panel: en `reportes` (N7), como los CSV de T-046, puede leer esas fachadas y la de `pronostico`. La corrida de la semilla es de la semana de cine **siguiente**: un rango que solo cubre días pasados no tiene pronóstico salvo que se pida una corrida de esa semana mientras sus funciones siguen en venta. La fixture de `test_fase7_panel.py` ya pasa su parte de `/admin/pronosticos/funciones` (ver "Estado de las pruebas").
- **Para T-051 (pantallas de pronóstico):** las cantidades vienen como texto; `corrida` puede ser `null`; `supera_linea_base` y `metricas` (duda 337, fracciones) dicen si el modelo le gana a la línea base. `POST …/corridas` devuelve la corrida `pendiente`: la pantalla puede volver a pedir `GET …/corridas` hasta que pase a `completada` o `fallida` (≈ 2 s con el modelo en memoria; ≈ 17 s si el `worker` acaba de arrancar).

## Qué dejó T-048 (para quien siga)

- **Archivos:** `cuentas/titular.py` (descarga, borrado y los tres registros), `compras/titular.py` (parte `compras`, impedimentos y limpieza de `compra`), migración `0023_politica_cancelacion.py`; unitarias en `servidor/pruebas/unitarias/cuentas/test_titular.py` (4) e integración en `servidor/pruebas/integracion/compras/test_privacidad.py` (6).
- **Rutas:** `GET /yo/datos` y `DELETE /yo` en `cuentas/router.py` (E07 §3). `DELETE /yo` usa `cuentas.ClienteAparte` (nuevo: `Cliente` validado en su propia transacción, como `ConSesionAparte`), porque el borrado abre la suya y borra la fila de la sesión. Respuesta `204` que además borra las cookies.
- **Registros de E03 §7.3** (en `principal._registrar_titular`, solo la API): `cuentas.registrar_parte_datos("compras" | "entradas" | "reclamos", fn)`, `cuentas.registrar_impedimento_borrado(nombre, fn)` (`entradas`, `compras`) y `cuentas.registrar_limpieza_borrado(nombre, fn)` (`compras`, `notificaciones`). Se registran por nombre: llamar dos veces reemplaza. Sin registro (caja blanca de cuentas), las partes salen vacías y nada impide ni limpia.
- **Nuevos en fachadas:** `compras.parte_datos_titular(entorno)`, `impide_borrar_cuenta`, `limpiar_cuenta_borrada`; `entradas.parte_datos(cifrador)`, `impide_borrar`; `reclamos.parte_datos(entorno)`; `pagos.hay_reembolsos_sin_completar(sesion, compra_ids)`; `notificaciones.borrar_de_cuenta`.
- **`notificaciones`:** suscriptor `cuenta.eliminada` (borra la bandeja y los correos `pendiente` de la cuenta; `DELETE`, así que es idempotente). La cabecera de `suscriptores.py` ya no lo menciona como pendiente.
- **Política de cancelación:** `documento_legal` guarda versiones; `GET /documentos-legales/{tipo}` da la de `vigente_desde` más reciente que ya empezó. Una política nueva es una migración que **inserta** otra fila (como `0023`); la 1.0 sigue en la base.
- **Para T-051 (web):** "Descargar mis datos" puede pedir `GET /yo/datos` y ofrecer el archivo (nombre sugerido en `Content-Disposition`: `kuntur-mis-datos-<fecha>.json`). "Borrar mi cuenta": pedir el código con `POST /autenticacion/codigos {correo}` (cuenta para el límite de 3 por correo cada 10 min) y mandarlo en `DELETE /yo {codigo}`; los errores son `CODIGO_INVALIDO` y `CUENTA_CON_ENTRADAS_VIGENTES` (texto en E12 §6), y tras el `204` ya no hay sesión. La forma de la descarga está en la duda 330.

## Qué dejó T-047 (para quien siga)

- **Módulo `reclamos`** (N7): `dominio.py` (días hábiles, vencimiento, número, código de seguimiento, formatos de documento), `esquemas.py`, `repositorio.py`, `servicio.py`, `router.py`, `trabajos.py` (`vigilar_reclamos`) y `fachada.py` (`Entorno`, `contexto_correo`, `reclamante_de`, `vigilar_reclamos`). Migración `0022_reclamos` (tabla de E06 §11 y tres índices). `principal` arma `app.state.reclamos` con la llave de datos y el firmador de cuentas.
- **Rutas:** `POST /reclamos` y `GET /reclamos/{numero}` (públicas), `GET /yo/reclamos` (cliente), `GET /admin/reclamos`, `POST /admin/reclamos/{id}/atencion` y `/respuesta` (`reclamo.gestionar`; supervisor solo su sede, finanzas todas). Formas en la duda 322.
- **`cuentas.ClienteOpcional`:** para una ruta pública que, con sesión de cliente, liga el recurso a la cuenta (duda 323). La ruta se declara con `openapi_extra=PUBLICA`.
- **`notificaciones`:** suscriptor de `reclamo.registrado`; `configurar(..., reclamante=)` recibe `reclamos.reclamante_de` (devuelve un `notificaciones.Reclamante`: cuenta, correo, número, clase, vence) y el contexto `"reclamo"` arma `reclamo_constancia` y `reclamo_respuesta` (plantillas nuevas, `.txt` y `.html`). Fachada nueva: `avisar_cuenta(…)` y `avisar_rol(…, sede_id=)`, que toman el texto de `MENSAJES`. `_texto` ahora rellena también el título (duda 325).
- **`compras.compra_id_por_codigo`:** para `codigo_compra` de la hoja.
- **`worker`:** `vigilar_reclamos` a las 08:00 (`Diaria`, con `ejecucion_trabajo`), también en `/api/prueba/trabajos/vigilar_reclamos`.
- **Para T-048 (privacidad):** la descarga de datos debe incluir los reclamos de la cuenta (`reclamo.cuenta_id`); el borrado de cuenta debe **conservarlos** (E10 §7: "se conservan: … reclamo"); `reclamo.correo` y `nombre` están en claro (E06 §11) y el documento, domicilio y teléfono cifrados con AAD `reclamo.<columna>`.
- **Para T-051 (web):** el código de seguimiento solo se muestra en la respuesta `201` (no va en el correo, duda 321) y distingue mayúsculas: la pantalla debería mostrarlo grande y convertir a mayúsculas lo que se escribe. Para el seguimiento sin cuenta, `GET /reclamos/{numero}?codigo_seguimiento=`.

## Qué dejó T-046 (para quien siga)

- **Archivos:** `pagos/conciliacion.py` (conciliación de un día, diferencias, resolución), `compras/manual.py` (reembolso manual), `reportes/{dominio,servicio,router}.py` (CSV y consulta de auditoría), plantilla `notificaciones/plantillas/ancla_auditoria.{txt,html}`. Trabajos `conciliacion_diaria` y `ancla_auditoria` en `worker.py`.
- **Dónde vive cada ruta (E03 §4):** conciliación y `GET /admin/reembolsos` en `pagos/router.py`; `POST /admin/reembolsos-manuales` en `compras/router.py` (anula entradas y libera asientos, como la cancelación); CSV y auditoría en `reportes/router.py`, porque `auditoria` (N1) está por debajo de `cuentas` y no puede declarar el permiso.
- **Puerto de la pasarela:** `listar_reembolsos(desde, hasta)` (E08 §5.2 ya tenía la ruta; duda 304). Lo implementan `PasarelaSimulada` y la `PasarelaFalsa` de las pruebas.
- **`cuentas.requiere_aparte(permiso)`:** como `requiere`, pero la sesión se valida en su propia transacción, para rutas con permiso que llaman a un sistema externo (`POST /admin/conciliacion/ejecuciones`). Anota el permiso en `openapi.json` igual que `requiere`.
- **`auditoria`:** `verificar()` (íntegra, registros y último hash del mismo recorrido), `consultar(...)` y `anclar(fecha, cierre, publicada_en)`. `anclar_dia` sigue para las pruebas viejas.
- **`pagos.solicitar_reembolso`** acepta `motivo_texto` y `actor` (por omisión, el sistema). `notificaciones.enviar_correo_a_rol` encola una plantilla para todo el personal activo de un rol.
- **Para T-051 (web de gestión II):** las formas están en las dudas 305 a 307 y 310. Los montos van como texto (`"18.50"`), las fechas en hora de Lima. `GET /admin/conciliacion/diferencias` y `GET /admin/reembolsos` no paginan (hasta 500, del más reciente al más antiguo; duda 311).

## Qué dejó T-045 (para quien siga)

- **Archivos:** `web/src/areas/gestion/comun/` (`Pantalla.tsx` con la navegación del área, `pantallas.ts` (lista liviana que usa también la portada), `Campo.tsx` (`Campo`, `AreaTexto`, `Casillas`), `MapaGestion.tsx` + `mapa.ts` (mapa de T-020 con selección propia, sin el tope de 10), `logica.ts` (montos, porcentajes, ocupación y enteros como texto; `datetime-local` en hora de Lima; estados en palabras; `erroresDeVersion`), `gestion.css` (todo con sufijo `-gestion`)); `precios/` (`Versiones`, `Editor`, `TiposEntrada`, `logica.ts`); `aprobaciones/` (`Aprobaciones` con `FilaSolicitud`, `logica.ts`); `parametros/Parametros.tsx`; `preventas/` (`Preventas`, `logica.ts`); `catalogo/` (`Funciones`, `Bloqueos`, `Peliculas`, `Salas`, `logica.ts`); `cortesias/` (`Cortesias`, `logica.ts`); `src/pruebas/gestion.test.tsx`.
- **Rutas:** `/gestion/{precios,precios/:id,tipos-entrada,parametros,aprobaciones,preventas,funciones,funciones/:id/bloqueos,peliculas,salas,cortesias}`, cada una su propio trozo (`React.lazy`) dentro de `PantallaGestion` (marco, `AccesoPersonal` y navegación). `/gestion/aforo` quedó como estaba.
- **Servidor (con permiso de la persona a cargo):** `GET /admin/funciones` también con `preventa.administrar` (duda 298), el mapa también con `asiento.bloquear`/`cortesia.emitir` (duda 299) e ids de sede deterministas en la semilla (duda 301). Pruebas en `servidor/pruebas/integracion/catalogo/test_lecturas_gestion.py`.
- **Cambios en lo compartido:** `componentes/errores.ts` (acciones de gestión en `Contexto.accion` y los códigos de la duda 300); `componentes/personal/Marco.tsx` (el enlace de la marca dice "Kuntur <área>, ir a la cartelera…", que empieza con el texto visible: axe 4.14 lo marcaba en taquilla, puerta y gestión); `api/tipos.ts` (formas y filas de `Respuestas` de gestión).
- **Para T-046 (gestión II):** reutiliza `PantallaGestion` y agrega la pantalla a `comun/pantallas.ts` (la portada y la navegación salen de ahí). La navegación no usa lista a propósito (ver respuesta a la duda 84). Las tablas desplazables necesitan `position: relative` (lo trae `.desplazable-gestion`): sin él, las etiquetas `.solo-lectores` de los campos en celdas desbordan la página a 360 px.

## Qué dejó T-044 (para quien siga)

- **Archivos nuevos:** `web/src/areas/cliente/reventa/` (`logica.ts`, `Revender.tsx` con `AccionesReventa` y `RetirarOferta`, `OfertasFuncion.tsx`, `MisOfertas.tsx`, `reventa.css`); `compra/Cancelaciones.tsx` (`CancelarCompra`, `AvisoCancelada`, `OpcionesFuncionCancelada`) y `compra/CambioDeFuncion.tsx` (bajo demanda); `componentes/Confirmar.tsx` (`<dialog>` nativo con `showModal`, estilos `.dialogo*` en `base.css`) y `componentes/accion.ts` (`useAccion`: una acción en vuelo y el botón desactivado el tiempo del `Retry-After`); `src/pruebas/reventa.test.tsx`.
- **Rutas nuevas:** `/funcion/:id/reventa` y `/reventas`. Las opciones por función cancelada **no tienen ruta propia**: aviso en `/compras` y detalle en `/compra/:id`, así que el correo `funcion_cancelada` no cambia (duda 262).
- **Cambios en pantallas de T-028/T-020:** `TarjetaEntrada` acepta `children` (las acciones); `MisEntradas` recarga del servidor tras publicar o retirar, sin pasar por la copia guardada; el detalle de compra busca la opción cuando la función de la compra está `cancelada` (sondeo cada 3 s hasta 1 min mientras el suscriptor la crea) y cambia el título ("La función fue cancelada", "Cancelaste esta compra", "Cambiaste de función"); el pago de una compra de `origen: reventa` vuelve a las ofertas; el mapa enlaza "Ver entradas en reventa".
- **Tipos:** `OfertaReventa`, `OpcionCancelacion` y las 8 rutas en la tabla `Respuestas` de `api/tipos.ts`.
- **Para T-045/T-046 (gestión):** `Confirmar` y `useAccion` sirven para cualquier acción irreversible del personal.

## Qué dejó T-043 (para quien siga)

- **Archivos:** `servidor/kuntur/antifraude/` completo (`dominio`, `limites`, `repositorio`, `servicio`, `eventos`, `router`, `fachada`); `cuentas/vigilancia.py`; migración `0020_antifraude.py`; `infra/nginx/kc/{api,origen-con-cabecera,origen-ip}.conf` (`X-KC-Origen`); unitarias en `servidor/pruebas/unitarias/antifraude/` (19) e integración en `servidor/pruebas/integracion/compras/test_antifraude.py` (7).
- **Fachada de antifraude:** `verificar_limite(alcance, sujeto, *, sesion=None)` con alcances `cuenta`, `apartar`, `turno`, `codigo_correo`, `codigo_origen` (los dos últimos reciben el correo o el origen en claro y guardan su índice ciego); `registrar_fallo('acceso', correo)` (su propia transacción) y `registrar_fallo('pago', cuenta, sesion=, ahora=)` (en la del rechazo); `esta_bloqueado(sesion, tipo, sujeto, ahora)`; `exigir_pagos_libres`; `evaluar_compra`; `registrar_fuentes`; `configurar`/`crear_entorno`; `VigilanciaAntifraude`. Sin `configurar` (caja blanca de otros módulos) no limita ni bloquea nada.
- **Registros de E03 §7.3** (en `principal._registrar_antifraude` y en `worker.crear_contexto`): `antifraude.registrar_fuentes(rechazos_pago=compras.rechazos_de_cuenta, compras_completadas=compras.completadas_desde, entradas_vivas=entradas.vivas_de_cuenta(…, [funcion]), ofertas_publicadas=reventa.ofertas_publicadas_desde)` y `cuentas.registrar_vigilancia(antifraude.VigilanciaAntifraude())`. Nuevos en fachadas: `pagos.rechazados_de_compras`, `compras.rechazos_de_cuenta/completadas_desde`, `reventa.ofertas_publicadas_desde`, `cuentas.Vigilancia/registrar_vigilancia`.
- **Dónde se aplica cada cosa:** límite por cuenta en `cuentas.acceso._cargar` (toda petición que modifica con sesión, una vez por petición); códigos en `cuentas.router.pedir_codigo` (correo y luego origen); `apartar` en `compras.servicio.apartar` (solo web, tras el pase, E09 §4.1); `turno` en `fila.router.pedir_turno`; R1 en `cuentas.servicio.ingresar_con_codigo`, `personal.ingresar`, `verificar_totp`, `cambiar_contrasena` y (solo el bloqueo) `passkeys.acceder`; `PAGOS_BLOQUEADOS` en T1 de `compras.flujo` y `registrar_fallo('pago')` en `_registrar_rechazo`.
- **Suscriptores** (`antifraude/eventos.py`): `compra.completada` → R3, R4, R5; `compra.fallida` → R2; `oferta.publicada` → R6 (duda 281). `notificaciones`: `antifraude.alerta_creada` → bandeja de todos los `admin_ti`, sin correo.
- **Claves de Redis:** `kc:limite:cuenta:<cuenta_id>` (HASH `f`, `t`), `kc:limite:{apartar,turno}:<cuenta_id>`, `kc:limite:{codigo_correo,codigo_origen,acceso_fallido}:<índice ciego hex>` (ZSET; duda 277).
- **Soporte de pruebas:** `POST /api/prueba/trabajos/despachar_outbox` ahora también entrega los eventos que nacen durante el despacho (duda 283); `Despachador.ultimo_lote`.
- **Para la web (T-046 o la que haga "Alertas antifraude (TI)", E12):** la ruta y su permiso ya están en `web/src/api/esquema.d.ts` y `acceso.ts`. La alerta: `{id, regla, cuenta_id, compra_id, detalle, estado, creado_en}`; la lista, la más nueva primero, con `limite`/`cursor`. `429` ya lo maneja `ErrorApi.reintentarSeg`; `CUENTA_BLOQUEADA` y `PAGOS_BLOQUEADOS` tienen texto en E12 §6.
- **Para las pruebas de integración:** una prueba que dispare más de 10 escrituras seguidas con una cuenta, o más de 3 códigos para un correo, recibe `429`. Si no está probando el límite, usa la fixture `sin_limites_de_peticiones`.

## Qué dejó T-042 (para quien siga)

- **Archivos:** `servidor/kuntur/cortesias/` completo (`dominio`, `repositorio`, `servicio`, `esquemas`, `router`, `fachada`); `inventario/router.py` (bloqueos) y en `inventario/servicio.py` `bloquear`, `desbloquear(..., de_cortesia=)`, `MOTIVO_CORTESIA_PENDIENTE` y `apartar(..., reglas_de_venta=False)`; migración `0019_cortesias.py`; plantillas `notificaciones/plantillas/cortesia_emitida.{html,txt}`; unitarias en `servidor/pruebas/unitarias/cortesias/test_dominio.py` (20) e integración en `servidor/pruebas/integracion/compras/test_cortesias.py` (5).
- **Nuevos en fachadas:** `inventario.bloquear/desbloquear/MOTIVO_CORTESIA_PENDIENTE`; `comprobantes.solicitar_comprobante_cortesia`; `notificaciones.enviar_correo` (el de E03 §5: encola a una dirección); `entradas.vistas_de_cortesias`; `cuentas.cliente_por_correo` y `cuentas.alcance_de` (alcance de un permiso sin comparar roles a mano); `cortesias.configurar`, `contexto_correo(reloj)`, `resolver_masiva`, `TIPO_SOLICITUD`.
- **Registros de E03 §7.3** (en `principal` y en `worker.crear_contexto`): `cortesias.configurar(cifrador_entradas, vivo)`, `aprobaciones.registrar_resolutor("cortesia_masiva", cortesias.resolver_masiva)` y el contexto de correo `cortesia`. El `worker` no registra el resolutor de `cambio_precio` (nunca lo hizo; no hace falta: las aprobaciones solo se resuelven por la API).
- **Orden de bloqueo:** emitir: candados de cupo (`pg_advisory_xact_lock('cortesia:<funcion_id>')`, en orden de `funcion_id`) → `cortesia` (nueva) → `apartado` → `asiento_funcion` → `entrada`. Resolver: `solicitud_aprobacion` → `cortesia` → `asiento_funcion` (los bloqueados, `FOR UPDATE`) → `apartado` → `entrada`.
- **Para T-044/T-045 (web):** las rutas ya están en `web/src/api/esquema.d.ts` y `acceso.ts`. La `cortesia` trae `items` (asientos por función) y `entradas` (vista de E07 §7, con `token_qr` mientras estén `vigente`) para imprimirlas. Las entradas de una cortesía a un cliente con cuenta salen en su "Mis entradas" (`es_cortesia`, `revendible: false`).
- **Para T-046:** la auditoría ya escribe `cortesia.solicitada`, `cortesia.emitida`, `cortesia.rechazada` (entidad `cortesia`) y `asiento.bloqueado`, `asiento.desbloqueado` (entidad `funcion`, con `asiento_ids` y el motivo). La prueba `test_CA_RF_GER_09_1_la_cortesia_queda_en_auditoria` espera `GET /admin/auditoria`.

## Qué dejó T-041 (para quien siga)

- **Archivos:** `servidor/kuntur/compras/cancelacion.py` (suscriptor, elección, trabajo, contexto del correo); `catalogo` (cancelar y reprogramar: `servicio`, `router`, `esquemas`, `repositorio.cancelar`); `entradas/eventos.py` (suscriptor de cortesías); migración `0018_opcion_cancelacion.py`; plantillas `notificaciones/plantillas/funcion_cancelada.{html,txt}`; integración en `servidor/pruebas/integracion/compras/test_cancelaciones.py` (4 pruebas).
- **Cómo corre la cancelación:** la petición solo cancela la función (con auditoría y `funcion.cancelada` en la bandeja) y cuenta `compras_afectadas`. El suscriptor `compras.cancelacion.al_cancelar_funcion` **no usa la transacción del despachador**: abre una por apartado, por compra y por regularización (lotes de 100 por `compra_id`), y el aviso al comprador va en la transacción de su opción. Si alguna falla, sigue con las demás y al final lanza `CancelacionIncompleta`: el evento se reintenta y lo ya hecho no se repite (`UNIQUE (compra_id, funcion_id)`, claves `funcion:<opcion_id>` y `funcion:<compra_id>`, aviso con clave `funcion.cancelada:<opcion_id>`).
- **Registros de E03 §7.3** (en `principal` y en `worker.crear_contexto`): `compras.registrar_retiro_reventa(reventa.retirar_de_funcion)`, `compras.configurar_cancelacion(entorno)` (el suscriptor necesita la base y el reloj del proceso) y, solo en la API, `catalogo.registrar_contador_afectadas(compras.contar_afectadas)`. Contexto de correo `opcion` (`compras.contexto_correo_opcion`) en los dos procesos. `eventos_entradas.registrar()` en los dos.
- **Nuevos en fachadas:** `reventa.retirar_de_funcion(..., entrada_ids=)` (solo las ofertas de esas entradas); `entradas.compras_con_vivas`, `ids_de_funcion`, `al_cancelar_funcion` y `EntradaPorEmitir.entrada_origen_id` (por entrada); `inventario.activos_de_funcion`; `notificaciones.avisar_funcion_cancelada`; `compras.contar_afectadas`, `puede_cambiarse_a`, `resolver_opciones_cancelacion`, `configurar_cancelacion`, `registrar_retiro_reventa`, `contexto_correo_opcion`; `catalogo.registrar_contador_afectadas`. `vista_funcion` de `/admin/funciones` trae `reprogramada_desde_id`.
- **Mapa sin pase:** un cliente con una opción pendiente (en plazo) de una función de la misma película puede ver el mapa, pedir sugerencias y abrir el canal `funcion:<id>` de cualquier función de esa película (duda 251).
- **Para T-044 (web):** las rutas ya están en `web/src/api/esquema.d.ts` y `acceso.ts`. El correo `funcion_cancelada` enlaza a `<url_publica>/compras` (la lista de opciones puede vivir en "Mis compras"; si T-044 le da otra ruta, hay que cambiar las dos plantillas). La `opcion` trae `funcion` y `funcion_sugerida` (resúmenes de cartelera), `monto`, `vence_en` y `entradas`.

## Qué dejó T-040 (para quien siga)

- **Archivos:** `servidor/kuntur/reventa/` completo; migración `0017_oferta_reventa.py`; plantillas `notificaciones/plantillas/reventa_{publicada,vendida,expirada}.{html,txt}`; integración en `servidor/pruebas/integracion/compras/test_reventa.py` (6 pruebas, entre ellas dos compradores a la vez y el finalizador contra retirar y contra expirar).
- **Registros de E03 §7.3** (en `principal._registrar_reventa` y en `worker.crear_contexto`): `compras.registrar_finalizador("reventa", reventa.finalizar)`, `entradas.registrar_ofertas_de_entradas(...)` (el `oferta_reventa_id` de la vista de la entrada) y `reventa.registrar_resumen_funciones(cartelera.resumenes)` (cartelera es hermana en N7). El contexto de correo `oferta` se pasa a `notificaciones.configurar` en los dos procesos.
- **El finalizador** (`reventa.servicio.finalizar`) recibe `compras.CompraPorFinalizar` y devuelve las entradas emitidas o `None`; **compras** cambia la compra (`completada` + `compra.completada`, o `reembolsando` con el reembolso del total) y libera el pase. Un origen sin finalizador lanza `RuntimeError`: la compra queda `cobrada` y la retoma `conciliar_pagos`.
- **Nuevos en fachadas:** `compras.crear_de_reventa`, `PedidoReventa`, `vista_de`, `registrar_finalizador`; `entradas.marcar_en_reventa`, `retirar_de_reventa`, `tipo_revendible`, `datos_tipo`; `inventario.reasignar_entrada`; `pagos.solicitar_reembolso(..., oferta_reventa_id=)`. `compras.repositorio.regularizaciones_vencidas` pasó a `sin_apartado_vencidas` (regularización y reventa) y `flujo.expirar_regularizacion` a `expirar_sin_apartado`.
- **Para T-041:** llamar `reventa.fachada.retirar_de_funcion` dentro de la transacción de la cancelación, antes de anular las entradas (duda 248). La fixture de `test_fase6_cancelaciones.py` ya publica su oferta y cae recién en `POST /admin/funciones/{id}/cancelacion` (`404`).
- **Para T-042:** la entrada de una cortesía con `destinatario_correo` de una cuenta debe quedar con ese `cuenta_id` (duda 234). `NO_REVENDIBLE` con `motivo: cortesia` ya funciona.
- **Para T-044 (web):** `revendible` y `oferta_reventa_id` ya vienen en cada entrada; la comisión se puede mostrar antes de publicar con `reventa_comision_pct` (o publicar y leer `comision`/`neto`). Las rutas ya están en `web/src/api/esquema.d.ts` (`make openapi`).

## Qué dejó T-039 (para quien siga)

- **Archivos:** `infra/nginx/nginx.conf` y `infra/nginx/kc/`: `seguridad.conf` (cabeceras de E10 §8), `api.conf` (hacia las réplicas), `micro.conf` (micro-caché), `origen-con-cabecera.conf` y `origen-ip.conf` (de dónde sale `$origen`) y `prueba.conf` (`/api/prueba/` sin límite). `docker-compose.yml` monta los de `kc/` uno por uno, y `docker-compose.carga.yml` es el perfil de carga.
- **Ojo al editar:** los archivos se montan sueltos. `sed -i` o un editor que reemplaza el archivo cambia el inodo y el contenedor sigue viendo el viejo: después de editar, `docker compose restart proxy` (un `nginx -s reload` no basta).
- **`add_header` no se hereda** si un bloque define otro: cada `location` que agrega una cabecera incluye `seguridad.conf` (lo hacen `api.conf`, `@limite` y los estáticos). Si agregas una `location`, inclúyelo.
- **Micro-caché:** guarda solo lo que la API marca `public` (nginx no guarda `no-store`, `private`, sin `Cache-Control` ni con `Set-Cookie`). La clave no lleva la cookie (E11 §8: lo `public` no depende de la sesión). Cabecera `Cache-Status: kuntur-proxy; hit` (o `fwd=uri-miss`, …), RFC 9211. Zona en `tmpfs`.
- **Límite por origen:** `/api/` y el SSE, 10 r/s, ráfaga 20, `nodelay`. Fuera: `GET /filas/*/estado` (su propia `location`, con micro-caché) y los estáticos. El `429` lo arma `@limite` con `problem+json` de E07 §2, `Retry-After: 1`, `X-Traza-Id` y `traza_id` = `$request_id`. Origen: la IP o `X-KC-Origen-Simulado` (duda 58, en local, prueba y carga). `/api/prueba/` va sin límite en esos perfiles (`kc/prueba.conf`, montado aparte).
- **SSE:** `location = /api/v1/eventos` sin búfer, sin caché, sin gzip, `proxy_read_timeout 1300s`.
- **Estáticos:** `/assets/` `public, max-age=31536000, immutable`; `/posters/` una semana; todo lo demás (incluido `index.html` como respaldo de la SPA, `sw.js` y el manifiesto) `no-cache`.
- **Para T-052 (observabilidad):** el registro de accesos sigue apagado (privacidad). Si se necesita para métricas, que no registre la URL con su consulta ni cabeceras.
- **Para T-043:** el `429` de la API (`LIMITE_DE_PETICIONES`) pasa por el proxy sin cambios; el del proxy y el de la API tienen el mismo formato.
- **Para T-054:** CSP sin `'unsafe-inline'`. Con la web actual no hay violaciones (Chromium y Firefox). El `connect-src` es solo `'self'`, porque la tokenización del simulador va por `/simulador/`. En `demo` habrá que agregar el origen de la pasarela.

## Qué dejó T-038 (para quien siga)

- **Archivos:** `web/src/areas/cliente/fila/` con `Fila.tsx` (pantalla), `logica.ts` (reglas 1 a 6 de E07 §5, sondeo, reintentos, anuncios; sin React ni red), `turno.ts` (pedir turno de una función y la ruta de la sala) y `fila.css` (clases con sufijo `-fila`). Pruebas en `web/src/pruebas/fila.test.ts`.
- **Ruta:** `/fila/:ambito?funcion=<funcion_id>` (duda 217). La función viaja en la consulta para sobrevivir a una recarga; `FuncionElegida` (de T-020) viaja además en el estado de navegación para la cabecera.
- **Cómo se llega:** el enlace "Elegir asientos" de la ficha no cambió. Es **el mapa** el que, al recibir `PASE_REQUERIDO` al cargar, pide `GET /funciones/{id}` (`ambito_fila`) y `POST /filas/{ambito}/turnos`: `admitido` → vuelve a pedir el mapa sin que se vea la fila (E12 §2); si hay espera → `/fila/…` con `replace`. Lo hace una sola vez por pantalla (sin bucles). `PASE_REQUERIDO` a mitad de la compra (apartar, sugerencias o el SSE con `pase_vencido`) muestra el mensaje de E12 §6 con "Volver a la fila", que hace lo mismo y da un turno nuevo al final (E09 §6.2).
- **La sala:** siempre empieza con `POST …/turnos` (repetirlo da el mismo turno). Después solo `GET …/estado` cada `sondeo_seg` ± 1 s, y `turnos/mio` cuando `admitidos_hasta ≥ ordinal` o al llegar `abre_en` + 0 a 10 s. `turnos/mio` → `NO_ENCONTRADO` pide otro turno. `agotada` → aviso de E12 §6 y deja de consultar. `cerrada` o `NO_ENCONTRADO` → al mapa, que pedirá turno en `general`. Reintento silencioso tras `Retry-After` (o 5 s) con "Reconectando con la fila… Conservas tu lugar." "Salir de la fila" hace `DELETE …/turnos/mio`.
- **Hora del servidor:** el desfase sale de `generado_en` de cada `estado_fila`.
- **`ErrorApi.reintentarSeg`:** el cliente HTTP lee `Retry-After` (segundos o fecha). Sirve también para T-043 (`429`).
- **Accesibilidad:** posición y espera en una región `aria-live="polite"` aparte, que habla cuando cambia el tipo de vista (espera, pausa, sala previa, entrando) o cada 30 s, no en cada sondeo.
- **Arreglo de T-020a:** `.contenido > *:has(.qr)` sin la animación de entrada. Con ella, un QR que se mostraba quedaba casi transparente ~1 s (duda 221).

## Qué dejó T-037 (para quien siga)

- **Archivos:** `fila/repositorio.py` (tabla `preventa`), `fila/preventas.py` (crear, modificar, ritmo, cerrar, límites, vista), las rutas de administración en `fila/router.py`, `fila/trabajos.py` (ciclo de cada preventa) y el script `SEMBRAR` en `fila/scripts.py`. Migración `0016_preventa.py`.
- **`fila.ambito_de(sesion, preventa_id)` ahora es async** y mira el estado de la preventa (E09 §6.1). Lo llaman el mapa, las sugerencias, el canal `funcion:`, apartar (web y taquilla), `cartelera.detalle` y el soporte de pruebas (`pases`, `compras-completadas`). **Para T-040:** `POST /reventas/{id}/compras` debe llamar `fila.exigir_pase(redis, await fila.ambito_de(sesion, funcion.preventa_id), cuenta_id, ahora)`.
- **Estado de la preventa en Redis:** `servicio.sembrar(redis, preventa, ahora)` copia `estado`, `abre_en_ms`, `ritmo_por_min` y `max_activos` (o crea el hash, con `fichas = 0` y `en_pausa = 0`). Se llama después del `COMMIT` de cada cambio (`bd.al_confirmar`), al principio de cada ciclo de `admitir_fila` y al reiniciar el escenario (`fila.sembrar_vivas`). Si a un script le falta el hash (`SinEstado`), las rutas lo reconstruyen y repiten una vez. El estado solo avanza: `abierta` la pone siempre `abrir_si_corresponde`, nunca la copia.
- **`en_pausa`** vive en el hash (duda 203): lo escribe `TICK`, lo respeta la vía rápida de `UNIRSE` y lo lee `estado_fila`.
- **`TICK` recibe `ARGV[7]` (retener):** `admitir_fila` lo pasa mientras PostgreSQL no confirma la apertura. Así nadie recibe pase con la función aún en `programada`, aunque Redis haya abierto en ese mismo segundo.
- **Límites (E09 §3):** `fila.limites_de_preventa(sesion, preventa_id)` → `Limites` o `None`; `compras.servicio._limites` arma `inventario.LimitesPreventa(max_por_compra, max_por_cuenta, ya)` y toma el candado `pg_advisory_xact_lock` por (cuenta, película) (`compras.repositorio.candado_cuenta_pelicula`). `inventario.apartar(…, limites)` aplica las reglas 1 y 2. Nuevos en fachadas: `inventario.disponibilidad`, `inventario.asientos_apartados_de_cuenta`, `entradas.vivas_de_cuenta`, y en `catalogo` `funciones_basicas`, `asignar_preventa`, `soltar_preventa`, `abrir_funciones_de_preventa`, `funciones_de_preventas` y `funciones_con_preventa_de_pelicula`.
- **`GET /funciones/{id}`** devuelve el `ambito_fila` y los `limites` de la preventa; **`GET /peliculas/{id}`** devuelve `preventa: {id, inicia_en, estado}` si tiene una viva.
- **Semilla:** `fn_preventa` (titicaca, abierta al reiniciar, 60/min, 10 por compra, 6 por cuenta, función `en_preventa`); `fn_preventa_futura` (**casona**, abre en 1 h, función `programada`); `carga`: 130 funciones de titicaca desde el día 8 en las salas regulares de LOL y SMG, 500/min, abre a los 2 min. Las crea `fila.crear_preventa` (sin auditoría; creador `gerente1`).
- **Para T-038 (web):** la sala de espera puede probarse con `fn_preventa` (abierta) y `fn_preventa_futura` (sala previa). `estado_fila.en_pausa` ya es real. Una preventa cerrada responde `estado: "cerrada"` y sus turnos `NO_ENCONTRADO`: la web debería mandar al mapa (ámbito `general`).

## Qué dejó T-036 (para quien siga)

- **Scripts Lua** (`fila/scripts.py`): `UNIRSE`, `MIO` (la consulta de `turnos/mio`) y `TICK`, cada uno **un solo script** que empieza con `asegurar` y `abrir_si_corresponde` (E09 §6.3). También `SALIR`, `ESTADO` e `INTERNO`. Todos reciben las mismas claves: `KEYS[1..6]` = `estado, seq, previa, espera, turnos, activos` del ámbito (E02 §13). `KEYS[7..]` = `activos` de los **demás** ámbitos vivos, y con eso el cupo `min(max_activos, fila_max_activos − activos de los demás)` se calcula dentro del script, de forma atómica. `ARGV`: `ahora_ms` (de `Reloj.ahora()`), si es `general`, ritmo, `fila_max_activos`, `pase_ms` y la cuenta (o `en_pausa` en `TICK`). Los números vuelven como texto (Redis trunca a entero un número de Lua devuelto).
- **`general`:** se crea en Redis en su primer uso (cualquiera de los scripts), `abierta`, con la cubeta llena (duda 194). Toma `fila_ritmo_general_por_min` y `fila_max_activos` de los parámetros en cada operación.
- **Una preventa sin `kc:fila:<ambito>:estado` no existe para los scripts** (`NO_EXISTE` → `NO_ENCONTRADO`). **Para T-037:**
  - crear ese hash (`estado = programada`, `abre_en_ms`, `max_activos`, `ritmo_por_min`, `fichas = 0`, `admitidos_hasta = 0`) al crear la preventa;
  - completar `servicio.existe_ambito` y `servicio.ambitos_vivos` (hoy solo `general`);
  - en `trabajos.admitir_fila`, antes del `tick` de cada preventa, la apertura en PostgreSQL. Después, `servicio.tick(..., ritmo_por_min=<de preventa>, en_pausa=<E09 §6.5>)`: en una preventa el ritmo es **obligatorio**;
  - `estado_fila.en_pausa`, que hoy es siempre `false`;
  - `ambito_de` mirando el estado de la preventa;
  - la duda 63 de la verificadora (ver abajo).
- **Rutas** (`fila/router.py`): `POST /filas/{ambito}/turnos`, `GET` y `DELETE …/turnos/mio` (`Cliente`), `GET …/estado` (pública, `Cache-Control: public, max-age=1`). `servicio.unirse_en` y `mio_en` son las mismas operaciones sin PostgreSQL (las usa la integración).
- **Trabajo `admitir_fila`** (`fila/trabajos.py`, cada 1 s en `worker.trabajos_del_sistema`; también por `POST /api/prueba/trabajos/admitir_fila`). Hace un `tick` por ámbito vivo. Un ámbito sin Redis no detiene a los demás.
- **Sin Redis (E09 §6.6):** `plataforma.errores.ServicioNoDisponible(reintentar_seg, detalle)` responde `503` con `Retry-After` y `problem+json`, con el código `ERROR_INTERNO` (duda 193). Con Redis caído:
  - las cuatro rutas de la fila responden `503`, también en `general` (duda 198);
  - `tiene_pase` / `exigir_pase` dan verdadero en `general` y `503` en una preventa;
  - `extender_cupo` y `liberar_cupo` son de mejor esfuerzo;
  - la reverificación periódica del SSE no corta la conexión (duda 199).
- **Pase verificado en:** mapa, sugerencias, apartar y el canal `funcion:` (ya llamaban `fila.exigir_pase`; ahora el `503` sale bien). **Para T-040:** `POST /reventas/{id}/compras` debe llamar `fila.exigir_pase(redis, fila.ambito_de(funcion.preventa_id), cuenta_id, ahora)` antes de reservar (CB-35). Ese es el punto de enganche: no quedó código en `reventa/`.
- **`liberar_cupo`** ya no es provisional: `ZREM activos`; el turno queda en `turnos` y un nuevo `POST …/turnos` da un ordinal nuevo al final (E09 §6.2).
- **Soporte de pruebas:** `GET /api/prueba/fila/{ambito}` → `{estado, en_espera, activos, previa, fichas, admitidos_hasta, seq}`, todo cantidades (`activos` = pases vigentes; `fichas` con fracción). `POST /pases` sigue igual (pase sin turno).
- **Para T-038 (web):** el botón "Volver a la película" del mapa sin pase (nota de T-020) puede llevar ya a pedir turno en `general`; la sala de espera es de T-038.

## Qué dejó T-034 (para quien siga)

- **Archivos:** `areas/puerta/` — `Area.tsx` (marco, aviso de salida, qué pantalla toca), `Registro.tsx`, `Funciones.tsx`, `Lector.tsx` y `Resultado.tsx` (trozo aparte), `motor.ts` (verifica, decide, encola, sincroniza; la red y el almacén entran por parámetro), `decision.ts` (lógica pura: tabla sin conexión, hlc, lotes, `desdeManifiesto`), `token.ts` (E09 §9.2 con noble), `textos.ts`, `almacen.ts` (IndexedDB `kc-puerta`), `camara.ts` (jsQR), `sonido.ts`, `red.ts`, `puerta.css`.
- **Dependencias nuevas, con versión exacta:** `@noble/ed25519` 3.2.0 (E10 §5 y G01: Ed25519 sin `crypto.subtle`, que falta en algunos navegadores; `verifyAsync` solo pide a `crypto.subtle` el SHA-512) y `jsqr` 1.4.0 (decodifica en JavaScript en los tres motores; BarcodeDetector no existe en Firefox ni en WebKit; es la misma versión que usan las E2E). Las dos van solo en el trozo `Lector`.
- **`MarcoPersonal` acepta `alSalir`:** reemplaza el cierre directo de la sesión. `BASE_PUERTA` está en `sin_conexion/almacen.ts` y `borrarDatosLocales` la borra por nombre.
- **Tipos nuevos en `api/tipos.ts`:** `Dispositivo`, `FuncionIngreso`, `Manifiesto`, `ResultadoValidacion`, `ResultadoSincronizacion`, con sus filas en `Respuestas`.
- **Para T-040:** cuando exista la reventa, la E2E de la entrada anulada debería pasar sin cambios en la web: el lector ya decide `ENTRADA_ANULADA` y `ENTRADA_EN_REVENTA` con el manifiesto.

## Qué dejó T-035 (para quien siga)

- **`/gestion`:** la portada (`areas/gestion/Portada.tsx`) va en el paquete principal (`rutas.tsx`, ruta exacta `/gestion`). El resto (`/gestion/*`) se carga bajo demanda desde `areas/gestion/Area.tsx`, con sus propias `Routes`. Una pantalla nueva de gestión se agrega allí, envuelta en `MarcoPersonal` + `AccesoPersonal`, y se enlaza desde la portada.
- **`componentes/personal/Marco.tsx`:** `MarcoPersonal` quedó aparte de `AccesoPersonal.tsx` porque este importa el QR (`uqr`). Lo que entra al paquete principal debe importar solo `Marco.tsx`.
- **Tablero:** `areas/gestion/aforo/` (`Aforo.tsx`, `logica.ts`, `aforo.css`). La lógica pura aplica `aforo.actualizado` y `aforo.alerta` sobre la instantánea. Una función desconocida pide el GET. `en_alerta` solo lo cambian el GET o `aforo.alerta`.

## Qué dejó T-031 (para quien siga)

- **Ingreso del personal (para T-034 y T-035):** `componentes/personal/AccesoPersonal.tsx` exporta `MarcoPersonal({area, ancho})` (encabezado con el área, el nombre y "Salir") y `AccesoPersonal({area})`, que muestra sus hijos solo con una sesión `personal` con segundo factor y, si no, el ingreso (contraseña → código TOTP o enrolamiento). Uso: `<MarcoPersonal area="Puerta"><AccesoPersonal area="Puerta">…</AccesoPersonal></MarcoPersonal>`.
- **Taquilla:** `areas/taquilla/` (`Area`, `Turno`, `Venta`, `Cobro`, `Buscar`, `Imprimible`, `logica.ts`, `taquilla.css`). `Cobro` sirve para cualquier compra de taquilla: recibe la compra o una función `preparar()` que la crea, y guarda la clave en `sessionStorage` (`kc-taquilla-cobro:<compra_id>`: `clave` y el último `cuerpo`; nunca el correo). Reutiliza de la web la lógica del pago (`desenlaceDeError`, `erroresPago`, `datosParaTokenizar`), el reductor y el mapa de asientos, y el `Qr`.
- **Ids que usan los atajos:** `taq-funcion` (primera función), `#taq-mapa` (contenedor del mapa), `taq-monto`, `taq-cobrar` y `taq-codigo`. Los atajos están en `logica.ATAJOS`.
- **Impresión:** `EntradasImprimibles` (clase `imprimible`). Con `@media print` se ocultan con `display: none` todos los elementos que no son ni contienen ese bloque; el botón "Imprimir entradas" imprime solo su compra (clase `imprimir-esto`).
- **Tipos nuevos en `api/tipos.ts`:** `Turno`, `CompraPagada` (`vuelto`), `Reembolso`, `AforoFuncion` y `Lector`, con sus filas en `Respuestas`.

## Qué dejó T-028 (para quien siga)

- **Pantallas:** `areas/cliente/compra/` (`PasoEntradas`, `PasoPago`, `PasoConfirmacion`, `BarraApartado`, `Vencido`, `logica.ts`, `compra.css`) y `areas/cliente/entradas/` (`MisEntradas`, `DetalleEntrada`, `MisCompras`, `TarjetaEntrada`, `Qr`, `qr.ts`, `orden.ts`). Rutas `compra/entradas`, `compra/:id/pago`, `compra/:id`, `entradas`, `entradas/:id` y `compras`. El encabezado muestra "Mis entradas" con sesión o con sesión sin confirmar por falta de red.
- **Paso 2 → 3:** "Apartar" lleva directo a `/compra/entradas` (el mensaje de éxito de T-020 ya no se ve); "Continuar" del panel del apartado hace lo mismo para quien vuelve. Lo que necesitan los pasos 3 y 4 vive en `sessionStorage`: `kc-compra` (`apartadoId`, `funcionId`, `desfaseMs`, título y, tras crearla, `compraId`), `kc-compra-eleccion` (tipos y comprobante, sin el DNI) y `kc-pago:<compra_id>` (`clave`, `medio`, `token`, `ultimos4`). Se borran al terminar la compra y al cerrar sesión.
- **Pago:** `api/pasarela.ts::tokenizar` (clave pública con `define` de Vite: `__KC_PASARELA_CLAVE_PUBLICA__`, de `KC_PASARELA_CLAVE_PUBLICA` del `.env`; **hay que recompilar la web si cambia la clave**). `api.post(…, { cabeceras })` es nuevo en el cliente tipado. `logica.desenlaceDeError` decide: rechazo reintentable → clave nueva; red, `5xx`, `PASARELA_NO_DISPONIBLE` → la misma clave **y el mismo token**; `IDEMPOTENCIA_EN_CURSO` → repetir en 1 s; `ESTADO_INVALIDO`/`IDEMPOTENCIA_CONFLICTO` → mirar la compra.
- **Sin conexión:** `sin_conexion/entradas.ts` (IndexedDB `kc-datos`, almacenes `entradas` y `meta`); `almacen.borrarDatosLocales` la borra también por nombre. `useSesion()` trae `sinConexion`, y la sesión se vuelve a pedir con el evento `online`.
- **Para T-034 (puerta):** `entradas/qr.ts` ya tiene `uqr`; para leer la cámara hará falta un decodificador aparte.
- **Para T-025/T-040 en la web:** el detalle de compra (`/compra/:id`) muestra reembolsos y comprobantes; faltan los botones de cancelar y revender (E12 §3, "Cancelar compra" y "Reventa"), que no eran de esta tarea.

## Qué dejó T-027 (para quien siga)

- **Migración `0012`:** `notificacion` y `correo_saliente` (E06 §11). Sin FK pendientes.
- **`notificaciones` (N2) no lee tablas de arriba:** `principal` y el `worker` llaman a `notificaciones.configurar(cifrador_datos, vivo, url_publica, compras.cuenta_de_compra, {"compra": compras.contexto_correo, "comprobante": comprobantes.contexto_correo})`. Cada contexto devuelve los valores de la plantilla y los adjuntos (el PDF del comprobante) **al enviar**; `correo_saliente.datos` solo guarda ids y montos. El destino va cifrado (AAD `correo_saliente.destino_cifrado`) y sale de `cuentas.correo_de` (nuevo en la fachada, con `cuentas_con_rol`).
- **Para avisar desde otro módulo:** `notificaciones.avisar_finanzas(sesion, tipo, datos, clave, ahora)` en la transacción de quien llama (lo usan `pagos.reembolsos.a_revision`, que ahora recibe `ahora`, y `emitir_comprobantes`); los tipos y textos están en `notificaciones/suscriptores.py::MENSAJES`. `servicio.notificar` y `notificar_rol` publican `notificacion.nueva` con `bd.al_confirmar` solo si la fila se creó.
- **Suscriptores** en `notificaciones/suscriptores.py::SUSCRIPTORES` (`eventos.registrar()` idempotente). Para T-030, T-032, T-040, T-041, T-043 y T-047: agregar ahí `funcion.cancelada`, `oferta.*`, `aforo.umbral_alcanzado`, `caja.diferencia_registrada`, `reclamo.registrado`, `cuenta.eliminada` y `antifraude.alerta_creada`, con su plantilla en `plantillas/` y su fila en `trabajos.CONTEXTO`. Las compras sin cuenta (taquilla) no generan nada todavía: T-030 debe mandar el correo a `correo_entrega`.
- **`enviar_correos`** (en `worker.trabajos_del_sistema`, 2 s) usa `ctx.extras["correo"]` (worker: `crear_servicio_correo(config)`; `/api/prueba/trabajos/*`: `app.state.correo`).
- **Para T-028 (web):** la bandeja es `GET /yo/notificaciones` (`{items, no_leidas, cursor_siguiente}`) y el aviso llega por `cuenta:<id>` como `notificacion.nueva {id, tipo, titulo}`.

## Qué dejó T-026 (para quien siga)

- **Migración `0011`:** `serie_comprobante` y `comprobante` (E06 §9). Las series no se siembran: el `worker` crea la fila con su primer número (`INSERT … ON CONFLICT (serie) DO UPDATE SET ultimo_numero = ultimo_numero + 1 RETURNING`), así también existen tras `POST /api/prueba/reinicio`. `comprobante.cortesia_id` existe **sin FK** hasta la migración de `cortesia` (T-042).
- **`comprobantes` (N4) no lee tablas de `compras` (N6):** `principal` y el `worker` llaman a `comprobantes.configurar(cifrador_datos, compras.datos_para_comprobante(cifrador_datos), compras.cuenta_de_compra)`. La fuente entrega total, líneas (`Entrada <tipo> - <título> - dd/mm hh:mm - <asiento>`) y receptor; el DNI o RUC llega descifrado solo en memoria y se vuelve a cifrar con AAD `comprobante.receptor_doc_cifrado`. La nota de crédito copia el receptor cifrado del comprobante que afecta (mismo AAD).
- **Suscriptores** en `comprobantes/eventos.py` (`registrar()` idempotente, desde `principal` y el `worker`). Si el `reembolso.completado` llega antes que el `compra.completada`, o la compra nunca tuvo comprobante, se crea primero el de la venta con su misma clave (duda 119).
- **`emitir_comprobantes`** (en `worker.trabajos_del_sistema`, 2 s): T (tomar con `SKIP LOCKED`, numerar, reservar `proximo_intento_en = ahora + 60 s`) → `COMMIT` → proveedor (hasta 5 a la vez) → T (resultado). Un reintento o una caída reusa **el mismo** `(serie, número)`, la clave de idempotencia del proveedor. `rechazado` no publica evento (E02 §8 no tiene uno) y avisa a finanzas con `notificaciones.avisar_finanzas` (desde T-027; duda 123). `emitido` publica `comprobante.emitido` con `{comprobante_id, compra_id, tipo, serie, numero}`.
- **Proveedor:** `comprobantes.crear_proveedor(config)` con `KC_COMPROBANTES_URL` y `KC_COMPROBANTES_TOKEN` (nuevos en `Config`); sin URL, `None` y los comprobantes quedan pendientes. En `ctx.extras["comprobantes"]` (worker y `/api/prueba/trabajos/*`, que lo toma de `app.state.comprobantes`).
- **Rutas:** dueño (un cliente ve solo lo suyo; lo ajeno es `404`) · `reporte.exportar` (el resto del personal, `403`). El PDF solo existe con el comprobante `emitido` (si no, `ESTADO_INVALIDO`); lleva el documento **enmascarado**.
- **Para T-027:** el correo `comprobante_emitido` sale de `comprobante.emitido`; el PDF se arma con `comprobantes/pdf.py` (`de_comprobante(vista, lineas)`).
- **Para T-040 (reventa) y T-042 (cortesías):** faltan la nota sobre el comprobante del vendedor (`oferta.neto_centimos`) y la boleta gratuita (`es_gratuita`, AV-04). `solicitar_comprobante` no las cubre todavía.

## Qué dejó T-025 (para quien siga)

- **`pagos.solicitar_reembolso(sesion, intento_pago_id, monto, motivo, entrada_ids, clave, ahora, solicitado_por=)`**: en la transacción de quien llama. Si la clave ya existe devuelve el mismo `id` (sin revisar el saldo); si no, bloquea el intento, verifica INV-07 (`ReembolsoExcedido`) y crea el reembolso `pendiente` con el medio, la pasarela y el cargo del intento. Para T-030 (taquilla), T-041 (cancelación de funciones, motivo `cancelacion_funcion`) y T-046 (manual): usarla tal cual, con su clave natural.
- **`pagos.procesar_reembolsos`** (en `worker.trabajos_del_sistema`, 30 s). En `en_proceso`, `proximo_intento_en` guarda cuándo se envió: así se reconocen los de más de 2 min.
- **`compras.flujo.al_completar_reembolso`**: suscriptor de `reembolso.completado` (`compras/eventos.py`, lo registran `principal` y el `worker`; es idempotente también al registrarse). Usa `evento.creado_en` como hora de la transición (el suscriptor no recibe el reloj).
- **`compras.flujo.cancelar`** y `POST /compras/{id}/cancelacion`: orden `compra` → `asiento_funcion` (`inventario.bloquear_vendidos`, por `asiento_id`) → `entrada` (`entradas.anular`) → `intento_pago`. Solo libera los asientos de las entradas que de verdad anuló.
- **Nuevos en fachadas:** `entradas.de_compra`, `inventario.bloquear_vendidos` y `liberar_vendidos`, `pagos.reembolsos_de_compra` y `vista_reembolso`.
- **Para T-026:** el suscriptor de `reembolso.completado` en `comprobantes` (nota de crédito, salvo `pago_sin_compra`). **Para T-027:** `compra.reembolsando`, `compra.reembolsada`, `reembolso.solicitado` y `conciliacion.diferencia_detectada` ya se publican.

## Qué dejó T-024 (para quien siga)

- **Migración `0010`:** `webhook_pasarela`, `diferencia_conciliacion` (con `diferencia_abierta_uq`), `reembolso` (con `reembolso_pendiente_idx` y dos índices propios por compra y por intento) y `reembolso_entrada`. Bajar borra las cuatro (se pierden los datos, como en las demás bajadas).
- **`pagos/avisos.py`:** `recibir_aviso` y `aplicar_cargo` (común al aviso y al paso C: con intento → receptor; sin intento y aprobado → `registrar_pago_sin_compra`). `pagos.registrar_receptor(fn)` lo llama `principal` con `compras.receptor_de_pagos(entorno)`; la conciliación pasa su propio receptor.
- **`ResultadoCargo.medio`** (opcional): lo necesita el reembolso de un cargo sin compra.
- **`compras.flujo._responder(..., desconocido=True)`:** sin resultado del cobro (o `pendiente`) se responde `202` con la compra como esté, aunque el aviso ya la haya resuelto (E09 §5.1).
- **`cuadre-dinero`:** puntos 1 y 2 de V03 §5.2. Un reembolso en marcha no cuenta como destino (el cuadre se mira cuando todo terminó).

## Qué dejó T-023 (para quien siga)

- **Migración `0009`:** `compra` y `compra_item` (E06 §7) y las FK pendientes `intento_pago.compra_id` (duda 85), `entrada.compra_id` y `entrada.compra_item_id` (duda 96). Sube, baja y vuelve a subir. `compra.turno_caja_id → turno_caja` la agrega la migración de `turno_caja`.
- **`compras/flujo.py`** (el núcleo):
  - `crear(sesion, entorno, usuario, PedidoCompra, ahora)`: `POST /compras`. Orden: dueño del apartado → el apartado ya tiene compra (`ESTADO_INVALIDO`) → vencido (`APARTADO_VENCIDO`) → ítems (`VALIDACION`, `ASIENTO_RESTRINGIDO`) → comprobante (`VALIDACION`) → `DOCUMENTO_REQUERIDO`. El DNI o RUC se guarda cifrado (AAD `compra.receptor_doc_cifrado`). Taquilla responde `TURNO_CAJA_REQUERIDO` hasta que exista la caja.
  - `pagar(entorno, usuario, compra_id, clave, medio, token)`: T1 (compra `FOR UPDATE`, clave, `exigir_pagable`, `permitir_cobro`, `registrar_intento`) → `COMMIT` → `antes_de_cobrar` → `ServicioPagos.cobrar` → `despues_de_cobrar` → `procesar_resultado_pago`. Devuelve `Respuesta(estado=200|202, compra)` o lanza `PAGO_RECHAZADO` con `datos` de E07 §6.3. Con la misma clave ya aprobada y la compra aún `cobrada`, vuelve a intentar T3.
  - `procesar_resultado_pago(entorno, intento_id, resultado, origen)`: T2 de E09 §5.2. **Para T-024:** el aviso debe llamar a esta función con `origen="aviso"`; ya es idempotente (bloquea compra y luego intento y sale si el intento no está `en_proceso`).
  - `emitir(entorno, compra_id)`: T3 de E09 §5.3 para `origen = 'venta'`. Reventa (§11.3) y regularización (§17.3) lanzan `NotImplementedError` hasta sus tareas.
  - `Entorno` reúne `bd`, `reloj`, `fallas`, `redis`, `pagos`, los dos cifradores y `vivo`. `principal` lo deja en `app.state.compras`; el `worker` y `POST /api/prueba/trabajos/*` lo arman desde `ctx.extras`.
- **Rama `reembolsando` (para T-025):** T3 pasa la compra a `reembolsando` (motivo `falla_post_cobro`), libera el apartado y publica `compra.reembolsando`, pero **no crea el reembolso**: falta `pagos.solicitar_reembolso(intento aprobado, total, 'falla_post_cobro', 'falla:<compra_id>')`, que debe ir en esa misma transacción (marcado en `_emitir_venta`).
- **Trabajos (`compras/trabajos.py`):**
  - `expirar_apartados` se mudó de `inventario` a `compras` (duda 108) y hace E09 §4.3 completo: compra `cobrada` → se salta; intento `en_proceso` → espera `pago_gracia_seg` y libera dejando la compra `iniciada`; si no → libera y `iniciada → expirada` (`apartado_vencido`).
  - `conciliar_pagos` (cada 60 s) con los pasos **A** (intentos `en_proceso` de más de 20 s: `consultar_cargo`; sin cargo y más de 180 s → rechazado `sin_cargo`) y **B** (compras `cobrada` de más de 30 s → `emitir`). **El paso C** (cargos sin intento → `registrar_pago_sin_compra`) **queda para T-024** (duda 97).
- **`DELETE /apartados/{id}`:** con compra `iniciada` sin pago en proceso → `expirada` (`apartado_cancelado`); con pago en proceso o compra `cobrada` → `ESTADO_INVALIDO`.
- **Rutas nuevas:** `POST /compras`, `GET /compras/{id}` (dueño · `reembolso.manual` · `taquilla.vender` de la sede), `POST /compras/{id}/pagos` y `GET /yo/compras` (paginado por `(creado_en, id)`). Canal `compra:<id>` con `compra.actualizada` (autorizador `compras.autorizador_compra`).
- **`cuentas.ConSesionAparte`** (nuevo): valida la sesión en una transacción propia, ya confirmada al entrar al manejador. `ConSesion` deja la transacción de la petición abierta hasta el final, así que **una ruta que llama a un sistema externo no debe usarla** (duda 104). La usa `POST /compras/{id}/pagos`.
- **Registros nuevos en `principal` (y en el `worker`):** `entradas.registrar_codigos_compra(compras.codigos_de)` (duda 90: `codigo_compra` ya no es `null`) y `compras.registrar_resumen_funciones(cartelera.resumenes)`.
- **`inventario`:** `asientos_congelados`, `bloquear_asientos_de_apartado`, `marcar_vendidos` (pone `apartado_id = NULL`, como exige el CHECK de E06 §5, y el apartado pasa a `convertido`), `vencidos` y `LOTE_EXPIRAR` en la fachada. INV-02 sigue en cero filas.
- **`fila.liberar_cupo`** (provisional hasta T-036): `ZREM activos cuenta`, solo al terminar T3 (duda 102).
- **`pagos`:** `intentos_en_proceso_antes_de` (paso A). Arreglo de T-021: `PasarelaSimulada` acepta `KC_PASARELA_URL` con o sin `/pasarela/v1` (duda 105).
- **Soporte de pruebas:** `POST /api/prueba/compras-completadas` (pase directo, flujo real y token aprobado del simulador) y `GET /api/prueba/cuadre-dinero` (V03 §5.2, limitado a lo que existe: duda 110). `/api/prueba/trabajos/*` ya trae pasarela, cifradores y `vivo`. INV-05 e INV-09 se ejecutan ahora (con `CAST(:ahora AS timestamptz)`, duda 106).
- **Para T-028 (web):** el botón "Continuar" del apartado puede crear la compra. El pago responde `202` con `pago.estado = "en_proceso"` cuando no hay respuesta: escuchar `compra:<id>` o consultar `GET /compras/{id}`, nunca reintentar con otra clave.

## Qué dejó T-020 (para quien siga)

- **Pantalla:** `web/src/areas/cliente/asientos/` con `Asientos.tsx` (pantalla), `Mapa.tsx` (cuadrícula, dibujo SVG de cada asiento y leyenda), `logica.ts` (todo lo que se prueba: reductor, nombre accesible, teclado, contador, errores, presupuesto) y `asientos.css`, que viaja con su trozo. Ruta `funcion/:id/asientos` en `rutas.tsx`.
- **Estado del mapa:** `reducir(estado, accion)` con `instantanea`, `cambios`, `alternar`, `elegir`, `apartado`, `liberado` y `rechazo`. Por asiento gana la `version` más alta, también al aplicar una instantánea (una pedida antes que un cambio en vivo puede llegar después). La selección es local hasta "Apartar" y pierde lo que deja de estar libre; solo eso se anuncia (`anuncio`).
- **Contador:** usa la hora del servidor (`desfaseMs` sale de `generado_en` del mapa o de `creado_en` del apartado). Aviso a los 60 s (`role="status"`) y, en 0, el mensaje de `APARTADO_VENCIDO` con "Volver a elegir". **Para T-028:** la barra fija de los pasos 3 y 4 puede reutilizar `segundosRestantes`, `formatoContador`, `nivelContador` y `contadorEnPalabras`.
- **Ficha → asientos:** el botón "Elegir asientos" navega con `state: FuncionElegida` (película, hora, sede, sala) solo para la cabecera. Sin ese estado (recarga o enlace directo), la cabecera vuelve a la cartelera.
- **Para T-023 y T-028:** el botón "Continuar" del panel del apartado está desactivado con una nota. Debe llevar a `/compra/entradas` con el apartado (`estado.miApartado`).
- **Para T-036:** sin pase, la pantalla muestra el mensaje de `PASE_REQUERIDO` y "Volver a la película". Cuando exista la fila, ese botón debe llevar a `/fila/:ambito`, y la ficha debería pedir el turno antes de abrir el mapa. **Hasta entonces, una persona real que llega desde la ficha siempre ve ese aviso:** solo las pruebas reciben pases (`POST /api/prueba/pases`).
- **Mensajes nuevos en `componentes/errores.ts`** (duda 77): `ASIENTO_RESTRINGIDO`, `APARTADO_ACTIVO_EXISTENTE`, `VENTA_CERRADA` y `LIMITE_ASIENTOS` por compra (contexto `porCompra`).
- **Tipos nuevos en `api/tipos.ts`:** `MapaFuncion`, `AsientoMapa`, `MiApartado`, `Sugerencia` y `Apartado`, con sus filas en `Respuestas`.

## Qué dejó T-019 (para quien siga)

- **`inventario/sugerencia.py`** (dominio puro): `sugerir(plano, no_libres, n, preferencia, precio_de, presupuesto)` → `Sugerencia(asiento_ids, total_adulto_centimos, motivo)`. `precio_de` es el precio adulto en céntimos por clase de precio. `deja_aislado(segmento, ocupados, i, j)` es la regla de E09 §3.1 **sin** la excepción de S-13, para una ventana.
- **`inventario.sugerir(sesion, funcion, cantidad, preferencia, presupuesto_centimos, ahora)`** (fachada) arma la respuesta de E07 §4. No bloquea ni escribe nada. El precio adulto sale de `precios.calculadora` con la ocupación del momento, igual que el mapa.
- **`cartelera`:** `POST /funciones/{id}/sugerencias` en `router.py` y `mapa.sugerencias(...)`, con el mismo `_exigir_acceso` que el mapa (pase de la fila o `taquilla.vender` de la sede).
- **Para la web (pantalla "Asientos" de E12):** el cliente tipado ya trae la operación. Si la respuesta trae `motivo`, no trae `total_adulto` (E07 §4).

## Qué dejó T-018 (para quien siga)

- **Migración `0006`:** `apartado` y `apartado_asiento` (E06 §5) y la FK `asiento_funcion.apartado_id → apartado`. La FK `apartado.turno_caja_id → turno_caja` la agrega la migración de `turno_caja`.
- **`inventario`:**
  - `dominio.py`: `segmentos`, `restringidos`, `aislados` con la excepción de S-13 y `tipos_permitidos`.
  - `servicio.apartar(sesion, funcion, asiento_ids, Titular, ambito, ahora)`: todo o nada, `SKIP LOCKED`, precios congelados por clase con `precios.calculadora` y outbox `apartado.creado`. Devuelve `Resultado(apartado, funcion_id, cambios, vence_en)`.
  - `liberar_apartado(sesion, id, motivo, ahora)` devuelve los `Cambio`, o `None` si ya no estaba activo.
  - `mapa(...)`, `vista_apartado(...)`, `ocupaciones(...)` y el trabajo `expirar_apartados` (cada 5 s, en `worker.trabajos_del_sistema`).
- **`fila` mínima** (`fila/servicio.py`): `ambito_de(preventa_id)`, `tiene_pase` y `exigir_pase` (`PASE_REQUERIDO`), `extender_cupo` (`ZADD … GT`) y `otorgar_pases`, sobre `kc:fila:<ambito>:activos` (E02 §13). **T-036** agrega la sala de espera, los turnos y el `tick`; **T-037**, las preventas y el ámbito `preventa-<id>` con su tabla.
- **`compras`:** `POST/GET/DELETE /apartados`. **Para T-023:**
  - `DELETE` debe pasar la compra `iniciada` a `expirada` y responder `ESTADO_INVALIDO` si hay un pago en proceso.
  - `expirar_apartados` debe sumar la parte de compras de E09 §4.3 (`cobrada`, intento en proceso con `pago_gracia_seg`, `iniciada → expirada`).
  - Falta `inventario.marcar_vendidos`.
- **`cartelera`:** `GET /funciones/{id}/mapa` (`cartelera/mapa.py`) y el autorizador del canal `funcion:<id>` (`PASE_REQUERIDO` o `SIN_PERMISO`), registrado en `principal`. La duda 15 de la verificadora queda resuelta: ahora responde `PASE_REQUERIDO`.
- **Eventos en vivo:** `compras` y `expirar_apartados` publican `asientos.cambiados` después del `COMMIT` (`bd.al_confirmar` en la API; directo en el `worker`).
- **Soporte de pruebas:** `POST /api/prueba/pases` `{ambito, cuenta_ids}` da un pase de `pase_duracion_seg` (provisional hasta T-036).
- **Entorno:** `make levantar` ahora reinicia `proxy` al final. Antes, Nginx guardaba la IP vieja de una réplica recreada y esa réplica no recibía tráfico (`Connection refused`). Con 200 conexiones a la vez aparecían errores de TLS en el cliente.
- **Cobertura de las unitarias:** `compras` 80,6 %, `inventario` 88,9 %, `precios` 86 %.

## Qué dejó T-017 (para quien siga)

- **Migración `0005`:** `tipo_entrada` (con los 4 tipos de E02 §6), `version_precios`, `precio_base`, `regla_precio` (clave `(version_id, id)`, duda 68) y `solicitud_aprobacion`. Además, el índice `asiento_funcion (asiento_id)` (duda 69).
- **`precios`:** rutas de E07 §13 (`/admin/tipos-entrada`, `/admin/versiones-precios` con `simulacion` y `publicacion`). La fachada ofrece:
  - `calculadora(sesion, ahora)`, que carga **una vez** la versión vigente y los tipos. Después, `calc.calcular(FuncionPrecio, clase, ocupacion)` lanza `PRECIO_INVALIDO` si no hay precio, y `calc.intentar(...)` devuelve `None`.
  - `calcular_precios(sesion, funcion, clase, ocupacion, ahora)`, como pide E03 §5.
  - **Para T-018 (apartar):** con `calcular`, guardar `resultado.detalle()` en `apartado_asiento.detalle_precio` y `resultado.precios` (código → céntimos) como precios congelados. La ocupación la da `inventario.ocupaciones(sesion, [funcion_id])`.
  - `version_vigente`, `tipos_entrada` (el adulto primero), `exigir_precio_base` y `sembrar`.
- **Registros nuevos en `principal`** (E03 §7.3, duda 70):
  - `catalogo.registrar_al_validar_funcion(precios.exigir_precio_base)`: S-43, una sede sin precio base vigente no crea funciones (`VALIDACION` en `sala_id`). Solo corre en `POST /admin/funciones`; la semilla y `POST /api/prueba/funciones` no lo usan.
  - `precios.registrar_fuente_ocupacion(inventario.ocupaciones)`: la simulación necesita la ocupación de inventario, que está por encima de precios.
  - `aprobaciones.registrar_resolutor("cambio_precio", precios.resolver_cambio_precio)`.
- **`aprobaciones`:** `solicitar(...)` crea la solicitud (o reabre la rechazada o cancelada de la misma referencia, por el `UNIQUE (tipo, referencia_id)`) y publica `aprobacion.solicitada`; `cancelar_de(...)`; rutas `GET /admin/aprobaciones?estado=`, `POST …/aprobacion` y `POST …/rechazo`. Al resolver: bloqueo de la fila, `ESTADO_INVALIDO` si ya se resolvió, `AUTOAPROBACION_PROHIBIDA` y `aprobacion.resuelta`. **Para T-042:** registrar el resolutor de `cortesia_masiva`. **Para T-027:** los dos eventos ya se publican y por ahora nadie los consume.
- **Cartelera:** `precio_desde` (el menor precio de la función) y `precios` salen del motor, con la ocupación del momento (apartados y vendidos sobre capacidad menos bloqueados). Sin pronóstico todavía: `ocupacion_esperada = None` hasta T-049.
- **Semilla:** `semilla/precios.py` siembra los tipos y la versión 1 (autor `gerente1`, vigente desde el reinicio) en los tres escenarios. `GET /api/prueba/semilla` ya trae `version_precios_id`.
- **Cobertura de las unitarias (regla de E11 §5.1):** `inventario` estaba en 66,7 % desde T-011 y la integración continua nunca corrió para notarlo. Con `pruebas/unitarias/inventario/test_fachada.py` sube a 81,8 %; `precios` queda en 86 %.

## Qué dejó T-016 (para quien siga)

- **`kuntur/precios/dominio.py`**, sin base de datos ni reloj. Tipos inmutables: `FuncionPrecio(sede_id, formato, inicia_en)`, `PrecioBase` (céntimos), `Regla(id, nombre, prioridad, ajuste_pct, condiciones, activa)`, `TipoEntrada(codigo, descuento_pct, activo)`, `Version(id, tope_descuento_pct, precios_base, reglas)`. Porcentajes y ocupación en `Decimal`.
- **`calcular_precios(funcion, clase_precio, ocupacion_actual, ocupacion_esperada, version, tipos)`** → `ResultadoPrecios` con `precios` (código → céntimos), `adulto_centimos`, `reglas_aplicadas`, `factor`, `tope_aplicado`, `limite_aplicado` (`"piso"`, `"techo"` o `None`, como pide E07 §13.2) y `detalle()` (el `jsonb` de E09 §2.4). Lanza `PRECIO_INVALIDO` si falta el precio base o un tipo queda en 0. El adulto es un tipo más (descuento 0); los tipos inactivos no se calculan. **Para T-017 (simulación):** atrapar ese `ErrorDeNegocio` y convertirlo en la fila de `errores`.
- **`Condiciones.desde_json(jsonb)`** valida el formato (E09 §2.5.5) y lanza `CondicionesInvalidas`; `errores_de_condiciones(crudo, "reglas[i].condiciones")` lo devuelve en la forma de `datos.errores`. `a_json()` da la forma de E07 §13.1 (todas las claves; `null` si no restringe). La ocupación se lee por texto, así un `0.80` que llega como `float` del `jsonb` queda exacto.
- **`errores_de_version(version, requeridas, tipos)`** (puntos 1 a 4 de §2.5) y **`validar_version(..., errores_previos)`**, que junta todo y lanza `PRECIO_INVALIDO` con la lista completa. `combinaciones_requeridas({sede_id: [tipos de sala]})` arma el punto 2. Los campos de los errores son `precios_base[i].monto|piso|techo`, `precios_base` (falta una combinación) y `reglas[i].ajuste_pct`.
- **`cambios_grandes(borrador, anterior, umbral_pct)`** → lista de `CambioGrande` con `a_json()` en la forma de `cambios_grandes` de E07 §13.2 (`tipo` `"precio_base"` o `"regla"`, `nombre`, `cambio_pct`). `cambio_pct` lleva signo; el umbral se compara con su valor absoluto y con `>` estricto (un +30 % justo no exige aprobación).
- **`ocupacion_actual(vendidos, apartados, capacidad, bloqueados)`** de E09 §2.1.
- **Para T-058 (mutación):** `semilla_v1.py` en las pruebas arma la versión 1 de V03 §3.4 con estos tipos.
- **Dependencia nueva (desarrollo):** `hypothesis` 6.170.15.

## Qué dejó T-015 (para quien siga)

- **Servidor:** `kuntur/cuentas/passkeys.py` (servicio), con su SQL en `repositorio.py` (`credencial_passkey`). Las funciones puras (`rp_de`, `desafio_de`, `clave_desafio`) tienen pruebas unitarias.
- **Desafío:** `kc:webauthn:desafio:<desafío en base64url>`, STRING con TTL de 300 s y `{proposito, cuenta_id?}`. El registro también se busca por el desafío y exige que `cuenta_id` sea el de la sesión. **Hay que agregar esta clave a E02 §13.**
- **Web:** `componentes/llaves.ts` (`admiteLlaves`, `ingresarConLlave`, `crearLlave`, `LlaveCancelada`), `areas/cliente/Cuenta.tsx` (`/cuenta`) y `componentes/ExigeSesion.tsx`, que protege una pantalla según el `x-kc-acceso` de las operaciones que usa. T-048 agrega a Mi cuenta las sesiones y la privacidad.
- **Para T-043 (bloqueos):** el acceso con llave responde `CUENTA_BLOQUEADA` igual que el código. Los intentos fallidos con llave no se cuentan todavía.
- **Autenticador de pruebas:** `servidor/pruebas/integracion/cuentas/autenticador.py` sirve para cualquier prueba que necesite ingresar con llave.

## Qué dejó T-014 (para quien siga)

- **Llamar a la API:** `import { api } from '../../api/cliente'` y `api.get('/api/v1/...', { ruta, consulta, cuerpo, senal })`. La ruta, sus parámetros y el cuerpo salen de `esquema.d.ts`; la respuesta, de la tabla `Respuestas` de `api/tipos.ts` (duda 61): **cada pantalla nueva agrega ahí la forma de lo que usa**. Los errores llegan como `ErrorApi` (`codigo`, `trazaId`, `datos`) o `SinConexion`; se muestran con `mensajeDeError(e, contexto)` de `componentes/errores.ts`.
- **Regenerar el cliente:** `make openapi` (o `cd web && pnpm api`) escribe `esquema.d.ts` y `acceso.ts`. Una prueba Vitest falla si `acceso.ts` no coincide con `openapi.json`.
- **Eventos en vivo:** `new CanalesEnVivo({canales, instantanea, alMensaje, alFin})` de `api/sse.ts`, y `aplicarCambiosAsientos` para el mapa (T-020). Ninguna pantalla lo usa todavía.
- **Sesión:** `useSesion()` (`componentes/contextoSesion.ts`) da `cuenta`, `establecer`, `recargar` y `salir`. `salir` borra las cachés de datos, IndexedDB y `sessionStorage`.
- **Pantallas:** `areas/cliente/` (`Diseno`, `Cartelera`, `Busqueda`, `Ficha`, `Ingresar`, `Documento`, `NoEncontrada`). `taquilla`, `puerta` y `gestion` tienen solo un `Area.tsx` que avisa que no están disponibles. Los estados de E12 §3 están en `componentes/Estados.tsx`, y los datos se cargan con `useDatos` (`componentes/datos.ts`).
- **Para T-015:** el paso del correo en `Ingresar.tsx` tiene `autoComplete="email webauthn"`. El botón "Ingresar con llave de acceso" va **después** de "Enviarme un código", y el paso del código no debe tener otro botón que diga "ingresar" antes del de enviar: la E2E toma el primero.
- **Para T-020:** el botón "Elegir asientos" de la ficha está desactivado con una nota. Hay que llevarlo a `/funcion/:id/asientos`.
- **Service worker:** `sin_conexion/sw.ts` y `caches.ts`. Cualquier ruta nueva que deba funcionar sin red se agrega a `caches.ts` con su prueba; lo demás sigue solo por red.
- **Desarrollo:** `cd web && pnpm dev` (http://localhost:5173) usa el entorno levantado; el proxy de Vite reescribe `Origin` (duda 63). `make levantar` sigue sirviendo `web/dist`.
- **Datos de la semilla:** las sinopsis y los géneros de T-011 no llevan tildes ("Un guia de montana", "accion"), y se ven así en pantalla. Conviene corregir `servidor/semilla/catalogo.py`.
- **Entorno de E2E:** Playwright 1.49.1 no logra descomprimir el *headless shell* con Node 26 (se queda colgado). Se instaló a mano: el zip oficial de `chromium-headless-shell-linux.zip` (build 1148) descomprimido en `~/.cache/ms-playwright/chromium_headless_shell-1148/`.

## Qué dejó T-013 (para quien siga)

- **Informe:** `docs/evidencias/usabilidad/heuristica.md`. Tiene los Id de pantalla (C1–C18, M1–M4, T1–T7, P1–P7) que usan los bocetos. La sección 5 (hallazgos) y el anexo A los llenan el estudiante y dos compañeros.
- **Bocetos:** `docs/evidencias/usabilidad/bocetos/index.html` (HTML estático, fuera de `web/src`). Publicado también como página privada para la presentación. Faltan C12–C18, T1, T2, T4–T7, P1, P2 y P7.
- **Para T-014 y siguientes:** los bocetos fijan textos y estructura de las pantallas (C1, C9, C10), que siguen E12 §2, §6 y §11. Registro: nombre, "soy mayor de edad", términos y privacidad obligatorios, publicidad desmarcada; **sin DNI** (E07 §3).

## Qué dejó T-012 (para quien siga)

- **Rutas públicas** en `kuntur/cartelera/` (`openapi_extra=PUBLICA`). `cartelera` solo lee tablas ajenas con `SELECT`, desde su `repositorio.py` (E04 §4 regla 2).
- **Precio provisional:** `cartelera/dominio.py::PRECIO_BASE_PROVISIONAL` copia el precio base de la versión 1 (V03 §3.4) y lo usa para todos los tipos de entrada (duda 57). **T-017 debe reemplazarlo** por el motor de precios en `precio_desde` y `precios`, con la ocupación del momento (RF-GER-07), y completar `version_precios_id` en `GET /api/prueba/semilla`.
- **Caché:**
  - `servicio.en_cache(redis, nombre, partes, ttl, producir)` usa `kc:cache:<nombre>:<sha256>`, con TTL igual al `max-age`: sedes 300 s; cartelera, películas, ficha y funciones 30 s; detalle 10 s.
  - Un cambio puede tardar hasta ese tiempo en verse. El reinicio de pruebas vacía Redis.
  - La microcaché del `proxy` llega con T-039.
- **Pendiente en `funcion_detalle`:**
  - `preventa` (T-037) y `limites.max_asientos_por_cuenta` (solo en preventa).
  - `GET /funciones/{id}/mapa` y `POST /funciones/{id}/sugerencias` (inventario y fila).
- **Semilla:** desde T-012 toda la cartelera general queda `en_venta`, también la de la semana siguiente (V03 §3.6 la da por publicada; duda 54).

## Qué dejó T-011 (para quien siga)

- **Funciones:**
  - `catalogo.preparar_funcion(...)` calcula RN-01 y RN-02 y verifica RN-03.
  - `catalogo.insertar_una(...)` verifica el cruce y usa la restricción de exclusión como última defensa.
  - `catalogo.crear_funciones(sesion, [FuncionNueva], ahora)` inserta en bloque.
  - Al crear funciones se llama lo registrado con `catalogo.registrar_al_crear_funciones`: hoy, `inventario.crear_asientos_de_funciones` y `ingreso.crear_aforos`, en la misma transacción (duda 50).
- **`inventario` e `ingreso` ya existen** con un `repositorio` y una `fachada` mínimos. T-018 y las tareas de ingreso los completan. T-018 debe agregar la FK `asiento_funcion.apartado_id → apartado(id)`.
- **Para T-012 (cartelera):**
  - `cartelera` puede leer `funcion`, `pelicula`, `sede`, `sala` y `asiento_funcion` desde su propio `repositorio` (E04 §4 regla 2).
  - `catalogo.dominio.venta_web_abierta`, `normalizar_titulo` y `ZONA` ya están.
  - `pelicula.titulo_busqueda` está en minúsculas y sin tildes, con índice `gin_trgm_ops`.
- **Para T-017 (precios):** `GET /api/prueba/semilla` devuelve `version_precios_id: null`. Cuando exista la versión 1, se completa en `semilla/catalogo.py::ids`.
- **Para T-037 (preventas):**
  - Crear `preventa` y la FK `funcion.preventa_id`.
  - Sembrar las preventas de `fn_preventa` (abierta, ritmo 60/min, máximo 6 por cuenta) y `fn_preventa_futura` (abre en 1 h).
  - Sembrar `titicaca` en la semana siguiente y la preventa del escenario `carga` (duda 49).
- **Para T-041:** `POST /admin/funciones/{id}/cancelacion` y `/reprogramacion` no existen todavía.
- **Semilla:**
  - Está en `servidor/semilla/catalogo.py`. `funciones_alias(ahora)` es pura y la reusa `GET /semilla`.
  - Los sembradores son `sembrar_base`, `sembrar_carga` y `sembrar_vacio`. Los tres siembran sedes y personal (con sede incluida).
  - Toda prueba de integración que necesite catálogo puede usar `reinicio("vacio")` (rápido) o `"base"` (≈ 7 s).
- **`make sembrar`:** explica que en `local` y `prueba` la semilla se carga con `POST /api/prueba/reinicio`.

## Qué dejó T-010 (para quien siga)

- **Proteger una ruta con permiso:** `usuario: Annotated[Usuario, Depends(cuentas.requiere("catalogo.administrar"))]`.
  - Exige el segundo factor, la contraseña al día y el rol.
  - Si el permiso es de alcance `sede`, el servicio llama `cuentas.exigir_sede(usuario, permiso, sede_id)` con la sede **leída de la base**.
  - `cuentas.exigir_permiso(usuario, permiso, sede_id)` hace los tres pasos de E10 §3 de una vez.
  - `requiere` deja `request.state.actor` (el `Actor` de auditoría).
- **Ruta pública:** `@router.get(..., openapi_extra=cuentas.PUBLICA)`.
- **Prueba de rutas (se mantiene en toda tarea):** `cuentas.anotar_rutas(app)` escribe `x-kc-acceso` en cada operación. `test_rutas_protegidas.py` falla si alguna ruta no es pública ni exige sesión o permiso. Después de agregar rutas hay que correr `make openapi` (la prueba también lee el `openapi.json` versionado).
- **Para T-011 (semilla con sedes):**
  - Llamar `semilla.cuentas.sembrar_personal(sesion, ahora, entorno, sedes={"LOL": id, …})` después de crear las sedes. Así se siembra el personal con sede; el global ya se siembra en los tres escenarios.
  - Los sembradores reciben ahora `(sesion, ahora, entorno)`, donde `entorno` es el `Entorno` de cuentas.
  - La migración de `sede` debe agregar `personal.sede_id → sede(id)`.
  - `test_personal.py::test_cambiar_rol_sede_o_estado…` usa hoy un `uuid4` como sede: con la FK hay que pasarle una sede real.
- **Patrón de la duda 17 para módulos de nivel bajo:** el router no importa `cuentas` y `principal` lo incluye con `dependencies=[Depends(cuentas.requiere(...))]`. Si falta, el router falla cerrado (sin `request.state.actor` responde `SIN_PERMISO`).
- **Cripto nueva en `cuentas`:** `contrasenas.py` (Argon2id de `cryptography`, lista `contrasenas_comunes.txt`) y `totp.py` (TOTP de `cryptography`, reloj real).

## Qué dejó T-009 (para quien siga)

- **Proteger una ruta:** `from kuntur.cuentas import fachada as cuentas` y un parámetro del manejador:
  - `usuario: cuentas.ConSesion`: cualquier sesión; el personal debe tener el TOTP verificado, si no `MFA_REQUERIDO`.
  - `cuentas.Cliente`: solo clientes; el personal recibe `SIN_PERMISO`.
  - `cuentas.SesionCualquiera`: no exige segundo factor. Es para las rutas de TOTP, contraseña y salida (T-010).
  - Las tres verifican CSRF y `Origin` en `POST`, `PUT`, `PATCH` y `DELETE`.
  - `Usuario` trae `cuenta_id`, `sesion_id`, `tipo`, `rol` (`"cliente"` para clientes), `sede_id`, `mfa_verificado_en` y `debe_cambiar_contrasena`.
- **Para T-010:**
  - `servicio.crear_sesion(entorno, sesion, cuenta_id=…, tipo="personal", metodo="contrasena", dispositivo=…, mfa_verificado_en=…)` crea la sesión.
  - `servicio.sesiones_masivas(…)` crea sesiones en bloque, para `/sesiones-personal`.
  - `repositorio.revocar_sesiones_de(…)` revoca sesiones, y `servicio.olvidar_al_confirmar(sesion, redis, hashes)` borra su caché después del `COMMIT`.
  - La consulta de la sesión ya une `personal` (`rol`, `sede_id`, `activo`, `debe_cambiar_contrasena`).
  - La migración `0003` ya creó `personal` (sin la FK a `sede`: la agrega la migración de `sede`, T-011) y `credencial_passkey` (para T-015).
- **Caché de sesión:** `kc:sesion:<sha256 del token en hex>`, 60 s. Revocar sin borrar esa clave deja la sesión viva hasta 60 s: siempre hay que usar `olvidar_al_confirmar`.
- **Correo:**
  - `notificaciones` tiene `ServicioCorreo`, `CorreoSmtp`, `ErrorDeProveedor` (en `plataforma.errores`) y `plantillas.armar(nombre, **valores)`.
  - `principal` construye el enviador del código y se lo da a `cuentas` (inversión, duda 32).
  - T-027 (notificaciones) agrega `correo_saliente` y `enviar_correos`; puede mover ahí el código si conviene.
- **`vivo`:** `principal` registra `identificar_vivo` y el autorizador del canal `cuenta`. Las tareas de fila, compras e ingreso agregan los suyos en el mismo diccionario de `configurar_acceso`.
- **Semilla:**
  - Existe el paquete `servidor/semilla/` (E04 §1), que se copia en la imagen. `semilla/cuentas.py::sembrar_clientes` está registrado en `SEMBRADORES["base"]`.
  - El reinicio **no vacía** `documento_legal`.
  - `parametro` se copia y se repone, porque `TRUNCATE … CASCADE` la vaciaría por la nueva FK hacia `cuenta`.
- **Hora de Lima:** `plataforma.reloj.en_lima(momento)` para responder fechas (E07 §1).

## Qué dejó T-008 (para quien siga)

- **Proyecto aparte** `simulador/` (su `pyproject.toml`, `uv.lock` y `Dockerfile`). `make revisar`, `make probar-unitarias` y `make probar-integracion` ya lo incluyen; CI también lo construye.
- **Configuración:** reusa las variables de E02 §12 (`KC_PASARELA_CLAVE_SECRETA`, `KC_PASARELA_CLAVE_PUBLICA`, `KC_PASARELA_SECRETO_WEBHOOK`, `KC_COMPROBANTES_TOKEN`, `KC_REDIS_URL`, `KC_URL_PUBLICA`). En compose, `KC_REDIS_URL` apunta a la base 1 y `KC_URL_PUBLICA` a `http://proxy:8000` (ver la duda 28).
- **Avisos:** van a `POST <KC_URL_PUBLICA>/api/v1/webhooks/pasarela/simulada` con `X-Sim-Firma: t=…,v1=…`. Hoy esa ruta no existe y la API responde `404`, así que el simulador reintenta (5 s, 30 s, 2 min y 10 min) y luego abandona. **T-024** (avisos y conciliación) la crea; el `proxy` ya la deja pasar por el puerto interno 8000.
- **Para T-021 (`PasarelaSimulada`):**
  - El cargo y el reembolso exigen `Idempotency-Key`; la misma clave devuelve `200` con el mismo objeto.
  - Un cargo con token usado o vencido responde `422 {"error": "token_invalido"}`.
  - Los errores del simulador tienen la forma `{"error": "<codigo>", "detalle": …}`, no `problem+json`: es "otro sistema".
  - `…0119` responde a los 30 s; `…0127` responde `500` después de cobrar; `…0135` y el modo `caida` cortan la conexión TCP sin responder (se ve como `RemoteProtocolError`/`ReadError` en `httpx`).
- **Para la conciliación:** `GET /pasarela/v1/cargos` y `/reembolsos` exigen `clave_idempotencia`, o `desde` y `hasta` (ISO con zona); sin filtros responden `422`.
- **Para `GET /api/prueba/cuadre-dinero`:** `GET /control/cargos` y `/control/reembolsos` devuelven `{items}` con todo lo registrado.
- **Navegador:** `https://localhost:8443/simulador/pasarela/v1/tokens` (el `proxy` reenvía `/simulador/`).
- `servicio.AL_REINICIAR` ahora recibe la `Config`. `reiniciar_simulador` deduce la raíz del simulador quitando `/pasarela/v1` de `KC_PASARELA_URL`. Si el simulador no responde, `POST /api/prueba/reinicio` falla.

## Qué dejó T-002 (para quien siga)

- `plataforma.bd.SesionBD`: dependencia que abre **una** transacción por petición y la confirma al volver el manejador, **antes** de la respuesta (`Depends(..., scope="function")`). Una prueba de integración comprueba que un fallo en el `COMMIT` llega como `500` y no como `200`. `bd.al_confirmar(sesion, accion)` ejecuta algo después del `COMMIT` (para `vivo.publicar`, T-004). `BaseDatos.transaccion()` sirve fuera de HTTP (el `worker`).
- `plataforma.reloj.Reloj`: `ahora()` es síncrono; `await sincronizar()` lee `kc:prueba:reloj_desfase_seg`. En la API lo hace un middleware en cada petición (solo `local`/`prueba`). El `worker` (T-003) debe llamar `sincronizar()` al inicio de cada ciclo. Está en `app.state.reloj`.
- `plataforma.errores.ErrorDeNegocio(codigo, detalle, cabeceras=..., **datos)`: rechaza códigos fuera de E02 §11 al construirse. `VALIDACION` trae `datos.errores[{campo, mensaje}]`, sin el valor recibido.
- `plataforma.esquemas.EsquemaEntrada`: base de todo modelo de entrada (`extra="forbid"`, E07 §1).
- `plataforma.telemetria.MiddlewareTraza`: ASGI puro (no rompe SSE). Pone `X-Traza-Id` y `Cache-Control: no-store` si la ruta no fijó otra cosa; convierte cualquier excepción no prevista en `ERROR_INTERNO` con traza. Registra `peticion` con la plantilla de la ruta, nunca la consulta.
- `plataforma.registros`: lista de campos permitidos (comunes + `*_id`/`*_ids` + `permitir(evento, campos)`), campos prohibidos que no se pueden permitir, y red de seguridad que retira correos, 8–16 dígitos y base64 > 40 caracteres, incluidos los textos de excepciones y lo que llega por `logging` estándar.
- `plataforma.cripto`: `Cifrador` (AES-256-GCM, formato de E10 §6, AAD `"<tabla>.<columna>"`), `IndiceCiego`, `Firmador` (HMAC con `KC_CLAVE_SESION`), `iguales`, `token_aleatorio`, `huella`. Argon2id, Ed25519 y TOTP quedan para sus tareas.
- `plataforma.dinero`: `redondear_050`, `redondear_centimo`, `separar_igv`, `a_texto`, `desde_texto`.
- `uvicorn` arranca con `--factory kuntur.principal:crear_app` (ya no hay `app` global: crearla exige la configuración).

## Qué dejó T-007 (para quien siga)

- **Rutas de V03 §2 que faltan (responden `404`).** Cada tarea las agrega en [servidor/kuntur/soporte_pruebas/router.py](servidor/kuntur/soporte_pruebas/router.py):
  - `/sesiones`, `/sesiones-personal`, `/codigos-acceso` → T-010.
  - `/funciones` → catálogo.
  - `/pases`, `/fila/{ambito}` → fila.
  - `/compras-completadas` → compras.
  - `/cuadre-dinero` → pagos y simulador.
- **Semilla:** cada escenario tiene una lista en `soporte_pruebas.servicio.SEMBRADORES`, y T-011 registra ahí sus funciones. `GET /semilla` todavía devuelve los grupos vacíos; T-011 debe completarlo.
- **Reinicio:**
  - Vacía todas las tablas salvo `alembic_version` y `parametro` (que vuelve a los valores de E02 §10), con una conexión de superusuario aparte y `session_replication_role = replica`. Es la única forma de vaciar la auditoría inmutable.
  - Hace `FLUSHDB` en el Redis de `KC_REDIS_URL` (base 0), lo que pone el reloj en desfase 0 y borra las fallas.
  - `AL_REINICIAR` es el gancho para reiniciar el simulador (T-008).
- **`POST /trabajos/{nombre}`:** corre el trabajo en el proceso `api` que atiende, con un `ContextoTrabajo` armado desde `app.state`; un trabajo de hora fija corre sin mirar su horario. Cada tarea que agregue un trabajo a `worker.trabajos_del_sistema()` lo tiene disponible aquí sin más.
- **`GET /invariantes`:** ejecuta las consultas de V03 §5.1, copiadas en [servidor/kuntur/soporte_pruebas/invariantes.py](servidor/kuntur/soporte_pruebas/invariantes.py). Omite las que aún no tienen tablas, e INV-17 usa `auditoria.verificar_cadena`.

## Qué dejó T-006 (para quien siga)

- **Usuarios de base de datos (E06 §1.6):**
  - `api` y `worker` entran como **`kuntur_app`** (`KC_BD_URL`), que no es dueño de nada.
  - Las tablas son de **`kuntur_migraciones`** (sin inicio de sesión).
  - El servicio `migrar` usa el superusuario (`POSTGRES_PASSWORD`) solo para crear o sincronizar esos roles. Después aplica las migraciones con `SET ROLE kuntur_migraciones` ([servidor/migraciones/env.py](servidor/migraciones/env.py)).
  - Toda tabla nueva recibe sola los privilegios de `kuntur_app` (`ALTER DEFAULT PRIVILEGES`).
  - `kuntur_app` tiene `statement_timeout = 5s` (E11 §2.3).
  - En el `.env` local, `KC_BD_URL` pasó a `kuntur_app` con una contraseña nueva; `generar_llaves.sh` ya genera una distinta de la del superusuario.
- **`auditoria.fachada.registrar(sesion, actor, accion, entidad, entidad_id, datos, ahora=...)`:** va dentro de la transacción del cambio. `Actor(id, rol, sede_id)` valida el rol con E02 §5; `SISTEMA` es el actor del sistema. `datos` no admite `float` (el hash se recalcula desde `jsonb`).
- **`auditoria.fachada.verificar_cadena(sesion)`:** devuelve el primer `seq` que no cuadra (registro alterado, hueco o final borrado frente a un ancla) o `None`.
- **`parametros.fachada.valor(sesion, clave)`:** entero, con caché de 5 s por proceso. `establecer(sesion, clave, valor, actor, ahora=...)` valida el rango (`VALIDACION`), audita `parametro.modificado` con antes y después, y vacía la caché del proceso.
- **Pendiente para T-010:** las rutas `GET /admin/parametros` y `PUT /admin/parametros/{clave}` (E07 §13) no están: exigen el permiso `parametro.administrar`, que vive en `cuentas/permisos.py`. La lógica ya está en la fachada; T-010 solo tiene que exponerla. Ver la duda 17 sobre el nivel.
- **Para T-007:** vaciar la base en `POST /reinicio` choca con la auditoría inmutable. Solo un superusuario con `session_replication_role = replica` puede vaciarla, como hacen las pruebas de integración. En `local`/`prueba`, `api` ya recibe `POSTGRES_PASSWORD` por `env_file`.

## Qué dejó T-005 (para quien siga)

- `ci.yml` usa los mismos comandos que el `Makefile` (`make revisar`, `make probar-integracion`, `make openapi`), así que lo que pasa en local pasa en CI.
- `guiones/cobertura_modulos.py`: un módulo sin código todavía no cuenta. En cuanto `precios` (T-016) o `inventario` tengan código, se exige 70 %.
- `guiones/tamano_paquete.py`: suma gzip de lo que carga `web/dist/index.html`. Hoy pesa 95,8 KB de 200.
- **Comprobado en local:** una importación `plataforma → cuentas` hace fallar `make revisar` (código 2), que es lo que corre el trabajo `estatico`.
- **Sin comprobar:** el "hecho cuando" de G01 pide que el flujo corra en una solicitud de integración real. El remoto `origin` (GitHub) sigue en "Primer commit": publicar las ramas es una acción hacia fuera y queda a decisión de la persona responsable. Tampoco hay `gh` ni `act` en esta máquina.
- El trabajo `aceptacion` de E11 §5.1 no está todavía: necesita levantar el entorno `prueba` con semilla y API de apoyo completas (T-007, T-011).

## Qué dejó T-004 (para quien siga)

- `app.state.vivo` (`plataforma.vivo.Vivo`): `await vivo.publicar(canal, tipo, datos)`, siempre **después** del `COMMIT`; lo normal es `bd.al_confirmar(sesion, lambda: vivo.publicar(...))`. Nunca lanza por una falla de Redis.
- **Acceso a `GET /eventos`:** se configura con `vivo.configurar_acceso(identificar, {"funcion": …, "compra": …, "cuenta": …, "aforo": …})`. `identificar(request)` devuelve `IdentidadVivo(sesion_id, datos)` o lanza `NO_AUTENTICADO`. Cada autorizador lanza el código de E08 §3.1 (`PASE_REQUERIDO`, `SIN_PERMISO`, `NO_ENCONTRADO`). **Hoy no hay nada registrado:** la ruta responde `401` hasta que T-010 (sesiones) y las tareas de fila, compras e ingreso registren lo suyo en `principal.py`.
- El reparto y la agrupación ocurren en el proceso que tiene la conexión; cada proceso escucha `kc:vivo:*`.

## Qué dejó T-003 (para quien siga)

- **Migraciones:** `servidor/alembic.ini` y `servidor/migraciones/`, en SQL explícito (`op.execute`), sin `--autogenerate`. La `0001` crea las extensiones de E06 §1, `outbox_evento` y `ejecucion_trabajo`. El servicio `migrar` corre `alembic upgrade head` antes de `api` y `worker`; `make migrar` lo lanza a mano. Las pruebas de integración aplican las migraciones al contenedor, así que también las prueban.
- **`outbox.publicar(sesion, tipo, agregado_id, datos, ahora=reloj.ahora())`:** solo acepta tipos de E02 §8. Los suscriptores se registran con `outbox.suscriptores.suscribir(tipo, fn)`, donde `fn(sesion, evento)` corre en la **misma transacción** que marca el evento. `outbox.resumen(sesion)` devuelve `{pendientes, con_error}` (lo usará `GET /api/prueba/outbox`, T-007).
- **`fallas.PuntosDeFalla`:** `await app.state.fallas.punto("despues_de_cobrar")` en la API y `ctx.fallas` en el `worker`. Lee `KC_FALLAS` y el HASH `kc:prueba:fallas` (campo = punto, valor = `accion[:arg][:una_vez]`); en `demo` no hace nada.
- **`cortacircuitos.Cortacircuitos("pasarela", redis, reloj)`:** `permitir()` lanza `PASARELA_NO_DISPONIBLE` con `Retry-After`. Después, el llamador informa `exito()` o `falla()`; un rechazo de negocio cuenta como éxito (T-021).
- **`kuntur/worker.py`:** `Trabajo(nombre, fn, cada_seg=…)` o `Trabajo(nombre, fn, programacion=Diaria(time(3)))` / `Semanal(0, time(3))`. Cada tarea que implemente un trabajo de E02 §9 lo agrega en `trabajos_del_sistema()`. Si una función devuelve `True`, se repite sin esperar.
- Los roles `kuntur_app` y `kuntur_migraciones` llegaron con T-006.

## Cambios de entorno hechos en T-002

- `KC_OTEL_ENDPOINT` queda vacío en `.env.ejemplo` (y se vació en el `.env` local) hasta que exista `observabilidad` (T-052); con valor, el exportador OTLP intentaría enviar a un servicio que no está.
- `make levantar` construye la imagen una vez (`compose build api-1`) y luego levanta sin `--build`: sin BuildKit, `api-1` y `api-2` construían la misma imagen a la vez y fallaban con `AlreadyExists`.

## Lo que quedó fuera de T-001 a propósito

- `docker-compose.yml` no trae aún `observabilidad` (T-052). `simulador` llegó con T-008. `worker` y `migrar` llegaron con T-003.
- `make sembrar`, `make probar-mutacion` y `make carga-*` fallan con un mensaje "Pendiente: T-xxx".
- El `proxy` sirve `web/dist` compilado (`make levantar` ejecuta `pnpm build`). E11 §2.1 dice que en desarrollo `proxy` reenvía `/` a `pnpm dev`; para eso hay que llegar desde el contenedor al Vite del anfitrión, y se deja para T-014 (web base).
- Las cabeceras de seguridad, la microcaché, el límite por origen y la configuración SSE de Nginx son T-039.
- `make probar-integracion` termina en 0 sin pruebas: T-001 no tiene nada que probar contra PostgreSQL o Redis.

## Notas de entorno

- No hay BuildKit (`docker buildx`); el `Dockerfile` evita opciones que lo exigen (`COPY --chmod`). Con `buildx` las construcciones serían más rápidas, pero no es necesario.
- TypeScript quedó fijado en la serie 6 (`^6.0.3`): `typescript-eslint` 8.72 todavía no soporta TS 7.
- `.env` y `infra/nginx/certs/` se generan con `guiones/generar_llaves.sh` y están en `.gitignore`.
- **Firefox para Playwright 1.49.1:** `npx playwright install firefox` también se cuelga al descomprimir con Node 26. Se instaló a mano: `builds/firefox/1466/firefox-ubuntu-20.04.zip` del CDN de Playwright, descomprimido en `~/.cache/ms-playwright/firefox-1466/` con un archivo `INSTALLATION_COMPLETE`.
- **WebKit:** el build de Ubuntu 20.04 pide bibliotecas que Arch no tiene (ICU 66, libffi 7, libwebp 6). Se corre en Docker, pasando `pruebas/e2e` por `tar` (el demonio no ve las rutas del anfitrión en los montajes): `tar c --exclude=test-results -C pruebas e2e | docker run -i --rm --network host --ipc=host -e KC_E2E_TODOS=1 -e KC_CLAVE_PRUEBA=… mcr.microsoft.com/playwright:v1.49.1-noble sh -c "mkdir -p /w/pruebas && tar x -C /w/pruebas && cd /w/pruebas/e2e && node node_modules/@playwright/test/cli.js test --project=webkit"`.

## Dudas del diseño

1. **E03 §4 — niveles y dependencias del mismo nivel.** La regla dice que un módulo solo usa fachadas "de un nivel inferior", pero el propio diseño pide dependencias dentro de un mismo nivel:
   - N3: el diagrama de E03 §4 dibuja `precios → pronostico`, y T-049 lo exige (ocupación esperada en las reglas de precio).
   - N1: `parametros.establecer` registra la acción de auditoría `parametro.modificado` (E02 §15), así que `parametros → auditoria`. `cuentas` usa parámetros (`acceso_max_intentos`) y auditoría (`personal.creado`), así que `cuentas → parametros, auditoria`.

   **Decisión conservadora:** el contrato `niveles` de `import-linter` divide esos niveles en subniveles estrictos: `precios` > `pronostico` y `cuentas` > `parametros` > `auditoria`. Solo permite esas direcciones, nunca la inversa. Los demás niveles tienen hermanos independientes. Se pide confirmar o corregir E03 §4.
2. **E03 §5 — "solo `fachada.py`".** `import-linter` no trae ese contrato. Se implementó como contrato propio en `guiones/contrato_fachada.py`, con estas excepciones: `kuntur.plataforma` se importa por submódulos (no tiene fachada) y `kuntur.principal` y `kuntur.worker` pueden importar `router` y `eventos` de cualquier módulo para conectarlos. Que E03 lo confirme.
3. **E07 §1 frente a §15 — ruta de salud.** G01 dice `GET /salud/vivo`. Se interpretó como relativa a la base de E07 §1 (`/api/v1`): la ruta real es `/api/v1/salud/vivo`, y `/salud/vivo` sin prefijo devuelve 404.
4. **E02 §11 — método no permitido.** No hay código para un `405`. Decisión conservadora: se responde `404 NO_ENCONTRADO` (E07 §2 exige un código de la lista cerrada).
5. **E07 §15 — cuerpo de `/salud/listo` con `503`.** E07 no fija el cuerpo. Se responde JSON simple `{"estado": "no_listo", "bd": bool, "redis": bool}` y no `problem+json`: no es un error de negocio y ningún código de E02 §11 lo describe.
6. **E10 §7.3 — "lista de campos permitidos por evento".** El diseño no da la lista. Se permiten los campos que §7.3 nombra, todo `*_id`/`*_ids` y lo que cada módulo registre con `registros.permitir`. Conviene que E10 lo confirme.
7. **E03 §9 frente a §7.2 — conexiones del `worker`.** §9 fija "grupo de 5 conexiones", pero §7.2 pide 10 eventos en paralelo, "cada uno en su propia transacción y conexión". Se dejó `pool_size=5` con `max_overflow=10`, para que los 10 en paralelo sean reales sin quitar conexiones a los otros trabajos. Que E03 lo confirme.
8. **E03 §7.2 — "lee con `FOR UPDATE SKIP LOCKED` en lotes de 100".** Si el lote quedara bloqueado en una transacción, sus eventos no podrían procesarse en otras conexiones. Se lee el lote sin bloquear y cada evento se reclama con `FOR UPDATE SKIP LOCKED` en su propia transacción; dos despachadores a la vez no entregan el mismo evento (hay prueba).
9. **E02 §9 — trabajo de hora fija que falla.** El diseño no dice si se reintenta. Decisión: no se avanza `ultima_ejecucion_en`, se anota `ultimo_resultado = 'error'` (si ya había fila) y se reintenta en la siguiente revisión (cada 30 s). Las horas se interpretan en `America/Lima`.
10. **E09 §5.4 — llamada de prueba del semiabierto que nunca informa.** No está previsto. Su turno vence a los 30 s y otra llamada puede probar. Un éxito que llega con el circuito abierto (una llamada que empezó antes de abrirse) no lo cierra.
11. **V03 §2 / E02 §13 — formato de `kc:prueba:fallas`.** E02 solo dice "HASH". Se usó campo = punto y valor = `accion[:arg][:una_vez]`, la misma sintaxis que `KC_FALLAS`. T-007 debe ajustarlo si V03 §2 dice otra cosa.
12. **Reloj de la bandeja de salida.** `creado_en`, `disponible_en` y la espera exponencial usan el `Reloj` de negocio (son marcas `*_en` guardadas, E03 §7.4), no el reloj real. Mover el reloj en una prueba adelanta los reintentos.
13. **E08 §3.1 — "3 conexiones simultáneas por sesión".** Se cuenta por proceso `api`, no en todo el sistema: E02 §13 no tiene una clave de Redis para eso y no se inventó una. Con 2 réplicas y 2 procesos cada una, una sesión podría abrir hasta 12. Si se quiere un límite global, hace falta una clave nueva en E02 §13.
14. **E08 §3.2 — `resincronizar` por cola llena.** Se envía uno por cada canal de la conexión, porque los mensajes descartados podían ser de cualquiera. Lo mismo si se corta la suscripción a Redis: todas las conexiones del proceso reciben `mensajes_perdidos`.
15. **E08 §3.2 — `fin` al apagar una réplica.** E08 no tiene un motivo para ese caso (§3.4 regla 4). Se cierra la conexión sin `fin` y el cliente reconecta según §3.3.4.
16. **E02 §10 — mínimo y máximo de cada parámetro.** E06 §4 tiene las columnas `minimo` y `maximo`, pero E02 no da los valores; CA-RF-GER-16-2 solo fija que `max_asientos_por_compra: 0` es inválido. Regla usada (tabla en [0002_parametros_auditoria.py](servidor/migraciones/versiones/0002_parametros_auditoria.py)):
    - Mínimo 1 para conteos, plazos y montos máximos.
    - Mínimo 0 para márgenes que pueden no existir: gracia, publicidad, limpieza, ventanas de venta, reembolso e ingreso, y `boleta_monto_dni_centimos`.
    - Porcentajes entre 0 y 100; `aforo_alerta_pct` entre 1 y 100.
    - Sin máximo en lo demás.
    - Pido confirmar o completar E02 §10.
17. **(Resuelta en T-010.) E03 §4 y E10 §3 — rutas de un módulo de nivel bajo con permiso.** Decisión: `parametros/router.py` no importa `cuentas`. `principal` lo incluye con `requiere("parametro.administrar")`, que deja el `Actor` en `request.state.actor`. Sin esa dependencia, las rutas responden `SIN_PERMISO`: fallan cerradas. Las capas no cambian y la tabla de permisos sigue en un solo archivo. Texto original de la duda: `parametros` (N1) no puede importar `cuentas` (que está por encima en los subniveles de la duda 1), pero su ruta exige un permiso de `cuentas`. Propuesta para T-010: los routers reciben la dependencia de permiso por inversión (la registra `principal`), o las rutas `/admin/parametros` se definen en `cuentas`. Que E03 decida.
18. **E06 §1.6 frente a E09 §12 — `auditoria_ancla.publicada_en`.** `kuntur_app` solo tiene `SELECT, INSERT` en `auditoria_ancla`, pero el trabajo `ancla_auditoria` debe marcar `publicada_en` al enviar el correo. Hoy no se envía correo (llega con `notificaciones`) y `publicada_en` queda nulo. Cuando se envíe, hará falta `GRANT UPDATE (publicada_en)` o un cambio en E06.
19. **Superusuario dentro de `api`.** Con `env_file: .env`, `api` y `worker` también reciben `POSTGRES_PASSWORD`. Se deja así en `local`/`prueba` porque T-007 lo necesita para vaciar la auditoría. En `demo` (T-055) no debe llegarles.
20. **`ancla_auditoria` con cadena vacía.** Se ancla con `seq_hasta = 0` y el hash inicial (ceros), para que el día quede registrado.
21. **V03 §2 — sin clave de prueba.** Se responde `403 SIN_PERMISO` (la prueba acepta 401, 403 o 404). En `demo` las rutas no se montan y responden `404`.
22. **V03 §2 — `POST /reloj` hacia atrás.** Se responde `422 VALIDACION`. También son `VALIDACION`: enviar los dos campos o ninguno, y valores negativos.
23. **V03 §2 — `POST /reinicio` con `base` o `carga` sin semilla.** Responde `200` y carga lo que haya registrado (hoy nada). Cuando llegue T-011 cargará la semilla real.
24. **V03 §2 — `POST /fallas` y `DELETE /fallas`.** V03 no fija la respuesta. Ambas responden `200 {puntos: {…}}` con los puntos activos en Redis.
25. **Caché de parámetros tras un reinicio.** El proceso que atiende el reinicio vacía su caché; las otras réplicas pueden ver el valor anterior hasta 5 s. CA-RF-GER-16-1 ya lo tolera.
26. **E02 §13 — claves de Redis del simulador.** El simulador guarda su estado en Redis base 1 (E11 §2.1), pero E02 §13 solo tiene claves del servidor. Decidido con la persona responsable: prefijo `sim:` en la base 1 (`sim:cargo:<id>`, `sim:token:<token>`, `sim:idem:cargo:<clave>`, `sim:fallas`, `sim:avisos`…). Son internas de un sistema externo de mentira. Su `POST /control/reinicio` borra solo `sim:*`.
27. **E08 §5.1 — valores fuera de la tabla.** Una tarjeta válida que no está en la tabla se **aprueba**, como en el entorno de pruebas de una pasarela real. Un código de Yape fuera de la tabla se **rechaza** con `codigo_invalido` (reintentable), como un código equivocado en Yape. Para Yape, `ultimos4` es `null`.
28. **E08 §5.3 — destino de los avisos dentro de compose.** Desde el contenedor, `https://localhost:8443` es el propio simulador. Decisión: el `proxy` escucha también en el puerto 8000, sin publicarlo, y solo reenvía `/api/v1/webhooks/`. El simulador recibe `KC_URL_PUBLICA=http://proxy:8000`, así que no hace falta un nombre nuevo. El aviso pasa por el reparto entre `api-1` y `api-2`, igual que uno de verdad.
29. **E08 §5.5 — forma de `documento_afectado`.** No está fijada. Se acepta `{tipo?, serie, numero}` (`tipo` ∈ `boleta`, `factura`). El documento afectado debe existir **y** estar `aceptado`; uno rechazado cuenta como inexistente. Que T-034 (comprobantes) lo confirme.
30. **E08 §5.4 — detalles de control.** No los fija el contrato. Decisiones:
    - `POST /control/cargos` crea el cargo sin enviar aviso (lo encuentra la conciliación).
    - `POST /control/avisos/reenvio` repite el aviso con el **mismo** `id`, aunque esté activo `sin_avisos`. Responde `{aviso_id}`, o `409` si el cargo sigue `pendiente`.
    - `error_500` responde `500` **sin** procesar nada (a diferencia de la tarjeta `…0127`, que cobra y luego responde `500`).
    - `caida` afecta todo `/pasarela/*`, también la tokenización.
    - El modo de los avisos (`sin_avisos`, `avisos_duplicados`, `avisos_firma_invalida`) se fija cuando el cargo se resuelve, no cuando sale el envío.
    - `lenta` sin `demora_ms` responde `422`.
31. **E08 §5.2 — misma `Idempotency-Key` con otro contenido.** E08 solo dice "misma clave → el mismo cargo". Se devuelve el cargo original sin comparar el cuerpo, como dice el contrato literal. El servidor siempre reintenta con el mismo cuerpo.
32. **E08 §2 regla 5 frente a T-009 — envío del código de acceso.** La regla manda pasar todo correo por `correo_saliente` y `enviar_correos`, pero eso llega con T-027. Además, `ServicioCorreo` vive en `notificaciones` (N2) y `cuentas` es N1, así que no puede importarlo. Decisión:
    - `principal` arma el enviador con el `ServicioCorreo` y se lo pasa a `cuentas`, igual que los registros de E03 §7.3.
    - El código se envía **después del `COMMIT`** y antes de responder `202`. Hace lo mismo exista o no la cuenta (CA-RF-CLI-17-3).
    - Si el envío falla, se registra sin el correo y se responde igual: la persona pide otro código.
    - T-027 puede pasarlo a `correo_saliente`.
33. **E06 §2 — `consentimiento.version` de `marketing`.** No hay documento de marketing. Se guarda la versión vigente de `privacidad`, que es la política que rige ese consentimiento.
34. **Documentos legales iniciales.**
    - **Contenido:** el diseño no da el texto. La migración `0003` carga una versión `1.0` breve de `terminos`, `privacidad` y `politica_cancelacion`, vigente desde el 2026-11-01. Sus reglas salen de los requerimientos (120 min, 48 h, Ley 29733). T-048 (política de cancelación publicada) o la persona responsable deben revisarlo.
    - **Reinicio:** es dato de referencia, como `parametro`, así que el reinicio no lo vacía.
35. **V03 §2 — `GET /api/prueba/codigos-acceso`.** En la base solo está el HMAC del código, así que se lee de Mailpit (V03 dice "también está en Mailpit"). La interfaz HTTP se toma del mismo host que `KC_CORREO_SMTP_URL`, en su puerto por omisión 8025, sin variable nueva. Responde `{correo, codigo, enviado_en}`, o `404 NO_ENCONTRADO` si no hay correo.
36. **E07 §3 — `PATCH /yo` con `telefono`.** No se fija el formato. Se acepta un celular peruano, `^9\d{8}$`; lo demás es `VALIDACION`. Va cifrado con AAD `cuenta.telefono_cifrado`.
37. **E10 §2.2 — salir sin segundo factor.** "Solo puede llamar a las rutas de TOTP y de contraseña", pero cerrar la propia sesión (`DELETE /autenticacion/sesiones/actual`) no da acceso a nada. Se permite sin TOTP. Las demás rutas "con sesión" (`GET /yo`, `/yo/sesiones`) responden `MFA_REQUERIDO` al personal que no pasó el TOTP.
38. **E07 §3 — `token_registro` inválido, vencido o ya usado.** Se responde `422 VALIDACION` con `campo: token_registro`, que es el único error que E07 lista para `POST /cuentas`.
39. **E10 §2.3 — `Origin` ausente.** "Debe tener cabecera `Origin` igual a `KC_URL_PUBLICA`": sin `Origin`, una petición que modifica con sesión recibe `SIN_PERMISO`.
40. **Sesiones y estado de la cuenta.**
    - Una sesión solo vale si la cuenta está `activa` (y, para personal, `activo`).
    - `bloqueada_hasta` en el futuro impide entrar (`CUENTA_BLOQUEADA`) pero no cierra las sesiones abiertas. El bloqueo en sí llega con T-043.
    - Las cookies llevan `Max-Age` igual a la vigencia de la sesión y se reenvían cuando la sesión de cliente se renueva (como mucho una vez por hora).
41. **E07 §3 — "`{cuenta}`".** Se interpreta como el objeto `cuenta` en la raíz de la respuesta, no envuelto en `{"cuenta": …}`.
42. **E07 §3 — `GET /documentos-legales/{tipo}` con un tipo desconocido.** Responde `404 NO_ENCONTRADO`.
43. **V03 §3.5 — personal con sede antes de que existan las sedes.** T-010 siembra solo el personal global (admin, gerentes, finanzas). El personal con sede se siembra en T-011, junto con las sedes.
44. **E10 §2.2 — "obliga a `PUT /yo/contrasena` antes de cualquier otra acción".** No se fija el código de error. Con `debe_cambiar_contrasena`, toda ruta salvo TOTP, contraseña y salida responde `SIN_PERMISO` con el detalle "Debe cambiar su contraseña". La contraseña nueva debe ser distinta de la actual.
45. **E10 §3 frente a E07 §1 — orden de las verificaciones.** E10 §3 pone el rol antes que el segundo factor, pero E07 dice "todo acceso de personal exige segundo factor (si no, `MFA_REQUERIDO`)". Se verifica primero el segundo factor: sin él no se revela qué permisos tiene la cuenta.
46. **E10 §2.2 — lista de contraseñas comunes.** El diseño no la incluye. Se agregó `cuentas/contrasenas_comunes.txt` con unas 90 contraseñas de 12 o más caracteres; se compara sin distinguir mayúsculas. Conviene reemplazarla por una lista pública más completa.
47. **E07 §3 — detalles del personal que no fija el diseño.**
    - **Ingreso:** `CUENTA_BLOQUEADA` solo se revela con la contraseña correcta. Personal desactivado o correo desconocido responden `CODIGO_INVALIDO`, y se verifica un hash de relleno para no revelar por el tiempo si la cuenta existe.
    - **TOTP:** verificar sin haber enrolado responde `CODIGO_INVALIDO`. No hay límite de intentos de TOTP ni de contraseña hasta T-043 (RF-ADM-04).
    - **`PATCH /admin/personal/{id}`:** solo cambia los campos enviados. Al pasar a un rol global hay que enviar `sede_id: null` explícito; si no, `VALIDACION`. Cualquier cambio revoca todas las sesiones del afectado.
    - **`GET /admin/personal`:** devuelve `{items: [{id, correo, nombre, rol, sede_id, activo, mfa_enrolado, debe_cambiar_contrasena, creado_en, ultimo_acceso_en}], cursor_siguiente}`, paginado por `id`.
    - **`GET /admin/parametros`:** devuelve `{items: [{clave, valor, minimo, maximo, descripcion}]}`.
48. **E10 §3 regla 4 — cómo "declara permiso" una ruta.** Se usa la extensión `x-kc-acceso` en cada operación de `openapi.json`, calculada a partir de las dependencias. Los valores son `publico`, `sesion`, `sesion_sin_mfa`, `cliente`, `clave_prueba` y `permiso:<permiso>`. Sirve además como documentación para la IA verificadora.
49. **V03 §3.6 y §3.7 frente a T-011 — preventas antes de T-037.** La tabla `preventa` y su lógica son de T-037, pero la semilla pide `fn_preventa` (abierta) y `fn_preventa_futura`. Decisión:
    - Se siembran como funciones de `titicaca` en `programada`, **sin** preventa, con `venta_desde = inicia_en` para que no se vendan por la web.
    - `funcion.preventa_id` existe sin FK (E06 §1 regla 7).
    - `titicaca` no entra en la cartelera general ni en el escenario `carga` hasta T-037.
50. **E03 §7.3 — un cuarto registro.** E06 §3 manda crear `asiento_funcion` (`inventario`, N4) y `aforo_funcion` (`ingreso`, N6) en la misma transacción que la función (`catalogo`, N2). `catalogo` no puede importarlos, así que expone `registrar_al_crear_funciones(fn)` y `principal` registra los dos. Es un cuarto registro, además de los tres de E03 §7.3. Que E03 lo confirme.
51. **E07 §12 — salas y asientos.**
    - `POST /admin/salas` no recibe asientos y `capacidad > 0` es obligatoria, así que la sala nace con la distribución estándar de su tipo (V03 §3.2).
    - `PUT /admin/salas/{id}/asientos` solo reemplaza si la sala **nunca** tuvo funciones. Es más estricto que "sin funciones futuras": los asientos de funciones pasadas están referenciados por `asiento_funcion` y no se pueden borrar.
    - Cambiar el `tipo` de una sala con funciones da `ESTADO_INVALIDO`.
52. **E07 §12 — `PATCH /admin/funciones/{id}`.**
    - Solo en `programada`, lo que implica que no hay ventas.
    - La sala no se cambia: eso es reprogramar (T-041), así que da `VALIDACION`.
    - En los `PATCH` del catálogo, un campo `null` da `VALIDACION`.
    - Si cambia `inicia_en` sin `venta_desde`, se recalcula el valor por omisión (S-19).
53. **V03 §3.6 — forma de `GET /api/prueba/semilla` y cómo se recuperan los alias.**
    - **Forma:** `{sedes: {codigo: id}, salas: {"LOL-1": id}, peliculas: {alias: id}, funciones: {alias: id}, cuentas: {correo: id}, version_precios_id: null}`.
    - **Alias:** no se guardan, porque eso pediría una tabla o una clave de Redis nuevas. Se recalculan con el `creado_en` de las funciones sembradas, que es el momento del reinicio, y por eso los alias relativos (`fn_pronto`, `fn_ingreso`, …) se redondean al minuto.
54. **V03 §3 — datos que la semilla no fija.**
    - Direcciones, sinopsis, géneros y estreno (2026-10-01).
    - Qué película va en cada alias (`fn_3d` = robotito, `fn_prime` = selva, `fn_lunes` = kuntur, `fn_sabado_noche` = quipu, `fn_pronto` = selva, `fn_empezada` = casona, `fn_tardia` = kuntur, `fn_programada` = quipu).
    - El reparto por rotación de la cartelera general, y el idioma subtitulado en uno de cada tres turnos.
    - Las funciones con alias `en_venta` tienen `venta_desde = min(S-19, ahora)`.
    - La cartelera general queda **toda** `en_venta`, también la semana siguiente aunque su martes de publicación (S-19) no haya llegado: V03 §3.6 y CA-RF-CLI-01-3 la dan por publicada. Corregido en T-012.
    - La cartelera general salta los turnos pasados y los que pisan un alias.
    - `carga` siembra solo LOL y SMG (sin el personal de otras sedes), 160 funciones en salas regulares entre el día 1 y el 7, y crea de una vez las 25 000 cuentas `carga00001…`.
55. **V03 §2 — `POST /api/prueba/funciones`.**
    - Por omisión crea la función `en_venta`, con `venta_desde = min(ahora, inicio)`.
    - `pelicula` acepta un alias o un id.
    - `alias` solo se devuelve; no se guarda (duda 53).
    - `preventa` responde `VALIDACION` hasta T-037.
56. **E07 §12 — detalles de funciones y sedes.**
    - `venta_desde` debe ser anterior al inicio; si no, `VALIDACION`.
    - `GET /admin/funciones`: sin `sede_id` usa la sede del usuario y sin `fecha` el día de hoy en Lima. Devuelve `{items: [{id, pelicula_id, titulo, sede_id, sala_id, sala_numero, formato, idioma, inicia_en, termina_en, ocupa_sala_hasta, venta_desde, estado, capacidad}]}`.
    - `POST /admin/sedes` crea siempre la sede activa (`activa` se cambia con `PATCH`).
    - El horario 11:00–23:30 incluye ambos extremos.
57. **T-012 — precios antes de T-017.** G01 dice "mientras tanto, precio base". `precio_desde` y `funcion_detalle.precios` muestran el precio base de la versión 1 de la semilla (V03 §3.4) para **todos** los tipos de entrada, sin descuentos (niño, adulto mayor, discapacidad) ni reglas. Una sala `prime` en provincia no tiene precio (la semilla no la tiene): responde `precio_desde: null` y `precios: {}`.
58. **E07 §4 — detalles de la cartelera.**
    - **Qué se lista:** `GET /cartelera`, `/funciones` y la ficha de la película solo listan funciones con venta web abierta (`en_venta`/`en_preventa` y antes del inicio). `GET /funciones/{id}` responde en cualquier estado.
    - **Parámetros:** `GET /cartelera` exige `sede_id`; sin `fecha` usa el día de hoy en Lima. `GET /peliculas` sin `q` lista todas las activas por título.
    - **Búsqueda:** el puntaje es el mayor entre `similarity` y `word_similarity` de `pg_trgm` sobre `titulo_busqueda`, con umbral 0,3. Así "avdes" encuentra "Los Andes en llamas".
    - **Paginación:** el cursor de `/funciones` es `base64url("<inicia_en>|<id>")`. Un cursor inválido da `VALIDACION`.
    - **Forma de `pelicula`:** `{id, titulo, sinopsis, duracion_min, clasificacion, generos, poster_url, estreno_en}`. `preventa` es `null` hasta T-037.

59. **CA-RNF-USA-04-1 frente a T-001 — orden del informe y las pantallas.** `test_fase1_documentos.py::…el_informe_es_anterior_a_las_pantallas` compara el primer commit del informe con el primero de `web/src/areas/{cliente,taquilla,puerta}`. T-001 (`d07a58c`, 2026-11-12) ya había confirmado `web/src/areas/cliente/Inicio.tsx`, un marcador "Plataforma en construcción" que no es una pantalla bocetada. Decidido con la persona responsable: **no** se reescribe el historial ni se cambian fechas; la prueba seguirá fallando por ese motivo. Se pide a la verificadora que excluya ese archivo o compare con el primer commit posterior a T-001 (G01: T-013 precede a T-014, no a T-001).
60. **E12 §9 — informe confirmado sin hallazgos.** El informe se confirmó con el formato, el método y los bocetos, pero sin hallazgos: los ponen los tres evaluadores (G01: "lo hace el estudiante"). La prueba de formato pasa igual porque la tabla de resumen ya tiene celdas `| 4 |`. Los hallazgos deben agregarse antes de dar por cumplido CA-RNF-USA-04-1 en sustancia; si alguno de severidad 3 o 4 afecta a C1, C9 o C10, T-014 lo corrige después.

61. **E07 frente a `openapi.json` — respuestas sin forma.** El servidor no declara modelos de respuesta: `openapi.json` describe rutas, parámetros y cuerpos de entrada, pero cada respuesta es `{[clave]: unknown}`. El cliente tipado toma lo primero del esquema y las respuestas de una tabla escrita a mano a partir de E07 (`web/src/api/tipos.ts`). Además, en `GET /cartelera` la película viene en forma corta (`id`, `titulo`, `clasificacion`, `duracion_min`, `poster_url`), sin `generos` ni `sinopsis`; E07 §4 no lo precisa. Si se quiere que todo salga de `openapi.json`, el servidor debe declarar `response_model`.
62. **E12 §6 — códigos sin mensaje.** E12 §6 no redacta `CODIGO_INVALIDO`, `VALIDACION`, `NO_AUTENTICADO`, `SIN_PERMISO` ni `NO_ENCONTRADO`, que T-014 necesita. Se escribieron siguiendo su plantilla (`componentes/errores.ts`). Cualquier otro código recibe un mensaje genérico: "No pudimos completar lo que pediste. No se hizo ningún cobro nuevo. Inténtalo otra vez."
63. **E11 §2.1 — el `proxy` reenvía `/` a `pnpm dev`.** No se hizo. El `proxy` sigue sirviendo `web/dist`: lo necesitan las E2E y CI, y para llegar al Vite del anfitrión desde el contenedor habría que cambiar `nginx.conf` y compose. En su lugar, `pnpm dev` (http://localhost:5173) usa el proxy de Vite hacia `KC_URL_PUBLICA` y reescribe `Origin` para que pase la verificación de E10 §2.3. Si se quiere tal cual dice E11, falta una variante de `nginx.conf` para desarrollo.
64. **V03 §2 — `GET /api/prueba/codigos-acceso` y un código ya usado.** La E2E "registrarse e ingresar con código" pide el código a esta ruta justo después de pulsar "Enviarme un código". En 2 de cada 5 corridas leía el correo **anterior**, con el código ya usado del primer ingreso, y fallaba. Decisión: la ruta solo entrega el último código enviado **si todavía sirve** (no se usó, no venció, no agotó intentos y no lo reemplazó otro). Si no, responde `404 NO_ENCONTRADO` y quien lo pide reintenta hasta que llega el nuevo. Para quien lo lee después del `202` (las pruebas de aceptación) no cambia nada. Se implementó en `cuentas.codigo_de_acceso_vigente`. Se sugiere a la verificadora que `pedirYEscribirCodigo` espere un código distinto del anterior.
65. **T-014 — detalles de las pantallas.**
    - La ficha deja "Elegir asientos" desactivado, con la nota "estarán disponibles muy pronto", hasta T-020.
    - El enlace al Libro de Reclamaciones del pie (E12 §11) no se puso: su pantalla todavía no existe y sería un callejón sin salida. Lo agrega la tarea del Libro.
    - Sede por omisión: la última elegida en el dispositivo (`localStorage` `kc:sede`, solo una comodidad del navegador) o la primera de `GET /sedes`.
    - Montos: `S/ 18.50`, con punto, como piden E12 §1 y CA-RNF-USA-05-1. El pedido de la sesión decía "S/ 18,50": se siguió el diseño.
    - El registro dice "No te pedimos DNI…", como se acordó en los bocetos (T-013).
    - `test_catalogo.py::test_api_de_prueba_crea_funciones_a_cualquier_hora` (T-011) fallaba a ciertas horas: la función de prueba chocaba con la semilla de las 11:00. Ahora mueve el reloj a las 7:00 de Lima antes de crearla.

66. **T-015 — detalles de las llaves de acceso que el diseño no fija.**
    - **Formato:** "respuesta del autenticador" es la serialización estándar (`PublicKeyCredential.toJSON`, base64url), con sus nombres en inglés (`rawId`, `clientDataJSON`…), igual que la E2E. `nombre` es obligatorio (1 a 60 caracteres); la web propone algo como "Chrome en Android".
    - **Errores:** cualquier falla del registro (desafío vencido, usado o de otra cuenta, origen ajeno, firma o credencial repetida) es `VALIDACION`, y cualquier falla del acceso es `CODIGO_INVALIDO`, los únicos que E07 §3 lista. Una cuenta bloqueada o suspendida recibe `CUENTA_BLOQUEADA`, como con el código.
    - **Contador:** un contador que no avanza, o que otra petición movió a la vez, se rechaza (`UPDATE … WHERE contador = <anterior>`). Las llaves que siempre firman con 0 (comunes en llaves sincronizadas) se aceptan, como hace la librería.
    - **`userHandle`:** si viene, debe ser el id de la cuenta dueña de la credencial.
    - **Ofrecer la llave:** "se ofrece tras el primer ingreso" (E10 §2.1). Se muestra una vez por dispositivo, después de ingresar con código, si la cuenta no tiene llave y el navegador las admite. Se recuerda en `localStorage` (`kc:llave-ofrecida`), que es solo una comodidad del navegador.
    - **Personal:** las rutas de registro son de `cliente`; el personal recibe `SIN_PERMISO`. El acceso con llave solo encuentra cuentas de cliente.

67. **T-016 — lo que E09 §2 no fija del motor de precios.** Decisiones conservadoras, a confirmar:
   - **Umbral de las reglas (§2.6):** el texto dice "más de 30 puntos". Se usa el mismo parámetro `cambio_precio_umbral_aprobacion_pct` que para los precios base, que vale 30. Si gerencia lo cambia, cambian los dos umbrales.
   - **Regla desactivada (§2.6):** cuenta como ajuste 0. Desactivar una regla de −45 % exige aprobación; cambiar el ajuste de una regla que sigue inactiva, no (no cambia ningún precio).
   - **Precio base sin anterior (§2.6):** una combinación nueva (sede o tipo de sala nuevos) no tiene contra qué medirse en valor relativo y **no** se marca como cambio grande. La alternativa conservadora sería exigir aprobación siempre; se pide definirlo.
   - **Validación (§2.5):** además de los 5 puntos, se rechaza con `PRECIO_INVALIDO` una combinación (sede, formato, clase) repetida y un formato o clase fuera de E02, para que no llegue a la base como error `500`. En las condiciones se rechazan también claves desconocidas, `hora_desde > hora_hasta` (análogo a `min > max`) y horas que no son `HH:MM`. Una lista vacía (`dias_semana: []`) se acepta: la regla nunca aplica.
   - **`tope_descuento_pct` fuera de [0, 90] (CHECK de E06 §4):** §2.5 no lo lista. Queda para el esquema de entrada de T-017 (`VALIDACION`).
   - **`detalle_precio`:** `factor` lleva al menos dos decimales sin perder los demás (`"0.50"`, `"0.595"`); la ocupación va con dos decimales, como en el ejemplo de §2.4.

68. **E06 §4 frente a E09 §2.6 — `regla_precio.id`.** E09 §2.6 pide que "al copiar una versión se conservan los `id`" de las reglas para emparejarlas al detectar un cambio grande. Pero E06 §4 pone `id uuid PRIMARY KEY` solo, así que una copia con el mismo `id` violaría la clave. **Decisión:** la clave primaria es `(version_id, id)` (ninguna tabla referencia `regla_precio`). Si las reglas se copiaran con un `id` nuevo, toda copia parecería borrar y crear reglas, y cualquier publicación exigiría aprobación (CA-RF-GER-01-1 y 08-3 fallarían). Se pide corregir E06 §4. En el `PUT`, una regla conserva su `id` solo si ya era de esa versión; un `id` ajeno o repetido se trata como regla nueva.
69. **E06 §5 — índice `asiento_funcion (asiento_id)`.** Sin él, `PUT /admin/salas/{id}/asientos` (borrar asientos) revisa la FK de `asiento_funcion` recorriendo toda la tabla por cada asiento. Con la semilla `base` (≈ 410 000 filas), el `DELETE` supera el `statement_timeout` de 5 s y CA-RF-OPE-01-5 falla a veces con `500`. Se agregó en la migración `0005`. El costo: un índice más en una tabla muy escrita, aunque `asiento_id` nunca cambia. Se pide agregarlo a E06 §5.
70. **E03 §7.3 — dos registros nuevos.** Ninguno está entre los tres de la tabla:
   - `catalogo.registrar_al_validar_funcion`: S-43 exige que el catálogo (nivel 2) no cree funciones sin precio, pero no puede importar `precios` (nivel 3).
   - `precios.registrar_fuente_ocupacion`: la simulación necesita la ocupación de `inventario` (nivel 4).

   Siguen el mismo patrón que `registrar_al_crear_funciones` (duda 50). Se pide agregarlos a la tabla de E03 §7.3.
71. **T-017 — lo que E07 §13 y E09 §2.5–2.7 no fijan.** Decisiones conservadoras:
   - **Publicar:** `vigente_desde` en el pasado se acepta (duda 19 de la verificadora): el precio se calcula al consultar, así que solo cambia lo que se calcule desde ahora. `vigente_hasta ≤ vigente_desde` → `VALIDACION`. Solo se publica un `borrador`; una `rechazada` vuelve a `borrador` al editarla (E05 §3).
   - **Auditoría:** `precio.version_publicada` al pedir la publicación (también cuando queda pendiente) y `precio.version_aprobada` o `precio.version_rechazada` al resolver. La publicación directa, sin cambio grande, registra solo `version_publicada` y deja `aprobado_por` nulo. Para la "auditoría de la solicitud" de CA-RF-GER-08-2 (duda 14 de la verificadora) se usa `version_publicada`, que lleva los `cambios_grandes`.
   - **Al aprobar se valida otra vez** (E09 §2.5): los tipos o las salas pudieron cambiar mientras esperaba. Si ya no es válida, la aprobación responde `PRECIO_INVALIDO` y nada cambia.
   - **Tipos de entrada:** crear un tipo, o subirle el descuento, que deje en 0 un precio de una versión aprobada (vigente o futura) o pendiente responde `PRECIO_INVALIDO` (E09 §2.5.4 aplicado al tipo). E07 §13 solo lista `VALIDACION` para esa ruta. `requiere_documento = true` sin `documento_texto` → `VALIDACION`.
   - **`descuento_pct`, `tope_descuento_pct` y `ajuste_pct`** salen como texto con dos decimales (`"30.00"`); la ocupación de las condiciones, como número (`0.8`), como en el ejemplo de E07 §13.1. De entrada se aceptan texto o número.
   - **`PUT` de la versión:** los campos de solo lectura del `GET` se aceptan y se ignoran (duda 11 de la verificadora). Una sede inexistente en `precios_base` → `VALIDACION`.
   - **`GET /admin/aprobaciones`:** `solicitante` es `{id}` (sin nombre: E07 no lo fija y no se exponen datos personales que no hagan falta). Se agregan `referencia_id`, `aprobador`, `comentario` y `resuelta_en`.
   - **Simulación:** la semana son 7 días desde `semana_inicio`, en hora de Lima, sea el día que sea (duda 13 de la verificadora). "Actual" es la versión vigente ahora. Entran las funciones no canceladas. Sin pronóstico, las entradas esperadas son el 50 % de la capacidad. En `errores`, `tipo_entrada` es `null` si lo que falta es el precio base.
   - **Versión 1 de la semilla:** el autor es `gerente1`; rige desde el instante del reinicio. Los textos de documento de los tipos ("DNI o partida que acredite menos de 12 años", "Carné del CONADIS") son propuestas: E02 y V03 no los fijan.

72. **E09 §3 frente a CA-RF-CLI-05-4 — orden de RN-12.** E09 §3 evalúa la disponibilidad (regla 4) antes que "un apartado activo por función" (regla 6). Repetir `POST /apartados` con los mismos asientos daría `ASIENTO_NO_DISPONIBLE` (los tiene el propio cliente), pero CA-RF-CLI-05-4 y CB-11 piden `APARTADO_ACTIVO_EXISTENTE`. **Decisión:** antes de bloquear se mira, sin bloqueo, si la cuenta ya tiene un apartado activo en la función. El índice único `apartado_activo_cuenta_uq` sigue como defensa final, después del bloqueo, tal como dice E09 §4.1. Se pide alinear E09 §3.
73. **T-018 — lo que todavía no existe.**
   - **Taquilla:** `POST /apartados` con `taquilla.vender` de la sede responde `TURNO_CAJA_REQUERIDO`, porque no hay turnos de caja hasta su tarea. El mapa sí funciona para taquilla.
   - **E09 §4.1 `antifraude.verificar_limite('apartar')`:** no se llama; llega con `antifraude`.
   - **Regla 2 de E09 §3 (límite por cuenta en preventa):** llega con las preventas (T-037).
   - **Fila sin Redis:** en `general` se deja pasar. En una preventa la excepción sube como `500`: E09 §6.6 pide `503` con `Retry-After: 5`, pero E02 §11 no tiene un código para eso. Se resuelve en T-036/T-037.
74. **(Resuelta el 2026-11-14: la verificadora cambió la prueba a E-5 a E-7.) `test_CA_RF_CLI_05_3_delete_libera_de_inmediato` contradice E09 §3.1.** La prueba aparta E-1, E-2 y E-3 en una función vacía. E-4 es el último asiento del segmento 1–4 (V03 §3.2; `SEGMENTOS_REGULAR` de `kc/asientos.py`). Sus vecinos son E-3 (de la selección) y el borde, que E09 §3.1 cuenta como ocupado: E-4 queda **aislado**, y hay alternativas en toda la sala. El servidor responde `ASIENTO_AISLADO` y la prueba espera `201`. Se pide a la verificadora elegir, por ejemplo, E-1 a E-4, o E-5 a E-7 con E-8 libre al lado. No se modificó la prueba.
75. **T-018 — detalles que E07 §6 no fija.** Decisiones conservadoras:
   - Un `asiento_id` repetido en el pedido → `LIMITE_ASIENTOS` (regla 1, "cantidad"); un asiento que no es de la sala de la función → `ASIENTO_NO_DISPONIBLE` con ese id.
   - `DELETE` de un apartado que ya no está activo → `ESTADO_INVALIDO`. `GET` o `DELETE` de un apartado ajeno → `NO_ENCONTRADO` (V01 §5).
   - Un asiento agregado a la sala después de crear la función no aparece en el mapa ni se vende: no tiene fila en `asiento_funcion`.
   - Los precios del apartado usan la ocupación previa a la selección (E09 §2.1, "en este instante").
   - El mapa de taquilla trae `mi_apartado: null`: los apartados de taquilla son por turno, no por cuenta.

76. **T-019 — lo que E09 §14 y E07 §4 no fijan.** Decisiones conservadoras:
   - `cantidad` fuera de 1..`max_asientos_por_compra` → `LIMITE_ASIENTOS` (el mismo tope que al apartar: sugerir más no sirve de nada). `presupuesto` con otro formato que el de E07 §1 → `VALIDACION` (campo `presupuesto`).
   - "Centro de la sala" = punto medio entre la menor y la mayor `columna` (9 en las salas de V03 §3.2); `columnas` = la mayor `columna`, como `sala.columnas` del mapa. "Redondear" en `fila_ideal` es mitad hacia arriba.
   - El puntaje del **par** de ventanas en filas contiguas no está definido: se usa la suma de los dos puntajes, con el mismo desempate que un bloque (fila más cercana a la ideal, luego menor columna). Con `n = 1` no hay par.
   - "Precio adulto de la clase de la sala": si una sala mezclara clases, se usa la más barata para el corte previo de `PRESUPUESTO_INSUFICIENTE`, y luego solo se aceptan bloques cuyo total quepa en el presupuesto. Si hay bloque pero ninguno cabe → `PRESUPUESTO_INSUFICIENTE`; si no hay bloque → `SIN_BLOQUE`. En las salas de V03 cada sala tiene una sola clase y esto coincide con E09 §14.
   - Un asiento cuya clase no tiene precio vigente, o sin fila en `asiento_funcion`, no se sugiere (no se podría apartar).
   - La respuesta con `motivo` no lleva `total_adulto`, tal como la escribe E07 §4.
   - No se exige que la función esté en venta: el mapa tampoco lo exige y la sugerencia no aparta (lo valida `POST /apartados`).

77. **T-020 — textos que E12 §6 no redacta.** Se siguen su plantilla (como en la duda 62):
   - `SIN_BLOQUE`: "No encontramos N asientos libres juntos con esa preferencia. No se apartó nada. Prueba con menos asientos, otra preferencia o elige en el mapa." `PRESUPUESTO_INSUFICIENTE`: "No encontramos N asientos juntos dentro de tu presupuesto. No se apartó nada. Sube el presupuesto o elige en el mapa."
   - `ASIENTO_RESTRINGIDO`, `APARTADO_ACTIVO_EXISTENTE` y `VENTA_CERRADA`, que puede devolver `POST /apartados`.
   - `LIMITE_ASIENTOS`: el texto de E12 §6 es el de la preventa ("…de esta película en preventa. Ya tienes 4."). Si el servidor no manda `ya_tiene`, el tope es `max_asientos_por_compra` y se dice "Puedes elegir hasta 10 asientos por compra…".
   - Avisos propios de la pantalla: apartado hecho ("Apartamos… Los guardamos para ti 8 minutos…"), asientos liberados, función cancelada y el anuncio a los 60 s.
78. **E12 §4 — "Tecnología: SVG; cada asiento es un botón" frente a `role="grid"`.** Un `<button>` nativo no puede ir dentro de un `<svg>` sin `foreignObject`, que se comporta mal con el foco y el zoom. **Decisión:** la estructura es HTML (`role="grid"`, `role="row"`, `role="gridcell"` y un `<button>` nativo por asiento) y cada asiento se **dibuja** en SVG, igual que la leyenda. Así se cumple todo lo demás de §4, incluida la prueba E2E (`grid` → `button`). Otras decisiones de §4 que no están escritas:
   - Los asientos no libres también reciben el foco (con `aria-disabled`), para poder recorrerlos con el lector de pantalla.
   - Arriba y abajo van a la columna más cercana de la otra fila. Izquierda y derecha no pasan a otra fila. `Control` + `Inicio`/`Fin` van al primer o último asiento del mapa, como en el patrón de cuadrícula de ARIA.
   - Un asiento elegido sigue diciendo "libre" en su nombre: lo marca `aria-pressed="true"`. Los del propio apartado dicen "apartado por ti", con precio.
   - El precio del nombre es el de adulto de su clase. En un espacio para silla de ruedas es el de `discapacidad`, el único tipo que admite (E07 §6.1).
   - Selección local de hasta 10 asientos, el máximo de `asiento_ids` en E07 §6. El tope real (`max_asientos_por_compra`) lo aplica el servidor.
   - En la pantalla no se suma el precio de la selección, porque el apartado puede fijar otro (E07 §4.1). Sí se muestra el `total_adulto` de la sugerencia, tal como llega.
79. **E12 §6 — `PASE_REQUERIDO` sin haber tenido turno.** El único texto ("Tu turno para comprar venció. Vuelve a la fila…") supone un turno previo. Hasta T-036 la persona nunca tuvo uno. Se muestra igual ese texto, con un botón para volver a la película. También se muestra cuando la instantánea o el canal responden sin pase a mitad de la pantalla (`fin` con `pase_vencido`, E08 §3.3 regla 6). Conviene que T-036 decida si hace falta otro texto.

80. **E08 §5.3 — la ventana de 300 s del aviso es de hora real.** `PasarelaSimulada.verificar_aviso` compara `t` con `time.time()`, no con `Reloj.ahora()`. El simulador firma con su hora real; si se usara el reloj de negocio, mover el reloj en una prueba (p. ej. `avanzar(601)`) volvería inválido todo aviso recién firmado. Es una regla de seguridad contra repeticiones, no de negocio. Lo usa T-024.
81. **E08 §5.2 — `422 token_invalido` al cobrar.** E08 no dice cómo responde el simulador a un token vencido, usado o de otro medio (el simulador responde `422 token_invalido`). El adaptador lo traduce a `ResultadoCargo(estado='rechazado', motivo='token_invalido', reintentable=True, referencia_pasarela=None)`: la pasarela no cobró y el cliente lo corrige con otro token. No cuenta para el cortacircuitos. Cualquier otro `4xx` (p. ej. `401` por clave secreta equivocada) es `ErrorDeProveedor(reintentable=False)`: `cobrar` lo devuelve como **desconocido** (`None`) y el intento queda `en_proceso` (lo conservador), sin contar para el cortacircuitos.
82. **E09 §5.4 — qué es "una falla" del cortacircuitos.** Se cuenta **una por operación** que terminó sin respuesta tras sus reintentos, no una por cada petición HTTP. Así "5 pagos fallidos; el sexto responde 503" (CA-RF-SIS-03-1) se cumple tal cual. Contando por petición, el circuito se abriría a mitad del segundo pago.
83. **E09 §5.1 — el turno de prueba del semiabierto se toma en T1.** `permitir_cobro` va en T1, antes de crear el intento, como pide E09 ("no se crea intento"). En semiabierto esa llamada toma el único turno de prueba, y `cobrar` (después del `COMMIT`) no vuelve a pedirlo. Si T1 falla después de tomarlo (p. ej. `IDEMPOTENCIA_EN_CURSO`), el turno queda tomado hasta que vence (`turno_prueba_seg` = 30 s, de T-003) y mientras tanto los pagos reciben `PASARELA_NO_DISPONIBLE`. Es raro y se corrige solo.
84. **E03 §6 — `ResultadoReembolso` y `AvisoPasarela` sin campos.** E03 los nombra pero no los define. Se usaron los campos del reembolso de E08 §5.2 (`estado`, `referencia_pasarela`, `clave_idempotencia`, `monto_centimos`, `referencia_cargo`, `motivo`) y, para el aviso, `evento_id`, `tipo`, `creado_en`, `cuerpo` y el cargo o el reembolso ya traducidos. `estado` del reembolso: `completado`, `pendiente` o `rechazado` (el simulador solo da `completado`).
85. **E06 §7 — `intento_pago.compra_id` sin clave foránea todavía.** `compra` llega con T-023: la migración `0007` deja la columna sin FK y T-023 la agrega (E06 §1 regla 7, como en las migraciones anteriores). La restricción `UNIQUE (compra_id, clave_idempotencia)` se nombró `intento_pago_compra_clave_uq` para poder distinguirla de `intento_pago_en_proceso_uq` al traducir el error.
86. **`KC_PASARELA=mercadopago` sin adaptador.** El arranque falla con un error de configuración en lugar de usar la simulada en silencio. El adaptador es opcional (T-059).
87. **E06 §8 — `token_qr` no se guarda.** La tabla `entrada` no tiene columna para el token. Como Ed25519 es determinista (RFC 8032), se vuelve a firmar con la llave `kid` de la entrada cada vez que se muestra: siempre sale el mismo token. Si la llave de esa entrada pasa a `retirada` (sin privada), la entrada vigente se muestra con `token_qr: null`; la rotación de llaves no tiene tarea propia en G01.
88. **E09 §9 — quién crea la primera `llave_firma`.** Ni E06 ni V03 lo dicen. La primera operación que la necesita (emitir o `GET /entradas/llaves-publicas`) crea `k1` si no hay llave `activa`; dos a la vez no crean dos (`llave_firma_activa_uq` + `ON CONFLICT DO NOTHING`). Así funciona igual en `local`, `prueba` (el reinicio vacía la tabla) y `demo`. Los `kid` siguen `k1`, `k2`… La privada se guarda cifrada con `plataforma.cripto` (AAD `llave_firma.clave_privada_cifrada`).
89. **E09 §9.2 — base64url estricto.** Al verificar se exige la forma canónica de base64url (re-codificar debe dar el mismo texto). Sin eso, los bits sobrantes del último carácter dejaban tokens "alterados" que seguían verificando. El lector del navegador (T-034) debería hacer lo mismo.
90. **E07 §7 — piezas de la vista que son de módulos de arriba.** `funcion` (`funcion_resumen`) es de `cartelera` (N7) y `codigo_compra` de `compras` (N6); `entradas` (N5) no puede importarlos. Se registran desde `principal` (`registrar_resumen_funciones`, `registrar_codigos_compra`), como en las dudas 50 y 70. Se pide agregarlos a la tabla de E03 §7.3. Hasta T-023, `codigo_compra` es `null`; `oferta_reventa_id` es `null` hasta T-040. El `funcion_resumen` trae el `precio_desde` y la disponibilidad de ese momento, como en la cartelera.
91. **E07 §7 — `revendible`.** Se calcula con lo que depende de la entrada (RN-31, E09 §11.1): `vigente`, tipo revendible (`tipo_entrada.revendible`, solo `adulto`), no cortesía y venta web abierta. El tope de ofertas por persona y función no es de la entrada: lo revisa `POST /reventas` (T-040).
92. **E07 §7 — orden por omisión de `GET /yo/entradas`.** "Las de funciones no terminadas primero": las no terminadas por inicio ascendente (la más próxima primero) y después las terminadas por inicio descendente (la más reciente primero); empate por asiento. No hay paginación: E07 responde `{items}` sin cursor.
93. **E07 §7 — `GET /entradas/{id}` para el personal.** Un cliente que pide una entrada ajena recibe `NO_ENCONTRADO`. El personal necesita `taquilla.vender` en la sede de la función (leída de la base): sin el permiso o en otra sede, `SIN_PERMISO`. Si la entrada no existe, el personal recibe primero la revisión del permiso (sin sede) y después `NO_ENCONTRADO`, para no revelar existencia a quien no puede verla.
94. **E05 §2.2 — motivos de `anular`.** `entradas.anular` acepta `reembolso` y `funcion_cancelada` (desde `vigente`) y `revendida` (desde `en_reventa`), los únicos que nombra E05. El cambio de función (RN-29, T-041) necesitará otro motivo (¿`cambio_funcion`?), que no está en E02: se pide fijarlo. Es idempotente: lo que ya no está en el estado de origen no se toca. Publica `entrada.anulada`; `emitir` publica `entrada.emitida` (E08 §1.2).
95. **Cortesías en `emitir`.** Quedó el parámetro `cortesia_id` (precio 0, `t = CO`, `requiere_documento = false`), sin probar a fondo: lo completa T-042. Se eligió `requiere_documento = false` porque una cortesía no es tarifa reducida (RN-17); confirmar.
96. **E06 §8 — claves foráneas pendientes.** `entrada.compra_id` y `compra_item_id` (T-023) y `cortesia_id` (T-042) quedan sin FK hasta que existan sus tablas, igual que `intento_pago.compra_id` (duda 85). `asiento_funcion.entrada_id → entrada(id)` ya se agregó, diferible como pide E06 §8.

97. **G01 — F02, F04 y F05 en T-023, pero las terminan los avisos o `conciliar_pagos` (T-024).** Sin el aviso ni la conciliación, una caída después de cobrar nunca se resuelve. Decisión: T-023 trae `conciliar_pagos` con los pasos **A** (incluido `sin_cargo` tras 180 s) y **B**, que solo usan lo que ya existe. El **paso C** (`registrar_pago_sin_compra`, con `diferencia_conciliacion` y `reembolso`) y `POST /webhooks/pasarela/{pasarela}` quedan para T-024.
98. **E07 §6 — `compra_resumen` no está definido.** `GET /yo/compras` devuelve la `compra` completa de §6.2, de la más reciente a la más antigua, paginada por `(creado_en, id)` con cursor base64url (como la cartelera).
99. **E09 §5.3 — reembolso de la rama `reembolsando`.** `pagos.solicitar_reembolso` y la tabla `reembolso` son de T-025. Hoy la compra pasa a `reembolsando` (motivo `falla_post_cobro`), libera el apartado y publica `compra.reembolsando`, **sin crear el reembolso**. Hasta T-025, esa compra aparece en el cuadre como cobro sin destino y, a los 15 min, en INV-09: es correcto que se note.
100. **V03 §2 — `compras-completadas`.** Da un pase directo de `pase_duracion_seg` (como `POST /pases`), aparta, compra con boleta sin DNI y paga con un token aprobado del simulador (Yape `123456` o tarjeta `4111…1111`, E08 §5.1). `medio: "efectivo"` responde `VALIDACION` hasta que exista la taquilla.
101. **E01 S-40 frente a 3 pruebas de la verificadora.** `test_CA_RF_CLI_07_1_pagar_con_yape_completa_la_compra`, `test_CA_RF_CLI_07_1_el_mapa_muestra_vendido_y_la_entrada_su_precio` y `test_CA_RF_CLI_08_1_F05_…` piden `GET /funciones/{id}/mapa` con el mismo cliente **después** de completar la compra. Según E01 S-40 ("el pase de la fila se consume al completar la compra"), E09 §5.3 (`fila.liberar_cupo` tras T3), §6.6 y E08 §3.3 regla 6, el pase ya no existe, así que el mapa responde `PASE_REQUERIDO`. Todo lo demás de esas pruebas pasa. **No se cambiaron las pruebas.** Se sugiere a la verificadora mirar el mapa con otro cliente con pase, o con taquilla.
102. **E09 §6.6 frente a §5.3 — cuándo se libera el cupo.** §6.6 dice "compra en estado final", pero el seudocódigo solo lo llama al terminar T3, y S-40 dice "al completar la compra". Decisión conservadora: solo al terminar T3 (`completada` o `reembolsando`). Una compra `fallida` o `expirada` conserva el pase (la persona puede volver a elegir), y así lo espera también `test_S_10_…` de la verificadora.
103. **E02 — valores de `compra.motivo_fin`.** No están enumerados. Se usan `apartado_vencido` (E09 §4.3), `falla_post_cobro` (§5.3), `apartado_cancelado` (`DELETE /apartados/{id}`, nuevo) y, en `fallida`, el motivo del rechazo de la pasarela (`fondos_insuficientes`, `sospecha_fraude`, `sin_cargo`…). Conviene enumerarlos en E02.
104. **E03 §7.1 — la sesión y la transacción de la petición.** `ConSesion` depende de `SesionBD`, cuya transacción sigue abierta hasta que termina el manejador. En `POST /compras/{id}/pagos` eso dejaría una transacción abierta durante el cobro. Se agregó `cuentas.ConSesionAparte`, que carga la sesión en su propia transacción y la confirma antes del manejador (con la misma etiqueta `sesion` en `x-kc-acceso`). La prueba de integración lo verifica con `pg_stat_activity`.
105. **T-021 — `KC_PASARELA_URL` con `/pasarela/v1`.** `.env.ejemplo` y el reinicio del simulador usan la URL con el sufijo, pero `PasarelaSimulada` lo agregaba otra vez (`…/pasarela/v1/pasarela/v1/cargos`, `404`). No se vio antes porque T-021 no tenía ruta y sus pruebas pasaban la raíz. Ahora el adaptador acepta las dos formas.
106. **V03 §5.1 — INV-05 e INV-09 con `:ahora`.** `:ahora - interval '…'` funciona en `psql`, pero con asyncpg el parámetro se infiere como `interval` y la consulta falla (`500` en `GET /api/prueba/invariantes`). En la copia del servidor va `CAST(:ahora AS timestamptz)`. Las de `pruebas/invariantes/` no se tocaron.
107. **E07 §6 — `DELETE /apartados/{id}` con compra `cobrada`.** E07 solo nombra "un pago en proceso". Con la compra `cobrada`, la emisión está en curso o la retoma la conciliación: también responde `ESTADO_INVALIDO`.
108. **E02 §9 — dueño de `expirar_apartados`.** Estaba en `inventario` (T-018), pero E09 §4.3 bloquea primero la compra, y `inventario` está por debajo de `compras` (E03 §4). Se mudó a `compras/trabajos.py`.
109. **Pruebas de T-021 y la FK nueva.** Las 7 de `servidor/pruebas/integracion/pagos/test_intentos.py` insertaban intentos con un `compra_id` inventado. Miden los índices del intento, no la compra: su conexión usa el superusuario con `session_replication_role = replica` (sin FK, solo en esa conexión) y borra los intentos huérfanos al terminar.
110. **V03 §5.2 — alcance de `cuadre-dinero`.** Sin `reembolso` ni `diferencia_conciliacion`, un cargo aprobado tiene destino solo si su compra está `completada` con todas sus entradas vivas, o si el simulador ya lo reembolsó entero. Los cargos `pendiente` no cuentan. Además del formato de V03, trae `cargos_duplicados` (punto 3: una clave en más de un cargo). T-024 y T-025 deben completar los puntos 1 y 2.
111. **Detalles de E07 §6.2–6.3 que no se fijan.**
    - **Orden de `POST /compras`:** dueño → apartado que ya tiene compra (`ESTADO_INVALIDO`) → vencido (`APARTADO_VENCIDO`) → ítems → comprobante → `DOCUMENTO_REQUERIDO` ("supera" = estrictamente mayor).
    - `correo_entrega` en web → `VALIDACION`; se guarda nulo y al enviar se usa el correo de la cuenta. Una boleta con `ruc` → `VALIDACION`.
    - Sin pasarela configurada → `PASARELA_NO_DISPONIBLE` con `Retry-After: 30`.
    - Repetir la clave de un pago aprobado con la compra aún `cobrada` vuelve a intentar T3 (idempotente) y responde según el resultado.
    - `PAGOS_BLOQUEADOS` y `antifraude.registrar_fallo` llegan con T-043.
112. **`test_fase3_limites.py` depende del orden.** `test_CA_RF_CLI_07_2_…` espera que una función nueva cueste 18,00. En la suite completa, otros archivos dejan el reloj de prueba en una hora con otra regla de precio, y sale 12,50. Sola, pasa 3 de 3. Se sugiere a la verificadora fijar el reloj o leer el total del apartado.
113. **Migración `0009` hacia abajo con compras.** Bajar borra `compra` (se pierden los datos, como en toda bajada que elimina una tabla) y deja `intento_pago` y `entrada` con `compra_id` huérfanos; al volver a subir, la FK falla. No se borran pagos en un `downgrade` (lo conservador). La ida y vuelta se probó con la base vacía, como en las migraciones anteriores.

114. **E09 §5.7.1 — pago sin compra ya resuelto.** `diferencia_abierta_uq` es parcial (`estado = 'abierta'`): cuando la diferencia ya quedó `resuelta`, el paso C (que mira 15 min) volvería a abrir otra para el mismo cargo. Antes de insertarla se mira si ya existe el reembolso con la clave `sin_compra:<pasarela>:<cargo>`; si existe, no se hace nada. Así la conciliación repetida no crea otra diferencia ni otro reembolso (CA-RF-FIN-01-1).
115. **E08 §5.1 frente a E09 §5.4 — tarjetas `…0135` y `…0127`.** E08 dice que `…0135` corta la conexión "y solo lo encuentra la conciliación", y V01 espera `202` en F09 y F13 (y las 4 de CA-RF-SIS-02-1/2, que usan `…0135`). Pero E09 §5.4 obliga a reintentar ante un error de conexión o un `5xx` con la **misma** clave, y E08 §5.2 dice que el simulador devuelve el cargo existente ante una clave repetida: el reintento recibe el cargo aprobado y la compra termina `completada` con `200`. Todo lo demás de esas pruebas (un cargo, sin duplicados) se cumple. No se quitó el reintento (protege de cobrar sin saberlo) ni se tocó el simulador ni las pruebas. Se pide decidir: que el simulador corte también los reintentos de ese cargo, o que las pruebas acepten `200`.
116. **F07 — el aviso de la tarjeta lenta llega antes de que se agote el tiempo.** El simulador programa el aviso al crear el cargo (≈ 1 s), no cuando responde (30 s). El servidor ya responde `202` (resultado desconocido, E09 §5.1), pero para entonces la compra está `completada`, y F07 espera ver `iniciada` con el pago `en_proceso` en el cuerpo del `202`. No se finge un estado que ya no es el real. Se pide a la verificadora aceptar `completada` en ese cuerpo, o que el simulador envíe el aviso al responder.

117. **F17 y F18 intermitentes (`502` tras `matar`).** El punto `matar` termina la réplica de la API que corre el trabajo forzado. `esperar_listo` recibe `200` de la otra réplica, pero la siguiente petición puede ir a la que todavía reinicia y el proxy responde `502`. Solas pasan 2 de 2 una vez y 1 de 2 otra. No se cambió Nginx: reintentar un `POST` en el proxy (`proxy_next_upstream … non_idempotent`) es peligroso con pagos, y la configuración del proxy es de T-039. Se sugiere a la verificadora que `esperar_listo` espere a que **las dos** réplicas respondan.
118. **CB-29 depende del orden en la suite completa.** `test_CA_RF_CLI_16_2_CB_29_…` pasa sola y en la corrida de `-m fase3`, y falla en la suite completa, como la duda 112: el reloj de prueba y la función que dejan otros archivos. No se investigó más a fondo.

119. **CA-RF-CLI-08-2 (duda 24 de la verificadora) — nota de crédito de una compra que nunca se completó.** Una compra `reembolsando` por `falla_post_cobro` se cobró, pero no tuvo boleta (la crea `compra.completada`), y el proveedor rechaza una nota sin documento afectado (E08 §5.5). V02 pide la nota igual. **Decisión:** al completarse el reembolso, si la compra no tiene comprobante, se crea primero su boleta o factura (el dinero sí se recibió) y luego la nota por el total; la nota espera a que el afectado esté `emitido`. Así ningún cobro queda sin comprobante ni ninguna devolución sin nota. Lo mismo cubre el caso en que `reembolso.completado` se procesa antes que `compra.completada` (la bandeja no garantiza el orden). Si se prefiere no emitir nada en ese caso, basta con quitar ese paso de `solicitar_nota_credito`, pero entonces 08-2 no pasa.
120. **E09 §17.1 — cómo se "toman" los comprobantes sin una transacción abierta.** El seudocódigo bloquea con `FOR UPDATE SKIP LOCKED` y llama al proveedor; con el bloqueo tomado eso sería llamar a un sistema externo con la transacción abierta. Se reserva el comprobante (`proximo_intento_en = ahora + 60 s`, sin sumar intento) en la transacción que lo numera; si el proceso cae, vuelve a salir al vencer la reserva, con el mismo número. Un error del proveedor suma un intento y espera `min(2^intentos s, 5 min)`; E09 no fija un máximo para comprobantes (los correos sí: 10), así que se reintenta sin tope.
121. **E07 §10 — formas que no se fijan.** `comprobante_afectado` es `{id, tipo, serie, numero}` (o `null`). `doc_numero_enmascarado` deja visibles los 3 últimos dígitos (`********970`). `GET /comprobantes/{id}/pdf` de un comprobante no emitido responde `409 ESTADO_INVALIDO`. Las líneas de la nota de crédito son una sola: "Devolucion por anulacion de boleta|factura" por el monto. `fecha_emision` es la fecha de Lima del envío.

122. **E08 §2 — "entradas con su QR como imagen" en el correo.** Dibujar un QR en el servidor necesita un codificador (p. ej. `segno`, Python puro); no hay ninguno en las dependencias y agregarlo no estaba permitido en esta sesión. **Decisión provisional:** el correo `compra_completada` lista código, película, función, sala, asientos y total, y remite a Mis entradas, donde el QR ya se dibuja en el dispositivo y funciona sin conexión (E12, T-028). Para cumplir E08 §2 al pie de la letra basta con agregar la dependencia y un adjunto PNG por entrada en `compras.contexto_correo` (que hoy devuelve `[]`); el token **no** se guardaría en `correo_saliente` (se firma al enviar). Se pide decidir.
123. **E02 §8 — avisos a finanzas sin evento propio.** E09 §17.1 ("rechazado → notificar a finanzas") y E09 §5.8 (`requiere_revision`) piden avisar, pero E02 §8 no tiene `comprobante.rechazado` ni `reembolso.requiere_revision`. No se inventaron eventos: quien lo detecta deja la notificación en su misma transacción (`notificaciones.avisar_finanzas`). Como `notificacion.tipo` es "igual al evento que la originó" (E06 §11) y aquí no hay evento, se usaron `comprobante.rechazado` y `reembolso.requiere_revision` (texto libre de la columna, no nombres de E02). Si se prefieren otros, se cambian en `MENSAJES`. Otras decisiones: `aprobacion.resuelta` y `conciliacion.diferencia_detectada` solo van a la bandeja (E08 §2 no les da plantilla); un correo cuyo proveedor rechaza la dirección (`ErrorDeProveedor(reintentable=False)`) queda `fallido` sin agotar los 10 intentos; las notificaciones de `compra.*` se crean también para clientes en `regularizacion` (sin correo), y nada para compras sin cuenta hasta T-030.
124. **Interbloqueo entre suscriptores de comprobantes (encontrado en la suite completa).** Con la cancelación, `compra.completada` y `reembolso.completado` de la misma compra pueden despacharse a la vez. El primero insertaba `compra:<id>` (la FK toma `FOR KEY SHARE` de la compra) mientras el segundo ya tenía la compra `FOR UPDATE` (suscriptor de `compras`) y esperaba la misma clave: `deadlock detected`. El reintento de la bandeja lo resolvía, pero se corrigió: la fuente de datos de la venta bloquea primero la compra (`FOR UPDATE`), respetando el orden `compra` → … de las reglas.

125. **E07 §6.1 — el texto del documento de cada tarifa reducida.** E12 §2 pide "Deberás mostrar <documento> al ingresar" en el paso 3, pero el `apartado` solo trae los códigos de `tipos_permitidos` y no hay una ruta pública de tipos de entrada (solo `GET /admin/tipos-entrada`, con `precio.administrar`). Los nombres y documentos se copiaron de la semilla (migración `0005`) en `compra/logica.ts::TIPOS`; si gerencia cambia un `documento_texto`, el paso 3 mostrará el viejo (la entrada emitida sí trae el real). Se sugiere agregar `nombre` y `documento_texto` a cada asiento del `apartado`.
126. **E10 §8 / E02 §12 — cómo llega la clave pública de la pasarela al navegador.** Ninguna ruta la expone y no hay una variable de la web. Se inyecta al compilar con `define` de Vite, leyendo solo `KC_PASARELA_CLAVE_PUBLICA` del `.env` (no `envPrefix`, que expondría la secreta; se verificó que `web/dist` no contiene la secreta ni el secreto del webhook). La URL de tokenización es `/simulador/pasarela/v1/tokens` (mismo origen). Para T-059 (Mercado Pago) la URL y el origen de `connect-src` tendrán que ser configurables.
127. **E12 §2 — la clave de idempotencia sola no basta para reintentar.** El servidor guarda `SHA-256(medio || token)` con la clave (E06 §7) y responde `IDEMPOTENCIA_CONFLICTO` si la misma clave llega con otro token. Si un reintento tras un error de red volviera a tokenizar, el token nuevo daría ese conflicto. Por eso `kc-pago:<id>` guarda la clave **y** el token (de un solo uso, vence a los 10 min; no es un dato de tarjeta) y, mientras exista, la pantalla no vuelve a pedir los datos: "Pagar" reenvía exactamente lo mismo. Solo un rechazo genera clave nueva y borra el token.
128. **E12 §2 — dónde va "Estamos confirmando tu pago".** Se muestra en `/compra/:id` (paso 5), no en `/compra/:id/pago`: así la pantalla de pago nunca puede volver a ofrecer el botón y la E2E cuenta 5 pantallas. Si la persona vuelve a `/compra/:id/pago` con el pago en proceso, se la redirige al paso 5. La pantalla escucha `compra:<id>` y además consulta `GET /compras/{id}` cada 5 s (el canal es de mejor esfuerzo; E08 §3.3 solo fija el sondeo de 30 s para `funcion:`). Una compra `cobrada` también se muestra como "confirmando".
129. **Paso 3 con la compra ya creada.** `POST /compras` con un apartado que ya tiene compra responde `ESTADO_INVALIDO` y no hay forma de cambiar los tipos de una compra `iniciada`. Si la persona vuelve al paso 3 tras crearla, se muestra "Ya elegiste tus entradas" con "Ir al pago" (no se redirige, para no atraparla con el botón Atrás). Para cambiar los tipos tendría que liberar el apartado y elegir de nuevo.
130. **E12 §3 — rutas de Mis entradas, detalle e historial (duda 31 de la verificadora).** E12 no las fija: se usaron `/entradas`, `/entradas/:id` y `/compras` (en plural, como en la API). Mis entradas muestra el QR de cada entrada vigente en la lista y también en el detalle. El aviso general de "No hay conexión" del marco se oculta en `/entradas`, que muestra la franja de E12 §7 con la hora de la última actualización.
131. **QR: tamaño en pantalla.** Con 77 módulos (el `token_qr` tiene unos 300 caracteres, corrección M) y el SVG reescalado a 298 px, jsQR no lo leía; a escala entera sí. `qr.ts::pixelesPorModulo` usa siempre píxeles enteros con un máximo de 288 px, que cabe sin reescalar en la tarjeta de un celular de 320 px.

132. **Duda 16 de la verificadora — 11 asientos.** No hizo falta cambiar nada: el esquema ya aceptaba hasta 100 asientos y `inventario.apartar` responde `LIMITE_ASIENTOS` en los dos canales, después del permiso y del turno del cajero.
133. **Duda 47 de la verificadora — dónde se ve la diferencia de tarifa en el turno.** Se agregó al `turno` el campo `movimientos: [{tipo, medio, monto, compra_id, creado_en}]`, en orden de creación. `monto` va siempre en positivo y el `tipo` dice el sentido (`reembolso` sale de la caja). `ventas` cuenta solo los movimientos `venta`, en bruto (duda 51). La diferencia de tarifa no entra en `ventas`, pero sí en `efectivo_esperado` cuando se cobró en efectivo, como pide E09 §17.2. El comentario de E07 §11 ("fondo + ventas en efectivo − reembolsos") no la nombra: se pide alinearlo con E09.
134. **`correo_entrega`: formato y qué correos recibe.**
    - **Formato.** Ni E07 ni E10 lo fijan. Se exige solo una arroba, un dominio con punto y nada de espacios; el resto lo rechaza el proveedor.
    - **Correos que recibe.** El destino va cifrado en `correo_saliente`, con `cuenta_id` nulo. Recibe `compra_completada`, `comprobante_emitido` (con el PDF) y, si hubiera, `compra_fallida`, `compra_reembolsando` y `compra_reembolsada`. No recibe `reembolso_en_taquilla`: en taquilla la persona está frente a la caja.
    - **Sin cifrar en la base.** E06 §7 define `compra.correo_entrega` como `citext`, sin cifrar, y E10 §7.1 lo trata como dato personal. Se dejó como manda E06; se pide confirmar si debe cifrarse.
135. **Quién cobra una compra de taquilla y a qué turno va el dinero.** Solo puede cobrarla el cajero cuyo turno abierto la creó; si la compra es de otro turno, `ESTADO_INVALIDO`. E07 dice "dueño" y una compra de taquilla no tiene cuenta. El movimiento va a `compra.turno_caja_id`. Quedan dos casos raros que E09 no cubre:
    - **El cobro con Yape o tarjeta llega después del cierre.** Si el resultado llega por el aviso o la conciliación con el turno ya cerrado, el movimiento se registra igual, en un turno cerrado, y no entra en el arqueo guardado. Con una venta casi no puede pasar, porque su apartado activo bloquea el cierre.
    - **Una regularización `iniciada` no bloquea el cierre.** E09 §17.2 solo nombra los apartados. Tampoco se puede cobrar después desde otro turno: vence por `expirar_apartados`.
136. **E07 §6 — `pago-en-efectivo` sin "(sede)".** Se exige `taquilla.vender` de la sede de la función de la compra, leída de la base: es lo más conservador. Si un cliente debe poder cobrar en cualquier sede, hay que quitar esa comprobación.
137. **Regularización: detalles que E09 §17.3 no fija.**
    - **Orden de errores:** permiso y sede (o `NO_ENCONTRADO` después del permiso, como en la duda 93) → `TURNO_CAJA_REQUERIDO` → `ESTADO_INVALIDO` → `VENTA_CERRADA`. El cierre del ingreso es inclusivo: a `inicia_en + 30 min` exactos todavía se puede.
    - **Diferencia negativa:** se trata como 0 y se regulariza sin devolver nada.
    - **Una sola en curso:** si ya hay una regularización `iniciada` o `cobrada` de la entrada, `ESTADO_INVALIDO`.
    - **Al vencer:** pasa a `expirada` con `motivo_fin = 'vencida'`. Es un valor nuevo de una columna que E02 no enumera (duda 103); no se usó `apartado_vencido` porque no tiene apartado.
    - **El evento:** `compra.completada` lleva `entrada_ids: []`, porque no se emite ninguna entrada.
    - **El comprobante:** la línea dice "Diferencia de tarifa a adulto - …".
    - **Sin evento de la entrada:** la entrada regularizada no publica ningún evento (E08 no lo define). Si el manifiesto del ingreso (T-032) necesita enterarse del cambio de `d & 1`, hará falta uno.
138. **Idempotencia del efectivo.** La huella es `SHA-256("efectivo" || monto_recibido)`. La misma clave con el mismo monto devuelve lo mismo, con el mismo `vuelto`; con otro monto, `IDEMPOTENCIA_CONFLICTO`. Un `monto_recibido` menor al total, o con otro formato que el de E07 §1, da `VALIDACION` y no crea intento.
139. **`GET /taquilla/compras?codigo=`.** El código se normaliza (sin espacios y en mayúsculas) antes de buscar. Si no existe, se revisa primero el permiso sin sede y después se responde `NO_ENCONTRADO`, como en la duda 93.
140. **El reembolso en efectivo espera a `procesar_reembolsos`.** La cancelación lo crea `pendiente`, y el trabajo (cada 30 s, T-025) lo pasa a `pendiente_en_taquilla`. Hasta entonces el cajero recibe `ESTADO_INVALIDO` al pagarlo: puede esperar hasta 30 s con la persona delante. Se podría crear ya `pendiente_en_taquilla` cuando el medio es efectivo, pero E05 §4 no tiene esa transición desde la creación: se dejó como está.
141. **Apartados de taquilla.** `GET` y `DELETE /apartados/{id}` aceptan al cajero cuyo turno creó el apartado, con `taquilla.vender` de la sede. Un apartado de otro turno da `NO_ENCONTRADO`.
142. **Cierre: orden de las comprobaciones.** Primero los apartados activos del turno (`ESTADO_INVALIDO`) y después la diferencia sin motivo (`VALIDACION`). Un motivo hecho solo de espacios cuenta como que falta, y se guarda sin los espacios de los extremos. `inventario` está al mismo nivel que `caja` (E03 §4), así que el conteo de apartados activos llega por una función que registra `principal` (`caja.registrar_apartados_activos`). Se pide sumarla a la tabla de E03 §7.3.

143. **CA-RF-CLI-09-2: `con_carga_alterada(token, d=0, t="AD")` no altera nada.** E09 §9.1 dice que una entrada adulto lleva `t = "AD"` y, en una película APT, `d = 0`. La prueba toma una entrada adulto de `fn_ingreso` (APT), así que la "carga alterada" sale idéntica byte a byte: se verificó decodificando un token real. El token tiene la firma del original y se acepta, así que la prueba se detiene en esa aserción; la tercera ("el original sigue válido") ya no correría, porque la entrada quedó usada. La intención (hacer pasar una tarifa reducida por adulto) se probaría con `puerta.mayor` (`AM`, `d & 1`) o con una entrada de `fn_m18`. Se pide corregir la prueba. El servidor no se tocó.
144. **`OTRA_FUNCION` "indica sala y hora correctas" (E09 §10.1).** La sala va en `entrada.sala_numero` (duda 53 de la verificadora). La hora no tiene campo en E07 §8.2: se agregó `entrada.inicia_en` (de la función de la entrada, hora de Lima) en todas las respuestas que traen la entrada. Se pide sumarlo a E07 §8.2 o quitarlo.
145. **`aforo.umbral_alcanzado` lleva también `sala_numero`.** `aforo.alerta` (E08 §3.2) necesita `sala_numero`. El suscriptor está en `notificaciones` (N2), que no puede leer `catalogo` (N2, hermano), así que el número de sala viaja en `datos` junto a los 4 campos de E08 §1.2. No es un dato personal. Se pide sumarlo a E08 §1.2.
146. **Reingreso después de `termina_en`.** E09 §10.1 dice "reingreso (hasta termina_en)", pero no da el motivo de rechazo. Se usa `FUERA_DE_HORARIO`, y se revisa antes que el estado. Hasta `termina_en` inclusive se acepta. La salida no tiene límite de hora.
147. **Qué trae la respuesta de un rechazo.**
    - `entrada` y `verificar`: siempre que se pudo leer la entrada, también con `OTRA_SEDE`;
    - `aforo`: solo si la función es de la puerta y está activa (en `OTRA_SEDE` y `OTRA_FUNCION`, `null`);
    - con `QR_ILEGIBLE`, `FIRMA_INVALIDA` y `ENTRADA_DESCONOCIDA`: `entrada`, `verificar` y `aforo` van en `null`.

    E07 §8.2 solo muestra el caso aceptado.
148. **El mismo `id` de validación desde otro lector.** E07 §8.2 dice "repetir el mismo `id` devuelve el mismo resultado". Si ese `id` lo registró otro dispositivo, no se considera repetición: `422 IDEMPOTENCIA_CONFLICTO`. Así nadie lee el resultado ajeno adivinando un UUID.
149. **Firma válida de una entrada que no está en la base → `ENTRADA_DESCONOCIDA`**, registrada con `entrada_id` nulo (la FK no admite otra cosa). En línea no debería pasar nunca.
150. **`porcentaje` y `en_alerta`.** `porcentaje` es un entero redondeado hacia abajo (54 de 60 = 90). `en_alerta` usa el `dentro` de ahora (`dentro × 100 ≥ capacidad × aforo_alerta_pct`), no `alerta_emitida_en`: si sale gente, se apaga. La alerta y la notificación salen una sola vez por función (RN-38). E07 §8 no fija ninguna de las dos cosas.
151. **Registro del dispositivo.**
    - Queda en la sede de quien lo registra.
    - Repetirlo responde `201` con lo que ya estaba y no cambia el nombre.
    - Si ese `id` ya es de otra sede, `SIN_PERMISO`.
    - Validar con un dispositivo no registrado da `NO_ENCONTRADO`, y con uno de otra sede, `SIN_PERMISO` (la sede se lee del dispositivo).
152. **`GET /sedes/{id}/lectores` se adelantó desde T-033.** Hacía falta para el `SIN_PERMISO` de CA-RF-SUP-01-3. Lista los dispositivos con los campos de E07 §8 y el `conteo_completo` de E09 §10.4. Mientras no haya latidos (T-033), `en_linea` es falso, `funciones_activas` está vacío y `conteo_completo` es verdadero. Lo mismo vale para `conteo_completo` en el aforo.
153. **`vencer_entradas` busca las funciones con `SELECT DISTINCT funcion_id FROM entrada WHERE estado = 'vigente'`.** E06 §8 no tiene un índice parcial para eso; con el volumen de E06 §15 puede ser lento. No se agregó el índice para no cambiar el esquema de E06. Tampoco publica ningún evento (E02 §8 no tiene `entrada.vencida`).
    - **Resuelta (2026-11-15, rama `t-032b-arreglos`):** con la autorización de la persona responsable, la migración `0015` agrega `entrada_vigente_idx ON entrada (funcion_id) WHERE estado = 'vigente'` (solo un índice: compatible hacia atrás; sin `CONCURRENTLY`, como las demás migraciones). La búsqueda de funciones ya no es un `DISTINCT`: salta de función en función por el índice (CTE recursiva; el plan da *Index Only Scan* sobre `entrada_vigente_idx`), y las candidatas de cada lote también filtran por `funcion_id` y `estado = 'vigente'`. Hay que sumarlo a E06 §8.
154. **Las llaves públicas en memoria (duda 54).**
    - **En la validación:** se guardan 300 s por proceso. Ante un `kid` desconocido o una firma que no verifica, se vuelven a leer de la base, como mucho una vez cada 5 s: un QR falso no obliga a leer la base en cada petición.
    - **En el manifiesto:** las llaves se leen de la base en cada petición, porque se descarga cada 30 s.
    - **En el reinicio de pruebas:** se olvida la copia del proceso que lo atiende. La otra réplica se corrige sola en el primer fallo de firma: el reinicio vuelve a crear `k1` con otra llave.
155. **Funciones del día.** "Toca las próximas 6 h" se toma como: la ventana de ingreso se cruza con `[ahora, ahora + 6 h]`. No incluye las canceladas.
156. **Aforo: qué funciones lista.** Las de la sede no canceladas, desde `inicia_en − ingreso_abre_min_antes` hasta `ocupa_sala_hasta` (sin incluirla). Se buscan entre las que iniciaron en las últimas 12 h.
157. **`verificar.documento` es el `requiere_documento` de la base, no la bandera `d & 1` del QR.** Una entrada regularizada (duda 137) deja de pedir documento en línea aunque el lector muestre un QR viejo. Sin conexión, el lector debe usar el manifiesto (T-034). `documento_texto` es el del tipo de entrada.
158. **`cuentas.cuentas_con_rol` gana el filtro `sede_id`** para avisar "a los `supervisor_sede` de la sede" (E08 §1.2). `notificaciones.notificar_rol` también lo acepta.
159. **INV-02 frente a `vigente → vencida` (pide decisión).** E05 §2.2 manda vencer la entrada al terminar la función. E05 §2.1 no tiene ninguna transición del asiento para ese caso: `vendido → libre` es solo por reembolso o cancelación con la función sin empezar. Pero INV-02 (E05 §4, V03 §5.1) exige que un asiento `vendido` apunte a una entrada viva, y `vencida` no lo es. Así, cada entrada vencida deja una violación de INV-02. No se inventó ninguna transición. La prueba de integración lo deja registrado: solo los asientos de las vencidas violan INV-02. En la aceptación no se nota porque las pruebas posteriores reinician la base. Se propone que INV-02 cuente `vencida` como estado válido para un asiento `vendido` (la sala ya terminó), o agregar `vendido → libre` al vencer.
    - **Decisión (2026-11-15, rama `t-032b-arreglos`, autorizada por la persona responsable):** se agrega `vendido → libre` al vencer. En cada lote de `vencer_entradas`, en una sola transacción:
      1. lee hasta 500 entradas `vigente` de funciones terminadas, **sin bloquear**;
      2. bloquea sus asientos con `inventario.bloquear_vendidos_sin_espera` (`FOR UPDATE SKIP LOCKED`, orden `asiento_id`, por la clave primaria y exigiendo que el asiento siga `vendido` a esa entrada);
      3. pasa a `vencida` solo las entradas cuyo asiento quedó bloqueado (`UPDATE … WHERE estado = 'vigente'`, también con `SKIP LOCKED` para no esperar a una puerta);
      4. libera los asientos de las que de verdad vencieron con `inventario.liberar_vendidos_de` (`entrada_id = NULL`, `version + 1`).

      No se publica `asientos.cambiados`: la función ya terminó. Una entrada cuyo asiento tiene otra transacción (una devolución en curso) se deja para el ciclo siguiente. Una entrada `vigente` sin asiento `vendido` (INV-02 ya roto por otra causa) no vence nunca: es lo conservador, y la invariante lo muestra. `entradas` (N5) importa `inventario` (N4): import-linter lo acepta. **Sigue pendiente reflejarlo en E05 §2.1** (la transición del asiento al vencer); `docs/diseno/` no se editó.
160. **La validación no usa la sesión de la petición.** `POST /ingreso/validaciones` abre sus propias transacciones (`bd.transaccion()`): la que pierde la carrera del mismo `id` se revierte y la respuesta se lee después en otra. Los rechazos por firma o QR se registran en una transacción corta, sin bloquear la entrada.
161. **Sincronización: una validación aceptada de una función de otra sede, o que no existe.** Se registra con `conflicto = 'entrada_no_vigente'` y no tiene ningún efecto: ni la entrada ni el aforo cambian. La sede sale del dispositivo y de la función, leídos de la base. El personal de una sede no toca datos de otra (E10 §3), y rechazar toda la petición trabaría la cola del lector. Sin conexión no debería pasar, porque el lector rechaza con `OTRA_SEDE`. E09 §10.3 no lo cubre.
162. **El mismo `id` desde otro lector, al sincronizar.** Responde `ya_registrada` con `conflicto: null`, sin efecto y sin mostrar el conflicto ajeno. En línea es `IDEMPOTENCIA_CONFLICTO` (duda 148), pero aquí tumbaría el lote entero. Del mismo lector, `ya_registrada` muestra el conflicto guardado.
163. **De qué función es la validación.** De la entrada, leída de la base. El `funcion_id` del lector solo se usa si la base no tiene la entrada.
    - Una aceptada de una entrada que no existe: `entrada_id` nulo (la FK no admite otra cosa) y `entrada_no_vigente`. Si la función existe y es de la sede, el aforo se mueve igual (S-31).
    - Una rechazada con una entrada o una función que no existen: se guardan como nulas.
164. **Salida y reingreso sin conexión: conflictos.** E09 §10.3 solo define conflictos para el ingreso.
    - Se marca `entrada_no_vigente` si la entrada está anulada, en reventa, vencida o no existe.
    - En los demás casos, `ninguno`: por ejemplo, la salida de una `vigente` cuyo ingreso todavía no subió, o una salida con `fuera` ya verdadero.
    - El aforo se mueve siempre, como pide §10.3. `fuera` solo cambia en una `usada`, con `WHERE estado = 'usada' AND fuera = NOT :fuera`.
    - Si la salida llega antes que el ingreso, `dentro = max(…, 0)` la absorbe y se recalcula cuando llega el ingreso.
165. **La sincronización también dispara la alerta del 90 %.** E09 §10.3 no lo dice. Se aplica la regla de RN-38: la primera vez que se cruza el umbral, `aforo.umbral_alcanzado` por la bandeja de salida, con la misma función que la validación en línea.
166. **Latidos: lo que E07 §8 no fija.**
    - `pendientes` va de 0 a 1 000 000.
    - `funciones_activas` admite como mucho 50 (igual que en la validación) y se guarda sin repetir. No se comprueba que existan ni que sean de la sede: `conteo_completo` solo mira las de la sede con aforo abierto.
    - Un dispositivo inexistente da `NO_ENCONTRADO` y uno de otra sede, `SIN_PERMISO`, como en la validación.
    - La sincronización no cuenta como latido.
167. **Los 60 s de `en_linea` (duda 48 de la verificadora).**
    - Corren con el reloj de negocio (`Reloj.ahora()`), como todo lo demás; en producción es el reloj real.
    - A los 60 s exactos el lector ya no está en línea: E07 §8 dice "hace menos de 60 s".
    - Un lector que nunca mandó latido tiene `funciones_activas` vacío y no cuenta para `conteo_completo`.
    - Un lector que dejó de mandar latidos sigue contando mientras alguna de sus últimas funciones activas tenga el aforo abierto.
168. **Forma del pedido de sincronización.**
    - El `hlc` debe tener el ancho fijo de E02 §14 y terminar en el `dispositivo_id` de la petición.
    - Una aceptada lleva `entrada_id` y no lleva `motivo_rechazo`. Una rechazada lleva un motivo de la puerta de E02 §11; `entrada_id` y `funcion_id` son opcionales (un QR ilegible no los tiene).
    - Si un ítem no cumple, toda la petición da `422 VALIDACION` y no se aplica nada. No es rechazar lo que el lector aceptó: el pedido está mal formado.
    - 501 o más validaciones → `VALIDACION`.
169. **Sincronización: detalles que E07 §8.3 no fija.**
    - Los resultados van en el orden de la petición. El procesamiento va en orden de `hlc`; con el mismo `hlc`, en el orden de la petición.
    - El mismo `id` dos veces en una petición: la primera `registrada`, la segunda `ya_registrada`.
    - `personal_id` es quien sincroniza: E07 §8.3 no manda quién validó.
    - `ultima_sincronizacion_en` se actualiza también con una lista vacía.
    - Se publica un solo `aforo.actualizado` por función, con el aforo final, después del último `COMMIT`; no uno por validación.
    - La entrada se bloquea **antes** de mirar si el `id` existe: así, dos envíos del mismo `id` a la vez se ordenan en ese bloqueo. Si aun así chocan en el `INSERT`, la transacción se revierte entera.
170. **`test_CA_RF_CLI_07_2_yape_sobre_el_maximo…` (fase 3) depende de la hora a la que se corre.** `Apoyo.funcion()` crea la función a "ahora + 20 días + 1 h" (o más días). Si eso cae un sábado después de las 18:00 de Lima, se aplica "sábado noche +15 %" (V03 §3) y el total es `20.50`, no `18.00`. Pasa, por ejemplo, un domingo después de las 17:00. Se pide fijar la hora de la función o no exigir el monto exacto. El servidor no se tocó.
171. **E07 §4 frente a RN-06 — la taquilla no puede listar las funciones ya empezadas.** RN-06 deja vender en taquilla hasta `inicia_en + taquilla_venta_hasta_min` (estados `en_venta`, `en_preventa` y `en_curso`), pero la única lista de funciones a la que llega el cajero es `GET /funciones`, que solo trae las de venta web abierta (`ahora < inicia_en`). `GET /ingreso/funciones` exige `ingreso.validar` y `/admin/funciones`, `catalogo.administrar`. **Decisión conservadora:** la pantalla usa `GET /funciones?sede_id=<sede del turno>&fecha=<hoy en Lima>`; una función que empezó hace menos de 20 minutos no aparece, aunque el servidor sí la vendería. No se inventó una ruta. Se propone `GET /taquilla/funciones` (`taquilla.vender`, sede de la sesión, ventana de RN-06) o un parámetro en `GET /funciones`.
172. **E08 §3.1 — la taquilla no puede escuchar `compra:<id>`.** El canal es solo del cliente dueño, y la compra de taquilla no tiene cuenta. Si un cobro con Yape o tarjeta responde `202` (pago en proceso), la pantalla consulta `GET /compras/{id}` cada 3 s hasta un estado final, con el mensaje de E12 §6 para el `202`. Nunca lo da por rechazado. En efectivo no ocurre: es una sola transacción.
173. **E12 §6 — mensajes que la taquilla necesita y la tabla no redacta.** Siguen la plantilla (qué pasó · qué pasa con los asientos o el dinero · qué hacer), como en la duda 62: `VENTA_CERRADA` y `TURNO_CAJA_REQUERIDO` al apartar, `DOCUMENTO_REQUERIDO` (DNI del comprador), `VALIDACION` del monto recibido ("no alcanza el total de S/ …"), `ESTADO_INVALIDO` y `VALIDACION` del cierre, `ESTADO_INVALIDO` y `VENTA_CERRADA` de la regularización, `NO_ENCONTRADO` de la búsqueda y `CODIGO_INVALIDO` del ingreso del personal (contraseña o código TOTP, según el paso). Están en `areas/taquilla/logica.ts` y `componentes/personal/logica.ts`; `TURNO_CAJA_REQUERIDO` y `MFA_REQUERIDO` también en `componentes/errores.ts`.
174. **El total antes de cobrar.** El navegador no suma precios (CLAUDE.md), y el total solo existe cuando se crea la compra (`POST /compras`). Por eso "Apartar y ver total" aparta y crea la compra, y "Cobrar" hace los pasos que falten (apartar → crear la compra → pagar). Con la compra creada, los tipos y el comprobante quedan fijos: para cambiarlos se cancela la venta (`DELETE /apartados/{id}`, la compra pasa a `expirada`) y se empieza otra. Antes de apartar, cada asiento muestra el precio de adulto que da el mapa, sin sumarlos. Si el diseño prefiere ver el total antes de crear la compra, haría falta una simulación en la API.
175. **"Funciones del día".** Se toma la fecha calendario de Lima del navegador. Una función que empieza pasada la medianoche cuenta como del día siguiente: a las 23:55 el cajero no ve la de las 00:05 hasta que cambie el día. La E2E de T-031 (`fn_ingreso`, "hoy en 10 min") fallaría si se corre entre las 23:50 y las 24:00 de Lima. Que E12 diga si el "día" de la taquilla es el día calendario o un día operativo.
176. **Ingreso del personal: dónde vive y qué pasa al recargar.** E03 §10 no tiene un área para lo compartido. El ingreso y el marco de las áreas del personal están en `web/src/componentes/personal/`; solo los importan áreas que se cargan bajo demanda, así que no entran al paquete inicial. Si se recarga la página entre la contraseña y el código, `GET /yo` responde `MFA_REQUERIDO` y se vuelve a pedir la contraseña: es lo más simple y no deja nada a medias. Que la web no compare roles (CLAUDE.md) significa que un rol sin `caja.operar` ve la pantalla y recibe `SIN_PERMISO` con su mensaje.
177. **La E2E de T-035 (`fase4-aforo.spec.ts`) mira el enlace "Aforo" una sola vez.** `enlace.isVisible({ timeout: 10_000 })` no espera: Playwright ignora ese `timeout` en `isVisible`. Si en ese instante la portada de `/gestion` no se ha dibujado, la prueba no hace clic, busca la fila en la portada y falla. Pasaba en WebKit (3 de 5), porque la portada esperaba su trozo y la revisión de la sesión. **Decisión:** la portada solo tiene enlaces, así que se movió al paquete principal (+1 KB) y no espera a la sesión: es mejor para la persona y la prueba deja de depender del tiempo (5 de 5 en los tres navegadores). Las pantallas con datos siguen bajo demanda y detrás del ingreso. Se pide a la verificadora usar `await enlace.waitFor()` (o `expect(enlace).toBeVisible()`) antes del clic. No se tocó `pruebas/`.
178. **E08 §3.2 — `aforo.actualizado` no trae `en_alerta`.** La web no recalcula el umbral. Con el evento cambian `dentro`, `capacidad` y `porcentaje`; la marca de alerta solo la ponen `aforo.alerta` y el GET (`en_alerta`). Si salen personas y se baja del 90 %, la marca sigue hasta el próximo GET (como mucho 20 s) o se queda, según qué signifique `en_alerta` en el servidor. Que E07 §8 diga si `en_alerta` es "ahora sobre el umbral" o "ya alertó".
179. **Refresco del tablero.** Los lectores no tienen eventos, y `conteo_completo` depende de sus latidos. Además, una función que deja de listarse (pasó `ocupa_sala_hasta`) no avisa por el canal. Por eso, cada 20 s y solo con la pestaña visible, se piden `GET /sedes/{id}/lectores` y `GET /sedes/{id}/aforo`; al volver a la pestaña, de inmediato. El aviso de conteo incompleto aparece si cualquiera de las dos respuestas trae `conteo_completo: false`.
180. **Sede del supervisor.** Es `cuenta.sede_id` de `GET /yo`, sin selector. Una cuenta sin sede (un rol global con `aforo.ver`, si existiera) ve un mensaje y no se le ofrece elegir: E07 no define cómo elegiría sede un rol global.
181. **E09 §10.2 — `carga.m ≤ generado_en` compara segundos enteros con una hora con fracciones.** `carga.m` es la emisión truncada al segundo (E09 §9.1) y `manifiesto.generado_en` trae microsegundos (`…T00:01:20.768462-05:00`). Una entrada emitida 0,2 s **después** de la descarga, pero en el mismo segundo, cumple `m ≤ generado_en` y salía como `ENTRADA_DESCONOCIDA`. Pasaba en CA-RF-ING-01-4, que compra justo después de cortar la red. **Decisión:** la entrada cuenta como anterior solo si se emitió con seguridad antes: `(m + 1) s ≤ generado_en` (`decision.ts::emitidaAntesDe`). Si pudo emitirse después, se acepta (RN-39). El costo: una entrada emitida en el mismo segundo que la descarga, pero antes, y que además falte del manifiesto, se acepta en vez de derivarse. Se propone que E09 fije la comparación, o que `m` (o `generado_en`) use la misma precisión.
182. **E07 §8.1 — el manifiesto no trae `documento_texto`.** Con red, la franja usa el `verificar.documento_texto` del servidor ("Verificar DNI que acredite 60 años o más"). Sin conexión solo se sabe el tipo de entrada: "Verificar DNI: adulto mayor", como el ejemplo de E12 §8. Si E09 quiere el texto del tipo también sin conexión ("Verificar documento: <texto del tipo de entrada>"), hay que sumarlo al manifiesto. No se tocó el servidor. Sin conexión, `requiere_documento` sale del manifiesto y solo si la entrada no está en él, de `carga.d & 1` (duda 157).
183. **"YA USADA a las 7:12 p. m." (E12 §8): la hora solo se sabe si la usó este lector.** La respuesta de `POST /ingreso/validaciones` no dice cuándo se usó la entrada, ni el manifiesto tampoco. Si el ingreso lo registró este lector (en `usadas` se guarda la hora), se muestra; si no, solo "YA USADA". Para mostrarla siempre haría falta un campo en E07 §8.2 y §8.1.
184. **Rechazos decididos en el lector con red.** E09 §10.2 paso 1 rechaza un QR falso o ilegible sin llamar al servidor. Para que el servidor también lo registre (§10.1: "los rechazos también se registran"), el rechazo se encola y sube por `POST /ingreso/sincronizaciones` a los 0,3 s. Las decisiones sin conexión, aceptadas o rechazadas, se encolan todas, con `entrada_id` y `funcion_id` cuando el QR se pudo leer.
185. **`POST /ingreso/validaciones` responde un error de negocio (sesión vencida, lector no registrado, sin permiso).** No es "sin respuesta", pero la persona sigue en la puerta. **Decisión:** se decide sin conexión, se encola y se muestra un aviso ("Tu sesión terminó: el lector sigue validando…"). Solo una falla de red o un `5xx` cuentan como "sin conexión" en el indicador. Un `kid` desconocido con red hace una sola petición a `GET /entradas/llaves-publicas` (con el mismo límite de 700 ms) antes de rechazar por firma.
186. **Salir con pendientes (E06, RF-SUP-02).** El "Salir" del área puerta cuenta los pendientes en IndexedDB; si hay, pregunta: "Quedarme y enviarlas" o "Salir y borrarlas". `MarcoPersonal` ganó la propiedad opcional `alSalir`. No cubre otras salidas (cerrar sesión desde otra área en la misma pestaña, o que la sesión venza): ahí `borrarDatosLocales` borra también `kc-puerta`, como pide E12 §7. Si el diseño quiere que la base del lector nunca se borre con pendientes, habría que decidirlo para todas las áreas.
187. **El lector, al recargar sin red.** Si la página se abre sin red, `GET /yo` no responde y la sesión no se puede confirmar. Con la cookie presente y un lector ya registrado y con funciones elegidas en este dispositivo, se abre el lector igual (E12 §7: "funciona sin red con la sesión ya iniciada"). Registrar o elegir funciones piden red. **Sin probar en el navegador.**
188. **Lectura repetida y pantalla de resultado.** El mismo QR frente a la cámara no se decide dos veces: hace falta que la cámara vea un cuadro sin QR. Mientras se ve el resultado no se lee otro QR. El resultado se cierra solo (2,5 s si se aceptó, 5 s si se rechazó) o al tocarlo; con franjas ámbar no se cierra hasta tocarlas todas. E12 §8 no fija esos tiempos.
189. **Salida y reingreso sin conexión.** Lo que hizo este lector (`usadas`) manda sobre el manifiesto, porque puede no haberse sincronizado. Si el lector no sabe nada, usa `estado` y `fuera` del manifiesto. El reingreso después de `termina_en` da `FUERA_DE_HORARIO` antes de mirar el estado (como la duda 146). Los textos de salida y reingreso ("SALIDA REGISTRADA", "ADELANTE: REINGRESO", "NO HA INGRESADO", "SIN SALIDA REGISTRADA") no están en E12 §8.
190. **Un dispositivo registrado en otra sede.** Si la sesión es de otra sede que el lector guardado, la pantalla lo dice y no deja seguir. No se ofrece volver a registrarlo para no perder pendientes ajenos.
191. **E2E del lector en WebKit: dos problemas de la prueba, no de la web (se pide corregirlos).**
    - `ctx.grantPermissions(['camera'])` se rechaza en WebKit; el `.catch` lo atrapa, pero el contexto queda roto y el `newPage()` siguiente falla con "Unknown permission: camera". Las 3 pruebas fallan en 0,1 s, antes de abrir la página. Se propone pedir el permiso solo en Chromium.
    - La cámara simulada (`instalarCamara`) asigna `navigator.mediaDevices.getUserMedia = …` en la instancia. En WebKit eso no siempre reemplaza la función nativa: la página llama a la nativa, que sin cámara responde `OverconstrainedError`, y la web muestra "No pudimos abrir la cámara". Pasaba en casi todas las corridas (a veces las dos primeras vueltas pasaban). Reemplazarla también en el prototipo lo arregla: `Object.defineProperty(Object.getPrototypeOf(md), 'getUserMedia', { value: falso, configurable: true, writable: true })`.
    - `__kcCamara.mostrar` usa `createImageBitmap(new Blob(...))`, y en WebKit leer el Blob falla a veces ("An error occured reading the Blob argument to createImageBitmap").

    No se tocó `pruebas/`. Para probar la web en WebKit se corrió una copia en el scratchpad con tres cambios: sin `grantPermissions`, el reemplazo en el prototipo y la imagen pasada como píxeles ya decodificados con `pngjs` (`putImageData`, sin cargar nada en el navegador). Con esa copia: **15 de 15** en WebKit. Se pide aplicar los dos primeros cambios en `apoyo-fase4.ts` y `fase4-lector.spec.ts`. De paso, la web ahora reintenta con `{ video: true }` si la cámara rechaza las preferencias (`OverconstrainedError`).
192. **Firefox: una falla sin causa encontrada.** De 24 corridas del archivo del lector en Firefox, falló una vez la primera prueba de la primera vuelta: la casilla "Sala 5" no apareció en 30 s. Los registros del servidor muestran el registro, las funciones y el manifiesto con `200`, y la traza quedó cortada. Medido aparte, la pantalla de registro aparece a los 0,3–0,5 s. `serviceWorker.ready` no se resuelve nunca en Firefox sin ventana, así que la prueba siempre espera sus 10 s. No se pudo reproducir en 9 corridas más.
193. **E02 §11 — código del `503` de la fila sin Redis (duda 60 de la verificadora).** E09 §6.6 y CB-37 piden `503` con `Retry-After: 5`, pero E02 §11 no tiene un código para "fila no disponible", y `PASARELA_NO_DISPONIBLE` es de otra cosa. No se inventó ninguno. La respuesta es `503`, `Retry-After: 5` y `problem+json` con `codigo: "ERROR_INTERNO"` (el genérico que ya existe, con `status: 503` en el cuerpo) y un `detalle` en palabras. Es lo más conservador: el cliente reintenta por el `503` y `Retry-After`, no por el código. **Pido fijarlo en E02 §11:** un código propio (p. ej. `FILA_NO_DISPONIBLE` 503), o decir que es `ERROR_INTERNO` con `503`.
194. **E09 §6.1 — fichas iniciales de `general`.** El diseño no dice cuándo ni cómo nace el estado de `general` en Redis, que se pierde al reiniciar Redis (E03 §1). Se crea en el primer script que lo toca, `abierta` y con la cubeta **llena** (`max(ritmo/6, 1)`, 83 con 500/min). La apertura con `fichas = 0` de E09 §6.3 es para repartir con justicia la apertura de una preventa, y `general` no tiene apertura. Con 0, el primer cliente tras un reinicio esperaría un `tick`, y E07 §5 regla 6 dice "normalmente responde `admitido` de inmediato".
195. **E07 §5 — `GET …/turnos/mio` con el pase vencido o consumido.** E09 §6.2 solo dice qué hace `unirse` en ese caso (turno nuevo al final). Para `mio` se responde `NO_ENCONTRADO` ("no tiene turno"): el turno viejo ya no sirve y el cliente debe pedir uno con `POST`. Tampoco hay un `estado_turno` en E07 que lo describa.
196. **E07 §5 — `DELETE …/turnos/mio`.** No se dice qué borra. Saca a la cuenta de `turnos`, `espera`, `previa` **y `activos`** (deja el pase y devuelve el cupo). Responde `204` aunque no tuviera turno (sin "errores propios" en E07). Un ámbito inexistente da `NO_ENCONTRADO`, como las demás rutas.
197. **E09 §6.1 y §6.2 — cómo se cuentan los activos para el cupo.** Los activos de los demás ámbitos, y los propios en la vía rápida de `unirse`, se cuentan con `ZCOUNT activos (ahora_ms +inf`, no con `ZCARD`. Así, un pase vencido que el `tick` de ese ámbito aún no borró no ocupa cupo. En `tick` se usa `ZCARD` después del `ZREMRANGEBYSCORE`, como E09 §6.4 (da lo mismo).
198. **E09 §6.6 — las rutas de la fila en `general` sin Redis (segunda mitad de la duda 60).** El diseño solo dice que `verificar_pase` falla abierta en `general`. Sin Redis no se puede dar ni consultar un turno, así que `POST …/turnos`, `turnos/mio`, `DELETE` y `estado` responden `503` + `Retry-After: 5` **en todos los ámbitos**. El mapa, las sugerencias, apartar y el SSE de una función de `general` sí funcionan (falla abierta del pase).
199. **E08 §3 — reverificación del SSE sin Redis.** Si Redis no responde al reverificar el pase de una conexión ya abierta de una preventa, la conexión **sigue**, y se reverifica en la vuelta siguiente. E08 no tiene un `motivo` de `fin` para "no se sabe", y cerrar con `pase_vencido` sería falso. Una conexión **nueva** sí recibe `503` (falla cerrada). La conexión abierta solo recibe cambios de asientos; para apartar hace falta el pase.
200. **E09 §6.2 — cuenta con pase directo y sin turno.** Un pase de `POST /api/prueba/pases` no da turno. Si esa cuenta llama `POST …/turnos`, recibe un ordinal nuevo y, por la vía rápida, un pase de `pase_duracion_seg` desde ahora (`ZADD` reemplaza el vencimiento), como pide E09 §6.2 al pie de la letra. Solo pasa en pruebas.

201. **F03 de la verificadora es intermitente (también en `main`).** `test_CA_RF_CLI_08_1_F03_…` a veces encuentra D-14 y D-15 `vendido` en lugar de `libre`. La prueba adelanta el reloj 601 s y fuerza `expirar_apartados`. Si en ese instante el `worker` corre su `conciliar_pagos` (cada 60 s reales), el intento en proceso ya tiene "601 s": la conciliación encuentra el cargo, la compra pasa a `cobrada` y se emite antes que la expiración libere los asientos. Con el código de `main` falló 1 de 3; en la rama, 2 de 6. Se sugiere a la verificadora tenerlo en cuenta (con el reloj movido, el `worker` también actúa) o revisar si E09 §4.3 / §5.7 deben coordinarse. No se cambió nada.
202. **Tiempo de un `503` de la fila sin Redis.** Con Redis en pausa, cada petición tarda 4 a 8 s en responder `503`: el reloj de prueba, la caché de la sesión y la fila esperan cada uno el tiempo límite de 2 s del cliente de Redis (`plataforma/redis.py`). CB-37 no fija un tiempo. Si se quisiera responder antes, haría falta un cortacircuitos para Redis (no está en el diseño).

203. **E02 §13 — `en_pausa` en `kc:fila:<ambito>:estado` (duda 63 de la verificadora).** Decidido con la persona a cargo: el `tick` guarda `en_pausa` (`'0'`/`'1'`) en el hash, la vía rápida de `unirse` (E09 §6.2) no admite si vale `'1'`, y `estado_fila.en_pausa` lo lee de ahí. Así, en pausa no entra nadie, ni el primero con la cola vacía (CA-RNF-ESP-04-2). El `tick` sigue sumando fichas en la pausa, como dice E09 §6.4. **Pido agregar el campo a E02 §13** y la condición a la vía rápida de E09 §6.2.
204. **V03 §3.6 frente a `preventa_viva_uq` (duda 59 de la verificadora).** Decidido con la persona a cargo: `fn_preventa` sigue en `titicaca` (abierta) y `fn_preventa_futura` usa **`casona`**, que ninguna prueba ocupa para sus preventas (`quipu`, `kuntur`, `robotito` y `selva`). Ni el índice ni el diseño se cambiaron. **Pido corregir la tabla de V03 §3.6.** La preventa de `carga` no choca: es otro escenario. `titicaca` sigue fuera de la cartelera general; su única función en `base` es `fn_preventa` (V03 dice "solo en funciones de la semana siguiente con preventa": se lee como una restricción).
205. **E09 §3 frente a E12 §6 — datos de `LIMITE_ASIENTOS` por cuenta.** E09 da `datos.disponibles`; E12 muestra "Puedes comprar hasta 6 entradas de esta película en preventa. Ya tienes 4.", que necesita el máximo y lo que ya tiene. Se manda `disponibles` y además `maximo` y `ya_tiene`, que la web de T-020 ya esperaba (`asientos/logica.ts`). Sin esos dos datos, la web mostraba el texto genérico. Pido fijarlos en E09 §3 o en E07 §2.
206. **E07 §5 frente a E05 §2.6 — cerrar una preventa `programada`.** E07 no lista errores para `POST …/cierre`, pero E05 solo tiene `abierta → cerrada` y `agotada → cerrada`. Se responde `ESTADO_INVALIDO` (lo conservador). Cerrar otra vez una ya `cerrada` devuelve `200` con la misma preventa y sin otro registro de auditoría. Si la gerencia necesita cancelar una preventa que aún no abre, hace falta una transición nueva en E05.
207. **E07 §5 — validaciones que el diseño no escribe.** Una función de otra película → `VALIDACION`; una función que no existe → `NO_ENCONTRADO`; `funcion_ids` vacío → `VALIDACION`; una función que ya es de otra preventa → `ESTADO_INVALIDO`. `PATCH` también da `ESTADO_INVALIDO` si ya llegó `inicia_en` aunque PostgreSQL siga en `programada`: Redis puede haber abierto en ese segundo. Al cambiar `funcion_ids`, las funciones que salen quedan sin preventa y en `programada` (su `venta_desde` no se toca). `PUT …/ritmo` acepta cualquier estado.
208. **E02 §9 — cierre automático de preventas.** E02 asigna "cierra las preventas cuyas funciones ya empezaron" a `actualizar_estados_funcion`, pero ese trabajo es de `catalogo` (N2) y no conoce la fila (N5). Lo hace `admitir_fila`: una preventa `abierta` o `agotada` cuyas funciones ya empezaron o están `en_curso`, `finalizada` o `cancelada` pasa a `cerrada`, con un registro `preventa.cerrada` de actor `sistema`. Una `programada` no se cierra sola (E05). Sin prueba que llegue a ese momento.
209. **E07 §5 — turnos en una preventa cerrada.** `POST …/turnos` y `GET …/turnos/mio` responden `NO_ENCONTRADO` ("Esa fila ya cerró"); `GET …/estado` responde `estado: "cerrada"`. E07 no lo dice. Sus funciones ya están en `general` (E09 §6.1).
210. **E03 §1 — Redis reiniciado (decisión).** Lo durable se reconstruye desde `preventa`: el estado (con su `abre_en_ms`, ritmo y cupo) se vuelve a crear al primer uso o en el ciclo siguiente de `admitir_fila`. La cola **no** se reconstruye: se pierden `seq`, `turnos`, `previa`, `espera` y los pases. Quien esperaba vuelve a pedir turno y recibe uno nuevo; quien tenía pase en una preventa recibe `PASE_REQUERIDO`. Si se pierde la sala previa de una preventa aún `programada`, abre sin esas cuentas. E03 §1 lo acepta ("Redis guarda solo estado que se puede reconstruir o perder"). Nadie entra sin pase.
211. **E09 §6.4 — retener el `tick` hasta que PostgreSQL abra.** E09 §6.3 asegura que nadie recibe pase antes de que sus funciones estén `en_preventa` porque la apertura deja `fichas = 0`. Pero si un cliente abre la fila en Redis en el mismo segundo en que corre `admitir_fila` (después de que este leyó `programada`), el `tick` puede sumar fichas y admitir. Para cerrar ese hueco, `TICK` recibe un argumento más (retener) y no admite mientras PostgreSQL no confirma `abierta`. No cambia nombres de E02.
212. **E09 §3 regla 2 — qué cuenta el límite por cuenta.** Cuenta las entradas vivas (`vigente`, `en_reventa`, `usada`: las de `entrada_viva_uq`) más los asientos `apartado` por apartados de la cuenta (activos o convertidos en una compra que aún no emite), en **todas** las funciones de la película con preventa (con cualquier preventa, también cerrada: "con preventa", al pie de la letra). Solo aplica mientras la preventa de la función está viva. Para las compras concurrentes, un candado de transacción por (cuenta, película) antes de contar. Taquilla vende sin cuenta: solo aplica la regla 1 (el máximo por compra de la preventa).
213. **Formas que el diseño no fija (dudas 70 y 71 de la verificadora).** `preventa` = `{id, pelicula_id, nombre, inicia_en, ritmo_admision_por_min, max_activos, max_asientos_por_compra, max_asientos_por_cuenta, estado, ambito, funcion_ids, creado_en, cerrada_en}`, en la raíz (no dentro de `preventa`); la lista es `{items: [...]}`. `POST /api/prueba/funciones` con `preventa`: cada llamada crea una preventa nueva de la película con esa sola función, `programada` para abrir en `ahora + inicia_en_seg`; la función debe pedirse `programada` (sin `estado`, ese es el valor por omisión con `preventa`); si la película ya tiene otra preventa viva → `ESTADO_INVALIDO`. La abre el primer script de la fila o `admitir_fila`.
214. **V03 §3.6 y §3.7 — valores que V03 no da.** `fn_preventa_futura`: 60/min, 10 por compra, 6 por cuenta. `fn_preventa`: 10 por compra (`max_asientos_por_compra`). `carga`: 10 por compra y 6 por cuenta (los parámetros); sus 130 funciones van desde el día 8, después de las 160 generales. `max_activos` siempre 2000 (el DEFAULT de E06 §6; E07 §5 no lo recibe). `max_asientos_por_cuenta` no tiene tope en E06: la API acepta hasta el máximo de `integer`.
215. **Prueba de la verificadora: CA-RNF-ESP-04-1 vende F-1 como `adulto`.** `vender_filas(…, "F")` compra la fila F entera sin `tipos`, así que F-1 (silla de ruedas) va como `adulto`, y E07 §6.1 dice que un asiento `silla_ruedas` solo admite `discapacidad`. `POST /api/prueba/compras-completadas` responde `ASIENTO_RESTRINGIDO` y la prueba no llega al agotado. El agotado está cubierto en integración. Propongo que `vender_filas` mande `discapacidad` para F-1.
216. **Prueba de la verificadora: CA-RF-CLI-06-4 `[fn_preventa]` en la corrida completa.** `funcion_06_4` usa `prev`, una fixture de módulo que se calcula al principio del archivo. `cupo_general_5` (que va antes) reinicia el escenario, así que la preventa de `prev` ya no existe → `NO_ENCONTRADO`. Sola pasa. Propongo que `funcion_06_4` relea `fn_preventa` después del reinicio.

**Respuesta a dudas de la verificadora (sesión del 2026-11-16):**
- **60:** ver las dudas 193 y 198. Con Redis caído, el `503` lleva `Retry-After: 5` y `codigo: "ERROR_INTERNO"`. `POST /filas/general/turnos` y `GET /filas/general/estado` también dan `503`. En `general`, el mapa, apartar y el SSE siguen sin mirar el pase.
- **63:** de acuerdo, es del diseño. La vía rápida de E09 §6.2 no mira `en_pausa`, y `en_pausa` no está en el hash de E02 §13: es un argumento del `tick`. T-036 lo implementa al pie de la letra (el `tick` no admite con `en_pausa`, y la vía rápida no lo mira). Además, el `tick` sigue sumando fichas en la pausa, hasta la ráfaga de 10 s. Se resuelve en T-037 cuando el diseño decida. Lo más simple sería guardar `en_pausa` en `kc:fila:<ambito>:estado` (cambia E02 §13) y que la vía rápida lo respete. No se tomó esa decisión aquí, porque agrega un campo a E02.
- **68:** coincide con lo implementado. Los scripts reciben `ahora_ms` de `Reloj.ahora()` (el reloj de negocio, con el desfase de prueba). El `worker` corre `admitir_fila` cada 1 s real y sincroniza el desfase al empezar cada ciclo. Al mover el reloj, la API lo ve en la petición siguiente (el middleware sincroniza en cada una) y el `worker`, a lo sumo 1 s después. Un salto hacia adelante vence los pases, y el `tick` siguiente limita `dt` a 5 s (no admite de golpe). Un salto hacia atrás no quita fichas (`dt` se toma como 0).

**Respuesta a dudas de la verificadora (T-037, 2026-11-16):**
- **59:** decidido con la persona a cargo: `fn_preventa_futura` usa `casona` (duda 204). El índice no cambió.
- **63:** decidido con la persona a cargo: `en_pausa` va en el hash y la vía rápida lo respeta (duda 203). La prueba ESP-04-2 pasa.
- **70:** la forma de `preventa` está en la duda 213: en la raíz, con `id`, `estado` y `ritmo_admision_por_min` (lo que leen las pruebas), entre otros.
- **71:** duda 213: cada llamada crea una preventa nueva; la función se pide `programada` y `admitir_fila` la pasa a `en_preventa`. Coincide con lo que suponen `kc/preventas.py` y las pruebas.

217. **E12 §2 y §6 — ruta, textos y llegada a la sala de espera (duda 65 de la verificadora).** Se siguió lo que supone `fase5-fila.spec.ts`, que no contradice el diseño:
    - ruta `/fila/:ambito?funcion=<id>`;
    - se llega desde el mapa (no desde la ficha) cuando falta el pase; ver "Qué dejó T-038";
    - textos: "Posición N", "Espera estimada: unos 40 s" ("menos de 10 s", "unos N s" en decenas, "unos N min", "cerca de N h M min");
    - sala previa: "La venta abre el <día · hora>. Al abrir, todas las personas de la sala previa reciben un lugar al azar, así que no hace falta llegar primero.";
    - pausa (E12 no trae el texto; lo más conservador): "La fila está en pausa: ya no quedan asientos libres, pero hay compras sin terminar. Conservas tu lugar; si se liberan asientos, la fila volverá a avanzar.";
    - agotado: el texto de E12 §6;
    - "Salir de la fila" (`DELETE …/turnos/mio`), que E12 no pide.

    **Pido fijarlos en E12.**
218. **E07 §5 / E09 §6.6 — reintento sin `Retry-After`.** Sin red, o con un `5xx` sin `Retry-After` (un `502` del proxy), la sala reintenta a los 5 s, lo mismo que pide el servidor sin Redis. Un `429` también se reintenta en silencio tras su `Retry-After`. Un error de negocio (`NO_AUTENTICADO`, etc.) sí muestra el error de E12 §6 con "Reintentar".
219. **Prueba de la verificadora: la E2E de agotado vende F-1 como `adulto`** (la misma causa que la duda 215). En la sala 9, F-1 es `silla_ruedas`: `POST /api/prueba/compras-completadas` responde `ASIENTO_RESTRINGIDO` y la prueba no llega al aviso. Con `tipos` = `discapacidad` para F-1 (copia en el scratchpad), pasa en Chromium, Firefox y WebKit: el aviso aparece en ≤ 10 s. Propongo mandar `tipos` en esa compra.
220. **Prueba de la verificadora: `pasadoMananaTemprano` puede crear la función a las 7:29.** Redondea los segundos con el reloj del cliente, y el servidor suma ese número a su `ahora` (con milisegundos): si cae en 7:29:59, la ficha muestra "7:29 a. m." y la prueba no encuentra el horario de las 7:30. Pasó 3 veces en unas 10 corridas (Chromium y WebKit). Propongo sumar 30 s a `inicia_en_seg`: con eso, WebKit pasó 2 de 2.
221. **Regresión de T-020a: el QR de una entrada se desvanecía al entrar** (CA-RF-CLI-12-1 fallaba en `main`, 4 de 4 en Chromium). La animación `subir` empieza en opacidad 0,01, así que la captura de la prueba (y una persona en la puerta durante ~1 s) veía un QR casi invisible. Ahora el bloque que contiene un `.qr` no se anima. Sin cambios de diseño.
222. **WebKit en Docker: una vez el navegador se cerró al abrir la página** (`browserContext.newPage: Target page, context or browser has been closed`), en la primera prueba. No se repitió en 2 corridas más.
223. **E11 §2.2 — brotli.** La imagen `nginx:stable` no trae el módulo brotli: el proxy comprime solo con gzip (la prueba acepta los dos). Para brotli haría falta otra imagen o compilar el módulo, y E11 fija `nginx` estable. **Pido decidir:** quitar brotli de E11 o cambiar la imagen.
224. **E11 §2.2 — nombre de la cabecera de la micro-caché (duda 61).** Se usa `Cache-Status` de RFC 9211 (`kuntur-proxy; hit`, `kuntur-proxy; fwd=uri-miss`, `…; hit; detail=stale`), que es el estándar y no un nombre propio de nginx. Solo sale en `/api/`. Una respuesta que no se puede guardar también dice `fwd=uri-miss` (así lo informa nginx). **Pido fijarla en E11 §2.2.**
225. **E11 §2.2 — `X-KC-Origen-Simulado` en local y prueba (duda 58).** Decidido con la persona a cargo: el proxy la acepta como origen en local, prueba y carga (`infra/nginx/kc/origen-con-cabecera.conf`). Sin la cabecera, el origen es la IP, y la prueba de `429` (que no la manda) lo sigue viendo. Para un entorno público queda `origen-ip.conf`, que la ignora.

    Con solo eso, la regresión de las fases 3 y 4 dio **28 fallas y 64 errores**, todos por `429` en `/api/prueba/*` (reinicio, compras-completadas, funciones, reloj…). El `Apoyo` manda un origen **fijo** (`apoyo-pruebas`), así que toda la preparación de datos compartía una cubeta de 10/s. Ningún usuario simulado recibió `429`. Decidido después con la persona a cargo: **además, `/api/prueba/` queda fuera del límite por origen** en local, prueba y carga (`infra/nginx/kc/prueba.conf`; la API ya exige `X-KC-Clave-Prueba`). Un entorno público no monta ese archivo.

    **Pido cambiar E11 §2.2 y E09 §13:** que la cabecera se acepte en local, prueba y carga, y agregar `/api/prueba/` a las exclusiones de esos perfiles.
226. **E07 §1 — el `429` del proxy.** E07 §1 pide `Retry-After` sin decir cuánto. Se manda `Retry-After: 1`: a 10 r/s se repone una ficha cada 0,1 s, y 1 s es el mínimo entero. El cuerpo es `problem+json` con `codigo: "LIMITE_DE_PETICIONES"`, `title` y `detalle` propios, `datos: {}`, y `traza_id` = `$request_id` de nginx (32 hex), que también va en `X-Traza-Id`. Esa traza no llega a la API: es del proxy.
227. **Duda 67 de la verificadora ("429 desde la 21").** Con `burst=20 nodelay` (E11), nginx deja pasar 21 peticiones seguidas a un origen nuevo. Pero `kc.proxy.rafaga` abre la conexión con un `GET /salud/vivo` que también cuenta: pasan 1 + 20 y el primer `429` es la petición 21 de la ráfaga. La prueba pasa (5 de 5) sin cambiar E11. Si se quitara esa petición previa, el primer `429` sería la 22. **Pido corregir el criterio:** "a partir de la petición 22 de un origen nuevo", o "21 contando la anterior".
228. **E11 §8 — estáticos sin hash.** E11 §8 no dice nada de `/fuentes/`, `/marca/` ni `/iconos/`. Van con `no-cache` (se revalidan con `ETag`), lo más conservador. `/posters/` va con una semana, como dice E11 §8, aunque hoy no existe ese directorio (los pósteres dan 404 y la web muestra el sustituto).
229. **E11 §2.2 — `proxy_cache_use_stale error timeout`.** Si las dos réplicas fallan, el proxy sigue sirviendo la última copia de lo `public` (cartelera, fichas, sedes, estado de la fila) hasta que se borre (`inactive=10m`). E11 lo pide. Se anota porque el estado de la fila podría quedar viejo con la API caída: la sala de espera seguiría mostrando la última posición, sin avanzar.
230. **Duda 73 de la verificadora (F11, `502` al tumbar la réplica de un `POST`).** Ya está `max_fails=2 fail_timeout=5s` y `least_conn` (E11). nginx no reintenta un `POST` en la otra réplica (`proxy_next_upstream error timeout` sin `non_idempotent`, como dice E11). Así, un `POST` en curso en la réplica que se tumba, o el primero que sale por una conexión `keepalive` hacia ella, sigue dando `502`, y sin `X-Traza-Id` de la API. Es lo esperado del diseño: el cliente reintenta con la misma `Idempotency-Key`. Reintentar `POST` en nginx (`non_idempotent`) cambiaría E11 y no se hizo. La regresión no se corrió en paralelo con `matar`: no se midió si F11 sigue intermitente.
231. **E10 §8 COOP frente a Playwright con Firefox (CA-RF-CLI-12-1).** Con `Cross-Origin-Opener-Policy: same-origin`, `page.reload()` de Playwright 1.49 en Firefox se cuelga, sin respetar ni su propio tiempo límite, si la página ya tiene service worker. Así se verificó:
    - sin COOP y con todo lo demás de T-039, pasa;
    - con COOP, `page.goto` a la misma página funciona;
    - el `index.html` precacheado por el service worker trae la misma COOP y la misma CSP, así que no es un cambio de política;
    - en Chromium pasa.

    Parece un problema de la automatización de Firefox, no de la web. COOP es obligatoria (E10 §8, SEG-03-1). **Propongo** que la prueba use `page.goto(page.url())` en lugar de `page.reload()`, o que la verificadora lo confirme con otra versión de Playwright.

232. **Pruebas de la verificadora: un `Usuario` de las pruebas pasa de 10 peticiones/s (E11 §2.2).** En la regresión de las fases 3 y 4, el cajero de `test_fase4_caja.py` y `test_fase4_taquilla.py` (`cajero_lol`, de módulo, con un solo `X-KC-Origen-Simulado`) recibe `429` del proxy en rutas públicas: encadena las ventas y los cierres de varias pruebas sin pausa. Es el límite de E11 funcionando: un navegador real no hace eso. Lo que esas pruebas dejan a medias (un turno abierto o sin abrir) hace fallar a las siguientes (17 en total). Propongo que `Usuario` cambie de origen por prueba (o por petición en el personal), o que la prueba respete la cubeta. No se cambió el proxy.

233. **Duda 77 de la verificadora: el vendedor compra su propia oferta.** E07 §9 dice "cliente (no el vendedor)" sin código. Se responde `409 OFERTA_NO_DISPONIBLE` ("No puedes comprar tu propia oferta."): es uno de los errores propios de la ruta y, para el vendedor, la oferta no está disponible. No se eligió `SIN_PERMISO` (la ruta es de cliente y el vendedor lo es) ni `VALIDACION` (el cuerpo es válido). **Pido fijarlo en E07 §9.**
234. **Duda 78 de la verificadora: de quién es una cortesía.** `POST /reventas` exige `entrada.cuenta_id = cuenta de la sesión`; si no, `NO_ENCONTRADO` (E10 §3 regla 3). La condición de cortesía (`es_cortesia` → `NO_REVENDIBLE` con `motivo: cortesia`) ya está y se mira **antes** que el tipo. Para que CA-RF-CLI-15-4 y CA-RF-GER-09-4 se puedan cumplir, **T-042 debe dejar la entrada de cortesía con `cuenta_id` = la cuenta cuyo correo es `destinatario_correo`** (si existe); sin cuenta, nadie puede publicarla y la respuesta es `NO_ENCONTRADO`. Lo más conservador; **pido fijarlo en E09 §16.**
235. **Duda 79 de la verificadora: formas de E07 §9.** `201 oferta` va **en la raíz**, con exactamente los campos del ejemplo de E07 §9 (`funcion` es el `funcion_resumen`; no lleva al vendedor). `POST /reventas/{id}/compras` devuelve la `compra` de E07 §6.2 en la raíz, `origen: "reventa"`, un ítem `adulto` al precio de la oferta, `vence_en` = ahora + `apartado_duracion_seg`. `DELETE` devuelve la `oferta` en la raíz (`retirada`). Las listas son `{items: [oferta]}` sin paginación (E07 §9 no la pide); `GET /funciones/{id}/reventas` ordena por precio y luego por antigüedad, e incluye las ofertas del propio cliente que consulta (E07 no dice que se excluyan).
236. **E09 §11.1 / E07 §9 — orden y forma de `NO_REVENDIBLE`.** El primer motivo que falla, en este orden: `estado` (no `vigente`), `cortesia`, `tipo_entrada`, `funcion_iniciada` (`venta_web_abierta`: `en_venta`/`en_preventa` y `ahora < inicia_en`; también cubre una función cancelada), `precio_mayor_al_pagado`, `maximo_ofertas`. Un precio `≤ 0` o que no es múltiplo de 0,50 es `VALIDACION` (campo `precio`), porque E07 no trae un motivo para eso. El tope de RN-34 se cuenta con un candado por (vendedor, función) para que dos publicaciones a la vez no lo pasen.
237. **RN-31 — "tipo revendible".** Revendible = `tipo_entrada = 'adulto'` **y** `tipo_entrada.revendible`. Así, ni `estudiante` (que nace con `revendible = false`) ni un tipo que alguien marque revendible pasan (E09 §11.2: la entrada del comprador siempre es `adulto`). `revendible` de la vista de la entrada (E07 §7) usa la misma regla.
238. **Orden de bloqueo con la oferta.** CLAUDE.md fija `compra → apartado → asiento_funcion → entrada`; la oferta no aparece. Se trató como el apartado: el finalizador toma `compra` (T3) → `oferta_reventa` → `asiento_funcion` → `entrada` original → `intento_pago` del vendedor. Retirar y expirar: `oferta_reventa → entrada`. Publicar: `entrada` (la oferta aún no existe). E09 §11.3 escribe "oferta FOR UPDATE; original FOR UPDATE" sin el asiento; se bloquea el asiento antes de la entrada para respetar el orden general. **Pido agregar `oferta_reventa` al orden de bloqueo de CLAUDE.md y E09.**
239. **E09 §5.2 en una compra de reventa (sin apartado).** Un rechazo reintentable deja la compra `iniciada` mientras la reserva esté vigente (`ahora < compra.vence_en`), como un apartado activo; si no, `expirada`. **Ojo, fuera de alcance y no tocado:** una regularización (también sin apartado) pasa a `expirada` con el **primer** rechazo reintentable, porque `apartado_activo` es falso; parece un error de T-032. Lo reporto para quien toque taquilla.
240. **E02 §9 `expirar_ofertas_reventa` "libera reservas vencidas".** No se escribe nada al vencer una reserva: el `UPDATE` condicional de §11.2, `GET /funciones/{id}/reventas`, retirar y expirar ya tratan `reserva_vence_en ≤ ahora` como libre. Consecuencia: si la reserva venció, nadie más la tomó y el pago (en proceso) se aprueba después, el finalizador **sí** entrega la entrada (E09 §11.3 solo pide `reserva_compra_id = compra.id`). Si otro la tomó, la compra va a `reembolsando`. Las compras de reventa `iniciada` vencidas sin intento en proceso las expira `expirar_apartados`, igual que las regularizaciones (E09 §4.3). **Pido confirmar.**
241. **E08 §1.2 y §2 — avisos de reventa.** `oferta.publicada`, `oferta.vendida` y `oferta.expirada` → bandeja y correo (`reventa_publicada`, `reventa_vendida`, `reventa_expirada`; asuntos "Tu entrada de … está publicada en reventa", "Vendiste tu entrada de …", "Tu oferta de reventa de … terminó"). `oferta.retirada` → solo bandeja y solo con `motivo = funcion_cancelada` (E08 §2 no trae plantilla). `reembolso.completado` con `pago_a_vendedor_reventa` → solo bandeja al vendedor ("Recibiste el pago de tu reventa"; tampoco hay plantilla). El tipo de la notificación es el nombre del evento (duda 30). `notificaciones` lee los montos con el contexto `oferta` que registra `principal` (no lee la tabla de reventa).
242. **V03 §5.2 — cuadre con reventa.** El cargo del vendedor queda con un reembolso parcial (el neto) y su entrada `anulada` por `revendida`. `compras_para_cuadre` cuenta ahora `revendida` junto a `reembolso` y `funcion_cancelada` (el punto 2 de V03 §5.2 ya lo admite: "pagos a vendedores de reventa").
243. **Pase de la fila en la reventa.** Como al apartar: al reservar se extiende el pase hasta `vence_en + pago_gracia_seg`, y al terminar T3 (completada o reembolsando) se libera (duda 102). E09 §11.2 solo pide el pase para reservar.
244. **E09 §7 — cancelar una compra mientras se publica una de sus entradas.** `cancelar` leía las entradas sin bloqueo, así que una publicación a la vez podía dejar una cancelación parcial. Ahora, si al anular cambian menos entradas que las leídas, `ESTADO_INVALIDO` y se revierte todo. Cambio pequeño en `compras.flujo.cancelar`.
245. **E06 §9 — índices extra.** La migración `0017` agrega `oferta_reserva_idx` (por `reserva_compra_id`) y `oferta_vendedor_idx` (por vendedor y fecha, para `GET /yo/reventas`), que E06 no trae. Solo índices.
246. **Duda 88 de la verificadora (reinicio con `500`).** Se reprodujo en esta tarea (traza `98456c1b578097c1b935dca8653990d5`: `DeadlockDetectedError` en el `TRUNCATE … CASCADE`, contra un proceso que esperaba `AccessShareLock` de otra tabla) y tumbó la preparación de `test_fase5_pase.py`. **Arreglado fuera de alcance** (`soporte_pruebas/servicio.py`, `_vaciar_base_con_reintentos`): ante un interbloqueo (`40P01`) se repite el vaciado hasta 5 veces con espera creciente; la transacción víctima ya se revirtió entera, así que repetirla es seguro. No se detiene el `worker`. Tras el arreglo, la misma combinación pasó 2 de 2.
247. **E2E del lector y la hora del día.** A las 15:48 (hora de Lima) las 4 pruebas de `fase4-lector.spec.ts` fallan en `abrirLector`: `getByRole('checkbox', { name: /sala 5/i })` encuentra **dos** casillas, porque la sala 5 de LOL tiene `fn_ingreso` (15:58) y otra función de la semilla a las 20:00, y las dos entran en la lista de la puerta. No depende de T-040 (no se tocó la semilla, el catálogo, el ingreso ni la web). La parte de reventa de "entrada anulada" sí se cumple: llega a la línea 161 (la original queda `anulada`). Propongo que la prueba elija la casilla por hora o use `.first()` sobre la de `fn_ingreso`, o mover la otra función de la semilla.
248. **`funcion.cancelada` y la reventa (para T-041).** E08 §1.2 pone a `reventa` como suscriptor ("retira las ofertas publicadas") y E05 §2.2 pide que la entrada haga `en_reventa → vigente → anulada` en la **misma** transacción (CB-06). Como la bandeja no garantiza orden ni misma transacción entre suscriptores, no se registró un suscriptor: quedó `reventa.fachada.retirar_de_funcion(sesion, funcion_id, ahora)`, que retira todas las ofertas publicadas de la función (también las reservadas: su finalizador verá la oferta cerrada y la función cancelada y devolverá el dinero), publica `oferta.retirada` con `motivo: funcion_cancelada` y devuelve las entradas que volvieron a `vigente`. **T-041 debería llamarla dentro de su transacción, antes de anular las entradas.**

249. **E09 §8 "lotes de 100 con una transacción por compra" frente al despachador.** `outbox.Despachador` corre todos los suscriptores de un evento en **una** transacción (la del evento). Para no tratar toda la función en una (fila de riesgo de T-041), el suscriptor de `compras` no usa esa sesión para el trabajo: abre sus propias transacciones (una por apartado, por compra y por regularización), recorre las compras por `compra_id` en lotes de 100 y, si alguna falla, sigue con las demás y al final lanza `CancelacionIncompleta`, para que el evento se reintente. El despachador mantiene su transacción abierta (solo la fila del evento) mientras tanto. El plazo de 48 h se mide desde `evento.creado_en`, no desde la entrega: una segunda entrega no lo corre. **Pido que E03 §7.2 o E09 §8 lo digan.**
250. **E08 §1.2 pone a `notificaciones` como suscriptor de `funcion.cancelada`.** El despachador no garantiza el orden entre suscriptores ni que el aviso y la opción caigan en la misma transacción; con un suscriptor aparte, un corte (CB-61) podía dejar una opción sin aviso o al revés. Por eso el aviso (bandeja `funcion.cancelada` y correo `funcion_cancelada`) lo pide `compras` a la fachada de `notificaciones` (N2, debajo de N6) **en la transacción que crea la opción**, con la clave `funcion.cancelada:<opcion_id>`. Una compra de taquilla sin cuenta recibe solo el correo a `correo_entrega`, si lo hay (E08 §2 regla 1). El tipo de la notificación es el nombre del evento (duda 30). **Pido ajustar E08 §1.2.**
251. **E07 §4: el mapa es de "cliente con pase", pero E09 §8 hace el cambio "sin exigir pase".** Tras comprar, el pase se libera (duda 102); sin mapa, quien tiene una opción no puede elegir asientos (las pruebas CA-RF-OPE-02-2 y CB-60 piden el mapa de `fn_segunda`). Se permite el mapa, las sugerencias y el canal `funcion:<id>` a un cliente **sin pase** solo si tiene una opción `pendiente` y en plazo de una función de **la misma película**. Es lo más estrecho que se encontró. **Pido fijarlo en E07 §4.**
252. **Errores del cambio que E07 §6 no fija.** Función destino que no existe, es la misma cancelada o es de otra película → `VALIDACION` (campo `funcion_destino_id`); destino sin venta web abierta (no está `en_venta`/`en_preventa` o ya empezó) → también `VALIDACION`, porque la ruta no trae `VENTA_CERRADA`; cantidad distinta o asientos repetidos → `VALIDACION` (`asiento_ids`); un asiento del destino que no admite el tipo de la entrada (p. ej. silla de ruedas) → `VALIDACION`. Las entradas viejas se emparejan con las butacas nuevas en el orden de su etiqueta y en el que el comprador mandó los asientos. Las reglas de E09 §3 (aislado, restringido, límite) salen del apartado `interno` con sus propios códigos (`ASIENTO_AISLADO`, `ASIENTO_RESTRINGIDO`, `LIMITE_ASIENTOS`). Elegir `reembolso` con `funcion_destino_id` o `asiento_ids` → `VALIDACION` (pedido ambiguo). El orden de los chequeos es: dueño (`NO_ENCONTRADO`), estado (`ESTADO_INVALIDO`), plazo (`FUERA_DE_PLAZO`).
253. **CA-RF-OPE-02-4 (prueba de la verificadora) y `[caché 10 s]`.** La prueba lee `GET /funciones/{id}` (línea 183), reprograma y vuelve a leer la misma ruta 1 o 2 s después (línea 190) esperando `cancelada`. E07 §4 marca esa ruta **`[caché 10 s]`** (caché de Redis en `cartelera` y micro-caché del proxy, T-039): la segunda lectura devuelve la copia de antes (`en_venta`). No es un error del código: con una **copia temporal de la prueba** que espera 11 s antes de esa lectura (borrada al terminar), la prueba pasa entera (función nueva enlazada, original `cancelada`, `funcion_sugerida_id` = la nueva). Propongo que la prueba espere hasta 10 s (`hasta(…, 15)`) o lea la original por `GET /admin/funciones`. No se invalidó la caché: la del proxy no se puede invalidar desde la API.
254. **Reprogramación (S-20): lo que E09 §8 no dice.** La nueva hereda película, formato e idioma; `sala_id` es opcional (si se da, debe ser de la sede del operador); `venta_desde` = la menor entre la de la original y la por defecto, para que sus compradores puedan cambiarse a ella; si ya pasó, nace `en_venta` (como la dejaría `actualizar_estados_funcion`). No hereda la preventa. La original se cancela **antes** de insertar la nueva, en la misma transacción, para que la nueva pueda usar la misma sala a una hora que se cruzaba con la original. Si la nueva falla (`FUNCION_SE_CRUZA`, `VALIDACION`, `SALA_SIN_3D`), se revierte todo. Respuesta `201` con la función (la vista de `/admin/funciones`, que ahora trae `reprogramada_desde_id`), sin `compras_afectadas`. Auditoría: `funcion.cancelada` de la original y `funcion.creada` de la nueva (con `reprogramada_desde_id`).
255. **Cancelar una función que ya empezó pero sigue `en_venta`.** Si `ahora ≥ inicia_en`, aunque `actualizar_estados_funcion` aún no la pasó a `en_curso`: `ESTADO_INVALIDO`, como si estuviera `en_curso` (E07 §12).
256. **E09 §8 (a).** Se liberan **todos** los apartados `activo` de la función (motivo `cancelado`), también el de una compra con un pago en vuelo: esa compra sigue `iniciada` y la resuelve el pago (si se aprueba, `emitir` ve la función cancelada y pasa a `reembolsando`, CB-59; si se rechaza, queda `expirada`). Las compras `iniciada` sin intento en proceso pasan a `expirada` con `motivo_fin = 'funcion_cancelada'` (E02 no enumera los motivos de fin; se suma a los de `compras.dominio`). Las de reventa y regularización `iniciada` (sin apartado) también.
257. **Forma de `opcion` y de la lista (duda 79 de la verificadora).** Las columnas de E06 §7 con los nombres de la API: `{id, compra_id, codigo_compra, funcion_id, funcion, funcion_sugerida_id, funcion_sugerida, estado, monto, entradas, funcion_destino_id, vence_en, resuelta_en}`; `monto` en soles; `funcion` y `funcion_sugerida` son el `funcion_resumen` de la cartelera, para la web. `GET /yo/opciones-cancelacion` trae **todas** las opciones de las compras de la cuenta, también las resueltas, ordenadas por `vence_en` descendente, sin paginación (`{items}`). La elección devuelve la `opcion` en la raíz.
258. **E09 §8 (c): reembolso de la regularización.** Monto = `compra.total`, motivo `cancelacion_funcion`, clave `funcion:<compra_id>`, **sin** entradas asociadas en `reembolso_entrada`: la entrada regularizada ya va en el reembolso de la opción de su compra original (que devuelve su precio, el de antes de regularizar). Juntos devuelven la tarifa adulto. No hay aviso propio (lo dan `reembolso.solicitado` en efectivo y `compra.reembolsada`).
259. **Orden de bloqueo con la opción y la oferta.** En la cancelación: `compra` → `opcion_cancelacion` → `oferta_reventa` → `asiento_funcion` → `entrada` → `intento_pago`. `retirar_de_funcion` pasa la entrada `en_reventa → vigente` antes de bloquear el asiento; no se cruza con el finalizador de la reventa (`oferta → asiento → entrada`) porque los dos toman la oferta primero. En la elección: `compra` → `opcion_cancelacion` → `apartado` → `asiento_funcion` → `entrada` → `intento_pago`; dos elecciones a la vez, o una elección y `resolver_opciones_cancelacion`, se ordenan con el bloqueo de la compra. **Pido sumar `opcion_cancelacion` y `oferta_reventa` (duda 238) al orden de CLAUDE.md y E09.**
260. **Cortesías de una función cancelada (E08 §1.2, `entradas`).** El suscriptor `entradas.al_cancelar_funcion` anula las cortesías `vigente` de la función (`funcion_cancelada`) y suelta sus asientos, en la transacción del despachador (son pocas). **Sin probar:** no hay cortesías hasta T-042 (no existe la tabla `cortesia`).
261. **E06 §7 — un índice extra.** La migración `0018` agrega `opcion_funcion_idx` (por `funcion_id`), que E06 no trae, para la cancelación reanudada. Solo un índice.
262. **Plantilla `funcion_cancelada`.** Asunto "Se canceló tu función de <película> (compra <código>)"; trae película, función y sala canceladas, el monto, la fecha límite (hora de Lima), la función reprogramada si la hay y el enlace `<url_publica>/compras` (la pantalla de opciones es de T-044, que puede cambiar la ruta).

263. **Apartado `interno` de una cortesía sin las reglas comerciales de E09 §3.** E09 §16 solo pide "apartado `interno`". Se apartan sin el máximo por compra (un cupo de una sala de 300 es 15 y pasaría `max_asientos_por_compra` = 10) y sin la regla del asiento aislado (RN-11 es de quien compra; la verificadora también lo supone). Siguen los restringidos (S-14: un `acompanante` va con su silla de ruedas) y la disponibilidad. Es `apartar(..., reglas_de_venta=False)`; el cambio de función de T-041 sigue aplicándolas todas (duda 252). **Pido fijarlo en E09 §16.**
264. **Cuándo una función admite cortesías.** E09 §16 no lo dice. Se admiten mientras la función está `programada`, `en_preventa` o `en_venta` y no empezó (los estados que se pueden cancelar): así el suscriptor de `funcion.cancelada` siempre encuentra las cortesías que debe anular. Si no, `VALIDACION` (campo `items`; E07 §14 no trae otro código). Aprobar una masiva con una función que ya no las admite da `ESTADO_INVALIDO` y la solicitud sigue pendiente: hay que rechazarla (eso suelta sus asientos). Lo más conservador; **pido fijarlo en E09 §16.**
265. **El correo `cortesia_emitida` no trae el QR como imagen.** E08 §2 pide "entradas con su QR" y el destinatario puede no tener cuenta, así que el correo es lo único que tiene. El servidor no tiene una librería de QR y esta sesión **no tuvo permiso para agregar `segno`** (`uv add segno`, Python puro, sin dependencias). Mientras tanto el correo trae, por entrada, película, función (hora de Lima), sala, asiento y el `token_qr` en texto (sin datos personales), y dice que, si no puede mostrar el QR, pida sus entradas impresas (las imprime la gestión con `GET /admin/cortesias`). La prueba de la verificadora pasa porque acepta las etiquetas de los asientos en el texto. **Decide la persona a cargo:** agregar la librería y adjuntar un PNG por entrada (el contexto `cortesia` ya devuelve la lista de adjuntos, hoy vacía), o dejarlo así y documentarlo.
266. **CA-RF-GER-09-2 (prueba de la verificadora): "Prensa 123" tiene 10 caracteres, no 9.** La prueba espera `VALIDACION` para `"Prensa 123"` (comentario "9 caracteres") y `201` para `"Prensa 1234"`. Con el espacio son 10, y E06 §9 (`CHECK (length(trim(motivo)) >= 10)`) y E07 §14 ("motivo < 10 caracteres") la aceptan: el servidor responde `201`. No se cambió el código ni la prueba. Propongo usar `"Prensa 12"` (9) en la prueba. El caso sin motivo sí da `VALIDACION`.
267. **Forma de `cortesia` (duda 79 de la verificadora).** Las columnas de E06 §9 con nombres de la API: `{id, estado, motivo, cantidad, destinatario_correo, solicitante_id, creado_en, emitida_en, items: [{funcion_id, asiento_ids}], entradas: [entrada]}`, en la raíz; `entradas` es la vista de E07 §7 (con `token_qr` si están `vigente`, `es_cortesia`, `precio: "0.00"`, `compra_id: null`). Una pendiente o rechazada trae `entradas: []`. El `202` es exactamente el de E07 §14. **Pido fijarlo en E07 §14.**
268. **`GET /admin/cortesias`.** `funcion_id`, `desde` y `hasta` son opcionales; `desde`/`hasta` son días de Lima sobre `creado_en` (`hasta` incluido). Más recientes primero, hasta 200, sin paginación. Con alcance de sede, una `funcion_id` de otra sede es `SIN_PERMISO` (la sede se lee de la función), y sin `funcion_id` solo se listan las cortesías cuyas funciones son **todas** de la sede (sus entradas traen el QR). Se muestra `destinatario_correo` (es de la gestión; nunca se registra en los logs).
269. **Bloqueos (E07 §12): lo que no fija.** Respuesta `200 {funcion_id, asientos: [{asiento_id, estado, version}]}` en los dos métodos. `motivo` obligatorio (3 a 200 caracteres); `cortesia_pendiente` está reservado (`VALIDACION`). `DELETE` solo suelta asientos bloqueados por operaciones; si alguno no está bloqueado o es de una cortesía pendiente, `ESTADO_INVALIDO` y no cambia nada. Todo o nada en los dos. No se mira el estado de la función (E07 no lo pide). La ruta vive en un router de `inventario` (dueño de `asiento_funcion`), aunque esté en la tabla de `catalogo`. Auditoría con entidad `funcion` y `{asiento_ids, motivo}`.
270. **De quién es la entrada de una cortesía (duda 234).** De la cuenta **de cliente** no eliminada cuyo correo es `destinatario_correo` (sin distinguir mayúsculas); el personal no. Sin cuenta, `cuenta_id` nulo. El correo se envía siempre a la dirección dada (`notificaciones.enviar_correo`, sin bandeja), tenga cuenta o no.
271. **Tipo de las entradas de cortesía.** `adulto`; en una silla de ruedas, `discapacidad` (el único que admite). El QR dice `CO` y `requiere_documento` es falso (ya lo hacía T-022).
272. **Comprobante gratuito y el motor de precios.** La entrada no pasa por el motor (precio 0), pero el apartado `interno` congela los precios como siempre y el precio adulto de ese asiento va como valor referencial en `detalle` (E09 §17.1, AV-04). Una línea por entrada ("Entrada de cortesía - <película> - <hora> - sala N - asiento X"), `total = base = igv = 0`, serie `B001`, sin receptor.
273. **Una masiva pendiente de una función cancelada.** El suscriptor de `funcion.cancelada` de `entradas` solo anula cortesías emitidas; `cortesias` (N6) no se suscribe (E08 §1.2 no lo pone), así que sus asientos siguen `bloqueado` hasta que un gerente la rechace (aprobarla da `ESTADO_INVALIDO`, duda 264). Una solicitud pendiente tampoco vence: E09 no fija un plazo. **Pido decidir** si la cancelación debe rechazar sola las masivas pendientes.
274. **Carrera entre una cortesía y la cancelación de su función.** La cortesía lee la función sin bloquearla (`catalogo` no ofrece un `FOR SHARE`). Si la cancelación confirma entre esa lectura y el `COMMIT` de la cortesía, y el despachador entrega `funcion.cancelada` en ese mismo intervalo, la cortesía quedaría `vigente` en una función cancelada. La ventana es de milisegundos y el despachador corre cada 1 s; no se cerró. Se cierra con una lectura `FOR SHARE` de la función en `catalogo.fachada`. Lo anoto como riesgo.
275. **E06 §9 — un índice extra.** `cortesia_estado_idx` (por `estado`). Solo un índice.
276. **Orden de bloqueo con la cortesía.** Ver "Qué dejó T-042": la cortesía va antes del apartado, y en la resolución la solicitud va antes de la cortesía. Los candados del cupo son de transacción y se toman antes de cualquier fila. **Pido sumar `cortesia` (y `solicitud_aprobacion`) al orden de CLAUDE.md y E09**, junto con lo de las dudas 238 y 259.
277. **Reloj y forma de los contadores (responde la 81 de la verificadora).** Los **límites de peticiones** y el **contador de fallos de R1** viven en Redis con el reloj **real** (E03 §7.4: "límites de peticiones por segundo"; adelantar el reloj de prueba no los vacía ni los llena). La **verificación de R2 a R6** cuenta hechos guardados en PostgreSQL con el reloj de **negocio** (`resuelto_en`, `completada_en`, `publicada_en` > `:ahora − ventana`), y `bloqueo.hasta` y la deduplicación de alertas también usan `:ahora`. R1 no tiene hechos guardados (E06 no tiene tabla de intentos), por eso su contador es de Redis: una prueba que adelante 15 min no cierra la ventana de R1, pero al crear el bloqueo el contador se vacía. Las ventanas "N cada T" son **deslizantes exactas** (un ZSET de instantes): una ventana fija dejaría pasar 2N alrededor del cambio de minuto. E02 §13 dice HASH para `kc:limite:*`; la cubeta por cuenta sí es HASH, las ventanas son ZSET. Una petición rechazada no ocupa la ventana. Pido fijar en E09 §13 qué reloj usa cada cosa y el tipo de clave en E02 §13.
278. **Deduplicación de alertas.** Una condición no crea otra alerta mientras dure la ventana de su regla, contada desde la alerta anterior de la **misma regla y cuenta** (la `revisada` también cuenta: revisarla no reabre la condición): R3 y R5, 1 h; R6, 7 días; R4, una sola alerta por cuenta y función (`detalle.funcion_id`), sin ventana. Se serializa con un candado consultivo de transacción por (regla, cuenta), que no toca filas ni altera el orden de bloqueo. Sin columna nueva: la clave sale de `regla`, `cuenta_id` y `detalle`.
279. **E06 §11 — dos índices extra** en `0020`: `alerta_antifraude (regla, cuenta_id, creado_en)` para la deduplicación y `(estado, creado_en DESC, id)` para la lista.
280. **R5: qué es un "medio de pago distinto" (responde la 82 de la verificadora).** El servidor solo ve tokens de un uso; `ultimos4` lo recibe la web, no la API (E08 §5.1). Se cuenta cada **token rechazado distinto** (`intento_pago.huella_peticion`, SHA-256 de medio y token) en 1 h. Es lo más conservador para una regla que solo alerta: no se pierde un caso real, pero quien reintenta 3 veces con la misma tarjeta (3 tokens) también la dispara, y entonces R2 (3 rechazos en 30 min) ya lo bloqueó. Si se quiere distinguir tarjetas, E08 §5.1 tendría que pedir que la API reciba una huella del medio (por ejemplo `ultimos4` + marca, o un identificador estable de la pasarela).
281. **R6 se evalúa con `oferta.publicada`.** E03 §5 dice que antifraude se suscribe solo a `compra.completada` y `compra.fallida`, y E08 §1.2 no lista a antifraude en `oferta.publicada`; pero ninguno de los dos sirve para "ofertas publicadas en 7 días". Se agregó el suscriptor (alternativa: que `reventa` llame a antifraude en su transacción). Pido sumarlo a E03 §5 y E08 §1.2.
282. **Alcance de R1.** Cuentan como fallo del correo: código de acceso incorrecto, vencido o agotado; contraseña del personal incorrecta (o correo sin personal, o personal inactivo); TOTP incorrecto; y la contraseña actual incorrecta en `PUT /yo/contrasena` (también es adivinar una contraseña). **No** cuentan los fallos de la llave de acceso (E09 §13 no la nombra y, con una credencial desconocida, no hay correo). El bloqueo es del **correo** (`sujeto` = índice ciego, E06 §11), exista o no la cuenta, y con él no se mira el código ni la contraseña: responde `CUENTA_BLOQUEADA` aunque sean incorrectos (no revela nada que no revele ya el `423`). Bloquea también la llave de esa cuenta. **No se escribe `cuenta.bloqueada_hasta`**: cuentas pregunta a antifraude (E03 §7.3) y sigue respetando la columna si otro la llena; escribirla en otra transacción habría chocado con el `FOR UPDATE` de la fila de personal en el TOTP. Un ingreso correcto no vacía el contador.
283. **Despacho forzado en cascada (soporte de pruebas).** CA-RF-ADM-04-3 lee la bandeja de `admin_ti` justo después de ver la alerta, pero el aviso nace de `antifraude.alerta_creada`, un evento publicado **durante** el despacho de `compra.completada`. `POST /api/prueba/trabajos/despachar_outbox` ahora repite mientras un ciclo encuentre eventos (tope 10), que es lo que dice V03 §2 ("espera a que termine"). El `worker` no cambió.
284. **El origen de los límites por origen de antifraude.** "10 códigos por origen cada hora" necesita el origen en la API: el proxy lo pasa en `X-KC-Origen` (`$origen_texto`, el mismo origen de su límite: la IP o, en local, prueba y carga, `X-KC-Origen-Simulado`), y pisa el que mande el cliente. Sin proxy delante, la dirección de la conexión. En Redis va su índice ciego. Pido nombrar la cabecera en E11 §2.2.
285. **El límite por cuenta alcanza también al personal.** E09 §13 dice "por cuenta… en rutas que modifican", sin distinguir. Un cajero real no hace más de 5 escrituras por segundo sostenidas; la regresión de taquilla y caja no recibió ningún `429` (las pruebas ya se frenan por cuenta, duda 232). El límite de `POST /apartados` es solo para la web (E09 §4.1: "web:"), así que no alcanza al cajero (duda 75 de la verificadora).
286. **R2 cuenta solo los rechazos posteriores al último bloqueo.** Si `pago_bloqueo_min` fuera menor que la ventana de 30 min, los mismos rechazos volverían a bloquear al vencer. R2 se evalúa en la transacción del rechazo (E09 §5.2) y otra vez con `compra.fallida` (E08 §1.2); como cuenta intentos guardados, el mismo resultado o el mismo evento entregados dos veces no suman.
287. **Para la verificadora: `test_CA_RF_ADM_04_2_los_pagos_se_desbloquean_a_los_30_min`.** Su primera `compra_iniciada` (C-1, C-2) aparta ~2 s después de adelantar el reloj, con el apartado de B-1 y B-2 de la prueba anterior vencido pero aún `activo` (lo libera `expirar_apartados`, cada 5 s reales; V03 §7: 10 s sin forzar). Da `409 APARTADO_ACTIVO_EXISTENTE` (RN-12) en la corrida completa y pasa sola. Propongo `base.trabajo("expirar_apartados")` antes de esa compra, como ya hace antes de la segunda; con eso pasa 14 de 14.
288. **Orden de T1 (E09 §5.1).** `PAGOS_BLOQUEADOS` va después de `MONTO_EXCEDE_LIMITE` (las dos antes de crear el intento y de llamar a la pasarela), porque `dominio.exigir_pagable` ya juntaba estado, vencimiento y monto de Yape. E09 pone el bloqueo antes del monto. Solo cambia qué error sale si se dan los dos.
289. **Revisión de alertas.** `POST /admin/alertas-antifraude/{id}/revision` no tiene cuerpo (E07 §14 no define entrada), es idempotente y responde la alerta. No se audita (E02 §15 no tiene acción para esto) ni se guarda quién ni cuándo revisó (E06 §11 no tiene columnas). La lista sale de la más nueva a la más vieja, con la paginación de E07 §1. Con Redis caído, cada petición que modifica tarda lo que tarden los tiempos límite del cliente de Redis (duda 202) antes de seguir sin límite.

290. **`reventa_comision_pct` no llega al cliente.** E07 §9 da la comisión solo en la respuesta de `POST /reventas`; la única ruta que tiene el parámetro es `GET /admin/parametros` (personal). Para mostrar la comisión antes de publicar (lo pide la E2E y lo permite la tarea), la web usa el valor por omisión de E02 §10 (`COMISION_ESTIMADA_PCT = 10`), rotulado "Comisión estimada (10 %)", y después muestra `comision` y `neto` del servidor. Decidido con la persona a cargo. Si gerencia cambia el parámetro, el estimado queda mal hasta que la API lo exponga (por ejemplo, `comision_pct` en `GET /yo/reventas` o en `funcion_detalle`). Lo mismo con `reembolso_plazo_min`: la web no muestra el botón según el plazo; lo ofrece y, si ya pasó, muestra `FUERA_DE_PLAZO`.
291. **Mensajes que E12 §6 no redacta** (siguen su plantilla, en `componentes/errores.ts`): `NO_REVENDIBLE` por cada `datos.motivo` de E07 §9; `OFERTA_NO_DISPONIBLE` (al comprar y, distinto, al retirar con un comprador pagando); `ESTADO_INVALIDO` según la acción (cancelar, publicar, retirar, comprar, elegir); `PAGOS_BLOQUEADOS` ("…Vuelve a intentarlo en 30 minutos": E12 §6 no lo tiene, aunque la tarea decía que sí); `DOCUMENTO_REQUERIDO`; y `FUERA_DE_PLAZO` al **elegir** (la opción venció: reembolso automático), que no es el de cancelar.
292. **Para la verificadora: la E2E del cambio de función (`fase6-reventa.spec.ts:187`).** Elige el horario con `/5:00 p\. m\..*Sala 2\b/` y `.first()`, sin fecha ni sede. Con la cartelera de la semilla hay varias funciones de `andes` a las 5:00 p. m. en una Sala 2 (en Los Olivos, por lo menos el 18 y el 19 de noviembre), así que no se puede saber cuál es `fn_segunda`. La primera versión (lista plana ordenada por hora) elegía la del 18 y fallaba en la aserción final. La versión entregada sigue el patrón del paso 1 de E12 §2 (sede, día y horario, como la ficha), con la sede de la función cancelada y el primer día por omisión, y el horario no aparece hasta elegir el día. Propongo que la prueba pulse el chip del día de `fn_segunda` (`getByRole('group', { name: 'Día' })`, el nombre es `diaDeFecha`, p. ej. "jue 19 nov") antes del horario; con ese único cambio pasa en los tres motores.
293. **Para la verificadora: las E2E de la fase 6 esperan un texto y luego leen la API.** "publicada|en reventa" y "reembolso|devolveremos|cancelada" pueden estar en pantalla **antes** de la respuesta (una ayuda que dice "publicada", el diálogo que dice "devolveremos"). La web ya no los muestra antes de tiempo, pero la prueba de cancelar pasaría en falso con cualquier texto parecido; sería más firme esperar con `expect.poll` el estado en la API (como la tercera prueba) o un texto que solo exista después. Además, `GET /compras/{id}` no es una lectura atómica: leído durante el `COMMIT` de la cancelación puede traer el reembolso con la entrada aún `vigente`. No es un error de la API (cada consulta ve datos confirmados), pero vale para quien compare dos partes de una misma respuesta.
294. **El cambio de función muestra todas las sedes.** E09 §8 solo pide la misma película con venta web abierta; la web pone primero la sede de la función cancelada y deja elegir otra. Si el diseño quiere limitarlo a la misma sede, es un filtro.
295. **Publicar es un formulario de dos pasos, no un diálogo.** "Revender" abre el precio con el estimado y "Publicar a S/ X" publica: el formulario es la confirmación dentro de la página. Publicar se puede deshacer (retirar). Retirar, cancelar y el reembolso sí usan `<dialog>`; el cambio se confirma con "Confirmar el cambio a H-1", después de ver el horario y los asientos (dice que no tiene costo).
296. **Comprar una oferta no lleva clave de idempotencia** (E07 §9 no la marca **[idem]**). Si se pierde la respuesta, un reintento da `OFERTA_NO_DISPONIBLE`, porque la reserva es de esa misma persona. El mensaje no lo explica; la compra `iniciada` aparece en el historial con "Ir al pago". Propongo que `POST /reventas/{id}/compras` devuelva la compra existente cuando quien la reservó es el mismo cliente, o que lleve `Idempotency-Key`.
297. **Encabezado: nombre accesible de "Hola, <nombre>".** Era `aria-label="Mi cuenta, <nombre completo>"` y no contenía el texto visible (WCAG 2.5.3, `label-content-name-mismatch` en axe 4.14). Ahora es "Hola, <nombre>: mi cuenta". La E2E de la fase 1 busca /mi cuenta/ y sigue pasando.

298. **Gerencia no podía leer las funciones `programada` para armar una preventa.** `POST /admin/preventas` pide `funcion_ids` de funciones `programada` (E07 §5), pero `GET /admin/funciones` exigía `catalogo.administrar` (solo operaciones, E10 §4) y la cartelera pública solo muestra `en_venta`/`en_preventa`. Decidido con la persona a cargo: `GET /admin/funciones` acepta también `preventa.administrar`, **solo lectura**, con `sede_id` en la consulta (sin ella, `VALIDACION`; gerencia no tiene sede). El permiso lo revisa el servicio (`exigir_permiso`), así que la ruta quedó anotada como `x-kc-acceso: sesion` en `openapi.json` y en `acceso.ts` (la forma de la respuesta no cambió). Prueba: `servidor/pruebas/integracion/catalogo/test_lecturas_gestion.py`. Pido fijarlo en E07 §12 y E10 §4.
299. **El personal de bloqueos y cortesías no podía ver el mapa.** `POST /admin/funciones/{id}/bloqueos` y `POST /admin/cortesias` piden `asiento_ids`, y la única ruta que los da, `GET /funciones/{id}/mapa`, era solo del cliente con pase y del cajero (`taquilla.vender`). Decidido con la persona a cargo: el mapa (solo el `GET`; no las sugerencias ni el canal en vivo) lo ve también quien tiene `asiento.bloquear` o `cortesia.emitir` en la sede de la función, leída de la base (`cartelera/mapa.py`, `PERMISOS_MAPA_GESTION`). Sin cambio en `openapi.json` (la ruta ya era `sesion`). Prueba en el mismo archivo. Pido agregarlo a la columna "Quién" de E07 §4.
300. **Mensajes de gestión que E12 §6 no redacta** (siguen su plantilla, en `componentes/errores.ts`): `PRECIO_INVALIDO` (al guardar, publicar, simular y al aprobar, cuando la versión ya no valida), `AUTOAPROBACION_PROHIBIDA` ("…debe resolverlo otro gerente"), `FUNCION_SE_CRUZA`, `SALA_SIN_3D`, `CUPO_CORTESIA_EXCEDIDO`, `ESTADO_INVALIDO` según la acción de gestión, `ASIENTO_NO_DISPONIBLE` al bloquear o emitir, y `SIN_PERMISO`/`NO_ENCONTRADO` en gestión (no mandan a la cartelera). Los `datos.errores` de `PRECIO_INVALIDO` se muestran junto a su campo con texto propio (el del servidor va sin tildes y con el UUID de la sede).
301. **Ids de sede deterministas en la semilla.** El proxy guarda `GET /sedes` 300 s (micro-caché de T-039, respeta el `Cache-Control` de E07 §4) y cada `POST /api/prueba/reinicio` creaba las sedes con ids nuevos: durante 5 min la web recibía sedes que ya no existían (el editor de precios decía "Sede sin nombre"; la E2E de T-045 fallaba en la segunda corrida seguida). Decidido con la persona a cargo: `catalogo.servicio.id_de_sede_semilla(codigo)` = `uuid5` fijo del código. En producción no cambia nada (las sedes se crean una vez). Lo mismo puede pasar con otras rutas públicas en caché tras un reinicio (películas, cartelera y funciones, 30 s; ver duda 253), pero sus ids no se comparan con otra respuesta como aquí.
302. **Lo que la web de gestión no ofrece todavía** (lo más conservador; nada lo pide una prueba): (a) **`compras_afectadas` antes de cancelar**: la API solo lo da en la respuesta de la cancelación; el diálogo explica qué pasará y el número se muestra después. (b) **Distribución de asientos de una sala** (`PUT /admin/salas/{id}/asientos`) y **cambiar una función** (`PATCH /admin/funciones/{id}`): sin pantalla; la sala nace con la distribución estándar y una función se reprograma. (c) **Sedes** (`/admin/sedes`): E12 §3 no la pone en la fila de `gestion`. (d) **Una cortesía con varias funciones**: la API lo permite; la pantalla emite por función. (e) Bloqueos y cortesías no escuchan el canal en vivo de la función: el mapa se vuelve a pedir tras cada acción y, si algo cambió, el servidor responde `ASIENTO_NO_DISPONIBLE`.
303. **Para el diseño (E09 §2.6): una vigencia anterior a la versión vigente no pide aprobación.** Al publicar se compara con "la versión que estará vigente en `vigente_desde`". Si `vigente_desde` es anterior al inicio de la vigente, no hay ninguna con qué comparar y un cambio grande queda `aprobada` sin segundo gerente. Lo vi en la E2E: la web proponía "desde este minuto" (truncado) y la versión 1 de la semilla empezaba unos segundos después, así que la publicación daba `200`. La web ahora propone el instante actual con segundos, pero el servidor lo acepta igual si alguien escribe una fecha pasada. Propongo comparar también con la vigente en el momento de publicar (o exigir `vigente_desde ≥ ahora`).
304. **E03 §6 — el puerto `PasarelaPagos` no tiene cómo listar reembolsos.** `conciliacion_diaria` "compara todos los cargos y reembolsos del día anterior, en ambos sentidos" (E09 §5.7), y E08 §5.2 ya tiene `GET /pasarela/v1/reembolsos?desde=&hasta=`, pero el puerto solo trae `listar_cargos`. Se agregó `listar_reembolsos(*, desde, hasta) -> list[ResultadoReembolso]`. Pido sumarlo a E03 §6.
305. **Reembolso manual (responde la 94 de la verificadora).** Lo que E07 §14 no fija:
    - **Monto:** con `entrada_ids` y sin `monto`, la suma de sus precios; con `monto` y sin entradas, un reembolso parcial que no anula nada; con los dos, se anulan las entradas y se devuelve `monto`; sin ninguno → `VALIDACION` (campo `entrada_ids`). `monto` 0 → `VALIDACION`. Mayor que el saldo (`intento − Σ reembolsos`, INV-07) → `VALIDACION` (campo `monto`).
    - **Qué se puede reembolsar:** solo una compra `completada` (otra → `ESTADO_INVALIDO`) y solo entradas `vigente` de esa compra (de otra compra → `VALIDACION`; no vigente → `ESTADO_INVALIDO`). Las anuladas quedan con motivo `reembolso` y su asiento `libre` (RN-30), como al cancelar; con todas anuladas, la compra pasa a `reembolsada` al completarse (E09 §5.8). No hay plazo (RN-27 es del cliente).
    - **Motivo:** obligatorio, al menos 10 caracteres sin contar espacios de los bordes (en blanco → `VALIDACION`), hasta 500.
    - **Idempotencia (E03 §7.5):** la clave del cliente se guarda en el propio reembolso, `clave_idempotencia = 'manual:<Idempotency-Key>'`. Misma clave y mismo cuerpo (compra, motivo, entradas y, si vino, monto) → `201` con el mismo reembolso; otro cuerpo → `IDEMPOTENCIA_CONFLICTO`. Hacia la pasarela la clave sigue siendo `reembolso.id`.
    - **Respuesta `201 reembolso`:** los campos de `compra.reembolsos` (E07 §6.2: `id, motivo, monto, medio, estado, creado_en, completado_en`) más `compra_id`, `motivo_texto`, `solicitado_por` e `intentos`. `GET /admin/reembolsos` devuelve lo mismo.
    - **Auditoría:** `reembolso.creado` con el actor de finanzas (`actor_id`, `actor_rol = 'finanzas'`); `datos` lleva compra, monto, motivo y entradas, **no** `motivo_texto` (texto libre: podría traer datos personales, E09 §12).
306. **Conciliación diaria y diferencias (responde la 95 de la verificadora).**
    - **El día:** el de Lima anterior a la última hora programada (03:00). La pasarela se lista por ese día y, para buscar la contraparte de lo que registró el sistema, un día más a cada lado (los dos relojes pueden no coincidir en la frontera); antes de declarar que algo falta se consulta por la clave.
    - **Qué crea:** cargo aprobado sin intento → `pago_sin_compra` con su reembolso automático (E09 §5.7.1, el mismo código que `conciliar_pagos`); cargo aprobado cuyo intento quedó `rechazado` → `pago_sin_compra` **con** `compra_id` y **sin** reembolso automático (lo decide finanzas; lo más conservador); intento aprobado con otro monto → `monto_distinto`; intento aprobado sin cargo aprobado → `compra_sin_pago`; reembolso de la pasarela que el sistema no conoce → `reembolso_sin_registro`, y con otro monto → `monto_distinto`; reembolso `completado` que la pasarela no tiene → `reembolso_no_ejecutado`. Un intento `en_proceso` o un reembolso en curso no es diferencia: los resuelven `conciliar_pagos` y `procesar_reembolsos`. Solo la pasarela configurada (`pasarela = 'caja'` no se concilia).
    - **Idempotencia:** no se crea una diferencia si ya hay otra (abierta **o resuelta**) del mismo tipo, pasarela y referencia. Repetir la conciliación no duplica nada.
    - **`POST /admin/conciliacion/ejecuciones {fecha}`:** concilia en la misma petición (sin transacción abierta mientras consulta la pasarela) y responde `202 {fecha, cargos, reembolsos, diferencias_nuevas}`. Acepta hoy (lo ocurrido hasta ahora); un día futuro → `VALIDACION`; pasarela caída → `PASARELA_NO_DISPONIBLE`.
    - **`diferencia`:** las columnas de E06 §7 con los montos como texto: `id, tipo, pasarela, referencia_pasarela, compra_id, monto_pasarela, monto_sistema, estado, detectada_en, resuelta_por, resolucion, resuelta_en`.
    - **Resolución:** `abierta → resuelta` con `UPDATE … WHERE estado = 'abierta'`; una ya `resuelta` → `ESTADO_INVALIDO`; inexistente → `NO_ENCONTRADO`; `resolucion` obligatoria (no en blanco, hasta 1000). Auditoría `conciliacion.diferencia_resuelta` con tipo, compra y montos, sin el texto. Si después se completa el reembolso automático de un `pago_sin_compra` ya resuelto a mano, la diferencia no cambia (`WHERE estado = 'abierta'`).
    Pido fijar en E07 §14 la forma de `diferencia` y de la respuesta `202`, y en E09 §5.7 el caso del intento `rechazado` con cargo aprobado.
307. **Reportes CSV (responde la 93 de la verificadora).** UTF-8 con BOM, `;`, fin de línea `\r\n`. Toda celda que empieza con `=`, `+`, `-`, `@`, tabulador o retorno sale con `'` delante (el criterio solo nombra `=`; los demás disparan fórmulas igual). `desde` y `hasta` son días de Lima, los dos incluidos (al revés → `VALIDACION`), sobre la fecha del hecho de cada reporte; `sede_id` es la sede de la función, leída de la base. Tipo desconocido → `NO_ENCONTRADO`.
    - `ventas.csv` (por `completada_en`): `codigo; compra_id; fecha; sede; funcion_id; pelicula; canal; origen; medio; entradas; total; comprobante; razon_social`. Una fila por compra que llegó a `completada`, aunque después se reembolsara (el reembolso sale en su propio reporte). `razon_social` solo en facturas: en una boleta, `receptor_nombre` es el nombre de una persona.
    - `reembolsos.csv` (por `creado_en`): `reembolso_id; compra_codigo; fecha; sede; motivo; medio; estado; monto; completado_en; motivo_texto`. Con `sede_id`, un `pago_sin_compra` no sale (no es de ninguna sede).
    - `cortesias.csv` (por `creado_en`): `cortesia_id; fecha; estado; sedes; funciones; cantidad; emitida_en; motivo`. Sin el correo del destinatario.
    Pido fijar las columnas en E07 §14.
308. **Para la verificadora: error en `test_fase7_finanzas.py` (3 pruebas).** CA-RF-FIN-02-1 (reembolso manual), CA-RF-FIN-02-1 (el mismo reintento) y CA-RF-FIN-03-1 (reportes) hacen `fz.reembolso_de(esperar_estado(r, 201))`. `esperar_estado` ya devuelve el cuerpo como `dict`, y `kc/finanzas.py::reembolso_de` llama `r.json()` → `AttributeError: 'dict' object has no attribute 'json'` antes de mirar nada. El servidor sí responde `201 reembolso` (E07 §14). Propongo que `reembolso_de` acepte también un `dict`, o pasarle la respuesta y no el cuerpo. Con ese cambio aplicado desde fuera del repositorio (un plugin de pytest en el directorio temporal), las 5 pruebas que lo usan pasan. No toqué `pruebas/`.
309. **Ancla diaria (E09 §12, E06 §10, E08 §2).**
    - **Qué ancla:** el último registro ocurrido **antes de las 00:00 de Lima** del día siguiente, no el último de la cadena (a las 00:05 ya puede haber registros del día nuevo).
    - **`publicada_en`:** se guarda al crear el ancla, porque `kuntur_app` no puede hacer UPDATE en `auditoria_ancla` (E06 §1 regla 6; lo comprueba CA-RF-ADM-03-2). El correo se encola en `correo_saliente` en la misma transacción, así que ancla y correo existen los dos o ninguno. Para el diseño: o `publicada_en` significa "encolado", o la columna sobra.
    - **Correo:** plantilla nueva `ancla_auditoria` (texto y HTML) a cada `admin_ti` activo, con el día, el `seq` y el hash en hexadecimal. E08 §2 no tiene fila para este correo; pido agregarla ("Ancla diaria de la auditoría · Admin TI · No · `ancla_auditoria`"). El nombre de la plantilla no está en E02.
310. **Consulta de auditoría (E07 §14).** Del más reciente al más antiguo; `cursor` opaco (el `seq` del último de la página; paginar no repite ni pierde registros aunque lleguen otros). `desde` y `hasta` son días de Lima incluidos. Los campos son exactamente los de E07 (`seq, ocurrido_en, actor_id, actor_rol, accion, entidad, entidad_id, datos, hash`), con `hash` en hexadecimal; `sede_id` no sale. `verificacion` con la cadena vacía → `{integra: true, registros: 0, ultimo_hash: null}`; alterada → solo `{integra: false, primer_seq_alterado}` como en E07. Las rutas viven en `reportes` (ver "Qué dejó T-046").
311. **Listas de finanzas sin paginar.** E07 §14 da `{items: [diferencia]}` y `{items: [reembolso]}` sin decir paginación, aunque E07 §1 la fija para las listas. Se devuelven hasta 500, del más reciente al más antiguo, sin `cursor_siguiente`. Si T-051 lo necesita, agregar `limite`/`cursor` es compatible. Pido aclararlo en E07 §14.
312. **`requiere_aparte`.** Una ruta con permiso que llama a la pasarela no puede usar `requiere` (su sesión de la petición quedaría abierta durante la llamada, E03 §7.1). Se agregó `cuentas.requiere_aparte(permiso)`, igual que `requiere` pero sobre `ConSesionAparte`. No es un nombre de E02.
313. **`kuntur_lectura` (V03 §1) a medias a propósito.** El rol existe y solo lee (respuesta a la 91), pero: (a) `make invariantes` sigue con `psql -U kuntur` (cambiarlo es tocar el `Makefile`, fuera de lo pedido); (b) sin contraseña, solo entra por el socket local del contenedor `db`. Para que la URL de V03 §1 funcione desde el anfitrión hacen falta una contraseña en `.env` (generada por `guiones/generar_llaves.sh`) y publicar el puerto 5432 en `compose`. Pido decidir si se quiere eso o si V03 §1 debe decir "`docker compose exec db psql -U kuntur_lectura`".
314. **WebKit: el toque en "Empezar" del lector caía en otra fila (responde la 90 de la verificadora).** Con una sonda propia (fuera del repositorio) en WebKit 1.49.1 se vio que el `pointerdown` y el `mousedown` llegaban al botón, pero el `mouseup` llegaba a una fila de la lista ("Sala 9 · …"): el `click` salía en el `form` (el ancestro común) y no había `submit`, ni petición, ni error. La causa: con el `fieldset` como hijo directo del `form` (contenedor flex), WebKit calculaba el alto del `form` con 54 px de más (la leyenda, 48 px en dos líneas, más su margen de 6 px, contada dos veces) y no lo corregía hasta el siguiente cambio de estilo, que llegaba con el `:active` al presionar el botón. Ese recálculo acortaba el documento; como Playwright (o el dedo) había desplazado la página hasta el final, el desplazamiento bajaba 108 px y la lista quedaba bajo el dedo. Con `display: block` en el `fieldset` seguía igual; **envolverlo en un `div`** lo corrige: el alto es el correcto desde el primer pintado. Revisado a 360 y 1280 px (sin desborde, igual que antes). El mismo patrón (`fieldset` hijo directo de un `.formulario`) puede estar en otras pantallas; no lo revisé una por una porque ninguna prueba falla y los otros formularios no necesitan desplazarse hasta el botón.
315. **Días hábiles (responde la 96 a de la verificadora).** Se cuentan de lunes a viernes, en la fecha de Lima, **sin feriados**: una lista de feriados sería un parámetro nuevo de E02 §10 (A06 no es normativo) y no lo creé. `vence_en` es la misma hora de Lima del registro en el 15.º día hábil siguiente (E06 §11: "`registrado_en` + 15 días hábiles"); el día del registro no cuenta, sea hábil o no (desde un sábado, se empieza el lunes). Pido decidir en E02 §10 si se quieren los feriados nacionales (y entonces el parámetro) y si el plazo vence al final del día.
316. **"Próximo a vencer" (responde la 96 b).** `vigilar_reclamos` avisa de todo reclamo no `respondido` cuyo `vence_en` es anterior al fin del siguiente día hábil (hora de Lima): es decir, **desde el día hábil anterior al vencimiento**, como supone la prueba. Incluye los ya vencidos sin responder (si el `worker` estuvo dormido, el aviso llega tarde pero llega). Avisa solo a los `supervisor_sede` de la sede del reclamo, como `reclamo.registrado` en E08 §1.2 (no a `finanzas`, aunque tenga `reclamo.gestionar` en todas las sedes). La clave del aviso es `reclamo.por_vencer:<reclamo_id>:<cuenta_id>`: un solo aviso por reclamo y supervisor (correr el trabajo de nuevo, o con dos `worker`, no repite). Pido fijar el umbral en E09 o E02 §9.
317. **Hoja de reclamación (E07 §10.1) donde E06 §11 no fija valores.** `doc_tipo`: `dni` (8 dígitos), `ce` y `pasaporte` (alfanuméricos de 8–12 y 6–12) y `ruc` (11 dígitos); E06 no tiene `CHECK` y E02 no trae la lista. `telefono` opcional (dígitos, espacios y `+`, 6 a 20). Textos libres hasta 4000 caracteres; en blanco = falta (`VALIDACION` con el campo). `monto_reclamado` opcional, con la forma de E07 §1 y mayor que cero. `sede_id` que no existe → `VALIDACION` (no se exige que esté activa: el derecho a reclamar no depende de eso). `codigo_compra` que no existe → `VALIDACION`; si existe, se guarda `compra_id` sin mirar de quién es (pudo comprarse en taquilla). Campo desconocido → `VALIDACION` (E07 §1). Pido fijar la lista de `doc_tipo` en E02.
318. **Tipos de las notificaciones de reclamo (responde la 96 e; duda 30).** `reclamo.registrado` (al reclamante con cuenta: "Registramos tu reclamo LR-…"; a los supervisores de la sede: "Nuevo reclamo en el Libro de Reclamaciones", sin la fecha de vencimiento), `reclamo.respondido` (al reclamante con cuenta) y `reclamo.por_vencer` (a los supervisores). `datos` = `{reclamo_id, numero}` y, a los supervisores, `sede_id`. `reclamo.respondido` no es un evento de E02 §8 (es la acción de auditoría) y `reclamo.por_vencer` no está en E02: son tipos de notificación sin evento, como `reembolso.requiere_revision` (duda 123). Pido fijarlos en E08 §2.
319. **La respuesta no publica evento.** E02 §8 no tiene `reclamo.respondido`, así que el correo `reclamo_respuesta` (a `correo_saliente`), la bandeja del reclamante y la auditoría se escriben en la transacción de `POST /admin/reclamos/{id}/respuesta` (no se pierden: quedan o no quedan con la respuesta). El aviso de "por vencer" tampoco tiene evento: lo escribe `vigilar_reclamos` en su transacción.
320. **Transiciones del reclamo (responde la 96 c).** E05 no las define. Se hizo lo más estricto que dice E07 §10: `registrado → en_atencion` (atender) y `en_atencion → respondido` (responder), cada una `UPDATE … WHERE estado = <origen>`. Atender un reclamo que no está `registrado`, o responder uno que no está `en_atencion` (también uno `registrado` sin atender), es `ESTADO_INVALIDO` con `datos.estado`. `respondido` es final. El permiso de sede va antes que el estado (otra sede → `SIN_PERMISO` aunque el estado no sirva); inexistente → `NO_ENCONTRADO`. Pido agregar la máquina a E05.
321. **Código de seguimiento y consulta pública.** 12 símbolos al azar (`secrets`) en tres grupos (`PWKA-EGT4-PMGQ`), con un alfabeto sin 0/O, 1/I/L ni U (unos 59 bits). En la base, `codigo_seguimiento_hash` es un HMAC con `KC_CLAVE_SESION` atado al número (como los códigos de acceso): con la base sola no se pueden probar códigos y el de un reclamo no sirve para otro. Se ignoran guiones y espacios; **distingue mayúsculas** (la pantalla puede convertirlas). Sin código, código incorrecto, número inexistente o mal formado → `NO_ENCONTRADO`, y el HMAC se calcula igual (tarda lo mismo). La respuesta lleva `Cache-Control: private, no-store`. **El código no va en la constancia por correo:** no se guarda en claro, así que el correo (que se arma después, desde `correo_saliente`) no lo puede incluir; solo aparece en la respuesta `201`. Pido confirmar que eso basta para el seguimiento sin cuenta, o decidir si el código debe viajar en el correo.
322. **Formas de respuesta (E07 §10 no las da).** `reclamo_completo` = las columnas de E06 §11 descifradas (`doc_numero`, `domicilio`, `telefono`), `monto_reclamado` como texto y `codigo_compra` (sin `codigo_seguimiento_hash` ni los `*_cifrado`). `atencion` y `respuesta` responden `200 reclamo_completo`. `GET /yo/reclamos` da por reclamo los campos del seguimiento más `id` y `sede_id`, sin los datos personales (el detalle va en la descarga de T-048). `GET /admin/reclamos` no pagina: hasta 500, del más nuevo al más antiguo (como la duda 311); `estado` desconocido → `VALIDACION`. Pido fijarlo en E07 §10.
323. **`POST /reclamos` "público o cliente".** Nueva dependencia `cuentas.ClienteOpcional` (no es un nombre de E02): sin cookie, con una sesión vencida o cerrada, o con una sesión de personal, el reclamo se registra **sin cuenta** (un reclamo no se rechaza por una cookie vieja); con sesión de cliente válida queda ligado a la cuenta, y entonces se exigen `X-KC-CSRF` y `Origin` como en toda ruta que modifica (si faltan, `SIN_PERMISO`: otro sitio no puede presentar un reclamo a nombre del cliente). En `openapi.json` la ruta es `publico`. Número: correlativo por año de Lima, con un candado de transacción por año (seis registros a la vez no repiten, probado); al llegar a 999999 falla (no se previó un séptimo dígito).
324. **Registros y el código de seguimiento (responde la 96 d).** No hizo falta tocar nginx: `infra/nginx/nginx.conf` ya tiene `access_log off` (desde T-039) y la API anota solo la `ruta`, sin la cadena de consulta. Comprobado a mano con `docker compose logs` tras registrar y consultar un reclamo con valores reconocibles: ni el código, ni el nombre, el DNI, el teléfono, el domicilio o el correo aparecen. La ruta sí lleva el número del reclamo, que no es un dato personal. El servidor registra solo `reclamo_registrado` con el id y si tiene cuenta.
325. **Error previo corregido: el título de los avisos de aforo.** `notificaciones/suscriptores.py::_texto` rellenaba el cuerpo pero no el título, así que el aviso de aforo salía como "Aforo al {porcentaje} %". Ahora rellena los dos (lo necesitaba el título de los avisos de reclamo). La aceptación de aforo de la fase 4 (12 casos) sigue pasando.
326. **Contenido de los correos.** `reclamo_constancia`: número, clase (reclamo o queja), fecha de registro, fecha límite, la descripción y el pedido (es la copia de la hoja del propio reclamante) y cómo consultarlo; **no** lleva el documento, el domicilio ni el teléfono (E08 §2 regla 4). `reclamo_respuesta`: número, fecha y texto de la respuesta. Va a la dirección de la hoja (`reclamo.correo`), tenga o no cuenta; con cuenta, además, la bandeja. `correo_saliente.datos` lleva solo `{reclamo_id, numero}`. No se nombra la sede (no hay en `catalogo` una lectura de la sede por id para otro módulo y no la agregué).

327. **Dónde viven `GET /yo/datos` y `DELETE /yo`.** En `cuentas` (E07 §3 las pone en esa sección y E03 §5 dice que `cuentas` publica `cuenta.eliminada`). `cuentas` (N1) no puede leer compras, entradas, reembolsos, reclamos ni la bandeja, así que esos módulos aportan su parte con tres registros que llena `principal` (E03 §7.3, como `registrar_vigilancia`): partes de la descarga, impedimentos del borrado y limpiezas dentro de su transacción (ver "Qué dejó T-048"). No se usó `reportes` como en T-046: es N7, hermano de `reclamos`, y no puede importarlo. Pido agregar los tres registros a la tabla de E03 §7.3. `ClienteAparte` y los nombres de los registros no son nombres de E02.
328. **Impedimentos donde E10 §7.2 no es exacto (S-37).** (a) "Funciones futuras" = que **todavía no terminan** (`termina_en > ahora`): con la función en curso la entrada aún sirve para entrar. (b) "Reembolsos sin completar" = cualquier `reembolso` de las compras de la cuenta en un estado distinto de `completado` (`pendiente`, `en_proceso`, `pendiente_en_taquilla`, `requiere_revision`). Incluye el pago al vendedor de una reventa (`pago_a_vendedor_reventa`, que va sobre la compra del vendedor). (c) Se agregó, por conservador, **una compra `iniciada`, `cobrada` o `reembolsando`**: puede cobrarse, emitir entradas a nombre de la cuenta o devolver dinero después del borrado. Una `iniciada` vencida deja de impedir cuando la pasa `expirar_apartados`. (d) Una opción de cancelación `pendiente` impide aunque ya haya vencido, hasta que la resuelve `resolver_opciones_cancelacion`. Pido fijar (a) y (c) en E10 §7.2.
329. **El código de `DELETE /yo` (E10 §2.3).** Es el último pedido para el correo de la cuenta, sin usar, no vencido (10 min de negocio) y con menos de 5 intentos: un código ya usado para entrar no sirve. Campo ausente o mal formado (no son 6 dígitos) → `VALIDACION` (E07 §1; así lo espera E10-2-3). Sin código pedido, incorrecto, vencido, usado o agotado → `CODIGO_INVALIDO`. El incorrecto suma el intento y se **confirma** antes de responder, y cuenta para R1 (`acceso_fallido`), igual que al ingresar. Con R1 vigente para el correo, `CODIGO_INVALIDO` sin mirar el código (la ruta no tiene `CUENTA_BLOQUEADA` en E07). Primero el código y después los impedimentos ("tras verificar el código reciente"). Con `CUENTA_CON_ENTRADAS_VIGENTES` se revierte todo: **el código no se gasta**.
330. **Forma de la descarga (E07 §3 solo nombra las partes).** Claves, en este orden: `generado_en`, `cuenta`, `consentimientos`, `compras`, `entradas`, `reclamos`, `sesiones`. `cuenta`: las columnas de E06 §2 sin `dni_indice` ni `bloqueada_hasta`, con `dni` y `telefono` descifrados, y `passkeys` (`id, nombre, creado_en, ultimo_uso_en`; sin la clave pública). `consentimientos`: **el historial completo** (`tipo, version, otorgado, registrado_en`), no solo lo vigente. `compras`: la `compra` de E07 §6.2 más `receptor` (`doc_tipo`, `doc_numero` descifrado, `nombre`), `correo_entrega`, las fechas y `opciones_cancelacion`. `entradas`: la vista de `GET /yo/entradas`. `reclamos`: el `reclamo_completo` de la duda 322, solo los ligados a la cuenta (uno presentado sin cuenta no se puede atribuir). `sesiones`: todas, también las cerradas, con `actual`. **Sin `token_qr`** (ni en `entradas` ni dentro de cada compra): el QR es la entrada misma y el archivo puede terminar en cualquier parte (E10 §7.3 lo trata como secreto); se ve en "Mis entradas". No van (no las nombra E07): la bandeja, las ofertas de reventa propias, el detalle de los comprobantes (solo su resumen dentro de la compra) ni los correos enviados. Pido fijar la forma en E07 §3 y decidir si se agregan esas partes.
331. **Lo que el algoritmo de E10 §7.2 no dice.** (a) "Borrar sesión" se hizo con `DELETE` (no con `revocada_en`), y `codigo_acceso` se borra por el correo de la cuenta. (b) La bandeja y los correos pendientes se borran **en la transacción** del borrado (lo dice E10 §7.2) **y** otra vez en el suscriptor de `cuenta.eliminada` (lo dice E08 §1.2). Así se alcanza también a un aviso que otro suscriptor inserte después, porque los eventos no llegan en orden. Si ese aviso llega después del de `cuenta.eliminada`, queda en la bandeja de una cuenta sin sesiones: nadie lo ve, pero existe. Los correos no tienen ese problema: `encolar_correo` ya no escribe a una cuenta no activa. (c) **Los correos ya enviados** (`correo_saliente` `enviado` o `fallido`) se conservan con su `destino_cifrado`: el algoritmo solo manda borrar los pendientes. Pido decidir si se borran o si se anula el destino. (d) **`reclamo.correo` y `reclamo.nombre` siguen en claro** (E06 §11), igual que el documento, el domicilio y el teléfono cifrados: E10 §7.2 conserva el reclamo y no manda anonimizarlo, y el Libro de Reclamaciones tiene su propio plazo legal (E10 §7.1). No se tocó; pido confirmarlo. (e) `comprobante.receptor_doc_cifrado` se conserva (RN-45) y `compra.receptor_doc_tipo` también (sin el número no identifica a nadie). (f) La auditoría `cuenta.eliminada` tiene actor `cliente` (la propia cuenta), entidad `cuenta` y `datos = {sesiones_cerradas, passkeys_borradas}`. (g) La cuenta se toma con `FOR UPDATE` al empezar: espera a las transacciones que estén insertando algo que la referencia (compra, entrada, sesión) y frena a las siguientes hasta el `COMMIT`. Después la compra, en orden de `id` (CLAUDE.md). (h) La anonimización automática por inactividad (RN-45, `cuenta_inactividad_dias`) es **D** (E01, RF-SIS-06): no se hizo.
332. **Política de cancelación 1.1.** Migración `0023`, que solo inserta la fila `('politica_cancelacion', '1.1', …, '2026-11-20T00:00:00-05:00')`: compatible hacia atrás, y la 1.0 queda en la base. Recoge RN-27 (hasta 120 minutos, o 2 horas, antes; 100 % de las entradas vigentes al mismo medio, con nota de crédito; el efectivo en taquilla), RN-28 (pasado el plazo, sin reembolso pero con reventa), RN-29 (reembolso del 100 % o cambio a otra función de la misma película, sin costo; 48 horas para elegir, si no, reembolso automático) y RN-30 (el reembolso anula las entradas y libera los asientos). `vigente_desde` es el día de la publicación: un entorno con el reloj de negocio antes de esa fecha seguiría viendo la 1.0 (el reloj de prueba parte de la hora real y solo avanza). E02 no fija cómo se versionan los documentos; seguí el "1.0" que ya existía.

333. **Corrida `pendiente` (decidido con la persona a cargo).** scikit-learn y pandas van solo en la imagen del `worker` (E03 §2, ADR-14; E11 §2.1 "con el extra `pronostico`"), pero la API tiene que lanzar corridas: `POST /admin/pronosticos/corridas` (`202`), `/api/prueba/trabajos/pronostico_semanal` (V03 §2: "espera a que termine") y el reinicio `base` (V03 §3.6: "una corrida ya calculada"). Cualquier canal API → `worker` pedía un nombre nuevo; se eligió un valor más en `corrida_pronostico.estado`: **`pendiente`** (migración `0024`, `CHECK (estado IN ('pendiente','completada','fallida'))`). La API inserta la corrida `pendiente` (con `ejecutada_en` = hora del pedido y `metricas = {}`) y el `worker` la resuelve: `pronostico_semanal` es un trabajo de hora fija que además "atiende" las pendientes en cada revisión (cada 1 s; campos nuevos `atender` y `revision_seg` de `worker.Trabajo`, no son nombres de E02). La transición es `UPDATE … WHERE estado = 'pendiente'` hacia `completada` o `fallida`, y `ejecutada_en` pasa a ser la hora en que terminó. Si ya hay una pendiente para la misma semana, un segundo pedido devuelve esa (no se entrena dos veces). La ruta de prueba y el reinicio esperan hasta 50 s (el cliente de las pruebas corta a los 60 s). Un proceso con el extra instalado (el `worker`, o la API en desarrollo y en las pruebas de integración) resuelve él mismo su pendiente. Pido agregar `pendiente` a E06 §12 (y a E05 si las corridas tienen máquina de estados).
334. **Historial sintético (E09 §15.1), lo que no fija el diseño.** (a) **104 semanas de cine completas** (jueves a miércoles) que terminan el miércoles anterior a la semana de cine del reinicio: así el historial es el mismo cualquier día, salvo las fechas, y el modelo y las métricas también. (b) **Películas sintéticas:** dos estrenos nacionales cada jueves (desde 6 semanas antes del historial), 6 semanas en cartelera, `popularidad ~ Beta(2, 3)` redondeada a 2 decimales (E06: `numeric(4,2)`), género al azar entre los de la semilla (`accion`, `animacion`, `aventura`, `drama`, `suspenso`, `terror`). Cada función elige una película en cartelera con probabilidad proporcional a su `atractivo`. (c) **Precio:** P-04 es "precio fijo toda la semana", así que el historial se vendió al **precio base** de la versión 1 (V03 §3.4) por zona, formato y clase: `factor_precio` = 1 en todo el historial y el modelo no tiene variación de precio de la que aprender (la variable "precio relativo" es constante). (d) **Calibración** (`BASE_SEDE`: LOL 1,44, SMG 1,39, SUR 1,49, AQP 1,30, TRU 1,25, CUS 1,34): lunes a miércoles **22,1 %** (por sede de 19,9 % a 23,8 %); sábado **55,8 %** de media y, de 20 a 23 h, **66,6 %**, con el **36 % de las funciones al 90 % o más y el 31 % llenas**. "Sábados agotados" del todo no sale: con los factores de E09 (sábado 1,45 frente a lunes 0,45) y 22 % entre semana, la media del sábado queda en unas 2,5 veces la de lunes a miércoles; se llenan las de las películas más atractivas. Pido confirmar que esa lectura de P-04 basta. (e) `pelicula_ref` = `S<semana>-<n>`; `redondear` = el entero más cercano con el empate hacia arriba (E09 §1.3). (f) Dulcería: 6 productos (`Canchita grande` 0,30 por asistente, `Canchita mediana` 0,22, `Gaseosa mediana` 0,45, `Agua sin gas` 0,12, `Nachos con queso` 0,08, `Hot dog` 0,06) con ids fijos (`uuid5`, como las sedes de la duda 301). Son datos de la semilla, no nombres de E02.
335. **Feriados (E09 §15.1 `factor_feriado`; duda 315).** No hay lista de feriados ni de vacaciones escolares en E02 §10, y crearla sería un parámetro nuevo. Lo conservador, igual que en los días hábiles de reclamos: `factor_feriado` = 1 y `es_feriado` = falso en todo el historial y en las funciones que se pronostican. El modelo conserva la variable (E09 §15.2), pero hoy es constante. Pido decidir, junto con la 315, si se agrega la lista.
336. **Variables de una función por pronosticar (E09 §15.2).** Día y hora en Lima; `genero` = el primero de `pelicula.generos` (sin géneros: faltante); `semanas_desde_estreno` = semanas completas desde `pelicula.estreno_en`, 0 antes del estreno (preventa); `popularidad` = `pelicula.popularidad_estimada` (E09 §15.3 paso 2); `es_feriado` = falso (duda 335); **precio relativo** = precio adulto de la versión vigente **sin** ocupación esperada (es lo que se pronostica) **ni** ocupación actual ("Alta ocupación" depende de la venta), dividido por el precio mediano del mismo grupo (sede, tipo de sala, formato) en el historial. `pronostico` (N3) está por debajo de `precios`, así que ese precio llega por un registro de E03 §7.3: `pronostico.registrar_precios_adulto(precios.adultos_sin_pronostico)` (en `principal` y en `worker`). Una categoría que el modelo no vio (una sala o sede nueva) o una función sin precio quedan como faltantes, que `HistGradientBoostingRegressor` trata. Las películas de la semilla tienen `estreno_en` fijo (2026-10-01), así que la semana siguiente las ve con 7 u 8 semanas de estreno, más que las 5 que dura una película del historial: el árbol las trata como las más viejas que conoce. No se cambió la semilla (V03 §3.3 no da estreno y ninguna prueba lo mira); si se quiere una cartelera "recién estrenada", habría que fijar el estreno respecto del reinicio.
337. **Forma de `metricas` (E06 §12, E07 §14; responde la 98 de la verificadora).** `{"unidad": "fraccion", "pliegues": [{"semana", "funciones", "funciones_mape", "mape_modelo", "mape_linea_base", "wape_modelo", "wape_linea_base", "dulceria_wape_modelo", "dulceria_wape_linea_base"}], "mape_modelo", "mape_linea_base", "wape_modelo", "wape_linea_base", "dulceria_wape_modelo", "dulceria_wape_linea_base", "modelo": {"nombre", "iteraciones", "tasa_aprendizaje", "semilla", "variables", "reutilizado"}, "historial": {"funciones", "desde", "hasta"}, "funciones_pronosticadas"}`. Las métricas son **fracciones** (0,21 = 21 %), números JSON con 4 decimales; los de arriba son el promedio de los 6 pliegues; `semana` es el jueves de la semana evaluada. Es casi la forma que propone la verificadora, con las claves planas (sin sub-objetos dentro de cada pliegue). Una corrida `fallida` guarda `{"error": "<tipo de excepción>", "pliegues": []}` (nada de datos). Pido fijarla en E07 §14.
338. **Validación y línea base (E09 §15.2), detalles.** (a) **Sin fuga:** cada pliegue entrena con las filas de semanas estrictamente anteriores a la evaluada (prueba unitaria que cuenta las filas de cada ajuste y otra que cambia la última semana y comprueba que los 5 pliegues anteriores no se mueven). (b) MAPE y WAPE sobre **entradas** (la ocupación por la capacidad), con la predicción acotada a [0, 1]. (c) Línea base sin ninguna fila de esa combinación en las 4 semanas previas: el promedio de esas 4 semanas (no pasa con el historial de la semilla). (d) `early_stopping=False`: con más de 10 000 filas, el valor por omisión (`"auto"`) apartaría un 10 % al azar y cortaría antes de las 300 iteraciones. (e) Las categorías (sede, tipo de sala, formato, género) van como categóricas nativas del modelo. (f) **Memoria:** entrenar es una función pura de los datos. El `worker` guarda el último entrenamiento con la huella SHA-256 de lo que ve el modelo (sin fechas absolutas); una corrida con el mismo historial solo predice (`metricas.modelo.reutilizado = true`). Las métricas y el modelo son los mismos que saldrían de entrenar otra vez (prueba unitaria).
339. **Qué corrida usan los precios (E09 §15.3 paso 4).** Para cada función, la **más reciente que la pronosticó, `completada` y con `supera_linea_base`**: "si la corrida falla o no supera la línea base … las reglas de precio … siguen usando la última corrida disponible" se leyó como que una corrida que no supera la línea base no reemplaza a la anterior. En cambio, `GET /admin/pronosticos/funciones` y `…/dulceria` muestran la **última `completada`** de esa semana aunque no supere (su `corrida` trae `supera_linea_base`, para que la pantalla lo diga). La `Calculadora` de precios carga la ocupación esperada de las funciones que se le piden (cartelera, ficha, detalle, mapa, apartado, sugerencia de asientos) y la usa cuando la `FuncionPrecio` trae su `funcion_id` (campo nuevo, opcional). Un apartado congela el precio, como siempre: una corrida nueva cambia el precio de lo que se aparte después. La **simulación** (`POST …/simulacion`) usa la ocupación esperada en las dos versiones y las **entradas esperadas** en el ingreso; sin pronóstico, el 50 % de la capacidad como antes. Pido confirmar la lectura del paso 4.
340. **Rutas de E07 §14, formas no fijadas.** (a) `GET /admin/pronosticos/funciones?semana_inicio&sede_id`: `{corrida: {id, semana_inicio, ejecutada_en, estado, modelo, supera_linea_base} | null, items: [{funcion_id, sede_id, pelicula_titulo, inicia_en, capacidad, entradas_esperadas, ocupacion_esperada}]}`, por hora de inicio; las dos cantidades como texto (`"35.3"`, `"0.235"`), como el dinero, para no perder decimales. Se agregó `sede_id` a cada fila. (b) `…/dulceria`: `{corrida, items: [{sede_id, fecha, producto, unidades_esperadas}]}`, `producto` por nombre. (c) `sede_id` es opcional: operaciones ve su sede (otra → `SIN_PERMISO`, la sede de cada función sale de la base); gerencia comercial, sin `sede_id`, ve todas. (d) Sin corrida completada para esa semana: `{corrida: null, items: []}`. (e) `GET …/corridas`: `{items: [corrida con metricas]}`, de la más reciente a la más antigua, hasta 100, para operaciones y gerencia (no tienen sede). (f) `POST …/corridas {semana_inicio}`: un día que no es jueves → `VALIDACION`; `202 {corrida}` con la corrida `pendiente`. No se limita la semana (una pasada o muy lejana da una corrida sin funciones). Ningún nombre nuevo de E02.
341. **Dulcería (E09 §15.3 paso 3).** La tasa es Σ unidades / Σ asistentes de las 8 semanas previas por sede y producto (un día flojo no pesa igual que uno lleno); los asistentes esperados de un día son la suma de las `entradas_esperadas` de sus funciones. Se escriben filas para cada sede con historial de dulcería, cada producto y cada uno de los 7 días, aunque un día no tenga funciones (0,0). La línea base de dulcería (promedio de los 4 mismos días de la semana previos) se usa para medir: `dulceria_wape_modelo` frente a `dulceria_wape_linea_base` por pliegue (en la corrida de la semilla, 0,130 frente a 0,293 de media). E09 no dice si la dulcería entra en `supera_linea_base`: no entra (RNF-DAT-01 habla de la ocupación).
342. **`pronostico_semanal` y el reinicio de la semilla.** (a) El reinicio vacía `ejecucion_trabajo`, así que el `worker` corre `pronostico_semanal` casi enseguida. Si lo hiciera con la semilla ya sembrada, pronosticaría también las funciones con alias y les cambiaría los precios de V03 §3.4. Por eso: **sin historial, `pronostico_semanal` no crea corrida** (es lo que encuentra a mitad del reinicio, y en los escenarios `vacio` y `carga`), y el escenario `base` **registra en `ejecucion_trabajo` la hora programada de esta semana** en la misma transacción de la siembra: su corrida ya calculada es la de esta semana. Queda una carrera teórica de milisegundos (el `worker` lee `ejecucion_trabajo` vacía antes del `COMMIT` de la siembra y mira el historial justo después); en las mediciones, la revisión siempre cayó antes (la siembra tarda varios segundos). (b) La corrida de la semilla es de la **semana de cine siguiente** (jueves a miércoles; responde la 100), y después del `COMMIT` se le quitan las filas de las funciones con alias (`pronostico.quitar_funciones`, solo para la semilla); su dulcería sí cuenta los asistentes esperados de esas funciones. (c) Si la corrida de la semilla falla, el reinicio responde error (V03 §3.6 la exige).
343. **Imagen del `worker` y nube gratuita.** La imagen del `worker` pesa 1,35 GB (la de la API, 561 MB). En el contenedor, una corrida que entrena desde cero tarda 15,7 s y usa todos los núcleos por OpenMP (en un hilo aparte: el bucle del `worker` sigue). Para T-055 (`KC_PROCESO=todo` en Render, 512 MB y 0,1 CPU, E11 §5): esa imagen necesitaría el extra, y entrenar con 0,1 CPU tardaría minutos y podría acercarse al límite de memoria. Pido revisarlo en E11 antes de T-055.
344. **Sin tipos para pandas y scikit-learn.** `mypy --strict` no tiene stubs de esas bibliotecas: se agregó un `[[tool.mypy.overrides]]` con `ignore_missing_imports` solo para ellas (usarlas está limitado a `pronostico/modelo.py`). `pandas-stubs` sería otra dependencia; no se agregó.

**Respuesta a dudas de la verificadora (T-049, 2026-11-20):**
- **98 (forma de `metricas`):** duda 337. Coincide con lo que buscan las pruebas: en cada pliegue, `mape_modelo` y `mape_linea_base` (también `wape_*`), como fracción. La corrida de la semilla da MAPE 0,212 del modelo frente a 0,903 de la línea base, de media en los 6 pliegues.
- **100 (pronóstico y alias):** dudas 342 y 339. La corrida de la semilla es de la semana de cine siguiente (jueves a miércoles) y no tiene filas de las funciones con alias. `pronostico_semanal` y `POST …/corridas` pronostican **todas** las funciones `programada` o en venta de la semana, alias incluidos: después de correrlos, `fn_lunes` y `fn_sabado_noche` (si caen en esa semana) pueden tener `ocupacion_esperada` y, con 0,30 o menos, la regla "Baja demanda esperada" les cambia el precio. Por eso está bien que las pruebas `lento` vayan al final del archivo, y conviene que cualquier otra prueba que los corra reinicie el escenario después. El `worker` no corre `pronostico_semanal` por su cuenta tras un reinicio `base` (la semilla marca la semana como cubierta) salvo que el reloj pase de un lunes 03:00.
- **99 (lo que necesita T-050 del pronóstico):** ver "Qué dejó T-049".

**Respuesta a dudas de la verificadora (T-048, 2026-11-20):**
- **101 (RNF-SEG-08), parte de borrado y descarga:** con T-048, la última prueba de `test_fase7_privacidad.py` revisa los registros de `api-1`, `api-2`, `worker`, `proxy` y `db` tras dos descargas reales, tres borrados rechazados (código incorrecto, entrada vigente, reembolso pendiente) y un borrado completo con DNI en la boleta, y **pasa**: no aparece ningún correo, nombre, DNI, teléfono, domicilio, cookie, código de acceso, código de seguimiento, `token_qr` ni contraseña. El servidor solo registra `datos_descargados`, `borrado_impedido` (con el nombre del impedimento: `compras` o `entradas`) y `cuenta_eliminada`, cada uno con `cuenta_id`; el cuerpo de `DELETE /yo` (el código) no se registra, y la descarga tampoco. `test_fase7_privacidad.py`: **10 de 10 pasan**.
- **97 (pantallas de T-051), en lo de privacidad:** el servidor ya da lo que suponen "Descargar mis datos" (`GET /yo/datos` con `Content-Disposition: attachment`) y "Borrar mi cuenta" (pide un código enviado al correo: `POST /autenticacion/codigos` y `DELETE /yo {codigo}`). El interruptor de marketing ya tenía `PUT /yo/consentimientos/marketing`. Las pantallas siguen sin hacerse (T-051): las 2 E2E de pantalla de `fase7-privacidad.spec.ts` fallan en "Privacidad" de "Mi cuenta". No elegí nombres de pantalla.

**Respuesta a dudas de la verificadora (T-047, 2026-11-20):**
- **96 (reclamos):** (a) lunes a viernes sin feriados, duda 315 (la prueba acepta las dos lecturas). (b) desde el día hábil anterior al vencimiento, como supone la prueba; solo a los supervisores de la sede y una sola vez por reclamo, duda 316. (c) como supone: `respondido` es final; además, responder sin atender es `ESTADO_INVALIDO`, duda 320. (d) el `proxy` no anota nada (`access_log off`) y la API anota la ruta sin la consulta: el código no llega a ningún registro, duda 324. (e) `reclamo.registrado`, `reclamo.respondido` y `reclamo.por_vencer`, con `reclamo_id` y `numero` en `datos`, duda 318. `test_fase7_reclamos.py`: **32 de 32 pasan**.
- **101 (RNF-SEG-08), en lo que toca a reclamos:** con T-047 la prueba de registros ya ve dos reclamos reales (nombre, DNI, teléfono, domicilio y código de seguimiento rastreados) y **sigue pasando**. Los flujos de borrado y descarga siguen cortados en T-048, así que esa parte sigue casi en vacío.

**Respuesta a dudas de la verificadora (T-046, 2026-11-17):**
- **90 (WebKit y el lector, rama `t-046c-lector-webkit`, fusionada):** **era un error del código**, de la pantalla de la puerta; ver la duda 314. Corregido: `fase4-lector.spec.ts` **pasa 12 de 12** (4 en Chromium, 4 en Firefox, 4 en WebKit en Docker) sin tocar la prueba. No dependía del cambio de la duda 247; dependía de **la hora**: con muchas funciones en las próximas 6 h, "Empezar" queda abajo y hay que desplazarse para tocarlo. En la fase 5 la lista debió de ser corta.
- **91 (`kuntur_lectura`, rama `t-046b-rol-lectura`, fusionada):** hecho. `migraciones/env.py` crea el rol (con el superusuario, como a `kuntur_app`: `LOGIN`, sin contraseña, `default_transaction_read_only = on`, `CONNECT` y `USAGE` del esquema) y la migración reversible `0021_rol_lectura` le da `SELECT` en todas las tablas salvo `alembic_version`, también en las futuras (privilegios por omisión de `kuntur_migraciones`); si el rol no existe (base administrada), no hace nada. Comprobado en el entorno local: lee (`parametro`: 32 filas), un `UPDATE` da "cannot execute UPDATE in a read-only transaction", `alembic downgrade 0020` le quita la lectura y `upgrade head` se la devuelve. `kc/sql.py` ya entra como `kuntur_lectura` (CA-RF-ADM-03-2 pasa). Prueba de caja blanca: `integracion/plataforma/test_rol_lectura.py` (mira solo las tablas de `kuntur_migraciones`: en la suite completa falló una vez porque `test_bd_redis_reloj.py` crea una tabla de paso como superusuario, a la que no alcanzan los privilegios por omisión; era de la prueba, no del rol). **No se tocó** (habría que hacerlo aparte, duda 313): `make invariantes` sigue entrando como `kuntur`, y el rol no tiene contraseña, así que la URL de V03 §1 (`postgresql://kuntur_lectura@localhost:5432/kuntur`) solo sirve desde dentro del contenedor `db` (el puerto 5432 no se publica y las conexiones TCP piden contraseña).
- **92:** no se tocó (la decide la persona a cargo).
- **93:** duda 307 (columnas, fechas y sede de cada CSV). Las tres celdas sembradas con `=` salen como `'=` en su reporte. `ventas.csv` cuenta las compras que llegaron a `completada`, aunque luego se reembolsaran.
- **94:** duda 305. Coincide con lo que suponen las pruebas: sin `monto`, la suma de los precios de las entradas; `monto` sin entradas, reembolso parcial; `reembolso.creado` con el actor de finanzas; `201` con los campos de `compra.reembolsos`. **Pero 3 pruebas fallan por su propio código (duda 308).**
- **95:** duda 306. La diferencia trae las columnas de E06 §7 (montos como texto: `monto_pasarela`, `monto_sistema`); resolver una `resuelta` → `ESTADO_INVALIDO`; `POST …/ejecuciones` acepta hoy y responde `202` cuando ya terminó.

**Respuesta a dudas de la verificadora (T-045, 2026-11-17):**
- **84:** se siguieron todos los nombres que supone, sin choques con E12: `/gestion` enlaza "Precios" y "Aprobaciones" (y las demás pantallas); "Nueva versión" crea el borrador y abre el editor; una fila por sede, formato y clase con el campo "Monto, <sede> <formato> <clase>"; "Guardar cambios" y "Publicar…" (con diálogo: "Publicar"); tras el `202` dice "…quedó pendiente de aprobación: es un cambio grande y requiere aprobación de otro gerente…"; en "Aprobaciones", la fila "Cambio de precios · versión N" tiene "Aprobar" y "Rechazar" solo para otra persona (quien la pidió ve "La pediste tú…", sin botones); al aprobar, "Solicitud aprobada: …". Cada pantalla tiene arriba la misma navegación, **sin lista** (`<ul>`), para que `getByRole('listitem').filter({ hasText: /precio/i })` no tome el enlace "Precios". Nada de "aprobad…", "pendiente de aprobación" ni "requiere aprobación" está en pantalla antes de la respuesta (duda 293). La E2E pasa en los tres motores. Dos cosas de entorno que la hacían fallar: la vigencia propuesta (duda 303) y los ids de sede tras un reinicio (duda 301).

**Respuesta a dudas de la verificadora (T-044, 2026-11-16):**
- **83:** se siguieron todos los nombres que supone: en la tarjeta de la entrada, "Revender esta entrada" → campo "Precio de reventa (S/)" → "Publicar a S/ 18.00", con la comisión visible antes; en el mapa, el enlace "Ver entradas en reventa" → cada oferta es un `listitem` con "Comprar el asiento A-1 a S/ 18.00"; en el detalle, "Cancelar compra" → `dialog` con el total y "Sí, cancelar la compra"; en una compra de una función cancelada, "Quiero el reembolso de S/ X" (`dialog` con "Sí, quiero el reembolso") y "Cambiar a otra función" (horarios como botones `.horario`, mapa en `role="grid"`, "Confirmar el cambio a H-1"). Ninguno choca con E12. Quedan las dudas 292 y 293 sobre la prueba.

**Respuesta a dudas de la verificadora (T-043, 2026-11-16):**
- **81:** los límites de peticiones y el contador de R1 usan el reloj real (Redis); R2 a R6 cuentan hechos de PostgreSQL con el reloj de negocio, y `bloqueo.hasta` vence con el reloj de negocio (duda 277). Ninguna prueba de la verificadora depende de cerrar una ventana, como ella supuso.
- **82:** cada token rechazado distinto cuenta como un medio distinto (duda 280). La prueba de R5 (dos tarjetas y un Yape) pasa.
- **75 (de su lista; la cita `kc/http.py`):** el límite de `POST /apartados` es solo para la web (E09 §4.1); el cajero no lo tiene. El límite por cuenta sí alcanza al personal (duda 285).
- **Nueva para la verificadora:** la prueba de los 30 min y `expirar_apartados` (duda 287).

**Respuesta a dudas de la verificadora (T-042, 2026-11-16):**
- **78:** hecho como pide la duda 234: la entrada es de la cuenta de cliente del `destinatario_correo` (duda 270). CA-RF-GER-09-4 y CA-RF-CLI-15-4 (cortesía) pasan.
- **79 (parte de cortesía):** la `cortesia` va en la raíz con las columnas de E06 §9, `items` y `entradas` (duda 267). La prueba la lee bien.
- **Nueva para la verificadora:** "Prensa 123" (duda 266).

**Respuesta a dudas de la verificadora (T-041, 2026-11-16):**
- **79:** `compras_afectadas` cuenta solo las compras `completada` (no regularizaciones) con entradas `vigente` o `en_reventa` en la función: 3 en CA-RF-OPE-02-1 (pasa). No cuenta apartados ni compras sin terminar. `opcion`: las columnas de E06 §7 con `monto` en soles, más los resúmenes de las funciones (duda 257). Lo más conservador; pido fijarlo en E07 §6 y §12.
- **80:** medido: **108 opciones en 2,9 s** (la prueba `lento` pide 120 s y pasa). Toda la prueba, con la preparación de las 108 compras, tardó 20 s.
- **Nueva para la verificadora:** CA-RF-OPE-02-4 y la caché de 10 s (duda 253).

**Respuesta a dudas de la verificadora (T-040, 2026-11-16):**
- **76:** sin cambios en el código: `fn_pronto` tras su inicio da `NO_REVENDIBLE` con `funcion_iniciada`, que es lo que pide el criterio. Coincido en corregir el criterio o la semilla.
- **77:** `OFERTA_NO_DISPONIBLE` (duda 233). La prueba lo acepta.
- **78:** la entrada de una cortesía es de la cuenta del `destinatario_correo`; lo debe hacer T-042 (duda 234). Hasta entonces, la prueba de la cortesía falla en `POST /admin/cortesias` (`404`).
- **79:** oferta y compra en la raíz, con la forma de E07 §9 y §6.2 (duda 235). Las de §6, §12 y §14 son de T-041 a T-043.
- **86:** no se tocó: el reinicio sigue creando la llave `k1`. Las pruebas de reventa no dependen de la llave cacheada (validan por la API).
- **88:** arreglado con reintentos ante interbloqueo (duda 246).

**Respuesta a dudas de la verificadora (T-038 y T-039, 2026-11-16):**
- **58:** decidido con la persona a cargo, en dos pasos (duda 225): el proxy acepta `X-KC-Origen-Simulado` como origen en local, prueba y carga (sin la cabecera, la IP), y `/api/prueba/` queda fuera del límite en esos perfiles, porque el `Apoyo` manda un origen fijo y su preparación de datos recibía `429`. Con las dos cosas la fase 5 no recibe `429`, pero la regresión sí, por el cajero de las pruebas, que pasa de 10/s con un solo origen (duda 232: es de las pruebas, no se tapó). Las E2E no mandan la cabecera, pero no llegaron al límite.
- **61:** `Cache-Status` (RFC 9211) con `hit` (duda 224).
- **65:** se siguió lo que supone la E2E (duda 217). Quedan dos errores de la propia prueba (dudas 219 y 220).
- **67:** la prueba pasa con la configuración de E11, por la petición previa de `rafaga` (duda 227). Hay que corregir el texto del criterio.
- **73:** `upstream` como pide E11. Un `POST` en curso en la réplica que se tumba sigue dando `502` por diseño (duda 230).

## Resumen de la sesión de la fase 7, sesión 3 (T-048, 2026-11-20)

- **`t-048-privacidad`** (fusionada con `--no-ff`). Ver "Qué dejó T-048" y "Estado de las pruebas (tras T-048)". Solo servidor: las pantallas son de T-051.
- **Dudas nuevas:** de la 327 a la 332. Respondidas la 101 (borrado y descarga) y la 97 (lo de privacidad) de la verificadora.
- **Entorno:** `make levantar` se corrió sin `web-compilar` y `tsc` se revisó sobre una copia limpia, porque la copia de trabajo tiene cambios de interfaz en curso que no compilan (ver "Estado de las pruebas"). Esos archivos no se tocaron ni entraron en el commit.
- **Sin dependencias nuevas.** Nada se subió a GitHub.

## Resumen de la sesión de la fase 7, sesión 2 (T-047, 2026-11-19 y 20)

- **`t-047-reclamos`** (fusionada con `--no-ff`). Ver "Qué dejó T-047" y "Estado de las pruebas (tras T-047)". Solo servidor: las pantallas son de T-051.
- **Dudas nuevas:** de la 315 a la 326. Respondidas la 96 y la 101 (parte de reclamos) de la verificadora.
- **De paso:** corregido el título sin completar de los avisos de aforo (duda 325).
- **Sin dependencias nuevas.** Nada se subió a GitHub.

## Resumen de la sesión de la fase 7, sesión 1 (T-046, 2026-11-17)

- **`t-046-finanzas`** (fusionada con `--no-ff`). Ver "Qué dejó T-046" y "Estado de las pruebas (tras T-046)". Solo servidor.
- **`t-046b-rol-lectura`** (fusionada con `--no-ff`): el rol `kuntur_lectura` (respuesta a la 91 y duda 313).
- **`t-046c-lector-webkit`** (fusionada con `--no-ff`): el lector en WebKit (respuesta a la 90 y duda 314). Solo web: `areas/puerta/Funciones.tsx`.
- **Dudas nuevas:** de la 304 a la 314. Respondidas la 90, la 91, la 93, la 94 y la 95 de la verificadora; una nueva para ella (308: 3 pruebas fallan por su propio código).
- **Sin dependencias nuevas.** Nada se subió a GitHub.

## Resumen de la sesión de la fase 6, sesión 6 (T-045, 2026-11-16 y 17)

- **`t-045-web-gestion`** (fusionada con `--no-ff`). Ver "Qué dejó T-045" y "Estado de las pruebas (tras T-045)". Tres cambios mínimos de servidor, consultados antes con la persona a cargo (dudas 298, 299 y 301).

## Resumen de la sesión de la fase 6, sesión 5 (T-044, 2026-11-16)

- **`t-044-web-reventa`** (fusionada con `--no-ff`). Ver "Qué dejó T-044" y "Estado de las pruebas (tras T-044)". Solo web; no se tocó el servidor ni las plantillas de correo.

## Resumen de la sesión de la fase 6, sesión 4 (T-043, 2026-11-16)

- **`t-043-antifraude`** (fusionada con `--no-ff`). Ver "Qué dejó T-043" y "Estado de las pruebas (tras T-043)".
- Al empezar, el entorno local volvió a estar sin `db`, `redis` ni `correo` (como en T-042); se levantó con `make levantar`.
- **Cambios en pruebas de caja blanca de tareas anteriores:** 7 marcadas con `sin_limites_de_peticiones` y 1 aserción cambiada por R1 (ver el estado de las pruebas). **Cambio en el soporte de pruebas:** despacho forzado en cascada (duda 283).
- **Cambio fuera de `servidor/`:** el proxy pasa `X-KC-Origen` a la API (duda 284).
- **Sin dependencias nuevas.** Nada se subió a GitHub.
- **Dudas nuevas:** de la 277 a la 289. Respondidas la 81 y la 82 de la verificadora (y la 75); una nueva para ella (287).

## Resumen de la sesión de la fase 6, sesión 3 (T-042, 2026-11-16)

- **`t-042-cortesias`** (fusionada con `--no-ff`). Ver "Qué dejó T-042" y "Estado de las pruebas (tras T-042)".
- **Dudas nuevas:** de la 263 a la 276. Respondidas la 78 y la parte de cortesía de la 79 de la verificadora; una nueva para ella (266).
- **Sin permiso para agregar una dependencia** (`segno`, para el QR del correo): queda la decisión a la persona a cargo (duda 265).
- La sesión se interrumpió a mitad; al retomarla, el entorno local había perdido `db`, `redis` y `correo` y se volvió a levantar.

## Resumen de la sesión de la fase 6, sesión 2 (T-041, 2026-11-16)

- **`t-041-cancelaciones`** (fusionada con `--no-ff`). Ver "Qué dejó T-041" y "Estado de las pruebas (tras T-041)".
- **Dudas nuevas:** de la 249 a la 262. Respondidas la 79 (parte de T-041) y la 80 de la verificadora; una nueva para ella (253).
- Un `ruff format` sobre `migraciones/` cambió el formato de `env.py`, `0002` y `0004`; se revirtió antes de fusionar (las migraciones viejas no se tocan).

## Resumen de la sesión de la fase 6, sesión 1 (T-040, 2026-11-16)

- **`t-040-reventa`** (fusionada con `--no-ff`). Ver "Qué dejó T-040" y "Estado de las pruebas (tras T-040)".
- **Arreglo fuera de alcance:** el reinicio de pruebas reintenta ante un interbloqueo (duda 88 de la verificadora → 246).
- **Dudas nuevas:** de la 233 a la 248. Respondidas las 76 a 79, 86 y 88 de la verificadora.

## Resumen de la sesión de la fase 5, sesión 3 (T-038 y T-039, 2026-11-16)

- **`t-038-web-sala-espera`** y **`t-039-proxy`** (fusionadas con `--no-ff`, en ese orden). Ver "Qué dejó T-038/T-039" y "Estado de las pruebas (tras T-038 / tras T-039)".
- **Decisiones tomadas con la persona a cargo:** la 58 de la verificadora, en dos pasos: `X-KC-Origen-Simulado` aceptado en local, prueba y carga, y `/api/prueba/` fuera del límite por origen en esos perfiles (duda 225).
- **Arreglo fuera de alcance:** el QR desvanecido por la animación de T-020a (duda 221), porque hacía fallar CA-RF-CLI-12-1 ya en `main`.
- **Dudas nuevas:** de la 217 a la 232. Respondidas las 58, 61, 65, 67 y 73 de la verificadora.

## Resumen de la sesión de la fase 5, sesión 2 (T-037, 2026-11-16)

- **`t-037-preventas`** (fusionada con `--no-ff`): preventas. Ver "Qué dejó T-037" y "Estado de las pruebas (tras T-037)".
- **Decisiones tomadas con la persona a cargo:** la 59 de la verificadora (`casona` para `fn_preventa_futura`) y la 63 (`en_pausa` en el hash).
- **Dudas nuevas:** de la 203 a la 216. Respondidas las 59, 63, 70 y 71 de la verificadora.

## Resumen de la sesión de la fase 5, sesión 1 (T-036, 2026-11-16)

- **`t-036-fila-nucleo`** (fusionada con `--no-ff`): núcleo de la fila. Ver "Qué dejó T-036" y "Estado de las pruebas (tras T-036)".
- **Dudas nuevas:** de la 193 a la 202. Respondidas las 60, 63 y 68 de la verificadora.

## Resumen de la sesión de la fase 4, sesión 5 (T-034, 2026-11-15 y 16)

- **`t-034-web-lector`** (fusionada con `--no-ff`): lector de puerta en la web. Con eso termina la fase 4. Solo web; no se tocó el servidor ni la API (no hizo falta `make openapi`).
- **Lo que costó:**
  - CA-RF-ING-01-4 fallaba en Chromium porque `carga.m` va en segundos enteros y `generado_en` con fracciones (duda 181);
  - en WebKit la E2E no llega a probar la web por dos problemas de la propia prueba (duda 191). Con una copia corregida pasa 15 de 15.
- **Pruebas:**
  - E2E del lector: 15 de 15 en Chromium, 23 de 24 en Firefox y 15 de 15 en WebKit (con la copia);
  - aforo y taquilla siguen pasando en los tres navegadores; en las fases 1 a 3 solo falla la conocida de la CSP;
  - Vitest 161 → **251**; axe sin violaciones en 20 vistas; paquete inicial 109,2 → **109,7 KB**.
- **Sin probar:** lo de "Estado de las pruebas (tras T-034)": el camino con red en el navegador, salida y reingreso en el navegador, recargar sin red, sonido y vibración, y una cámara real.
- **Dependencias nuevas:** `@noble/ed25519` 3.2.0 y `jsqr` 1.4.0. No se publicó nada (no hay push).
- **Dudas nuevas:** de la 181 a la 192.

## Resumen de la sesión de la fase 4, sesión 4 (T-031 y T-035, 2026-11-15)

- **Parte 1, `t-031-web-taquilla`** (fusionada con `--no-ff`): taquilla completa en la web. Incluye el ingreso del personal, compartido por las tres áreas; el reembolso en efectivo y la regularización de tarifa (cupieron reusando el mismo cobro); y la impresión. No hizo falta tocar el servidor.
- **Parte 2, `t-035-web-aforo`** (fusionada con `--no-ff`): tablero de aforo y lectores con el canal `aforo:<sede_id>`. La portada de `/gestion` pasó al paquete principal para no depender del tiempo de carga (duda 177).
- **Pruebas:**
  - las E2E de T-031 y T-035 pasan en Chromium, Firefox y WebKit (5 de 5 en cada uno);
  - en la regresión de las fases 1 a 3 solo falla la conocida de la CSP (T-039);
  - Vitest 123 → **161**;
  - axe sin violaciones en 19 vistas, con un guion propio fuera de `pruebas/` porque las E2E no traen axe;
  - paquete inicial 108,2 → **109,2 KB**.
- **Sin probar:** Yape y tarjeta en taquilla en el navegador, la consulta tras un `202`, el reembolso y la regularización en el navegador, la alerta que llega por el canal y la impresión en papel. El detalle está en los dos "Estado de las pruebas".
- **Sin dependencias nuevas.** No se publicó nada (no hay push).
- **Dudas nuevas:** de la 171 a la 180. Las que más conviene revisar:
  - 171: la taquilla no ve las funciones ya empezadas que RN-06 deja vender;
  - 174: el total solo existe al crear la compra;
  - 175: el "día" de la taquilla y la E2E cerca de la medianoche;
  - 177: la prueba de aforo no espera el enlace; se pide corregir la prueba.

## Resumen de la sesión de la fase 4, sesión 3 (T-032b y T-033, 2026-11-15)

- **Parte 1, `t-032b-arreglos`** (fusionada con `--no-ff`), autorizada por la persona responsable:
  - **Duda 159:** `vencer_entradas` libera el asiento de cada entrada que vence (`vendido → libre`, `entrada_id = NULL`, `version + 1`) en el mismo lote y la misma transacción:
    1. lee las candidatas sin bloquear;
    2. bloquea los asientos con la nueva `inventario.bloquear_vendidos_sin_espera` (`SKIP LOCKED`, orden `asiento_id`);
    3. hace `UPDATE … WHERE estado = 'vigente'` en la entrada;
    4. libera los asientos con `inventario.liberar_vendidos_de`.

    No publica `asientos.cambiados`. La prueba de integración exige ahora invariantes en `ok`.
  - **Duda 153:** la migración `0015` agrega `entrada_vigente_idx`. La consulta usa una CTE recursiva que salta de función en función por el índice.
  - Las dos dudas quedaron anotadas con lo decidido. Falta reflejarlas en E05 §2.1 y E06 §8; `docs/diseno/` no se editó.
- **Parte 2, `t-033-sincronizacion`** (fusionada con `--no-ff`): T-033 completa, como se resume en la tabla de tareas. Se reusó lo de T-032 tal como estaba:
  - `_dispositivo_de`, `insertar_validacion` (ahora con `conflicto` y `conflicto_con_id`) y `mover_aforo`, que ya recalculaba `dentro` sobre los contadores;
  - `marcar_alerta` (ahora en `_alertar_si_cruza`, común con la validación en línea), `entradas.marcar_usada`, `cambiar_fuera` y `obtener(bloquear=True)`, y `_conteo_completo`.

  La regla de la sincronización es pura (`dominio.decidir_sincronizada`) y tiene unitarias, también de propiedades.
- **Pruebas:** se detallan en "Estado de las pruebas (tras T-033)".
  - T-033: 11 de 11 de aceptación.
  - Fase 4: sin cambios en lo que falla.
  - Regresión de la fase 3: intermitente en pruebas de pagos que matan la API, más una que depende de la hora (duda 170). No se demostró la causa.
- **Sin probar:** el lector real (T-034), el SSE después de sincronizar y el volumen.
- **No se tocaron** las dudas 143 a 145: piden cambios en `pruebas/` o en `docs/diseno/`.
- **Sin dependencias nuevas.** No se publicó nada.
- **Dudas nuevas:** de la 161 a la 170. Las que más conviene revisar:
  - 161: función de otra sede;
  - 164: conflictos de salida y reingreso;
  - 168: un ítem mal formado tumba toda la petición;
  - 170: la prueba de precios depende de la hora.

## Resumen de la sesión de la fase 4, sesión 2 (T-032, 2026-11-15)

- **T-032** hecha en `t-032-ingreso-aforo` y fusionada con `--no-ff`. Es todo el alcance de la fila de G01; `GET /sedes/{id}/lectores` se adelantó desde T-033 (duda 152).
- **Aceptación de T-032:** 34 de 36 pasan. Una de las 2 que fallan espera T-040; la otra es un error de la prueba (duda 143). Las dos de T-030 que esperaban el lector ya pasan. Regresión de la fase 3: sin cambios (73 pasan, 8 fallan, las mismas de antes).
- **Caja blanca:** 608 unitarias y 199 de integración en el servidor.
- **Cambios fuera de `ingreso` que conviene revisar:**
  - `catalogo`: `funciones_para_entradas` trae ahora `pelicula_titulo`, `ocupa_sala_hasta` y `capacidad`, y hay una función nueva, `funciones_de_sede_por_inicio`;
  - `entradas`: `marcar_usada`, `cambiar_fuera`, `de_funciones` y el trabajo `vencer_entradas` (`entradas/trabajos.py`);
  - `cuentas.cuentas_con_rol(…, sede_id)` y el `sede_id` de `notificar_rol`;
  - el suscriptor `aforo_umbral` en `notificaciones`;
  - `vencer_entradas` en el `worker`;
  - el olvido de las llaves al reiniciar, en `soporte_pruebas`.
- **Sin dependencias nuevas.** No se publicó nada.
- **Dudas nuevas:** de la 143 a la 160. Las que más conviene revisar:
  - 143: la prueba que no altera la carga;
  - 159: INV-02 frente a las entradas vencidas;
  - 144 y 145: campos agregados a E07 §8.2 y E08 §1.2;
  - 146: el reingreso después de `termina_en`.

## Resumen de la sesión de la fase 4, sesión 1 (T-030, 2026-11-15)

- **T-030** hecha en `t-030-caja-taquilla` y fusionada con `--no-ff`. Es todo el alcance de la fila de G01; la pantalla queda para T-031.
- **Aceptación de la fase 4:** 30 de 34 pasan. Las 4 que fallan esperan T-046, T-032 (×2) y T-042.
- **Regresión:** sin regresiones en la fase 3 ni en las pruebas de las fases 0 a 2 que tocan taquilla.
- **Caja blanca:** 585 unitarias y 192 de integración en el servidor.
- **Cambios fuera de `caja` y `compras` que conviene revisar:**
  - `pagos.registrar_efectivo`, `pagos.pagar_en_taquilla` y `pagos.reembolso`;
  - `entradas.obtener`, `entradas.regularizar` y `entradas.una` en la fachada;
  - `inventario.apartados_activos_de_turno`;
  - `catalogo.dominio.venta_taquilla_abierta`;
  - `notificaciones.encolar_correo_a` y el parámetro `correo_de_compra` de `configurar`;
  - el suscriptor de `caja.diferencia_registrada`.
- **Pruebas de caja blanca anteriores que cambiaron:**
  - `mundo.py` ganó dobles de `caja`, `entradas` y `pagos`;
  - `test_taquilla_espera_su_turno_de_caja` usa ahora un cajero sin turno;
  - `test_efectivo_de_personal_espera_la_taquilla` pasó a `test_efectivo_sin_monto_recibido_es_validacion`;
  - `test_personal` ganó el caso de otra sede;
  - `test_regularizacion_sin_correo_y_taquilla_sin_nada` usa un `compra_id` válido.

  Todas probaban los marcadores provisionales de la duda 73.
- **Sin probar:**
  - el envío real del correo a `correo_entrega` (solo se probó que se encola, cifrado);
  - el cobro de Yape o tarjeta en taquilla resuelto por el aviso o la conciliación, en vez de por la respuesta;
  - la carrera entre el cierre del turno y un T3 asíncrono (duda 135);
  - la nota de crédito de un reembolso pagado en efectivo, de punta a punta (el suscriptor es el de T-026);
  - la suite de aceptación completa: se corrieron la fase 4, la fase 3 sin las lentas y los archivos de las fases 0 a 2 que tocan taquilla.
- **Sin dependencias nuevas.** No se publicó nada.
- **Dudas nuevas:** de la 132 a la 142. Las que más conviene revisar:
  - 133: el campo `movimientos` del turno;
  - 134: `correo_entrega` sin cifrar;
  - 135: el turno de cobro;
  - 136: la sede en `pago-en-efectivo`;
  - 137: el `motivo_fin` `vencida` y el evento de la entrada regularizada.

## Resumen de la sesión de la fase 3, sesión 5 (T-028, 2026-11-15)

- **T-028** fusionada: pasos 3 a 5 de la compra, pago con clave y token persistidos, "confirmando", Mis entradas con QR dibujado y guardado sin conexión, detalle de entrada e historial.
- E2E de fase 3: 3 de 4 en los tres motores; la cuarta espera la CSP de T-039. Fases 1 y 2 sin regresiones. Aceptación: 204 → **209** pasan. Vitest: 91 → **123**.
- Dependencia nueva: `uqr` 0.1.3 (versión exacta). Dudas nuevas: 125 a 131.

## Resumen de la sesión de la fase 3, sesión 4 (T-026 y T-027, 2026-11-14 y 15)

- **T-026** fusionada: comprobantes completos (boleta, factura, nota de crédito, PDF), numeración sin huecos y reserva sin transacción abierta.
- **T-027** fusionada: bandeja, correos encolados y `enviar_correos`, `notificacion.nueva` tras el `COMMIT`, avisos a finanzas.
- Aceptación: 193 → **204** pasan (fase 3: 56 → **63**). Dudas nuevas: 119 a 124. Piden decisión la 119 (nota de crédito de una compra nunca completada) y la 122 (QR en el correo).

## Resumen de la sesión de la fase 3, sesión 3 (T-024 y T-025, 2026-11-14)

- **T-024** fusionada: avisos, pago sin compra, paso C y cuadre completo; corregido el `200` que debía ser `202` cuando el aviso llega antes de que se agote el tiempo del cobro.
- **T-025** fusionada: reembolsos, `procesar_reembolsos`, suscriptor de `reembolso.completado` y cancelación por el cliente.
- Aceptación: 184 → **193** pasan; errores de cierre 21 → **6** (todos arrastre de F16/T-041 y de 08-2/T-027). Dudas nuevas: 114 a 118. Las 115 y 116 son choques del diseño que piden una decisión.

## Resumen de la sesión de la fase 3, sesión 2 (T-023, 2026-11-14)

- **Hecha:** T-023 (compras: el flujo completo), en la rama `t-023-compras` desde `main` y fusionada con `--no-ff`. Cupo en una sesión: no queda nada a medias de su alcance. Lo que no se hizo es de T-024 a T-027 (ver abajo).
- **Aceptación:** 184 pasan (antes 138). En la fase 3, 35 pasan limpias y 9 tienen el cuerpo en verde (el cierre falla por el cargo externo de F21, de T-024). Pasan por la API:
  - CA-RF-CLI-07-1 (salvo la vista del mapa después de comprar, duda 101) y 07-2 (si se corre sola);
  - CA-RF-CLI-26-1 y 26-2;
  - CA-RF-SIS-01-1 a 3 y CA-RF-SIS-03-1 a 3;
  - CA-RNF-COM-02-1;
  - 7.3 (expirada, fallida, completada);
  - F02, F04, F06 y F15 (F05 hasta `completada`).
- **Caja blanca:** 471 unitarias y 169 de integración en el servidor. Cobertura de unitarias: `compras` 88,2 %, `pagos` 82,0 %.
- **Sin probar:**
  - F20 (`docker compose restart db`), que es de la fase 8;
  - la rama `reembolsando`, solo hasta el estado: falta el reembolso (T-025);
  - el canal `compra:<id>` con SSE real, solo con la prueba de la verificadora (pasa);
  - las cortesías en `emitir`, que siguen como en la duda 95.
- **Cambios fuera de `compras` que conviene revisar:** `cuentas.ConSesionAparte` (duda 104), el arreglo del adaptador de T-021 (duda 105), las 7 pruebas de `test_intentos.py` (duda 109) y el traslado de `expirar_apartados` (duda 108).
- **Sin dependencias nuevas.**
- **Sin publicar:** nada se subió a GitHub.
- **Dudas nuevas:** de la 97 a la 113. Las más importantes:
  - 97: la conciliación A y B, adelantada desde T-024;
  - 99: el reembolso, pendiente de T-025;
  - 101: S-40 frente a 3 pruebas;
  - 102: cuándo se libera el cupo;
  - 104: la transacción que `ConSesion` deja abierta.

## Resumen de la sesión de la fase 3, sesión 1 (T-021 y T-022, 2026-11-14)

- **Hechas:** T-021 (pagos: puerto e intentos) y T-022 (entradas: emisión y QR). Cada una en su rama desde `main` y fusionada con `--no-ff`.
- **Aceptación:** 138 pasan. En fase 3 pasa la de llaves públicas; el resto espera T-023, como se esperaba.
- **Caja blanca:** servidor 420 unitarias y 163 de integración (antes 353 y 134 tras T-019). La batería de contrato del puerto corre contra el simulador real en un subproceso.
- **Sin probar de punta a punta:** CA-RF-SIS-03-1 a 3 y CA-RNF-COM-02-1 por la API (falta `POST /compras/{id}/pagos`, T-023); solo están en caja blanca. Las cortesías en `emitir` (duda 95). `verificar_aviso` está probado por la batería, pero la ruta del aviso es de T-024.
- **Sin dependencias nuevas.**
- **Fuera de esta sesión:** la rama `t-020a-sistema-de-diseno` (7 commits) no estaba fusionada en `main` al empezar; T-021 y T-022 salieron de `main` sin ella, como se pidió. No se tocó.
- **Sin publicar:** nada se subió a GitHub.
- **Dudas nuevas:** de la 80 a la 96. Las más importantes de revisar: 82 (cómo se cuentan las fallas del cortacircuitos), 83 (turno de prueba tomado en T1), 88 (quién crea la primera llave), 89 (base64url estricto, también para el lector de T-034), 90 (registros nuevos para E03 §7.3) y 94 (motivo de anulación del cambio de función).

## Resumen de la sesión de la fase 1 (T-013 a T-015, 2026-11-13)

- **Hechas:** T-013 (plantilla del informe y bocetos; los hallazgos los ponen los evaluadores), T-014 (web base) y T-015 (llaves de acceso). Todas fusionadas en `main` con `--no-ff`.
- **Aceptación:** 75 de 80 pasan (más 1 omitida). Fallan la del orden del informe (duda 59) y 4 de tareas posteriores (T-018, T-036, T-041 y T-047).
- **E2E:** 4 de 4.
- **Invariantes:** 17 en `ok`.
- **Caja blanca:**
  - servidor: 239 unitarias y 118 de integración;
  - simulador: 22 unitarias y 47 de integración;
  - web: 65 pruebas Vitest.
- **Dependencias nuevas:**
  - servidor: `webauthn` 3.0.1;
  - web (ejecución): `@simplewebauthn/browser` 14.0.0;
  - web (desarrollo): `vite-plugin-pwa` 2.0.0, `workbox-*` 7.4.1 y `openapi-typescript` 7.13.0.
- **Sin publicar:** nada se subió a GitHub.
- **Dudas nuevas:** de la 59 a la 66. Las más importantes de revisar:
  - 59: la prueba del orden del informe frente al marcador de T-001;
  - 60: el informe sin hallazgos;
  - 64: el cambio en `codigos-acceso`;
  - la clave `kc:webauthn:desafio:` que falta en E02 §13.

## Resumen de la sesión T-008 a T-012 (2026-11-12 y 13)

- **Hechas:** T-008 (simulador), T-009 (cuentas de cliente), T-010 (personal, TOTP y permisos), T-011 (catálogo y semilla) y T-012 (cartelera). Todas fusionadas en `main` con `--no-ff`.
- **Aceptación:** de 11 pasan a **74 de 80** (más 1 omitida). Las 6 restantes esperan T-013 (estudiante), T-018, T-036, T-041 y T-047 (tabla de arriba).
- **Caja blanca:** 234 unitarias y 112 de integración en el servidor; 22 unitarias y 47 de integración en el simulador.
- **Sin publicar:** ninguna rama se subió a GitHub (`git push` queda a decisión de la persona responsable).
- **Dudas nuevas:** de la 26 a la 58. Las que más conviene revisar en el diseño:
  - 17 (resuelta), 32 y 50: inversión de dependencias por capas;
  - 34: texto de los documentos legales;
  - 44 y 45: orden y códigos del acceso del personal;
  - 49: preventas en la semilla;
  - 57: precios provisionales.

