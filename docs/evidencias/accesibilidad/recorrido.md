# Recorrido manual con lector de pantalla (E12 §5, CA-RNF-USA-03-2)

> **ESTADO: PENDIENTE. Nadie lo ha hecho todavía.** Este recorrido lo hace **una persona** con un
> lector de pantalla real. Lo que está abajo es la plantilla: cada `☐` y cada _(por llenar)_ espera
> lo que esa persona encuentre. **No se dan por buenas las casillas vacías.**
>
> Aviso para quien revise: la prueba `test_E12_5_recorrido_manual_con_teclado_y_lector_de_pantalla`
> solo busca las palabras "teclado" y el nombre de un lector en esta carpeta, así que **pasa con la
> plantilla vacía**. Que pase no significa que el recorrido esté hecho (duda 361).

Lo que sí está hecho, automático: [`axe.md`](axe.md) (axe-core en cada pantalla, antes y después de
T-057) y [`teclado.md`](teclado.md) (el recorrido solo con teclado, medido en Playwright).

## Datos del recorrido

| Campo | Valor |
|---|---|
| Persona que lo hizo | _(por llenar; un código o el rol, no hace falta el nombre)_ |
| Fecha | _(por llenar)_ |
| Celular o computadora, sistema y navegador | _(por llenar; p. ej. "Android 14, Chrome 131")_ |
| Lector de pantalla y versión | _(por llenar: TalkBack o VoiceOver en el celular, como pide E12 §5; NVDA u Orca en escritorio, si se puede)_ |
| Entorno y versión de la web | _(por llenar: `prueba` o `demo`, y el commit o la fecha de la versión desplegada)_ |

## Qué revisar (de `pruebas/guiones/accesibilidad-manual.md`)

Para cada paso: lo que el lector **dijo** (copiado tal cual, si se puede) y si algo faltó o sobró.

### 1. Los 5 pasos de la compra

| Paso | Qué comprobar | ¿Bien? | Lo que dijo el lector / lo encontrado |
|---|---|---|---|
| 1 · Función | El título de la película, la sede, los días y horarios se anuncian como botones con su fecha y hora; el elegido se anuncia "presionado" o "seleccionado". | ☐ | _(por llenar)_ |
| 2 · Asientos | Cada asiento dice "Fila F, asiento 12, libre, S/ 22.00" (o "vendido", "apartado por otra persona", "no disponible"). Al elegir: "Elegiste el asiento: F-12". La palabra "Pantalla" está sobre la fila A. | ☐ | _(por llenar)_ |
| 2 · Asientos | "Sugerir asientos" funciona sin usar el mapa. | ☐ | _(por llenar)_ |
| 3 · Entradas | Cada tipo de entrada y su precio se leen; "boleta" y "factura" se anuncian como opciones; los errores se leen junto al campo. | ☐ | _(por llenar)_ |
| 4 · Pago | El contador de 8 minutos se anuncia **a los 60 s** del final (E12 §5, 2.2.1). "Pagar S/ …" dice el monto. Con un dato mal, el error se anuncia (`role=alert`) y el foco va al campo. | ☐ | _(por llenar)_ |
| 5 · Confirmación | "Compra completada" se anuncia al llegar; el QR dice "Código QR de la entrada, asiento F-12". | ☐ | _(por llenar)_ |
| Al cambiar de paso | El lector empieza a leer en el título del paso nuevo (el foco va al `h1`). | ☐ | _(por llenar)_ |

### 2. La sala de espera (fila)

| Qué comprobar | ¿Bien? | Lo encontrado |
|---|---|---|
| Al llegar se lee "Sala de espera" y la posición. | ☐ | _(por llenar)_ |
| Cuando cambia la posición o la espera, se anuncia sin interrumpir (región `polite`), y no a cada segundo. | ☐ | _(por llenar)_ |
| Cuando llega el turno, se anuncia y se puede seguir sin buscar el botón. | ☐ | _(por llenar)_ |

### 3. Mis entradas, Libro de Reclamaciones y encabezado

| Qué comprobar | ¿Bien? | Lo encontrado |
|---|---|---|
| "Mis entradas": cada entrada dice película, función y asiento; el QR tiene su texto. | ☐ | _(por llenar)_ |
| Libro: enviar la hoja vacía lleva el lector al resumen de errores, y cada enlace del resumen lleva a su campo. | ☐ | _(por llenar)_ |
| Libro: "Reclamo" y "Queja" se anuncian con su explicación (la ayuda va aparte del nombre). | ☐ | _(por llenar)_ |
| Encabezado: "Notificaciones, N sin leer" y "Hola, …: mi cuenta" se anuncian enteros, aunque en el celular el nombre se vea recortado. | ☐ | _(por llenar)_ |
| Mi cuenta → Privacidad: el interruptor se anuncia como "interruptor", con su estado, y al cambiarlo se lee "Activado…" o "Desactivado…". | ☐ | _(por llenar)_ |
| Panel de gestión: el `<details>` "Ver las ventas día por día" se anuncia "contraído"; al abrirlo, la tabla se lee con sus encabezados. ¿Basta así o la tabla debería verse abierta? (T-051) | ☐ | _(por llenar)_ |

### 4. Teclado en escritorio, zoom y ancho

El recorrido con teclado ya está medido en [`teclado.md`](teclado.md). Lo que una persona debe
confirmar a ojo:

| Qué comprobar | ¿Bien? | Lo encontrado |
|---|---|---|
| Teclado: la compra completa sin ratón; el contorno de foco se ve siempre (incluido el mapa, en oro). | ☐ | _(por llenar)_ |
| Zoom al 200 % en escritorio: todo se lee y se usa; solo el mapa se desplaza dentro de su caja. | ☐ | _(por llenar)_ |
| Ancho de 320 px: sin desplazamiento horizontal fuera del mapa (E12 §5, 1.4.10). | ☐ | _(por llenar)_ |

## Problemas encontrados

| # | Pantalla | Qué pasó | Gravedad (bloquea / molesta / cosmético) | Qué se hizo |
|---|---|---|---|---|
| _(por llenar)_ |  |  |  |  |

## Conclusión

_(por llenar: ¿se completa la compra solo con el lector de pantalla? ¿Qué hay que corregir antes de
dar por cumplido CA-RNF-USA-03-2?)_
