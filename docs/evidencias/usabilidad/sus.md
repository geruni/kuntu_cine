# Prueba con usuarios: registro SUS (E12 §10, CA-RNF-USA-02-1)

> **ESTADO: SIN HACER.** Esta tabla la llenan las personas que conducen la prueba, con
> participantes reales. Mientras siga vacía, `test_CA_RNF_USA_02_1_prueba_con_5_usuarios_y_SUS_de_70`
> falla, y eso es lo correcto: el criterio no se ha cumplido. **No se inventan participantes ni
> puntajes.**

Material de apoyo, en esta misma carpeta:

- [`guion-sesion.md`](guion-sesion.md): cómo preparar y conducir cada sesión, y qué decir.
- [`tareas.md`](tareas.md): las 5 tareas de E12 §10 tal como se leen al participante, con la hoja de observación.
- [`cuestionario-sus.md`](cuestionario-sus.md): las 10 preguntas del SUS en español, para imprimir o copiar a un formulario.

## Cómo llenar la tabla

- **Una fila por participante.** En `Participante` va un código (`P1`, `P2`…), nunca el nombre:
  la tabla queda en el repositorio.
- **P1 a P10:** la respuesta a cada pregunta del SUS, de 1 (totalmente en desacuerdo) a 5
  (totalmente de acuerdo), en el orden del cuestionario. La prueba recalcula el puntaje con esas 10
  celdas, así que tienen que ser las primeras 10 cifras de la fila: en `Edad` escribe un rango con
  texto (`50 a 59`, `menos de 30`), no un número suelto.
- **SUS:** (Σ impares − 5 + 25 − Σ pares) × 2,5, de 0 a 100. Por ejemplo, quien responde 4, 2, 4,
  1, 5, 2, 4, 2, 4 y 2 obtiene (21 − 5 + 25 − 9) × 2,5 = 80.
- **T1 a T5:** ✓ o ✗, el tiempo en segundos y los errores; por ejemplo `✓ 95 s, 1 error`.
- **Perfil:** si usa lector de pantalla o solo teclado (E12 §10 pide, si es posible, al menos una
  persona así y al menos una mayor de 50 años).
- **Meta:** al menos 5 participantes que no sean del equipo y un promedio ≥ 70.

## Participantes

| Participante | Edad | Perfil | P1 | P2 | P3 | P4 | P5 | P6 | P7 | P8 | P9 | P10 | SUS | T1 | T2 | T3 | T4 | T5 | Hallazgos |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P1 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| P2 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| P3 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| P4 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| P5 |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |

**Promedio SUS:** _(por calcular)_

**Fechas, dispositivos y entorno:** _(por llenar: fecha de cada sesión, modelo del celular y
navegador, entorno usado — `demo` o `prueba` — y la versión de la web)_

## Hallazgos y cambios

Una fila por hallazgo: qué pasó, a cuántas personas, qué tan grave (bloquea / molesta / cosmético) y
qué se cambió (con la tarea o el commit) o por qué no se cambió.

| Hallazgo | Participantes | Gravedad | Cambio aplicado |
|---|---|---|---|
| _(por llenar)_ |  |  |  |
