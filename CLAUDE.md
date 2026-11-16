# Kuntur Cines — guía para agentes

Plataforma de venta de entradas de cine (proyecto de curso, UNI). Vende cada asiento una sola vez, cobra una sola vez, valida el ingreso sin internet. Sin dinero real: la pasarela es un simulador.

## Antes de escribir código

1. Averigua **qué rol tienes** en esta sesión:
   - **Implementadora:** trabajas una tarea de `docs/diseno/gestion/G01-plan-de-implementacion.md`. Lee solo las secciones que indica su columna "Lee".
   - **Verificadora:** escribes pruebas en `pruebas/`. Lee `docs/diseno/verificacion/` y `docs/diseno/especificacion/`. **No abras** `servidor/`, `simulador/` ni `web/src/`.
2. Los nombres de módulos, tablas, estados, eventos, roles y códigos de error están en `docs/diseno/especificacion/E02-nombres-canonicos.md`. Úsalos **exactamente**. Si necesitas uno nuevo, detente y pregunta.
3. El alcance está en `E01-alcance-y-supuestos.md`. Lo marcado **D**, **F** o "variante avanzada" **no se programa**.

## Comandos

```bash
make preparar            # dependencias, llaves locales, .env
make levantar            # entorno local completo (https://localhost:8443)
make revisar             # ruff, mypy, import-linter, eslint, tsc
make probar-unitarias    # rápido; sin base de datos
make probar-integracion  # PostgreSQL y Redis reales (testcontainers)
make probar-aceptacion   # pruebas de caja negra contra el entorno levantado
make probar-e2e          # Playwright
make invariantes         # consultas que deben devolver cero filas
make openapi             # regenera docs/api/openapi.json
```

Una sola prueba: `cd servidor && uv run pytest pruebas/unitarias/precios -k tope`.

## Mapa del repositorio

- `servidor/kuntur/<modulo>/` — monolito modular en Python (FastAPI). Capas: `router → servicio → dominio / repositorio`. Otros módulos solo importan `fachada.py`.
- `servidor/kuntur/plataforma/` — lo compartido: `bd`, `reloj`, `outbox`, `vivo`, `cripto`, `errores`, `dinero`, `fallas`.
- `simulador/` — pasarela y proveedor de comprobantes de mentira, con inyección de fallas.
- `web/src/areas/{cliente,taquilla,puerta,gestion}` — una PWA en React y TypeScript.
- `pruebas/` — caja negra (de la verificadora). `servidor/pruebas/` — caja blanca (de la implementadora).
- `docs/diseno/` — el diseño. **No se edita**; si encuentras un error, repórtalo.

## Reglas que no se rompen

**Dinero y asientos**
- Dinero en céntimos enteros (`*_centimos`) y `Decimal` para calcular. Nunca `float`.
- El cliente jamás envía precios, estados, roles ni resultados de pago.
- Nunca llames a un sistema externo con una transacción abierta: registrar intención → `COMMIT` → llamar → registrar resultado.
- Todo cobro y todo reembolso llevan clave de idempotencia; un reintento usa **la misma** clave.
- Un intento de pago sin respuesta queda `en_proceso`. Nunca lo marques rechazado por tiempo agotado.
- Las transiciones de estado son las de `E05`. Se escriben como `UPDATE … WHERE estado = <origen>`.
- Orden de bloqueo: `compra` → `apartado` → `asiento_funcion` (por `asiento_id`) → `entrada`.

**Tiempo**
- Usa `Reloj.ahora()` y pásalo a SQL como `:ahora`. Prohibido `now()` y `CURRENT_TIMESTAMP` en lógica de negocio.
- Guarda en UTC; muestra en `America/Lima`.

**Eventos**
- Lo que no puede perderse (correos, comprobantes, reembolsos): `outbox.publicar` dentro de la transacción. Suscriptores idempotentes.
- Lo que es solo aviso de pantalla: `vivo.publicar` **después** del `COMMIT`.

**Seguridad y privacidad**
- Toda ruta declara su permiso (o es pública de forma explícita). La tabla permiso → rol vive solo en `cuentas/permisos.py`. No compares roles a mano.
- La sede de un recurso se lee de la base, no de la petición.
- Nunca registres correos, nombres, documentos, teléfonos, cookies, tokens ni cuerpos de peticiones.
- Datos sensibles (DNI, teléfono, RUC) cifrados con `plataforma.cripto`. Nada de criptografía propia.
- Sin secretos en el repositorio.

**Interfaz (web): sistema de diseño de Kuntur**
- Toda pantalla nueva o modificada sigue el sistema de diseño de T-020a. Está definido en `web/src/estilos/base.css` (el comentario inicial explica las reglas); el logo fuente está en `docs/kuntur-logo-svg/` y las capturas de referencia, en `docs/evidencias/t-020a/despues/`.
- Colores, sombras, radios, espaciado y tipografía salen **solo de los tokens** de `:root` (`--superficie`, `--relieve`, `--hundido`, `--radio-lg`, `--t-16`, `--fuente-titulo`…). Nada de hex sueltos ni de colores del tema viejo (azul marino `#1b2233`, sombras azuladas).
- Lenguaje visual: neumorfismo cálido. Relieve = "se puede tocar"; hundido = "elegido" o "no disponible"; el oro = "es tuyo". Los bloques son tarjetas en relieve (`box-shadow: var(--relieve)` o `--relieve-lg`, sin borde fino); lo elegido va hundido con contorno carbón y punto dorado (ver `.horario[aria-pressed='true']`). Títulos en Poppins (`--fuente-titulo`). El mapa de butacas y el visor de la puerta son "sala oscura" (`--sala-*`).
- Cargando = pieza que "respira" (`.esqueleto`, `respirar`); **nada de ruedas giratorias**. Toda animación se apaga con `prefers-reduced-motion`.
- La sombra nunca es el único límite de un control: siempre hay contorno o texto. Contraste ≥ 4,5:1 en texto y ≥ 3:1 en bordes (el oro puro solo sobre carbón o sala; sobre claro usa `--oro-oscuro`).
- Reutiliza las clases de `base.css` (`.boton`, `.campo`, `.chip`, `.horario`, `.alerta`, `.vacio`, `.formulario`…) antes de crear otras. El CSS de un trozo cargado bajo demanda queda activo en toda la página: **no redefinas clases globales** en la hoja de un área, y si un nombre puede chocar con otra área, ponle el sufijo del área (`.lista-funciones-puerta`, `.medios-taquilla`).
- El encabezado de las áreas del personal es `componentes/personal/Marco.tsx` (misma marca que el cliente); no hagas otro.
- Si tocas la web, revisa la pantalla a 360 px y a 1280 px antes de dar la tarea por terminada.

**Estructura**
- Un módulo no lee tablas de otro: usa su `fachada.py`. `import-linter` lo verifica.
- Cambios de esquema solo con migraciones de Alembic, compatibles hacia atrás.
- Errores de negocio: `ErrorDeNegocio(<código de E02 §11>)`. No inventes códigos.

## Forma de trabajar

- Una tarea = una rama = una solicitud de integración. Commits en español: `T-018: apartar asientos con SKIP LOCKED`.
- Antes de empezar una tarea, `git branch --no-merged main` debe salir vacío (salvo tu propia rama). Si una tarea anterior quedó sin fusionar, avisa antes de seguir: así se perdió una vez el sistema de diseño (T-020a).
- Código y comentarios: nombres del dominio en español sin tildes (`funcion`, `apartado`, `nino`); comenta el **porqué**, no el qué.
- Antes de dar algo por terminado: `make revisar`, pruebas del nivel que tocaste, `make invariantes`, y `make openapi` si cambió la API.
- Si una prueba de `pruebas/` falla, arregla el código, no la prueba. Si crees que la prueba está mal, cita la sección del diseño y repórtalo.
- Si la especificación no dice qué hacer, **no inventes**: elige lo más conservador, anótalo en la solicitud de integración y sigue.
- Reporta con honestidad: si algo quedó sin probar o a medias, dilo.

## Dónde está cada cosa

| Necesito… | Está en |
|---|---|
| Qué se construye y qué no | `especificacion/E01` |
| Un nombre, un estado, un código de error, un parámetro | `especificacion/E02` |
| Módulos, dependencias, puertos | `especificacion/E03` |
| Tablas y restricciones | `especificacion/E06` |
| Una ruta de la API | `especificacion/E07` |
| Un evento, el SSE, el simulador | `especificacion/E08` |
| Cómo se calcula o en qué orden se hace algo | `especificacion/E09` |
| Permisos, cifrado, cabeceras | `especificacion/E10` |
| Contenedores, CI, métricas | `especificacion/E11` |
| Pantallas y accesibilidad | `especificacion/E12` |
| Colores, logo y estilo visual | `web/src/estilos/base.css` (sistema de diseño T-020a) |
| Qué pasa en un caso raro | `especificacion/E14` |
| Cuándo está terminado un requerimiento | `verificacion/V02` |
| Cómo preparar datos y mover el reloj en una prueba | `verificacion/V03` |
| El porqué de una decisión | `aprendizaje/A02` |
