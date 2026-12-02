# Recorrido con teclado (E12 §5: 2.1.1, 2.4.1, 2.4.3, 2.4.7; CA-RNF-USA-03-2)

**Fecha:** 2026-12-02 · **Rama:** `t-057-accesibilidad` · **Navegador:** Chromium (Playwright 1.49.1),
celular de 360 × 640 con teclado · **Entorno:** local (`make levantar`), escenario `base`.

**Cómo se hizo:** automatizado en Playwright con [`guiones/recorrido-teclado.spec.ts`](guiones/recorrido-teclado.spec.ts)
(cómo repetirlo: [`guiones/LEEME.md`](guiones/LEEME.md)). En cada pantalla se tabula desde el
principio del documento hasta que el foco sale de la página, y en cada parada se anota el control
(rol y nombre), si tiene contorno de foco de al menos 2 px (en el control o, como el buscador, en
su contenedor con `:focus-within`), si quedó a la vista y si el foco se repite (trampa). La compra
se hace entera con el teclado: Tab, Enter, Espacio, flechas, Inicio y Fin. El detalle de cada
parada está en [`teclado.json`](teclado.json).

Esto **no reemplaza** el recorrido a ojo de una persona ni el del lector de pantalla
([`recorrido.md`](recorrido.md), pendiente): mide lo que se puede medir.

## Resultado

**231 paradas en 10 pantallas: todas con contorno de 2 px, todas a la vista, ninguna trampa.** El
foco nunca cae en `body` a mitad de camino.

| Pantalla | Paradas | Foco al llegar | Notas |
|---|---|---|---|
| Cartelera | 71 | `h1` | Muchas paradas (cada día y cada horario); por eso importa "Saltar al contenido". |
| 1 · Función (ficha) | 36 | — | Sede (select nativo, flechas), día y horario con Enter. |
| 2 · Asientos | 15 | `h1` "Elige tus asientos" | El mapa es **una sola parada** (E12 §4). Flechas entre filas, Inicio y Fin en la fila; Espacio elige y la región en vivo dice "Elegiste el asiento: E-1." |
| 3 · Entradas y comprobante | 14 | `h1` "Elige tus entradas" | |
| 4 · Pago | 15 | `h1` "Paga tu compra" | Los radios de medio de pago son una parada (flechas entre ellos). Pagar sin datos: `role=alert` y el foco va al primer campo con error (corregido en T-057). |
| 5 · Confirmación | 15 | `h1` "Compra completada: tus entradas" | |
| Mis entradas | 14 | — | |
| Mis compras | 12 | — | |
| Libro de Reclamaciones | 27 | — | Enviar la hoja vacía lleva el foco al resumen de errores (`role=alert`) con 9 enlaces; Enter en el primero lleva a su grupo de campos. |
| Sala de espera (fila) | 12 | `h1` "Sala de espera" | La posición y la espera se anuncian en una región `polite`. |

**Saltar al contenido** (2.4.1): el primer Tab de la página muestra el enlace (visible, con
contorno); Enter lleva el foco a `main#principal` y el siguiente Tab cae en el primer control del
contenido ("Buscar película" en la cartelera). Antes de T-057, `main` no tenía `tabIndex=-1`:
Chromium igual movía el punto de partida, pero Safari no mueve el foco a un elemento que no puede
recibirlo.

**Orden de tabulación** (2.4.3): siempre encabezado → contenido → pie, y dentro del contenido el
orden visual. Ejemplo, el paso 4 con Yape:

1. Saltar al contenido · 2. Kuntur Cines, ir a la cartelera · 3. Mis entradas · 4. Notificaciones ·
5. Hola, …: mi cuenta · 6. Salir · 7. ‹ Entradas · 8. Yape (radio) · 9. Celular de Yape ·
10. Código de aprobación · 11. Pagar S/ 18.00 · 12–15. Términos, Privacidad, Cancelación, Libro de
Reclamaciones.

El encabezado del cliente cambió en T-057: en el celular, "Notificaciones", "Hola, …" y "Salir"
bajan a una segunda fila. El orden visual sigue siendo el del DOM, así que el orden de tabulación
no cambió.

## Lo que se corrigió en T-057 por este recorrido

- **Pago sin datos:** el foco se quedaba en "Pagar"; ahora va al primer campo con error, cuyo
  mensaje se lee por `aria-describedby` (E12 §5, 3.3.1).
- **Botones que se desactivaban con el foco encima:** "Pagar", "Continuar al pago", "Enviar
  reclamo", "Consultar" (seguimiento) y el interruptor de marketing usaban `disabled` mientras
  esperaban al servidor. Un control desactivado pierde el foco; si la respuesta es un error, un
  lector de pantalla queda sin posición. Ahora usan `aria-disabled` (se ven igual: `base.css` ya
  daba el mismo estilo a `.boton[aria-disabled='true']`) y el doble envío lo sigue impidiendo el
  código (`useAccion` y `enVuelo`).
- **"Saltar al contenido":** `main` con `tabIndex=-1` en el cliente y en las áreas del personal.

## Lo que este recorrido no cubre

- Taquilla, puerta y gestión (no estaban en el alcance pedido; axe sí las audita).
- Firefox y WebKit: el recorrido se corrió solo en Chromium. `fase3-compra.spec.ts` (compra con
  teclado) y `fase2-asientos.spec.ts` (mapa) sí corren en los tres motores.
- Zoom al 200 % y 320 px de ancho: lo revisa una persona ([`recorrido.md`](recorrido.md)).
- Quedan unos 25 botones más con `disabled` mientras esperan (cuenta, reventa, cancelación,
  ingreso…): fuera del recorrido pedido; anotado como duda 362 en `avance/implementadora.md`.
