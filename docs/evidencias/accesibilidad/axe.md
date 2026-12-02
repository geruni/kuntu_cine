# axe-core por pantalla, antes y después de T-057 (E12 §5, CA-RNF-USA-03-1)

**Prueba:** `pruebas/e2e/pruebas/fase8-accesibilidad.spec.ts` (de la verificadora), con
`@axe-core/playwright` 4.10.1 y las reglas `wcag2a`, `wcag2aa`, `wcag21a` y `wcag21aa`. Falla con
impactos `serious` o `critical`; las violaciones menores quedan adjuntas al informe. Celular de
360 × 640 en Chromium y WebKit; 360 × 640 sin emulación táctil en Firefox (la configuración de la
prueba).

**Fecha:** 2026-12-02, entorno local (`make levantar`), base reiniciada con el escenario `base`.

## Resultado

| Corrida | Pruebas | Pantallas auditadas | Violaciones serias o críticas | Violaciones menores |
|---|---|---|---|---|
| Antes (rama `main`, Chromium) | 2 pasan, **8 fallan** | 52 | `color-contrast` en 25 pantallas | 0 |
| Después (rama `t-057-accesibilidad`, Chromium) | **10 de 10** | 52 | **0** | **0** |
| Después, Firefox | **10 de 10** | 52 | **0** | **0** |
| Después, WebKit (Docker, `mcr.microsoft.com/playwright:v1.49.1-noble`) | **10 de 10** | 52 | **0** | no se guardó (informe `list`, sin adjuntos) |

La verificadora había visto 5 fallos (2026-12-02); en la línea base de esta tarea fueron 8: las
pantallas de gestión del gerente, de finanzas y de administración también fallaron. La causa
(abajo) depende de cuánto tarda cada pantalla en dibujarse, así que el número variaba entre
corridas.

Los detalles de cada pantalla, con los selectores que señaló axe, están en
[`axe-antes-chromium.json`](axe-antes-chromium.json),
[`axe-despues-chromium.json`](axe-despues-chromium.json) y
[`axe-despues-firefox.json`](axe-despues-firefox.json).

## Causa y corrección

Ningún token de color estaba mal: la paleta de `:root` cumple 4,5:1 en texto y 3:1 en bordes (lo
comprueba ahora `web/src/pruebas/t057.test.ts`). axe señalaba también títulos en `--texto`
(15:1), lo que no podía venir de un color.

La causa era la **animación de entrada** del sistema de diseño (`@keyframes subir` en
`web/src/estilos/base.css`): cada bloque de la pantalla subía **y aparecía desde
`opacity: 0.01`**, escalonado hasta 400 ms, durante 650 ms. axe calcula el contraste con la
opacidad del momento, y la prueba audita en cuanto la pantalla deja de cargar. Comprobado con una
sonda sobre la portada de gestión: **15 nodos sin contraste al instante, 0 a los 2,5 s y 0 con
`prefers-reduced-motion`**.

No era un falso positivo: durante casi un segundo el texto de verdad estaba por debajo de 4,5:1
(1.4.3). La corrección es de raíz y en un solo sitio: la entrada **solo se desplaza, ya no se
desvanece** (`from { transform: translateY(14px); }`). Se conserva el movimiento escalonado; con
`prefers-reduced-motion` sigue apagada. Las otras dos animaciones con opacidad son pasajeras y no
tocan texto de lectura: `lista-abrir` (160 ms, la lista desplegable) y `cascada` (el dibujo de las
butacas, un gráfico).

No hay modo oscuro (`color-scheme: light` fijo en `:root`), así que no hubo nada que revisar ahí.

## Pantalla por pantalla (Chromium antes; Chromium y Firefox después)

"5+ nodos": la prueba guarda hasta 5 selectores por regla.

| Pantalla | antes-chromium | despues-chromium | despues-firefox |
|---|---|---|---|
| `1-funcion` | color-contrast (serious, 1 nodos) | 0 | 0 |
| `2-asientos` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `3-entradas` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `3-entradas-factura` | 0 | 0 | 0 |
| `4-pago` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `5-confirmacion` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `fila` | color-contrast (serious, 4 nodos) | 0 | 0 |
| `cartelera` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `mis-entradas` | color-contrast (serious, 2 nodos) | 0 | 0 |
| `mis-compras` | color-contrast (serious, 4 nodos) | 0 | 0 |
| `notificaciones` | color-contrast (serious, 4 nodos) | 0 | 0 |
| `mi-cuenta` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `libro-de-reclamaciones` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `terminos` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `privacidad` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `politica-de-cancelacion` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `ficha-de-pelicula` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `ingresar` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/taquilla-portada · cajero.lol` | 0 | 0 | 0 |
| `/puerta-portada · ingreso.lol` | 0 | 0 | 0 |
| `/gestion-portada · supervisor.lol` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/aforo · supervisor.lol` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/cortesias · supervisor.lol` | 0 | 0 | 0 |
| `/gestion/reclamos · supervisor.lol` | 0 | 0 | 0 |
| `/gestion-portada · operaciones.lol` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/aforo · operaciones.lol` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/pronostico · operaciones.lol` | 0 | 0 | 0 |
| `/gestion/funciones · operaciones.lol` | 0 | 0 | 0 |
| `/gestion/peliculas · operaciones.lol` | 0 | 0 | 0 |
| `/gestion/salas · operaciones.lol` | 0 | 0 | 0 |
| `/gestion-portada · gerente1` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/panel · gerente1` | 0 | 0 | 0 |
| `/gestion/aforo · gerente1` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/pronostico · gerente1` | 0 | 0 | 0 |
| `/gestion/preventas · gerente1` | 0 | 0 | 0 |
| `/gestion/cortesias · gerente1` | 0 | 0 | 0 |
| `/gestion/precios · gerente1` | 0 | 0 | 0 |
| `/gestion/tipos-entrada · gerente1` | 0 | 0 | 0 |
| `/gestion/aprobaciones · gerente1` | 0 | 0 | 0 |
| `/gestion/auditoria · gerente1` | 0 | 0 | 0 |
| `/gestion/parametros · gerente1` | 0 | 0 | 0 |
| `/gestion-portada · finanzas` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/conciliacion · finanzas` | 0 | 0 | 0 |
| `/gestion/reembolsos · finanzas` | 0 | 0 | 0 |
| `/gestion/reportes · finanzas` | 0 | 0 | 0 |
| `/gestion/reclamos · finanzas` | 0 | 0 | 0 |
| `/gestion/auditoria · finanzas` | 0 | 0 | 0 |
| `/gestion/antifraude · finanzas` | 0 | 0 | 0 |
| `/gestion-portada · admin` | color-contrast (serious, 5+ nodos) | 0 | 0 |
| `/gestion/auditoria · admin` | 0 | 0 | 0 |
| `/gestion/antifraude · admin` | 0 | 0 | 0 |
| `/gestion/personal · admin` | 0 | 0 | 0 |
