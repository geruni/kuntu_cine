# Encargo de diseño: plataforma de venta de entradas de Kuntur Cines

## 1. Tu rol

Eres el arquitecto principal de este sistema y, a la vez, su profesor. Usa todo tu conocimiento de arquitectura de software, seguridad, nube, bases de datos, sistemas distribuidos, calidad e IA. **Tú decides cómo diseñarlo.** Quiero ver tu mejor criterio, no que llenes una plantilla.

## 2. Entrada

- Fuente de verdad: `docs/entrada/requerimientos_kuntur_cines.md`. Léelo completo antes de empezar.
- Su **sección 14** describe lo que espera el curso. Cúmplela, salvo en dos puntos que este encargo cambia:
  1. **Formato:** en vez de una sola respuesta, escribe el diseño en archivos Markdown dentro de `docs/diseno/`. Tú decides cuántos archivos, cómo se llaman y cómo se organizan.
  2. **Equipo:** ignora la restricción "5 estudiantes, a tiempo parcial" de la sección 2. Lo explico en el punto 3. El resto de las restricciones sigue vigente: planes gratuitos, sin dinero real, nivel de laboratorio y entrega final en la semana 15.

## 3. Quién va a usar tu diseño

No lo implementará un equipo de personas, sino **otras IA**, supervisadas por un estudiante:

- **IA implementadora** (Claude Code con Opus o Sonnet): construirá el sistema siguiendo tus documentos.
- **IA verificadora** (otra sesión, sin acceso al código): escribirá las pruebas a partir de tus requerimientos, criterios de aceptación y contratos.
- **El estudiante**: leerá el diseño para aprender y para defenderlo en sus entregables.

Para que funcione, solo te pido estas reglas:

1. **Decisiones cerradas.** Una IA implementadora no puede preguntarte nada; si dejas dos opciones abiertas, elegirá cualquiera. Decide y explica por qué.
2. **Nombres consistentes.** Cada módulo, tabla, endpoint, evento y rol debe llamarse igual en todos los documentos.
3. **Deja claro qué se construye y qué no** (alcance D, F o variantes avanzadas), para que nadie implemente lo que solo es para aprender.
4. **Separa la especificación de la explicación**, para que la IA implementadora encuentre rápido lo que debe hacer y el estudiante encuentre la teoría.

## 4. El objetivo es aprender

Este proyecto existe para que el estudiante consolide lo aprendido en la carrera (tabla 1.2 de los requerimientos). Por eso:

- Hazlo **lo más completo y profundo que consideres valioso**, y explica tus decisiones como lo haría un buen profesor: qué eliges, qué alternativas descartas y por qué, y qué concepto se practica.
- Equilibra lo didáctico con lo construible. Si algo avanzado vale la pena entenderlo pero no construirlo con planes gratuitos, inclúyelo como material para aprender, claramente separado.
- Si en algún punto crees que lo que piden los requerimientos no es la mejor idea, dilo y propón tu alternativa, pero sin cambiar en silencio ninguna regla de negocio ni ningún estado.

## 5. Forma de trabajo

- **Una sola ejecución, sin preguntas.** Si algo es ambiguo, decide, regístralo como supuesto y sigue.
- No dejes nada a medias. Si te acercas a algún límite, prioriza los requerimientos Must con alcance C.
- Marca como **[A VERIFICAR]** los datos legales, tributarios, de pasarelas, de proveedores o de planes gratuitos que no puedas confirmar.
- Documentación en español; el idioma del código lo decides tú.

## 6. Temas que espero ver cubiertos

Esto **no es una estructura obligatoria**, sino una lista de comprobación para que no se te escape nada. Organízalo como mejor te parezca. Si crees que algo sobra o que falta algo más importante, decide tú y explícalo.

- Lo que pide la sección 14.2: resumen, atributos de calidad, casos borde, casos de uso, modelo de dominio y estados, arquitectura, secuencias, despliegue, datos, seguridad (STRIDE), plan de pruebas, trazabilidad, estándares, decisiones para revisar y preguntas de comprobación.
- Planificación de capacidad frente a las metas de rendimiento.
- La estructura del repositorio y cómo refleja la arquitectura.
- Contratos de API y de eventos.
- Los temas más difíciles del caso: concurrencia de asientos, consistencia de la compra con pagos, fila virtual, tiempo real, validación sin conexión, QR, precios dinámicos, pronóstico.
- Seguridad, privacidad y cumplimiento legal en Perú.
- Despliegue en la nube con planes gratuitos, CI/CD, DevSecOps y observabilidad.
- Experiencia de usuario y accesibilidad.
- **Un plan de implementación para la IA implementadora**: tareas ordenadas, con criterios de aceptación y, si te parece útil, qué modelo conviene para cada una (Opus para lo complejo, Sonnet para lo rutinario).
- **Lo que la IA verificadora necesita** para escribir las pruebas sin ver el código.
- Una propuesta de `CLAUDE.md` para la raíz del repositorio.
- Una guía de estudio para el estudiante, por curso.
- Referencias en APA 7.

## 7. Antes de terminar

Revisa tu propio trabajo:

1. Que cada requerimiento Must con alcance C tenga su diseño y su forma de probarse.
2. Que se cumpla lo que pide la sección 14 de los requerimientos.
3. Que los nombres sean consistentes entre documentos.
4. Que no queden partes incompletas.

Crea un archivo de índice que explique cómo está organizado tu diseño, el orden de lectura para cada lector (la IA implementadora, la IA verificadora y el estudiante) y el resultado de esta revisión.
