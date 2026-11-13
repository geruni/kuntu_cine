# Diseño de la plataforma de venta de entradas de Kuntur Cines — Índice

> Punto de entrada del diseño. Explica **cómo está organizado**, **en qué orden debe leerlo cada lector** y **el resultado de la revisión final**.
> Fuente de verdad de los requerimientos: [`docs/entrada/requerimientos_kuntur_cines.md`](../entrada/requerimientos_kuntur_cines.md).

## 1. Cómo está organizado

El diseño son 33 documentos en cuatro carpetas. La carpeta dice **qué tipo de contenido es**, para que cada lector encuentre rápido lo suyo:

| Carpeta | Qué contiene | Carácter | Lector principal |
|---|---|---|---|
| [`especificacion/`](especificacion/) (E01 a E15) | **Qué se construye**: alcance, nombres, arquitectura, datos, contratos, algoritmos, seguridad, despliegue, pantallas, casos de uso, casos borde, secuencias | **Normativo.** Decisiones cerradas | IA implementadora y IA verificadora |
| [`verificacion/`](verificacion/) (V01 a V03) | **Cómo se comprueba**: plan de pruebas, criterios de aceptación, entorno y datos de prueba, invariantes | **Normativo** | IA verificadora |
| [`gestion/`](gestion/) (G01 a G05) | **Cómo se ejecuta y se rinde cuentas**: plan de implementación, `CLAUDE.md` propuesto, trazabilidad, estándares, referencias | Normativo (G01 a G03) y evidencia (G04, G05) | Las dos IA y el estudiante |
| [`aprendizaje/`](aprendizaje/) (A01 a A10) | **Por qué**: resumen, decisiones con sus alternativas, teoría de los temas difíciles, capacidad, amenazas, marco legal, diseños que no se construyen, guía de estudio, preguntas | **Explicativo.** No añade obligaciones | Estudiante |

Reglas de lectura:

- Si dos documentos se contradicen: requerimientos > `especificacion/` > `aprendizaje/` (E01 §1).
- Los nombres de [E02](especificacion/E02-nombres-canonicos.md) son obligatorios en todas partes.
- Lo marcado **D**, **F** o "variante avanzada" **no se programa** (E01 §2; A07).
- Lo marcado **[A VERIFICAR]** remite a la lista de E01 §5.

## 2. Mapa de documentos

| ID | Documento | Para qué sirve |
|---|---|---|
| **Especificación** | | |
| E01 | [Alcance y supuestos](especificacion/E01-alcance-y-supuestos.md) | Qué se construye (C), qué solo se diseña (D), qué no (F); 43 supuestos; 22 datos por verificar |
| E02 | [Nombres canónicos](especificacion/E02-nombres-canonicos.md) | Módulos, roles, permisos, estados, tablas, eventos, trabajos, parámetros, códigos de error, variables |
| E03 | [Arquitectura](especificacion/E03-arquitectura.md) | Estilo, tecnología, componentes, niveles de dependencia, puertos, mecanismos transversales |
| E04 | [Estructura del repositorio](especificacion/E04-estructura-del-repositorio.md) | Árbol de carpetas, quién escribe qué, comandos |
| E05 | [Modelo de dominio y estados](especificacion/E05-modelo-de-dominio-y-estados.md) | Diagrama de clases, las cinco máquinas de estado, 18 invariantes |
| E06 | [Modelo de datos](especificacion/E06-modelo-de-datos.md) | 57 tablas con restricciones, consultas críticas, qué vive fuera de la base |
| E07 | [Contratos de la API](especificacion/E07-contratos-api.md) | Todas las rutas con entradas, respuestas y errores |
| E08 | [Contratos de eventos](especificacion/E08-contratos-eventos.md) | Eventos de dominio, notificaciones, eventos en vivo, contrato del simulador |
| E09 | [Reglas y algoritmos](especificacion/E09-reglas-y-algoritmos.md) | Precios, asientos, compra y pago, fila, QR, validación sin conexión, reventa, auditoría, pronóstico |
| E10 | [Seguridad y control de acceso](especificacion/E10-seguridad-y-control-de-acceso.md) | Autenticación, matriz de permisos, criptografía, privacidad, 37 controles |
| E11 | [Despliegue, integración continua y observabilidad](especificacion/E11-despliegue-cicd-observabilidad.md) | PC y nube gratuita, flujos de integración, métricas, SLO, respaldo |
| E12 | [Experiencia de usuario y accesibilidad](especificacion/E12-ux-y-accesibilidad.md) | Flujo de 5 pasos, pantallas, mapa accesible, modo sin conexión, heurística, SUS |
| E13 | [Casos de uso](especificacion/E13-casos-de-uso.md) | Diagrama, 7 casos en formato de Cockburn, catálogo de 44 |
| E14 | [Casos borde](especificacion/E14-casos-borde.md) | 72 situaciones límite y cómo se resuelve cada una |
| E15 | [Secuencias](especificacion/E15-secuencias.md) | 7 diagramas de secuencia de los flujos críticos |
| **Verificación** | | |
| V01 | [Plan de pruebas](verificacion/V01-plan-de-pruebas.md) | Estrategia y las seis pruebas de la sección 10 de los requerimientos |
| V02 | [Criterios de aceptación](verificacion/V02-criterios-de-aceptacion.md) | 208 criterios comprobables, por requerimiento |
| V03 | [Entorno y soporte de pruebas](verificacion/V03-entorno-y-soporte-de-pruebas.md) | API de apoyo, datos semilla, recetas, invariantes en SQL |
| **Gestión** | | |
| G01 | [Plan de implementación](gestion/G01-plan-de-implementacion.md) | 60 tareas en 9 fases, con criterio de "hecho" y modelo sugerido |
| G02 | [Propuesta de `CLAUDE.md`](gestion/G02-CLAUDE-propuesto.md) | El archivo que va en la raíz del repositorio |
| G03 | [Trazabilidad](gestion/G03-trazabilidad.md) | Requerimiento → diseño → criterio → tarea |
| G04 | [Estándares e ISO/IEC 25010](gestion/G04-estandares-e-iso25010.md) | Dónde se evidencia cada estándar; matriz de calidad |
| G05 | [Referencias](gestion/G05-referencias.md) | Bibliografía en APA 7 |
| **Aprendizaje** | | |
| A01 | [Resumen y atributos de calidad](aprendizaje/A01-resumen-y-atributos-de-calidad.md) | El diseño en 10 líneas; escenarios y tácticas |
| A02 | [Decisiones de arquitectura](aprendizaje/A02-decisiones-adr.md) | 20 decisiones: qué, alternativas, por qué, qué se aprende |
| A03 | [Los temas difíciles](aprendizaje/A03-temas-dificiles.md) | Concurrencia, pagos, fila, tiempo real, sin conexión, QR, precios, pronóstico |
| A04 | [Capacidad y costos](aprendizaje/A04-capacidad-y-costos.md) | Cuentas de capacidad; costo por transacción y retorno de la inversión |
| A05 | [Modelo de amenazas STRIDE](aprendizaje/A05-modelo-de-amenazas-stride.md) | 49 amenazas en tres alcances, con control y prueba |
| A06 | [Marco legal peruano](aprendizaje/A06-legal-peru.md) | Datos personales, comprobantes, reclamos, consumidor |
| A07 | [Alcance D y variantes avanzadas](aprendizaje/A07-alcance-d-y-variantes.md) | Diseño breve de lo que no se construye |
| A08 | [Guía de estudio por curso](aprendizaje/A08-guia-de-estudio.md) | Conceptos, ejercicios y preguntas por curso |
| A09 | [Preguntas de comprobación](aprendizaje/A09-preguntas-de-comprobacion.md) | 10 preguntas de casos borde con respuesta (y 5 más) |
| A10 | [Decisiones para revisar](aprendizaje/A10-decisiones-para-revisar.md) | Lo que podrías cambiar, con alternativa e impacto |

## 3. Orden de lectura

### 3.1 IA implementadora

Objetivo: construir sin preguntar. **No necesita** leer `aprendizaje/`.

| Cuándo | Qué leer |
|---|---|
| Una vez, al empezar | G02 (pasa a ser `CLAUDE.md`) → E01 → E02 → E03 → E04 |
| En cada tarea | La fila de la tarea en G01 y **solo** las secciones de su columna "Lee" |
| Al tocar datos | E06 (la sección del módulo) y E05 (estados e invariantes) |
| Al tocar una ruta o un evento | E07, E08 |
| Al implementar una regla | E09 (la sección) y los casos borde de E14 que la citan |
| Antes de dar por terminada la tarea | Los criterios de V02 listados en la tarea; G01 §4 (trampas) |
| Si algo no está especificado | No inventar: opción más conservadora y anotarlo (G01 §1) |

### 3.2 IA verificadora

Objetivo: escribir pruebas sin ver el código.

1. V03 (reglas, interfaces permitidas, datos semilla, recetas, invariantes).
2. V02 (un criterio = al menos una prueba).
3. V01 (niveles, las seis pruebas de carga y fallas, seguridad).
4. E07 y E08 (contratos exactos) y E02 §11 (códigos de error).
5. E14 (casos borde) y E05 §4 (invariantes), para pruebas adicionales.
6. E09, cuando un criterio exige conocer el orden exacto de un algoritmo (por ejemplo, los puntos de falla de §5.6).

**No debe leer** `servidor/`, `simulador/` ni `web/src/`.

### 3.3 Estudiante

Objetivo: aprender y poder defender el diseño.

| Paso | Qué leer | Para qué |
|---|---|---|
| 1 | A01 | Visión completa en 10 minutos |
| 2 | A10 §1 y §4 | Lo que conviene acordar con el docente **antes** de empezar |
| 3 | E01 | Qué se construye y qué supuse |
| 4 | A02 | Por qué cada decisión |
| 5 | A03, con E15 al lado | Los temas difíciles y sus diagramas |
| 6 | E05, E13, E14 | Dominio, casos de uso y casos borde (lo que más se pregunta en una defensa) |
| 7 | A04, A05, A06 | Capacidad, amenazas y marco legal (tres entregables de análisis) |
| 8 | A08 | Estudiar por curso, con ejercicios |
| 9 | A09 | Comprobar que entendiste |
| 10 | G01, V01 | Cómo se construirá y cómo se probará; qué supervisar |
| 11 | G03, G04, G05 | Para redactar los entregables (trazabilidad, estándares, citas) |

## 4. Correspondencia con la sección 14.2 de los requerimientos

| # | Lo que pide la sección 14.2 | Dónde está |
|---|---|---|
| 1 | Resumen en 10 líneas | A01 §1 |
| 2 | Atributos de calidad priorizados, con escenario y táctica | A01 §3 y §4 |
| 3 | Casos borde (incluidos los ocho obligatorios) | E14 (los ocho: CB-01 a CB-08) |
| 4 | Casos de uso: diagrama, formato completo y catálogo | E13 |
| 5 | Modelo de dominio: clases con multiplicidades y estados | E05 |
| 6 | Arquitectura: estilo, componentes, interfaces, dependencias, decisiones | E03 y A02 |
| 7 | Secuencias: falla después del cobro, fila, validación sin conexión, reventa | E15 §2, §3, §4, §5 (y tres más) |
| 8 | Arquitectura física y despliegue (plan gratuito y PC) | E11 §2 y §3 |
| 9 | Modelo de datos, restricciones y datos fuera de la base | E06 (en especial §14) |
| 10 | Seguridad: STRIDE y control de acceso | A05; E10 §3 y §4 |
| 11 | Plan de pruebas que cubra la sección 10 | V01 §4 |
| 12 | Trazabilidad | G03 |
| 13 | Aplicación de los estándares | G04 |
| 14 | Decisiones para revisar | A10 |
| 15 | Diez preguntas de comprobación | A09 |

Los entregables de análisis de la sección 12 de los requerimientos: STRIDE → A05 · evaluación heurística → E12 §9 · matriz RNF ↔ ISO/IEC 25010 → G04 §2 · informe de carga antes y después → V01 §4.7 · costo por transacción y retorno → A04 §6.

## 5. Correspondencia con los temas del encargo

| Tema del encargo | Dónde está |
|---|---|
| Planificación de capacidad | A04 |
| Estructura del repositorio | E04 |
| Contratos de API y de eventos | E07, E08 |
| Concurrencia de asientos, compra con pagos, fila, tiempo real, validación sin conexión, QR, precios, pronóstico | E09 (qué hacer) y A03 (por qué) |
| Seguridad, privacidad y cumplimiento legal en el Perú | E10, A05, A06 |
| Nube gratuita, integración continua, DevSecOps, observabilidad | E11 |
| Experiencia de usuario y accesibilidad | E12 |
| Plan de implementación para la IA implementadora | G01 |
| Lo que necesita la IA verificadora | V01, V02, V03 |
| Propuesta de `CLAUDE.md` | G02 |
| Guía de estudio por curso | A08 |
| Referencias en APA 7 | G05 |
| Decisiones cerradas, nombres consistentes, alcance claro, especificación separada de la explicación | E01, E02 y la división en carpetas |

## 6. Resultado de la revisión final

La revisión se hizo con dos guiones de comprobación automática sobre todos los documentos y una lectura dirigida a los puntos de mayor riesgo.

### 6.1 Los cuatro puntos que pide el encargo

| Punto | Resultado | Evidencia |
|---|---|---|
| 1. Cada requerimiento Must con alcance C tiene su diseño y su forma de probarse | **Cumplido** | Los **62** Must de alcance C (y los 110 de alcance C en total) tienen fila en G03 con sus elementos de diseño, al menos un criterio en V02 y una tarea en G01 |
| 2. Se cumple la sección 14 de los requerimientos | **Cumplido, con dos cambios pedidos por el encargo** | Los 15 puntos de 14.2 están en §4. Cambios: el formato (archivos en lugar de una sola respuesta) y la restricción de equipo. El resto de 14.1 se respeta: supuestos declarados (E01 §4), alcance D breve y F ausente (A07), reglas y estados sin cambios silenciosos (A10 §1), trazabilidad por identificador, datos por verificar marcados, diagramas en UML con su código PlantUML |
| 3. Los nombres son consistentes entre documentos | **Cumplido** | Coinciden entre documentos: 57 tablas (E02 ↔ E06), 17 conjuntos de estados (E02 ↔ E06), 27 eventos de dominio y 9 tipos de evento en vivo (E02 ↔ E08), 24 permisos (E02 ↔ E10), 37 códigos de error, 32 parámetros y 16 trabajos. No hay identificadores citados sin definir: 72 casos borde, 43 supuestos, 22 datos por verificar, 37 controles, 20 decisiones, 60 tareas, 18 invariantes, 49 amenazas, 44 casos de uso, 208 criterios. No hay secciones ni enlaces citados que no existan |
| 4. No quedan partes incompletas | **Cumplido** | Los 16 requerimientos de alcance D tienen su ficha; las 47 reglas de negocio y las 5 máquinas de estado están trazadas; no quedan marcadores de pendiente |

### 6.2 Lo que la revisión encontró y se corrigió

| Hallazgo | Corrección |
|---|---|
| Con un cupo de cortesías de 5 % por función, ninguna operación sobre una función puede superar el umbral de 20 que exige doble aprobación (RN-20) | Una operación de cortesías puede abarcar varias funciones (E06, E07, E09 §16). Queda como DR-07 en A10 |
| El aviso de "agotado" no cabía en 10 s con una caché de 2 s en el estado de la fila | Caché de 1 s; presupuesto de 9 s documentado (E09 §6.5) |
| El plan de pruebas simulaba 20 000 usuarios con k6, que necesita entre 1 y 5 MB por usuario: no cabe en la PC de 12 GB | Generador de carga propio en Python para las pruebas con muchos usuarios; k6 solo para "mismo asiento" (V01 §4, A02 ADR-17, A04 §3.4) |
| Los precios esperados de las funciones de prueba dependían del día en que se ejecutara la prueba | Funciones semilla en un día y hora sin reglas aplicables (V03 §3.6) |
| El reloj controlable de las pruebas habría invalidado los avisos de la pasarela (ventana de 300 s) | Tabla de qué usa el reloj de negocio y qué el reloj real (E03 §7.4) |
| La respuesta a un pago repetido con la misma clave difería entre el contrato y el algoritmo | Alineado: `202` si el intento ya es visible; `409` solo en el cruce simultáneo (E07 §6.3, V02) |
| El aforo podía descuadrarse con salidas registradas sin conexión | Se recalcula a partir de los contadores (E09 §10.3; INV-16) |
| Faltaba la popularidad estimada de la película para pronosticar funciones futuras | Columna `pelicula.popularidad_estimada` |
| Errores de sintaxis en diagramas (flechas, sentido de `<<extend>>`, cuerpos de clases) | Corregidos |

### 6.3 Lo que **no** se verificó (límites honestos)

| Qué | Estado | Qué hacer |
|---|---|---|
| **Diagramas PlantUML** | Sin renderizar: PlantUML no está instalado en esta PC y no se pudo ejecutar. Solo pasaron una comprobación estática (bloques balanceados, participantes declarados) | Renderizar los 21 diagramas (por ejemplo, con la extensión de PlantUML del editor) y corregir lo que falle |
| **Rendimiento y capacidad** | Todo número de A04 marcado "estimado" es una hipótesis. No existe código: nada se ejecutó ni se midió | Las pruebas de V01 §4 lo confirman o lo corrigen |
| **Datos legales y tributarios** | 22 puntos marcados [A VERIFICAR] (E01 §5). Solo se contrastaron con fuentes secundarias el plazo del Libro de Reclamaciones y el reglamento de protección de datos | Confirmar en la publicación oficial antes de afirmarlos |
| **Planes gratuitos** | Los límites de Render y Neon se consultaron en noviembre de 2026; los de Cloudflare, Grafana Cloud y el proveedor de correo no se confirmaron. Cambian con frecuencia | Revisar al desplegar (T-055) |
| **Referencias** | Redactadas en APA 7 de memoria | Comprobar cada dato bibliográfico antes de citar (G05) |
| **Mercado Pago** | Solo se confirmó que existe el flujo de Yape por token y credenciales de prueba | El adaptador es opcional (T-059) |

### 6.4 Lo que el estudiante debería decidir antes de empezar

1. **Aceptar o cambiar** las cuatro lecturas de reglas que más afectan el comportamiento: gracia de pago (DR-01), reintento tras un rechazo (DR-02), cortesías masivas (DR-07) y compatibilidad entre ritmo y cupo de la fila (DR-13). Están en A10 §1.
2. **Confirmar el idioma de los nombres** (español, ADR-20): es lo más caro de cambiar después.
3. **Ubicación del archivo de requerimientos:** estaba en la raíz del proyecto y se copió a `docs/entrada/` sin modificarlo; el original sigue en la raíz (se puede borrar para no tener dos copias).

### 6.5 Segunda revisión (12-11-2026): correcciones aplicadas

Revisión del diseño contra los requerimientos. Las decisiones de pago **no** cambiaron: la pasarela sigue siendo el `simulador` (S-32) y Mercado Pago sigue siendo opcional (T-059).

| # | Hallazgo | Corrección | Dónde |
|---|---|---|---|
| 1 | Un cargo aprobado que el sistema no conoce quedaba como diferencia sin reembolso posible (RNF-FIA-06): `reembolso` exigía compra e intento | Reembolso automático del total (`registrar_pago_sin_compra`); `reembolso` admite el motivo `pago_sin_compra` sin compra | E09 §5.7.1, E06 §7, E02 §6, E14 CB-24, V01 F21, V02 CA-RF-FIN-01-1, V03 §5.2 |
| 2 | La fila de preventa abría con hasta 60 s de retraso (dependía de `actualizar_estados_funcion`) y quien llegaba tarde entraba al sorteo (RN-40) | Subrutina `abrir_si_corresponde` al comienzo de todo script de la fila; PostgreSQL se pone al día en `admitir_fila` (1 s) | E09 §6.1–6.4, E02 §9, E05 §2.4, E07 §5, V02 CA-RF-CLI-06-2 |
| 3 | La bandeja de salida (50 eventos/s) no alcanzaba los ≈ 55 eventos/s de 500 compras/min, y sus suscriptores llamaban al proveedor y al correo | Despacho continuo, 10 en paralelo; los suscriptores solo encolan; trabajos nuevos `emitir_comprobantes` y `enviar_correos` | E03 §7.2, E09 §17.1, E08 §1.2 y §2, E06 §9 y §11, E02 §9, A04 §3.1 |
| 4 | El pago al vendedor de una reventa dejaba su compra `reembolsada` (contradice 7.3) | Tabla de efectos por motivo de reembolso; `pago_a_vendedor_reventa` no cambia la compra | E09 §5.8, E05 §2.3, E08 §1.2, V02 CA-RF-CLI-15-2 |
| 5 | Tras un cambio de función (RN-29), la cancelación usaba la función original de la compra | Regla: la función de una entrada es siempre `entrada.funcion_id` | E06 §7, E09 §7 y §8, V02 CA-RF-OPE-02-2 |
| 6 | La prueba "mismo asiento" podía quedar sin ganador (reglas evaluadas tras el bloqueo) | Preparación obligatoria de cada repetición | V01 §4.3, E09 §4.1 |
| 7 | G01 permitía recortar T-049, que cubre un Must | T-049 sale de la lista de recorte | G01 §2 |
| 8 | No había forma de administrar sedes (RF-OPE-01) | `/admin/sedes`, permiso `sede.administrar` (S-43) | E07 §12, E02 §5, E10 §4, E01 S-43, V02 CA-RF-OPE-01-5 |
| 9 | Solo se podían editar los 4 tipos de entrada, no crear otros (RF-GER-15) | `POST /admin/tipos-entrada`; abreviatura en el QR | E06 §4, E07 §13, E09 §9.1, E02 §6, V02 CA-RF-GER-15-2 |
| 10 | La regularización de tarifa (RN-17) no tenía algoritmo, pago ni comprobante | Compra de taquilla de origen `regularizacion` | E09 §17.3, E06 §7, E07 §6, E02 §6, V02 (RN-17) |
| 11 | Las cortesías no llegaban a su destinatario | Correo `cortesia_emitida`; `token_qr` para imprimir | E09 §16, E08 §2, E07 §14, V02 CA-RF-GER-09-1 |
| 12 | Tope de descuento con dos fuentes de verdad | Solo `version_precios.tope_descuento_pct`; sale de los parámetros | E02 §10, G03 |
| 13 | E01 decía 7 fases; G01 tiene 9 | Corregido | E01 §3 |
| 14 | S-05 no decía que una tarifa reducida puede quedar bajo el piso | Explícito en S-05 y DR-20 | E01 S-05, A10 DR-20 |
| 15 | `UPDATE oferta` en E15; acciones de auditoría sin lista canónica | `oferta_reventa`; lista en E02 §15 | E15, E02 §15, E09 §12 |
| 16 | El SQL de E06 crea claves foráneas hacia tablas aún no creadas | Regla 7 de E06 §1 (orden de creación) | E06 §1 |
| 17 | El reloj lógico híbrido se ordenaba mal como texto | Formato de ancho fijo | E02 §14, E06 §8, E09 §10.2, E07 §8 |
| 18 | Agrupador de Neon con `asyncpg` | Sin caché de sentencias preparadas; migraciones por conexión directa | E11 §3 |
| 19 | División entre cero en `ocupacion_actual`; aviso `pase_vencido` tras comprar | Corregidos | E09 §2.1, E08 §3.3 |
| 20 | En Render gratuito, los trabajos de hora fija nunca corrían (el servicio duerme) | Tabla `ejecucion_trabajo`: se ponen al día al despertar; pronóstico reducido en `demo` | E02 §9, E06 §11, E11 §3 |
| 21 | Riesgos de la Pages Function (SSE, API de caché, cupo) | Qué hacer si falla cada uno; AV-16 ampliado | E11 §3 y §8, E01 AV-16 |
| 22 | El flujo `aceptacion` con 3 navegadores en cada solicitud de integración | Solo Chromium en solicitudes; los 3 en `main` y semanal | E11 §5.1, E01 AV-19 |
| 23 | Tamaño del diseño frente a "no compliques de más" | Registrado como DR-21 con su recorte | A10 DR-21 |

## 7. El diseño en números

| | |
|---|---|
| Documentos | 33 (más este índice): ≈ 9 300 líneas |
| Requerimientos cubiertos | 130 (110 de alcance C, 16 D, 4 F) y 47 reglas de negocio |
| Módulos del servidor | 24 |
| Tablas | 57 |
| Criterios de aceptación | 208, más 13 de reglas de negocio |
| Casos borde resueltos | 72 |
| Invariantes verificables por SQL | 18 |
| Amenazas analizadas / controles | 49 / 37 |
| Decisiones de arquitectura | 20 |
| Tareas de implementación | 60, en 9 fases |
| Diagramas UML (PlantUML) | 21 |
