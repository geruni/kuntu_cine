# Evaluación heurística de los bocetos (RNF-USA-04)

> **Tarea:** T-013 · **Criterio:** CA-RNF-USA-04-1 · **Formato:** E12 §9
> **Estado:** BORRADOR. Lo completan las tres personas que evalúan. Se confirma en git **antes** de programar las pantallas.

## 1. Datos de la evaluación

| Dato | Valor |
|---|---|
| Fecha | _(aaaa-mm-dd)_ |
| Evaluador 1 (E1) | _(estudiante)_ |
| Evaluador 2 (E2) | _(compañero/a)_ |
| Evaluador 3 (E3) | _(compañero/a)_ |
| Material evaluado | Bocetos en `docs/evidencias/usabilidad/bocetos/` (lista de la sección 3) |
| Dispositivo de referencia | Celular de 360 × 640 px (E12 §1); taquilla en pantalla ancha |

## 2. Método

1. Cada persona recorre **por separado** todos los bocetos de la sección 3 con las 10 heurísticas de Nielsen y anota sus hallazgos.
2. Se juntan los hallazgos y se quitan los repetidos. Cada hallazgo tiene una sola fila en la sección 5.
3. Cada persona puntúa **todos** los hallazgos, también los que no encontró, con esta escala:

   | Severidad | Significado |
   |---|---|
   | 0 | No es un problema de usabilidad |
   | 1 | Solo estético; se corrige si sobra tiempo |
   | 2 | Menor; baja prioridad |
   | 3 | Mayor; alta prioridad, se corrige antes de programar |
   | 4 | Catastrófico; se corrige antes de programar, sin excepción |

4. La **severidad** de la sección 5 es la mediana de las tres puntuaciones. Las tres puntuaciones quedan en el anexo A.
5. Todo hallazgo con severidad 3 o 4 lleva una corrección que se aplica en los bocetos antes de programar.

### Las 10 heurísticas

| # | Heurística | Qué se pregunta en cada boceto |
|---|---|---|
| H1 | Visibilidad del estado del sistema | ¿La persona sabe qué está pasando (cargando, apartado, tiempo restante, pago en curso, conexión)? |
| H2 | Relación entre el sistema y el mundo real | ¿Usa palabras del cine y del Perú (función, butaca, boleta, Yape, S/)? ¿Evita términos técnicos? |
| H3 | Control y libertad del usuario | ¿Puede volver atrás, cancelar o deshacer sin perder lo hecho ni pagar dos veces? |
| H4 | Consistencia y estándares | ¿Los mismos estados tienen el mismo color, forma y nombre en todas las áreas? |
| H5 | Prevención de errores | ¿El diseño evita el error antes de que ocurra (botones desactivados, confirmaciones, reglas explicadas)? |
| H6 | Reconocer antes que recordar | ¿Lo necesario para decidir está a la vista (resumen de compra, función elegida, total)? |
| H7 | Flexibilidad y eficiencia de uso | ¿Hay atajos para quien repite la tarea (sugerencia de asientos, llave de acceso, teclado en taquilla)? |
| H8 | Diseño estético y minimalista | ¿Cada pantalla pide una sola decisión y no muestra información que sobra? |
| H9 | Ayudar a reconocer, diagnosticar y recuperarse de errores | ¿Los mensajes dicen qué pasó, qué pasa con los asientos o el dinero y qué hacer (E12 §6)? |
| H10 | Ayuda y documentación | ¿Hay ayuda donde hace falta (fila, reventa, política de cancelación)? |

## 3. Pantallas bocetadas (alcance)

Cada boceto muestra el estado normal y, donde aplique, los estados **cargando**, **vacío** y **error** (E12 §3). Celular primero (E12 §1), salvo taquilla.

### 3.1 Flujo de compra (E12 §2)

| Id | Pantalla | Ruta | Qué debe verse | Boceto |
|---|---|---|---|---|
| C1 | Paso 1 · Función (ficha de película) | `/pelicula/:id` | Sede, día y horario; precio desde | ☐ |
| C2 | Fila (solo si hay espera) | `/fila/:ambito` | Posición, tiempo estimado, qué pasa si cierra la pestaña | ☐ |
| C3 | Paso 2 · Asientos | `/funcion/:id/asientos` | Mapa, leyenda de 4 estados, "Sugerir asientos", "Apartar", vista de lista; errores `ASIENTO_NO_DISPONIBLE` y `ASIENTO_AISLADO` | ☐ |
| C4 | Paso 3 · Entradas y comprobante | `/compra/entradas` | Barra fija con contador y total; tipo por asiento; aviso RN-17; boleta/factura; DNI si supera S/ 700 | ☐ |
| C5 | Paso 4 · Pago | `/compra/:id/pago` | Yape o tarjeta; botón "Pagar S/ …" que se desactiva; contador a 60 s; enlace a la política de cancelación | ☐ |
| C6 | "Estamos confirmando tu pago" (respuesta `202`) | `/compra/:id/pago` | Sin botón de pagar; mensaje de E12 §6 | ☐ |
| C7 | "Tu apartado venció" | — | Botón para volver a elegir; lo del paso 3 se conserva | ☐ |
| C8 | Paso 5 · Confirmación | `/compra/:id` | Estados `completada` (QR), `reembolsando`, `fallida`, `expirada` | ☐ |

### 3.2 Otras pantallas de cliente (E12 §3)

| Id | Pantalla | Qué debe verse | Boceto |
|---|---|---|---|
| C9 | Cartelera y búsqueda | Sede, fecha, búsqueda con errores de tipeo, estado vacío | ☐ |
| C10 | Ingresar y registrarse | Correo → código; llave de acceso; consentimientos (E12 §11) | ☐ |
| C11 | Mis entradas y detalle de entrada (QR) | QR sin conexión; franja "Sin conexión: mostrando tus entradas guardadas" | ☐ |
| C12 | Mis compras y cancelar compra | Confirmación antes de cancelar; `FUERA_DE_PLAZO` | ☐ |
| C13 | Opciones por función cancelada | Elegir reembolso u otra función | ☐ |
| C14 | Reventa: publicar, mis ofertas, ofertas de una función | Ayuda sobre la reventa (H10) | ☐ |
| C15 | Mi cuenta: datos, sesiones, llaves de acceso, privacidad | Descargar datos, borrar cuenta | ☐ |
| C16 | Notificaciones | — | ☐ |
| C17 | Libro de Reclamaciones: formulario y seguimiento | — | ☐ |
| C18 | Términos, privacidad y política de cancelación | — | ☐ |

### 3.3 Mapa de asientos accesible (E12 §4)

| Id | Aspecto del boceto | Boceto |
|---|---|---|
| M1 | Estados por color **y** forma: libre (contorno), seleccionado (relleno + ✓), apartado (rayado), vendido (gris + ✕), bloqueado (diagonal); silla de ruedas y acompañante | ☐ |
| M2 | Texto "Pantalla" sobre la fila A; desplazamiento dentro del contenedor al 200 % | ☐ |
| M3 | Vista de lista por filas como alternativa al mapa | ☐ |
| M4 | Dónde aparece el aviso en vivo ("El asiento F-12 ya no está disponible") | ☐ |

### 3.4 Taquilla (E12 §3, pantalla ancha)

| Id | Pantalla | Boceto |
|---|---|---|
| T1 | Ingresar con segundo factor | ☐ |
| T2 | Abrir turno | ☐ |
| T3 | Venta en una sola pantalla: función → asientos → entradas y cobro, con atajos de teclado | ☐ |
| T4 | Buscar compra por código; imprimir o mostrar QR | ☐ |
| T5 | Reembolsos en efectivo | ☐ |
| T6 | Regularizar tarifa | ☐ |
| T7 | Cierre con arqueo | ☐ |

### 3.5 Lector de puerta (E12 §3 y §8)

| Id | Pantalla | Qué debe verse | Boceto |
|---|---|---|---|
| P1 | Ingresar | — | ☐ |
| P2 | Registrar lector y elegir funciones | — | ☐ |
| P3 | Lector (cámara) | Botones grandes Ingreso / Salida / Reingreso; indicador "En línea" / "Sin conexión · 14 pendientes" | ☐ |
| P4 | Resultado aceptado | Verde a pantalla completa: "ADELANTE — F-12 · Sala 3" | ☐ |
| P5 | Resultado rechazado | Rojo con el motivo: "YA USADA a las 7:12 p. m.", "ES DE OTRA FUNCIÓN: Sala 5, 9:40 p. m." | ☐ |
| P6 | Verificación obligatoria | Franja ámbar que hay que tocar: "Verificar DNI: adulto mayor", "Verificar edad: +18" | ☐ |
| P7 | Salida y reingreso; estado de sincronización | — | ☐ |

## 4. Riesgos que E12 §9 pide revisar

Vienen de la lista de verificación de E12 §9. Cada uno se confirma o se descarta en los bocetos. Si se confirma, pasa a la sección 5 con su severidad.

| Heurística | Riesgo | Bocetos | Resultado |
|---|---|---|---|
| H1 | El contador del apartado queda oculto por el teclado del celular | C4, C5 | _(confirmado / descartado)_ |
| H2 | La gente dice "reservado" y no "apartado" | C3, C4, C7 | _(confirmado / descartado; se prueba con usuarios, E12 §10)_ |
| H3 | "Atrás" del navegador en el paso 4 duplica el pago | C5, C6 | _(confirmado / descartado)_ |
| H5 | Falta confirmación en acciones masivas (cancelar una función) | gestión | _(fuera de estos bocetos; anotar si se boceta)_ |
| H8 | La tabla de reglas de la pantalla de precios se satura | gestión | _(fuera de estos bocetos; anotar si se boceta)_ |

## 5. Hallazgos

Una fila por hallazgo. `pantalla` usa el Id de la sección 3. `heuristica` usa H1 a H10. `severidad` es la mediana de E1, E2 y E3 (anexo A).

| # | pantalla | heuristica | descripcion | severidad | correccion |
|---|---|---|---|---|---|
| 1 | _(C3)_ | _(H1)_ | _(qué se observó en el boceto)_ | _(0–4)_ | _(qué se cambia en el boceto y si ya se aplicó)_ |

## 6. Resumen

| Severidad | Cantidad | Corregidos en los bocetos |
|---|---|---|
| 4 | | |
| 3 | | |
| 2 | | |
| 1 | | |
| 0 | | |

Conclusión: _(¿quedan hallazgos de severidad 3 o 4 sin corregir? Si es así, no se programa esa pantalla hasta corregirlos.)_

## Anexo A. Puntuaciones individuales

| # | E1 | E2 | E3 | Mediana |
|---|---|---|---|---|
| 1 | | | | |
