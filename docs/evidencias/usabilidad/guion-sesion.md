# Guion de la sesión de usabilidad (E12 §10, CA-RNF-USA-02-1)

Una sesión por participante, de unos 30 minutos. Conducen dos personas del equipo: una habla con
el participante (moderación) y otra solo observa y anota en la hoja de [`tareas.md`](tareas.md).

## Antes de empezar (una sola vez)

1. **Entorno al que llega un celular.** E12 §10 pide el celular del participante contra `demo` o
   `prueba`, con el simulador de pagos. El entorno local (`https://localhost:8443`) **no sirve**:
   un celular no lo alcanza y no confía en su certificado de `mkcert`. Hace falta `demo` (T-055) o
   un entorno `prueba` publicado. **Hoy ninguno de los dos existe**; esto bloquea la prueba.
2. **Datos que hay que preparar** (en el entorno elegido):
   - Una función con asientos libres, al menos a un día de distancia (así se puede cancelar y
     revender según la Política de cancelación), y con precio de niño. Anotar película, día, hora y
     sede para T1.
   - Para T4, una compra ya hecha en la cuenta del participante y que todavía se pueda cancelar.
     Anotar su código.
   - Una cuenta por participante (que no sea la suya real): un correo de prueba que el equipo
     pueda leer para el código de ingreso.
3. **Pagos:** el simulador aprueba Yape con el celular `987654321` y el código `123456` (E08 §5).
   Si un participante escribe otro código, el simulador puede rechazar: `000000` da "código
   inválido" y `999999` "cuenta bloqueada". Eso es parte de la prueba; se anota como error.
4. Imprimir las tarjetas de las tareas, la hoja de observación y el cuestionario SUS.

## Al recibir al participante

Leer, más o menos con estas palabras:

> "Gracias por venir. Vamos a probar una aplicación para comprar entradas de cine. **Estamos
> probando la aplicación, no a ti**: si algo no te sale, es un problema de la aplicación y nos
> sirve mucho verlo. No hay respuestas correctas.
>
> Te voy a pedir que pienses en voz alta: di lo que buscas, lo que esperas que pase y lo que te
> sorprende. Yo no te voy a poder ayudar mientras haces las tareas; si te trabas, puedes decir
> 'me rindo' y pasamos a la siguiente.
>
> No usamos dinero real: los pagos son de mentira. No grabamos tu cara ni tu voz, y no anotamos tu
> nombre: serás 'P1'. ¿Te parece bien? ¿Alguna pregunta?"

Pedir su **consentimiento verbal** y anotarlo en la hoja. Preguntar su rango de edad, si suele
comprar entradas por internet y si usa lector de pantalla o solo el teclado.

## Durante las tareas

- Entregar la tarjeta de cada tarea y leerla en voz alta. Anotar la hora.
- No señalar la pantalla ni dar pistas. Si pregunta "¿y ahora?", responder "¿qué harías tú?".
- Si se queda en silencio, recordarle: "¿qué estás pensando?".
- Si pasan 5 minutos o dice "me rindo", la tarea es ✗: pasar a la siguiente (si la siguiente
  depende de esta, el equipo hace el paso que faltó y se anota).
- T2 pide poner el celular en **modo avión**: recordarle quitarlo al terminar.

## Al terminar

1. Entregar el cuestionario SUS ([`cuestionario-sus.md`](cuestionario-sus.md)) antes de conversar.
2. Preguntas abiertas: "¿Qué fue lo más difícil?", "¿Qué cambiarías?", "¿La usarías para comprar
   entradas de verdad?".
3. Agradecer.

## Después de cada sesión

- Pasar las respuestas y los tiempos a la tabla de [`sus.md`](sus.md) (una fila; sin nombres).
- Anotar cada hallazgo en "Hallazgos y cambios" de `sus.md`.
- Las hojas en papel no se suben al repositorio.

## Al terminar las cinco (o más) sesiones

- Calcular el promedio SUS y escribirlo en `sus.md`.
- Correr `cd pruebas && uv run pytest aceptacion/test_fase8_documentos.py -k USA_02` y confirmar
  que pasa.
- Por cada hallazgo, decidir: se corrige (abrir una tarea), no se corrige (decir por qué) o se
  vuelve a probar.
