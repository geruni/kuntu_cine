# V01 · Plan de pruebas

> **Tipo:** especificación normativa · **Lectores:** IA verificadora, IA implementadora, estudiante
> Cumple el punto 11 de la sección 14.2 de los requerimientos y cubre **todas** las pruebas de su sección 10. Los criterios uno a uno están en [V02](V02-criterios-de-aceptacion.md); el entorno, en [V03](V03-entorno-y-soporte-de-pruebas.md).

## 1. Estrategia: pirámide de pruebas (RNF-MAN-02)

| Nivel | Qué prueba | Herramientas | Dónde | Quién | Cuándo corre |
|---|---|---|---|---|---|
| **Unitarias** (base, muchas, milisegundos) | `dominio.py` de cada módulo: precios, asiento aislado, sugerencia, máquinas de estado, firma del QR, cadena de auditoría, cubeta de fichas | `pytest`, `hypothesis` (propiedades); Vitest (verificación del QR y decisión del lector en el navegador) | `servidor/pruebas/unitarias`, `web/src/pruebas` | IA implementadora | En cada cambio |
| **Integración** (contra PostgreSQL y Redis **reales**) | Repositorios, transacciones, restricciones, concurrencia de apartar, scripts Lua de la fila, bandeja de salida, trabajos | `pytest` + `testcontainers` | `servidor/pruebas/integracion` | IA implementadora | En cada cambio |
| **Aceptación** (caja negra por HTTP) | Cada criterio de V02 de tipo `API`; casos borde de E14; permisos por rol | `pytest` + `httpx` | `pruebas/aceptacion` | IA verificadora | En cada cambio |
| **Extremo a extremo** (pocas, en navegador) | Los recorridos de usuario: compra en 5 pasos, fila, mis entradas sin conexión, lector de puerta, taquilla, publicación de precios | Playwright (Chromium, Firefox, WebKit; perfil de celular) + `axe-core` | `pruebas/e2e` | IA verificadora | En cada cambio |
| **Carga, estrés y caos** | Sección 10 de los requerimientos | Generador propio en Python (`aiohttp`); k6; guiones de Docker | `pruebas/carga`, `pruebas/caos` | IA verificadora | A mano, en la PC |
| **Mutación** | Que las pruebas de precios detectan errores sembrados | `mutmut` | `servidor/kuntur/precios/dominio.py` | IA implementadora | Semanal |
| **Seguridad** | SAST, SCA, DAST, secretos; pruebas de control de acceso | E11 §5.2; `pruebas/aceptacion/seguridad` | — | Ambas | En cada cambio a `main` |
| **Con personas** | Usabilidad (SUS), heurística, accesibilidad manual | E12 §9 y §10 | `docs/evidencias/usabilidad` | Estudiante | Una vez por entrega |

Por qué integración contra una base real: los fallos que más importan aquí (doble venta, interbloqueos, restricciones) **solo existen en la base de datos real**; un doble de prueba los ocultaría.

## 2. Cobertura (RNF-MAN-01)

- Cobertura de líneas y ramas ≥ 70 % en `compras`, `pagos`, `inventario` y `precios`, medida con `coverage.py` sobre unitarias + integración. La integración continua falla por debajo.
- `precios/dominio.py`: cobertura de ramas ≥ 95 % y puntaje de mutación ≥ 80 % (RNF-MAN-03).
- Cada requerimiento Must con alcance C tiene al menos un criterio en V02 y una prueba automática (o un procedimiento manual documentado si es de tipo `Manual`).

## 3. Datos y entorno

- Entorno `prueba` de E11 §1, levantado con `make levantar`.
- Datos: escenarios `base`, `carga` y `vacio` de V03 §3.
- Tiempo: reloj de prueba (V03 §2). Las pruebas de carga usan el reloj real.
- Pagos: `simulador` con sus valores de prueba y modos de falla (E08 §5).
- Aislamiento: cada archivo de pruebas de aceptación empieza con `POST /api/prueba/reinicio`; dentro del archivo, cada prueba usa cuentas y asientos propios.

## 4. Pruebas de la sección 10 de los requerimientos

Se ejecutan en la PC de referencia (S-02) con `docker-compose.carga.yml`: 2 réplicas de `api`, observabilidad apagada o con muestreo al 10 %, límite por origen activo usando `X-KC-Origen-Simulado`. El generador de carga corre en la misma PC (o en una segunda PC en la misma red, si está disponible: se anota en el informe).

Herramientas (decisión cerrada, ADR-17):

| Herramienta | Para | Motivo |
|---|---|---|
| **Generador en Python** (`pruebas/carga/generador/`, `aiohttp` + `uvloop`, varios procesos; cada usuario es una corrutina) | Carga sostenida (4.1), llegada masiva (4.2), caída (4.5) y estrés (4.6) | Los usuarios tienen estado (turno, pase, apartado) y una conexión SSE. Una corrutina ocupa ≈ 20 KB; un usuario virtual de k6, entre 1 y 5 MB: 20 000 no caben en la PC (A04 §3.4) |
| **k6** | Mismo asiento (4.3) y mediciones de una sola ruta | 1 000 usuarios virtuales que disparan a la vez; informe de percentiles estándar |

### 4.1 Carga sostenida — RNF-REN-01, REN-02, REN-03, REN-07

| Elemento | Definición |
|---|---|
| Escenario de datos | `carga` (funciones `en_venta`, ámbito `general`) |
| Modelo | Llegada constante de **500 recorridos de compra por minuto** durante **15 min** (más 2 min de rampa). Cada recorrido dura ≈ 4 min y hace 1 petición cada 5 s → ≈ 2 000 usuarios simultáneos y ≈ 400 peticiones/s (ley de Little). Ráfagas: cada 3 min, 30 s al doble de llegada (≈ 800 peticiones/s) |
| Recorrido (48 peticiones) | Ver cartelera y fichas (≈ 26) → pedir turno → abrir SSE del canal `funcion:<id>` → mapa (≈ 8, incluidas las instantáneas cada 30 s) → sugerencia de 2 o 3 asientos (media 2,5) → apartar (si `409`, pedir otra sugerencia; máximo 3 veces) → crear compra → tokenizar en el simulador → pagar (tarjeta aprobada o Yape, 50/50) → consultar la compra → mis entradas |
| Conexiones en vivo | Cada usuario mantiene su conexión SSE desde que entra al mapa hasta terminar: ≥ 2 000 simultáneas en régimen (se mide `kc_vivo_conexiones`) |
| Latencia de eventos | El generador registra, para cada asiento apartado por un usuario, cuándo lo reciben los demás usuarios suscritos a esa función (correlación por `asiento_id` y `version`) |

Criterios de aprobación:

| Métrica | Umbral | Requerimiento |
|---|---|---|
| Compras `completada` | ≥ 99 % de los recorridos que llegaron a pagar; ≥ 7 400 en los 15 min | REN-01 |
| Errores (`5xx`, tiempos agotados, conexiones rechazadas) | < 1 % de las peticiones. No cuentan `409 ASIENTO_NO_DISPONIBLE` ni `429` con reintento exitoso | REN-01 |
| Cartelera y funciones | p95 < 200 ms, p99 < 500 ms | REN-02 |
| Mapa de asientos | p95 < 300 ms, p99 < 800 ms | REN-02 |
| Apartar | p95 < 300 ms, p99 < 1 s | REN-02 |
| Confirmar compra (tiempo propio: duración de `POST …/pagos` menos la duración del cargo en la pasarela, tomada de la traza) | p95 < 1 s, p99 < 2 s | REN-02 |
| Cambio de asiento visible en otros clientes | p99 ≤ 2 s | REN-03 |
| Conexiones SSE simultáneas | ≥ 2 000 sostenidas, sin desconexiones masivas | REN-07 |
| Al terminar | `make invariantes` sin filas; cuadre de dinero correcto | FIA-01, FIA-02 |

### 4.2 Llegada masiva — RNF-REN-06, RNF-ESP-01 a 05

| Elemento | Definición |
|---|---|
| Escenario de datos | `carga` (preventa de `titicaca`: ritmo 500/min, cupo 2 000) |
| Modelo (generador en Python, 3 o 4 procesos) | 20 000 usuarios con sesión llegan en 60 s (perfil: 40 % en los primeros 10 s). 5 000 llegan **antes** de la apertura (sala previa). Cada uno: pide turno → sondea el estado cada 6 s ± 1 s → al ser admitido hace el recorrido de compra de 4.1. Las conexiones HTTP se comparten por proceso (hasta 2 000 abiertas); se registra la CPU del generador y, si supera 80 %, la prueba se repite con el generador en otra máquina |
| Duración | Hasta agotar las entradas o 20 min |

Criterios de aprobación:

| Métrica | Umbral | Requerimiento |
|---|---|---|
| Errores visibles: peticiones de fila que terminan en error tras los reintentos automáticos (hasta 5, con espera) | **0** | REN-06 |
| Activos simultáneos (`GET /api/prueba/fila/{ambito}`, muestreado cada 1 s) | Nunca > 2 000 | REN-06 |
| Admisiones por minuto mientras hay espera y cupo | 500 ± 10 % en cada ventana de 1 min | ESP-02 |
| Cambio de ritmo a 300/min en el minuto 5 (por API) | Efectivo en ≤ 2 s; el minuto siguiente mide 300 ± 10 % | ESP-02 |
| Orden | Entre quienes llegaron después de abrir: el ordinal crece con el instante de llegada. Entre los 5 000 previos: la correlación entre orden de llegada y ordinal es ≈ 0 (\|ρ de Spearman\| < 0,05) | RN-40 |
| Frescura de la posición | Cada usuario recibe un estado nuevo cada ≤ 30 s (en la práctica ≤ 8 s) | ESP-03 |
| Peticiones a mapa o apartar sin pase (1 000 intentos intercalados) | 100 % `403 PASE_REQUERIDO` | ESP-05 |
| Aviso de agotado | Todos los que esperan ven `agotada` en ≤ 10 s desde que el último asiento pasa a `vendido` | ESP-04 |
| Disponibilidad en la ventana | ≥ 99,9 % de las peticiones sin `5xx` | FIA-03 |
| Al terminar | Invariantes y cuadre de dinero correctos; entradas vendidas = asientos de la preventa | FIA-01 |

### 4.3 Mismo asiento — RNF-FIA-01, RN-09

| Elemento | Definición |
|---|---|
| Modelo (k6) | 1 000 usuarios con pase esperan una barrera y envían **a la vez** `POST /apartados` por la misma butaca de `fn_normal`. Se repite 20 veces con butacas distintas. Variante: 1 000 usuarios piden 3 butacas que se solapan en distinto orden |
| Preparación de cada repetición (obligatoria) | Las reglas de asiento aislado y de un apartado por función se comprueban después de bloquear (E09 §4.1); si rechazan al que tiene el bloqueo, la ronda queda sin ganador y la prueba falla sin que haya un error. Para evitarlo: (1) la butaca de cada repetición es el **primer asiento de un segmento** de una fila **sin ningún asiento ocupado** (una fila distinta en cada repetición), así no puede dejar un asiento aislado; (2) al terminar cada repetición, el ganador cancela su apartado (`DELETE /apartados/{id}`), así ninguno de los 1 000 usuarios llega a la siguiente con un apartado activo en `fn_normal`. En la variante, las 3 butacas son las 3 primeras de una fila vacía |
| Criterios | En cada repetición: **exactamente 1** respuesta `201` y 999 `409 ASIENTO_NO_DISPONIBLE`; ningún `5xx`; ningún interbloqueo en el registro de PostgreSQL; p99 < 1 s. En la variante: a lo sumo 1 ganador por butaca y nunca dos apartados con una butaca en común. Invariantes INV-01, INV-03 e INV-11 sin filas |

Además, la versión de integración (200 corrutinas contra PostgreSQL real) corre en cada cambio.

### 4.4 Fallas en la compra — RNF-FIA-02, RNF-FIA-06

Para **cada fila** de la matriz: preparar un apartado y una compra, activar la falla, pagar, y esperar el estado final (acelerando con `POST /api/prueba/trabajos/conciliar_pagos`; una ejecución completa sin acelerar verifica el límite de 5 min).

| # | Falla inyectada | Estado final esperado | Cargos en la pasarela |
|---|---|---|---|
| F01 | Punto `antes_de_cobrar: matar` | Compra `fallida` (intento `rechazado`, motivo `sin_cargo`); asientos `libre` | 0 |
| F02 | Punto `despues_de_cobrar: matar` | `completada` con sus entradas (si el apartado sigue activo) | 1 |
| F03 | F02 con el simulador en `sin_avisos`; avanzar el reloj más allá de la gracia y ejecutar `expirar_apartados` antes de `conciliar_pagos` | `reembolsada`; asientos `libre`; reembolso por el total | 1 cargo, 1 reembolso |
| F04 | Punto `despues_de_registrar_cobro: matar` | `completada` (la retoma `conciliar_pagos`) | 1 |
| F05 | Punto `durante_emision: abortar` (una vez) | `completada` en el reintento; **sin entradas duplicadas** | 1 |
| F06 | Punto `despues_de_emitir: matar` | `completada`; el cliente la obtiene al consultar | 1 |
| F07 | Tarjeta `…0119` (respuesta a los 30 s) | `202` y luego `completada` por el aviso | 1 |
| F08 | Tarjeta `…0127` (aprobado con respuesta `500`) | `completada` por el aviso | 1 |
| F09 | Tarjeta `…0135` (sin respuesta y sin aviso) | `completada` o `reembolsada` por la conciliación en ≤ 5 min | 1 |
| F10 | Tarjeta `…0143` (pendiente; se aprueba a los 20 s) | `completada` por el aviso | 1 |
| F11 | F07 + punto `aviso_antes_de_procesar: matar` | `completada` (reintento del aviso o conciliación) | 1 |
| F12 | Simulador en `avisos_duplicados` | `completada` una sola vez; número de entradas = ítems | 1 |
| F13 | Simulador en `avisos_firma_invalida` + tarjeta `…0127` | Avisos rechazados con `401`; `completada` por la conciliación | 1 |
| F14 | Simulador en `caida` al pagar | `202` o `503`; tras 5 fallas, `PASARELA_NO_DISPONIBLE` inmediato; al vencer el apartado: `fallida` o `expirada`; sin cobro | 0 |
| F15 | Doble envío del pago con la misma `Idempotency-Key` (10 peticiones simultáneas) | Una sola compra `completada` | **1** |
| F16 | Pago aprobado + función cancelada antes de emitir (punto `despues_de_cobrar: demorar:5000`) | `reembolsada` | 1 cargo, 1 reembolso |
| F17 | Reembolso con punto `antes_de_reembolsar: matar` | Reembolso `completado` tras reiniciar | 1 reembolso |
| F18 | Reembolso con punto `despues_de_reembolsar: matar` | Reembolso `completado`; **no** se reembolsa dos veces | 1 reembolso |
| F19 | Punto `outbox_antes_de_marcar: abortar` (una vez) al completar una compra | Un solo comprobante, una sola notificación, un solo correo | — |
| F20 | `docker compose restart db` durante el pago | Estado final correcto; ninguna venta confirmada se pierde | ≤ 1 |
| F21 | Cargo creado con `POST <simulador>/control/cargos` (el sistema no lo conoce) | Diferencia `pago_sin_compra` en ≤ 5 min, notificación a finanzas y reembolso automático del monto total; la diferencia queda `resuelta` (E09 §5.7.1) | 1 |

Criterio global tras cada fila y al final: **cuadre de dinero correcto** (V03 §5.2) e invariantes INV-04 a INV-09 sin filas. Resultado esperado del conjunto: **0 cobros sin entrada ni reembolso**.

### 4.5 Caída de un componente — RNF-FIA-07, RNF-FIA-05

Con la carga de 4.1 en régimen:

| Minuto | Acción | Se espera |
|---|---|---|
| 4 | `docker compose kill api-2` | `proxy` deja de enviarle tráfico en ≤ 5 s; los usuarios reconectan su SSE a `api-1`; los pagos en vuelo de `api-2` se resuelven por reintento con la misma clave, aviso o conciliación |
| 7 | `docker compose start api-2` | Vuelve a recibir tráfico |
| 9 | `docker compose kill worker` (60 s) y `start` | Durante la pausa no vencen apartados ni salen correos; al volver se pone al día. Ninguna venta se pierde |
| 12 | `docker compose pause redis` (20 s) y `unpause` | Las compras con apartado siguen (PostgreSQL); la admisión general falla abierta; el SSE se interrumpe y se recupera |

Criterios: se siguen cumpliendo los umbrales de 4.1 en el conjunto de la prueba (con una ventana de degradación ≤ 30 s tras cada acción, que se reporta aparte); **0** compras `completada` perdidas (las que el generador vio como `completada` existen en la base); invariantes y cuadre de dinero correctos (FIA-01 y FIA-02).

### 4.6 Estrés — RNF-REN-08

| Elemento | Definición |
|---|---|
| Modelo | Mismo recorrido de 4.1; la llegada sube en escalones de 250 recorridos/min cada 3 min (500, 750, 1 000, …). La fila general sigue activa con su cupo de 2 000: se mide también una variante con `fila_max_activos` elevado **solo para esta prueba** mediante el parámetro, para encontrar el límite del servidor y no el de la admisión |
| Punto de quiebre | Primer escalón donde p95 de apartar > 600 ms (el doble de la meta) **o** errores > 1 % |
| Informe | Capacidad máxima sostenida (compras/min y peticiones/s), margen sobre la meta (× veces), **primer componente que se satura** y la evidencia (CPU por contenedor con `docker stats`, conexiones en uso, esperas por bloqueos en `pg_stat_activity`, retraso del bucle de eventos), y qué se haría para subir el límite |

No tiene umbral de aprobación: el entregable es el informe (`docs/evidencias/carga/estres.md`).

### 4.7 Informe "antes y después" (entregable de la sección 12 de los requerimientos)

Se ejecuta 4.1 dos veces y se comparan:

- **Antes:** al terminar la fase 3 del plan (compra funcional, sin optimizar): una réplica de `api`, sin micro-caché, sin agrupación de eventos.
- **Después:** al final, con la configuración completa.

El informe (`docs/evidencias/carga/antes-y-despues.md`) muestra por ruta p50, p95, p99, errores y uso de CPU, y explica qué cambio produjo cada mejora.

## 5. Pruebas de caos adicionales (RNF-FIA-05)

Además de 4.5: matar `api-1` en el instante de mayor concurrencia de 4.3; reiniciar `db` durante 4.1 (se acepta una ventana de errores ≤ 30 s; invariantes correctos); `simulador` en `lenta` (5 s) durante 4.1 (los apartados no vencen en masa gracias a la gracia; el cortacircuitos no se abre por lentitud dentro del tiempo límite). Guiones en `pruebas/caos/`; cada uno termina con invariantes y cuadre de dinero.

## 6. Pruebas de seguridad (RNF-SEG-01, SEG-02)

| Prueba | Cómo | Criterio |
|---|---|---|
| Matriz de permisos | Para cada ruta de `openapi.json` × cada cuenta de V03 §3.5 × (sede propia, sede ajena) | Coincide con E10 §4. Ninguna ruta sin permiso declarado |
| Recursos ajenos | Cliente A pide compras, entradas, apartados, ofertas y comprobantes de B | `404` en todos |
| Segundo factor | Personal con contraseña correcta y sin TOTP llama a cualquier ruta protegida | `MFA_REQUERIDO` |
| Manipulación de precio y estado | Enviar `precio`, `estado`, `cuenta_id` en los cuerpos | `VALIDACION` |
| Falsificación del QR | Firma con otra llave; carga alterada con la firma original; `kid` inexistente | `FIRMA_INVALIDA` |
| Avisos | Firma inválida; marca de tiempo antigua; repetición | `401`; `401`; `200` sin efecto |
| CSRF | `POST` con cookie válida y sin `X-KC-CSRF`, o con `Origin` ajeno | `403` |
| Fuerza bruta | 6 códigos incorrectos; 4 pagos rechazados | `CUENTA_BLOQUEADA`; `PAGOS_BLOQUEADOS` |
| Límite de peticiones | 30 peticiones en 1 s desde un origen | `429` con `Retry-After` a partir de la 21 |
| Cabeceras | Cualquier respuesta | Las de E10 §8; cookie con `HttpOnly; Secure; SameSite=Lax` |
| TLS | `testssl.sh` o `sslyze` contra `proxy` | Sin TLS 1.0 ni 1.1; sin cifrados débiles |
| Datos en reposo | Consultar por SQL de solo lectura las columnas `*_cifrado` | No contienen el valor en claro; dos cifrados del mismo valor difieren |
| Registros | V03 §4, última receta | Sin datos personales ni tokens |
| Auditoría | Modificar un registro con un usuario administrador de la base; borrar el último | `verificacion` devuelve `integra: false` y el `seq` correcto; el usuario de la aplicación no puede modificar |
| API de pruebas en `demo` | Levantar con `KC_ENTORNO=demo` y llamar `/api/prueba/reinicio` | `404` |
| Análisis automático | `seguridad.yml` | Sin hallazgos altos ni críticos |

## 7. Pruebas de precios (RNF-MAN-03)

1. **Ejemplos** de V03 §3.4 (tabla de precios esperados).
2. **Propiedades** P1 a P7 de E09 §2.3 con `hypothesis` (generando bases, pisos, techos, reglas y ocupaciones válidas).
3. **Mutación** con `mutmut` sobre `precios/dominio.py`: puntaje ≥ 80 %; cada mutante superviviente se justifica o se mata con una prueba nueva. Informe en `docs/evidencias/mutacion/`.
4. **Validación de configuración:** cada regla de E09 §2.5 con un caso que la viola.

## 8. Evaluación del pronóstico (RNF-DAT-01)

`POST /admin/pronosticos/corridas` sobre el historial semilla → la corrida reporta, por pliegue, MAPE y WAPE del modelo y de la línea base. Criterio: `supera_linea_base = true` y MAPE promedio del modelo < MAPE promedio de la línea base. La prueba verifica además que ningún pliegue entrenó con datos posteriores a su semana de evaluación (la corrida reporta el rango de fechas de entrenamiento de cada pliegue).

## 9. Pruebas con personas

| Prueba | Requerimiento | Procedimiento | Criterio |
|---|---|---|---|
| Evaluación heurística | RNF-USA-04 | E12 §9, antes de programar las pantallas | Todos los hallazgos de severidad 3 y 4 corregidos |
| Usabilidad con 5 usuarios | RNF-USA-02 | E12 §10 | SUS promedio ≥ 70 |
| Accesibilidad | RNF-USA-03 | `axe-core` automático + recorrido manual con teclado y lector de pantalla | 0 violaciones serias; flujo de compra completado solo con teclado |
| Compatibilidad | RNF-COM-01 | Playwright en los tres motores + prueba manual en un Android y un iPhone reales | Flujo de compra completado en todos |
| Instalación | RNF-USA-01 | Instalar la PWA en un celular; Lighthouse | Instalable; compra en ≤ 5 pasos |

## 10. Simulacro de recuperación (RNF-FIA-04)

Procedimiento de E11 §7. Criterio: recuperación en < 60 min con pérdida ≤ 15 min; invariantes correctos tras restaurar.

## 11. Criterios de entrada y de salida por entrega

| Entrega | Debe estar en verde |
|---|---|
| PC3 (interfaces y codificación I) | Unitarias e integración de las fases 1 a 3; aceptación de catálogo, precios, apartado y compra feliz; evaluación heurística hecha |
| PC4 (base de datos, servidor, prototipo) | Aceptación de todos los Must; pruebas 4.3 y 4.4 completas; informe "antes" de 4.7; planes de ejecución (RNF-REN-05) |
| Entrega final | Todo V02; pruebas 4.1 a 4.6 con informe; seguridad; mutación; SUS; simulacro de recuperación; matriz de trazabilidad actualizada con el resultado de cada prueba |

## 12. Registro de resultados

Cada ejecución de las pruebas de la sección 4 deja en `docs/evidencias/carga/<fecha>-<prueba>/`: la configuración usada, la versión del código (commit), el resumen de métricas, las gráficas de Grafana exportadas y el resultado de invariantes y cuadre. Un defecto se registra como incidencia con: criterio violado, pasos, resultado esperado y obtenido, y `traza_id`.
