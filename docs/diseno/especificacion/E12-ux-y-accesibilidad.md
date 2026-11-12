# E12 · Experiencia de usuario y accesibilidad

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora, estudiante
> Cubre RNF-USA-01 a 05, RNF-COM-01, RF-CLI-12 y los entregables de evaluación heurística y de usabilidad.

## 1. Principios de diseño

1. **Primero el celular.** Se diseña para 360 × 640 px y se adapta hacia arriba. Zonas táctiles de al menos 44 × 44 px.
2. **Una decisión por pantalla** en el flujo de compra.
3. **El tiempo siempre visible:** desde que hay un apartado, un contador muestra cuánto falta.
4. **Nunca un callejón sin salida:** todo error dice qué pasó, qué ocurre con los asientos y el dinero, y qué puede hacer la persona.
5. **El estado del sistema manda:** la pantalla refleja lo que dice el servidor; nunca asume éxito.
6. Interfaz en español; montos como `S/ 18.50`; fechas y horas en hora de Lima, formato `jue 19 nov · 7:30 p. m.` (RNF-USA-05). Se usa `Intl.DateTimeFormat('es-PE', {timeZone: 'America/Lima'})` y `Intl.NumberFormat('es-PE', {style: 'currency', currency: 'PEN'})`.

## 2. Flujo de compra en 5 pasos (RNF-USA-01)

Iniciar sesión y la fila **no son pasos de compra**: son condiciones previas que, en el caso normal, no se ven (sesión ya iniciada; admisión inmediata).

| Paso | Pantalla | Qué hace la persona | Llamadas |
|---|---|---|---|
| 1 | **Función** (`/pelicula/:id`) | Elige sede, día y horario | `GET /peliculas/{id}` |
| — | *Fila* (`/fila/:ambito`) — solo si hay espera | Espera viendo su posición y el tiempo estimado | `POST /filas/{ambito}/turnos`, `GET …/estado` |
| 2 | **Asientos** (`/funcion/:id/asientos`) | Elige asientos en el mapa o acepta la sugerencia; pulsa "Apartar" | `GET …/mapa`, SSE `funcion:<id>`, `POST …/sugerencias`, `POST /apartados` |
| 3 | **Entradas y comprobante** (`/compra/entradas`) | Elige el tipo de cada entrada; boleta o factura | `POST /compras` |
| 4 | **Pago** (`/compra/:id/pago`) | Elige Yape o tarjeta e ingresa los datos | Tokenización en la pasarela, `POST /compras/{id}/pagos`, SSE `compra:<id>` |
| 5 | **Confirmación** (`/compra/:id`) | Ve sus entradas con QR | `GET /compras/{id}` |

Reglas de las pantallas:

- **Paso 2.** Leyenda de los cuatro estados. Al pulsar un asiento `libre` se marca como seleccionado (solo local); el servidor se entera en "Apartar". Si responde `ASIENTO_NO_DISPONIBLE`, el mapa se actualiza, los asientos perdidos se resaltan y el mensaje dice cuáles fueron. Si responde `ASIENTO_AISLADO`, se resalta el asiento que quedaría solo y se propone la corrección.
- **Pasos 3 y 4.** Barra fija con el contador del apartado (`vence_en`) y el total. Cuando faltan 60 s, el contador cambia de color y se anuncia a los lectores de pantalla. Al llegar a 0: pantalla "Tu apartado venció" con un botón para volver a elegir.
- **Paso 3.** Cada asiento muestra un selector con los `tipos_permitidos` y su precio. Si se elige una tarifa reducida, aparece el aviso "Deberás mostrar <documento> al ingresar" (RN-17). Boleta por defecto; "Necesito factura" despliega RUC y razón social; si el total supera S/ 700 se pide el DNI (RN-25).
- **Paso 4.** El botón "Pagar S/ 37.50" se desactiva al pulsarlo y muestra progreso. La `Idempotency-Key` se genera al entrar a la pantalla y **se reutiliza** si la persona reintenta o recarga (se guarda en `sessionStorage` por compra); solo se genera una nueva tras un rechazo. Con respuesta `202`: pantalla "Estamos confirmando tu pago" que escucha `compra:<id>`; nunca muestra el botón de pagar otra vez.
- **Paso 5.** Estados posibles: `completada` (entradas y QR), `reembolsando` ("No pudimos emitir tus entradas. Te devolveremos S/ 37.50 automáticamente"), `fallida`, `expirada`.

## 3. Inventario de pantallas

| Área | Pantallas | Requerimientos |
|---|---|---|
| `cliente` | Cartelera y búsqueda · Ficha de película · Fila · Asientos · Entradas y comprobante · Pago · Confirmación · Mis entradas · Detalle de entrada (QR) · Mis compras · Cancelar compra · Opciones por función cancelada · Reventa: publicar, mis ofertas, ofertas de una función · Ingresar y registrarse · Mi cuenta: datos, sesiones, llaves de acceso, privacidad (consentimientos, descargar datos, borrar cuenta) · Notificaciones · Libro de Reclamaciones: formulario y seguimiento · Términos, privacidad y política de cancelación | RF-CLI-01 a 22, 26 |
| `taquilla` | Ingresar (con segundo factor) · Abrir turno · Venta (función → asientos → entradas y cobro, en una sola pantalla ancha) · Buscar compra por código · Imprimir o mostrar QR · Reembolsos en efectivo · Regularizar tarifa · Cierre con arqueo | RF-TAQ-01 a 04, 06 |
| `puerta` | Ingresar · Registrar lector y elegir funciones · Lector (cámara) con resultado a pantalla completa · Salida y reingreso · Estado de sincronización | RF-ING-01, 02, 04, 05 |
| `gestion` | Aforo en vivo y lectores (supervisor) · Cortesías · Catálogo: películas, salas, funciones, bloqueos, cancelar y reprogramar (operaciones) · Pronóstico · Precios: versiones, reglas, simulación, publicación · Tipos de entrada · Parámetros · Preventas · Aprobaciones · Panel (gerencia) · Conciliación · Reembolsos manuales · Reportes · Auditoría (finanzas) · Personal · Alertas antifraude (TI) · Reclamos | RF-SUP, RF-GER, RF-OPE, RF-FIN, RF-ADM |

Cada pantalla define tres estados además del normal: **cargando** (esqueleto, no una rueda a pantalla completa), **vacío** (texto y una acción sugerida) y **error** (mensaje de §6 y botón de reintentar).

## 4. Mapa de asientos accesible (RNF-USA-03)

| Aspecto | Especificación |
|---|---|
| Tecnología | SVG (≤ 180 asientos); cada asiento es un botón |
| Estructura | `role="grid"` con una fila (`role="row"`) por fila de la sala; cada asiento `role="gridcell"` con un botón |
| Nombre accesible | `aria-label="Fila F, asiento 12, libre, S/ 22.00"`; para los demás estados: "apartado por otra persona", "vendido", "no disponible". Seleccionado: `aria-pressed="true"` |
| Teclado | Flechas mueven el foco entre asientos (una sola parada de tabulación en el mapa); `Espacio` o `Enter` selecciona; `Inicio` y `Fin` van a los extremos de la fila |
| No solo color | Cada estado se distingue por **color y forma**: libre (contorno), seleccionado (relleno + ✓), apartado (rayado), vendido (relleno gris + ✕), bloqueado (línea diagonal). Silla de ruedas y acompañante con su icono |
| Contraste | Texto ≥ 4,5:1; elementos gráficos ≥ 3:1 |
| Cambios en vivo | Región `aria-live="polite"` que anuncia solo lo que afecta a la selección de la persona ("El asiento F-12 ya no está disponible"). Los demás cambios no se anuncian |
| Zoom | Usable al 200 % y con zoom táctil; el mapa se desplaza dentro de su contenedor |
| Alternativa | Botón "Sugerir asientos" que evita usar el mapa (RF-CLI-04) y una vista de lista por filas |
| Referencia | Texto "Pantalla" sobre la fila A |

## 5. Requisitos WCAG 2.1 AA del flujo de compra

| Criterio | Cómo se cumple |
|---|---|
| 1.1.1 Contenido no textual | Pósteres con `alt` = título; QR con `alt` = "Código QR de la entrada, asiento F-12" |
| 1.3.1 Información y relaciones | Encabezados jerárquicos, etiquetas `<label>` en todos los campos, tablas con encabezados |
| 1.4.3 / 1.4.11 Contraste | Paleta verificada: ≥ 4,5:1 texto, ≥ 3:1 gráficos |
| 1.4.4 / 1.4.10 Tamaño y reajuste | Unidades relativas; sin desplazamiento horizontal a 320 px de ancho |
| 2.1.1 Teclado | Todo el flujo se completa sin ratón (incluido el mapa) |
| 2.2.1 Tiempo ajustable | El límite de 8 min es **esencial** para la venta (excepción del criterio). Se avisa al inicio, se muestra el contador y se anuncia a los 60 s. Al vencer, lo elegido en el paso 3 se conserva para reintentar |
| 2.4.3 / 2.4.7 Orden y foco visible | Foco visible con contorno de 2 px; al cambiar de paso, el foco va al encabezado del paso |
| 3.3.1 / 3.3.3 Errores | Mensaje junto al campo y resumen al inicio del formulario, con `aria-describedby` |
| 4.1.3 Mensajes de estado | `role="status"` para confirmaciones; `role="alert"` para errores bloqueantes |

Verificación: `axe-core` en cada pantalla del flujo dentro de las pruebas de Playwright (cero violaciones serias o críticas) + recorrido manual con teclado y con lector de pantalla (TalkBack o VoiceOver) documentado en `docs/evidencias/accesibilidad/`.

## 6. Mensajes de error (por `codigo`)

La aplicación web traduce `codigo` a un mensaje; nunca muestra el `detalle` técnico. Plantilla: **qué pasó · qué ocurre con tus asientos o tu dinero · qué puedes hacer**.

| `codigo` | Mensaje |
|---|---|
| `ASIENTO_NO_DISPONIBLE` | "Alguien tomó los asientos F-12 y F-13 un instante antes. No se apartó ninguno. Elige otros." |
| `ASIENTO_AISLADO` | "Tu selección deja un asiento solo (F-14). Mueve tu selección un lugar o incluye ese asiento." |
| `APARTADO_VENCIDO` | "Se acabó el tiempo y tus asientos quedaron libres. No se hizo ningún cobro. Puedes volver a elegir." |
| `PAGO_RECHAZADO` (reintentable) | "Tu pago no pasó (fondos insuficientes). Tus asientos siguen apartados hasta las 7:09 p. m. Te quedan 2 intentos." |
| `PAGO_RECHAZADO` (definitivo) | "No pudimos procesar tu pago y la compra se canceló. No se hizo ningún cobro. Tus asientos quedaron libres." |
| `PASARELA_NO_DISPONIBLE` | "El sistema de pagos no responde. Tus asientos siguen apartados hasta las 7:09 p. m. Vuelve a intentar en unos segundos." |
| Respuesta `202` al pagar | "Estamos confirmando tu pago. No cierres esta pantalla ni vuelvas a pagar. Si el pago se aprobó, recibirás tus entradas; si no podemos emitirlas, te devolveremos el dinero automáticamente." |
| `PASE_REQUERIDO` | "Tu turno para comprar venció. Vuelve a la fila para recibir uno nuevo." |
| `FILA_AGOTADA` | "Las entradas de esta preventa se agotaron. Gracias por esperar." |
| `LIMITE_ASIENTOS` | "Puedes comprar hasta 6 entradas de esta película en preventa. Ya tienes 4." |
| `LIMITE_DE_PETICIONES` | "Estás yendo muy rápido. Espera unos segundos e inténtalo de nuevo." |
| `FUERA_DE_PLAZO` | "Solo se puede cancelar hasta 2 horas antes de la función. Aún puedes revender tu entrada." |
| `CUENTA_BLOQUEADA` | "Demasiados intentos. Por seguridad, vuelve a intentar en 15 minutos." |
| `ERROR_INTERNO` | "Algo falló de nuestro lado. No se hizo ningún cobro nuevo. Inténtalo otra vez; si persiste, indica el código <traza_id>." |
| Sin conexión | "No hay conexión. Tus entradas siguen disponibles en 'Mis entradas'." |

## 7. Aplicación instalable y sin conexión (RNF-USA-01, RF-CLI-12)

| Elemento | Especificación |
|---|---|
| Manifiesto | `name: "Kuntur Cines"`, `display: "standalone"`, `lang: "es-PE"`, `start_url: "/"`, iconos de 192 y 512 px (también *maskable*), color de tema |
| Service worker | Generado con Workbox (`vite-plugin-pwa`), estrategia `injectManifest` |
| Recursos de la aplicación | Precargados (*precache*): la aplicación abre sin red |
| `GET /api/v1/yo/entradas`, `GET /api/v1/entradas/{id}` | *Network first* con 3 s de tiempo límite y respaldo en caché. Además, la aplicación guarda las entradas en IndexedDB al recibirlas |
| Cartelera y fichas | *Stale while revalidate* |
| Todo lo demás de la API (compras, pagos, apartados, fila, eventos) | **Solo red.** Nunca se cachea ni se reintenta en segundo plano (un pago repetido por el service worker sería un riesgo) |
| QR sin conexión | El `token_qr` se guarda con la entrada y el QR se **dibuja en el dispositivo**; no depende de una imagen del servidor |
| Aviso de estado | Franja "Sin conexión: mostrando tus entradas guardadas (actualizadas el …)". Una entrada mostrada sin conexión advierte que su estado puede haber cambiado |
| Al cerrar sesión o borrar la cuenta | Se borran IndexedDB y las cachés de datos |
| Actualización | Al detectar una versión nueva: aviso "Hay una versión nueva" con botón de recargar; nunca se recarga sola durante una compra |
| Área `puerta` | Precarga completa; el lector funciona sin red con la sesión ya iniciada (E09 §10.2) |

Compatibilidad (RNF-COM-01): dos últimas versiones de Chrome, Safari y Firefox en Android e iOS. Las pruebas de extremo a extremo corren en Chromium, Firefox y WebKit con perfil de celular. En iOS la instalación es manual ("Compartir → Agregar a inicio"): la aplicación muestra esa instrucción.

Presupuesto de rendimiento en un celular de gama media (red 4G simulada): paquete inicial del área `cliente` ≤ 200 KB comprimido; contenido principal visible (LCP) < 2,5 s; cada área se carga bajo demanda.

## 8. Lector de puerta

- Resultado a **pantalla completa** en ≤ 1 s: verde "ADELANTE — F-12 · Sala 3" o rojo con el motivo en palabras ("YA USADA a las 7:12 p. m.", "ES DE OTRA FUNCIÓN: Sala 5, 9:40 p. m."). Acompañado de sonido y vibración distintos para aceptar y rechazar.
- Si la entrada exige verificación (RF-ING-05), franja ámbar que **debe tocarse para continuar**: "Verificar DNI: adulto mayor" o "Verificar edad: +18".
- Indicador permanente: "En línea" / "Sin conexión · 14 pendientes".
- Botones grandes para cambiar de modo: Ingreso / Salida / Reingreso.

## 9. Evaluación heurística (RNF-USA-04)

Se hace **antes de programar** cada grupo de pantallas, sobre los bocetos (tarea T-013), con las 10 heurísticas de Nielsen. Tres evaluadores (el estudiante y dos compañeros) puntúan cada hallazgo de 0 (no es problema) a 4 (catastrófico). Formato del informe: `docs/evidencias/usabilidad/heuristica.md`, una fila por hallazgo (pantalla, heurística, descripción, severidad, corrección).

Lista de verificación inicial, ya aplicada a este diseño:

| # | Heurística | Cómo la atiende el diseño | Riesgo a revisar en los bocetos |
|---|---|---|---|
| 1 | Visibilidad del estado del sistema | Contador del apartado, posición en la fila, "confirmando tu pago", indicador de conexión | Que el contador no quede oculto por el teclado en el celular |
| 2 | Relación con el mundo real | Palabras del cine: función, butaca, boleta, Yape | Evitar "apartado" si los usuarios dicen "reservado": probar con usuarios |
| 3 | Control y libertad | Cancelar el apartado, volver atrás sin perderlo, retirar una reventa | Que "atrás" del navegador en el paso 4 no duplique el pago |
| 4 | Consistencia y estándares | Mismos colores y formas de estado en web, taquilla y leyenda | — |
| 5 | Prevención de errores | Botón de pago desactivado tras pulsar; RN-11 explicada antes del error; confirmación antes de cancelar una compra | Confirmaciones en acciones masivas (cancelar función) |
| 6 | Reconocer antes que recordar | Resumen de la compra visible en cada paso | — |
| 7 | Flexibilidad y eficiencia | Sugerencia de asientos; llave de acceso; taquilla en una sola pantalla con atajos de teclado | — |
| 8 | Diseño minimalista | Una decisión por pantalla | Pantalla de precios: la tabla de reglas puede saturarse |
| 9 | Ayuda ante errores | Mensajes de §6 | — |
| 10 | Ayuda y documentación | Preguntas frecuentes sobre la fila y la reventa; política de cancelación enlazada en el pago | — |

## 10. Prueba de usabilidad con usuarios (RNF-USA-02)

| Elemento | Definición |
|---|---|
| Participantes | Al menos 5, que no sean del equipo; al menos uno mayor de 50 años y uno que use lector de pantalla o solo teclado, si es posible |
| Entorno | Su propio celular contra el entorno `demo` o `prueba`, con el simulador de pagos |
| Tareas | T1 comprar 2 entradas (un adulto y un niño) para una función dada y pagar con Yape · T2 encontrar la entrada y mostrar el QR sin conexión (modo avión) · T3 publicar una entrada en reventa · T4 cancelar una compra · T5 presentar un reclamo |
| Medidas | Éxito por tarea, tiempo, número de errores, comentarios en voz alta |
| Cuestionario | SUS (10 preguntas, escala 1 a 5). Puntaje = (Σ impares − 5 + 25 − Σ pares) × 2,5. Meta: promedio ≥ 70 |
| Registro | Plantilla en `docs/evidencias/usabilidad/sus.md`: una fila por participante, puntaje, hallazgos y cambios aplicados |

## 11. Consentimiento y privacidad en la interfaz (RF-CLI-20, RF-CLI-21)

- Registro: dos casillas **obligatorias y separadas**, sin marcar por defecto ("Acepto los términos y condiciones", "Acepto la política de privacidad"), cada una con enlace al texto; una casilla **opcional** y separada para marketing; y la declaración "Soy mayor de 18 años".
- "Mi cuenta → Privacidad": interruptor de marketing, botón "Descargar mis datos", botón "Borrar mi cuenta" (explica qué se conserva y por qué: comprobantes por obligación tributaria).
- El enlace al **Libro de Reclamaciones** está en el pie de todas las pantallas del área `cliente`, con el icono oficial (AV-10).
