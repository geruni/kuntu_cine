# G04 · Aplicación de los estándares y matriz ISO/IEC 25010

> **Tipo:** explicación y evidencia · **Lectores:** estudiante (para sus entregables), docente
> Cumple el punto 13 de la sección 14.2 de los requerimientos y RNF-MAN-04. Dice **dónde se evidencia** cada estándar del curso; no repite su contenido.

## 1. Dónde se evidencia cada estándar

### 1.1 SWEBOK 4.0 (áreas de conocimiento)

| Área de conocimiento | Dónde se evidencia en este diseño |
|---|---|
| Requisitos de software | `docs/entrada/` (línea base); E01 (alcance, supuestos); E13 (casos de uso); E14 (casos borde); V02 (criterios de aceptación verificables); G03 (trazabilidad) |
| Arquitectura de software | E03 (estilo, componentes, interfaces, dependencias); A01 (atributos de calidad, escenarios y tácticas); A02 (registro de decisiones) |
| Diseño de software | E05 (dominio y estados); E06 (datos); E07 y E08 (interfaces); E09 (algoritmos); E15 (comportamiento) |
| Construcción de software | E04 (estructura); G01 (plan); G02 (reglas de construcción); E03 §8 (capas) |
| Pruebas de software | V01 (estrategia, niveles, técnicas: propiedades, mutación, carga, caos); V02; V03 |
| Operaciones de ingeniería de software | E11 (despliegue, integración continua, observabilidad, SLO, respaldo, guía ante alertas) |
| Mantenimiento de software | Fronteras de módulos verificadas (E03 §4); migraciones compatibles (E11 §5.3); A10 (decisiones revisables con su impacto) |
| Gestión de la configuración | E04 §4 (contrato versionado, migraciones por tarea); E11 §4 y §5 (ramas, entornos, imagen única) |
| Gestión de la ingeniería de software | G01 (fases, hitos, tamaños, orden de recorte); V01 §11 (criterios por entrega) |
| Proceso de ingeniería de software | G01 §1 (flujo por tarea y definición de "hecho"); división de roles entre IA implementadora y verificadora |
| Modelos y métodos | UML 2.5.1 con PlantUML (E03, E05, E11, E13, E15); máquinas de estado; pruebas basadas en propiedades |
| Calidad de software | Sección 2 de este documento (ISO/IEC 25010); V01 §2 (cobertura y mutación); invariantes (E05 §4) |
| Seguridad de software | A05 (STRIDE); E10 (controles, ASVS); E11 §5.2 (SAST, SCA, DAST) |
| Práctica profesional | A06 (marco legal peruano); honestidad sobre lo no verificado (E01 §5) |
| Economía de la ingeniería de software | A04 §6 (costo por transacción y retorno de la inversión) |
| Fundamentos de computación | A03 (concurrencia, transacciones, sistemas distribuidos, criptografía); A08 |
| Fundamentos matemáticos | A04 (ley de Little, teoría de colas); E09 §15 (evaluación de modelos); A07 §2.5 y §2.6 (programación lineal, inventarios) |
| Fundamentos de ingeniería | A04 (medición, capacidad, márgenes); V01 §4.6 (ensayo hasta la falla) |

### 1.2 SEBoK

| Tema de SEBoK | Dónde se evidencia |
|---|---|
| Pensamiento sistémico y contexto del sistema | E03 §3 (diagrama de contexto: actores y sistemas externos); requerimientos §1.4 (interesados) |
| Necesidades de los interesados y requisitos del sistema | A01 §2 (atributos de calidad derivados de los problemas P-01 a P-08); G03 §5 |
| Arquitectura lógica y física del sistema | E03 (lógica); E11 §2 y §3 (física: PC y nube) |
| Análisis del sistema y estudios de compromiso | A02 (alternativas y motivos); A04 (capacidad); A10 |
| Verificación y validación | V01 a V03 (verificación); E12 §10 (validación con usuarios) |
| Gestión de riesgos | A05 (amenazas); E14 (casos borde como riesgos resueltos); G01 §4 (trampas) |
| Ciclo de vida | G01 §2 (hitos); A07 (lo que queda para versiones futuras) |

### 1.3 ISO/IEC/IEEE 12207 (procesos del ciclo de vida del software) e ISO/IEC/IEEE 15288 (del sistema)

Los dos estándares comparten la estructura de procesos; 15288 la aplica al sistema completo (personas, sedes, lectores, pasarela) y 12207, al software.

| Proceso | Dónde se evidencia |
|---|---|
| Análisis del negocio o de la misión | Requerimientos §1 (problemas, objetivo); G03 §5 |
| Definición de necesidades y requisitos de los interesados | Requerimientos §1.4, §4, §5 |
| Definición de requisitos del sistema y del software | E01; V02; E14 |
| Definición de la arquitectura | E03; A01; A02 |
| Definición del diseño | E05 a E10; E12; E15 |
| Análisis del sistema | A04 (capacidad); A03 (análisis de alternativas técnicas) |
| Implementación | G01; G02; E04 |
| Integración | E11 §5 (integración continua); E03 §6 (puertos hacia sistemas externos) |
| Verificación | V01; V02; V03 |
| Transición | E11 §3 y §5.3 (despliegue, prueba de humo) |
| Validación | E12 §9 y §10 (heurística, SUS); V01 §9 |
| Operación | E11 §6 y §9 (observabilidad, alertas) |
| Mantenimiento | E11 §5.3 (migraciones); A10 |
| Retiro | A07 §2.12 (retención y anonimización); E10 §7.2 (borrado de cuenta) |
| Planificación del proyecto | G01 |
| Evaluación y control del proyecto | V01 §11 (criterios por entrega); E11 §6.4 (presupuesto de errores) |
| Gestión de decisiones | A02; A10 |
| Gestión de riesgos | A05; E14 |
| Gestión de la configuración | E04; E11 §4, §5 |
| Gestión de la información | Este índice de documentos (00-INDICE); `docs/evidencias/` |
| Medición | E11 §6.2 (métricas); V01 §4 (umbrales) |
| Aseguramiento de la calidad | V01; sección 2 de este documento; G01 §1 (definición de "hecho") |

Específico de 15288 (sistema, no solo software): los lectores de puerta como elementos del sistema que operan desconectados (E09 §10); la interfaz con la pasarela y el proveedor de comprobantes como sistemas habilitadores (E03 §6); los procedimientos humanos (verificar documento en puerta, arqueo de caja, atención de reclamos) en E13 y E12.

### 1.4 UML 2.5.1 y APA 7

| Estándar | Dónde |
|---|---|
| UML 2.5.1 | Casos de uso (E13 §1); clases (E05 §1); máquinas de estado (E05 §2); componentes (E03 §4); despliegue (E11 §2, §3); secuencia (E15). Todos con su código PlantUML |
| APA 7 | G05 (referencias). Las citas dentro del texto de los entregables las redacta el estudiante con esas referencias |

## 2. Matriz RNF ↔ ISO/IEC 25010 (RNF-MAN-04)

Se usa la edición **ISO/IEC 25010:2023**. Dos nombres cambian respecto de la edición de 2011: "usabilidad" pasó a **capacidad de interacción** y "portabilidad" a **flexibilidad**; además se añadió **seguridad física** (*safety*), que no aplica a este sistema. Si el curso trabaja con la edición de 2011, basta sustituir esos dos nombres.

| RNF | Característica | Subcaracterística | Métrica | Umbral | Cómo se mide |
|---|---|---|---|---|---|
| RNF-REN-01 | Eficiencia de desempeño | Capacidad | Compras por minuto sostenidas con errores < 1 % | 500 durante 15 min con 2 000 usuarios | V01 §4.1 |
| RNF-REN-02 | Eficiencia de desempeño | Comportamiento temporal | p95 y p99 por ruta | Cartelera 200/500 ms; mapa 300/800 ms; apartar 300 ms/1 s; confirmar 1/2 s | V01 §4.1 |
| RNF-REN-03 | Eficiencia de desempeño | Comportamiento temporal | p99 de propagación de un cambio de asiento | ≤ 2 s | V01 §4.1 |
| RNF-REN-04 | Eficiencia de desempeño | Comportamiento temporal | p99 del tiempo de decisión de una validación | ≤ 1 s | CA-RNF-REN-04-1 |
| RNF-REN-05 | Eficiencia de desempeño | Comportamiento temporal | Tiempo de ejecución de Q1 a Q5 | < 50 ms | `EXPLAIN ANALYZE` |
| RNF-REN-06 | Eficiencia de desempeño | Capacidad | Llegadas por minuto sin error visible; máximo de activos | 20 000; ≤ 2 000 | V01 §4.2 |
| RNF-REN-07 | Eficiencia de desempeño | Capacidad | Conexiones en vivo simultáneas | ≥ 2 000 | V01 §4.1 |
| RNF-REN-08 | Eficiencia de desempeño | Capacidad / utilización de recursos | Carga en el punto de quiebre y componente saturado | Informe | V01 §4.6 |
| RNF-ESP-01 | Fiabilidad | Tolerancia a fallos | Activación de la fila al superar la carga | 100 % de los casos | CA-RNF-ESP-01-1 |
| RNF-ESP-02 | Adecuación funcional | Corrección funcional | Desviación del ritmo de admisión | ± 10 % | V01 §4.2 |
| RNF-ESP-03 | Capacidad de interacción | Autodescripción | Antigüedad máxima de la posición mostrada | ≤ 30 s | CA-RNF-ESP-03-1 |
| RNF-ESP-04 | Capacidad de interacción | Autodescripción | Tiempo hasta el aviso de agotado | ≤ 10 s | CA-RNF-ESP-04-1 |
| RNF-ESP-05 | Seguridad | Integridad | Accesos a mapa o compra sin pase que tienen éxito | 0 | CA-RNF-ESP-05-1 |
| RNF-FIA-01 | Adecuación funcional | Corrección funcional | Asientos vendidos dos veces | 0 | V01 §4.3; INV-01 |
| RNF-FIA-02 | Fiabilidad | Tolerancia a fallos | Cobros sin entrada ni reembolso tras inyectar fallas | 0 | V01 §4.4 |
| RNF-FIA-03 | Fiabilidad | Disponibilidad | Proporción de peticiones sin error del servidor | ≥ 99,5 % mensual; ≥ 99,9 % en preventa | V01 §4.2; SLO-4 |
| RNF-FIA-04 | Fiabilidad | Recuperabilidad | Pérdida máxima de datos y tiempo de recuperación | ≤ 15 min; < 1 h | Simulacro |
| RNF-FIA-05 | Fiabilidad | Tolerancia a fallos | Invariantes violados tras apagar componentes bajo carga | 0 | V01 §4.5 |
| RNF-FIA-06 | Fiabilidad | Recuperabilidad | Tiempo hasta detectar y resolver un pago sin entrada | ≤ 5 min | CA-RNF-FIA-06-1 |
| RNF-FIA-07 | Fiabilidad | Tolerancia a fallos | Ventas confirmadas perdidas al caer una réplica | 0 | V01 §4.5 |
| RNF-FIA-08 (D) | Flexibilidad | Escalabilidad | Capacidad añadida por réplica | ≥ 70 % | A07 §2.13 |
| RNF-SEG-01 | Seguridad | Resistencia | Amenazas identificadas con control y prueba | 100 % | A05 |
| RNF-SEG-02 | Seguridad | Resistencia | Requisitos ASVS nivel 2 aplicables cumplidos | Lista completa | T-054 |
| RNF-SEG-03 | Seguridad | Confidencialidad | Peticiones aceptadas sin TLS ≥ 1.2; cabeceras presentes | 0; 100 % | CA-RNF-SEG-03-1 |
| RNF-SEG-04 | Seguridad | Confidencialidad | Datos de tarjeta almacenados o registrados | 0 | CA-RNF-SEG-04-1 |
| RNF-SEG-05 | Seguridad | Confidencialidad | Datos sensibles en claro en la base | 0 | CA-RNF-SEG-05-1 |
| RNF-SEG-06 | Seguridad | Confidencialidad | Secretos en el repositorio | 0 | `gitleaks` |
| RNF-SEG-07 | Seguridad | Resistencia | Hallazgos altos o críticos sin tratar | 0 | `seguridad.yml` |
| RNF-SEG-08 | Seguridad | Confidencialidad | Datos personales o tokens en los registros | 0 | CA-RNF-SEG-08-1 |
| RNF-SEG-09 | Seguridad | Resistencia | Peticiones por segundo aceptadas por origen | ≤ 10 | CA-RNF-SEG-09-1 |
| RF-ADM-03 (referencia) | Seguridad | No repudio / responsabilidad | Alteraciones de auditoría no detectadas | 0 | CA-RF-ADM-03-2 |
| RNF-USA-01 | Capacidad de interacción | Operabilidad | Pasos de la compra; instalable | ≤ 5; sí | CA-RNF-USA-01-1, 2 |
| RNF-USA-02 | Capacidad de interacción | Capacidad de aprendizaje | Puntaje SUS | ≥ 70 | E12 §10 |
| RNF-USA-03 | Capacidad de interacción | Inclusividad | Violaciones WCAG 2.1 AA serias en la compra | 0 | `axe-core` + manual |
| RNF-USA-04 | Capacidad de interacción | Protección contra errores del usuario | Hallazgos de severidad 3 y 4 sin corregir | 0 | E12 §9 |
| RNF-USA-05 | Capacidad de interacción | Reconocibilidad de la adecuación | Textos, moneda y hora localizados | 100 % | CA-RNF-USA-05-1 |
| RNF-COM-01 | Flexibilidad | Adaptabilidad | Navegadores objetivo donde pasa el flujo de compra | 3 de 3 motores | CA-RNF-COM-01-1 |
| RNF-COM-02 | Flexibilidad | Capacidad de ser reemplazado | Módulos de negocio que cambian al cambiar de pasarela | 0 | CA-RNF-COM-02-1 |
| RNF-MAN-01 | Mantenibilidad | Capacidad de ser probado | Cobertura en compra y precios | ≥ 70 % | `coverage.py` |
| RNF-MAN-02 | Mantenibilidad | Capacidad de ser probado | Niveles de prueba automatizados | 3 | `ci.yml` |
| RNF-MAN-03 | Mantenibilidad | Capacidad de ser probado | Puntaje de mutación en precios | ≥ 80 % | `mutmut` |
| RNF-MAN-04 | Mantenibilidad | Capacidad de ser analizado | RNF con característica y métrica | 100 % | Esta matriz |
| RNF-OPE-01 | Mantenibilidad | Capacidad de ser analizado | Compras con traza, métricas y registros | 100 % | CA-RNF-OPE-01-1 |
| RNF-OPE-02 | Flexibilidad | Capacidad de ser instalado | Cambios desplegados sin pasos manuales | 100 % | CA-RNF-OPE-02-1 |
| RNF-OPE-03 | Fiabilidad | Disponibilidad | SLO definidos con presupuesto de errores | 4 | E11 §6.4 |
| RNF-OPE-04 (D) | Flexibilidad | Capacidad de ser instalado | Infraestructura descrita como código | 100 % | A07 §2.14 |
| RNF-OPE-05 (D) | Fiabilidad | Disponibilidad | Peticiones fallidas durante un despliegue | 0 | A07 §2.15 |
| RNF-OPE-06 | Eficiencia de desempeño | Utilización de recursos | Proporción de lecturas de cartelera servidas desde caché | ≥ 90 % bajo carga | Métricas de `proxy` |
| RNF-LEG-01 | Seguridad | Confidencialidad | Datos personales pedidos sin necesidad; consentimientos sin registro | 0; 0 | CA-RNF-LEG-01-1 |
| RNF-LEG-02 | Adecuación funcional | Corrección funcional | Compras completadas sin comprobante emitido tras 5 min | 0 | CA-RNF-LEG-02-1 |
| RNF-LEG-03 | Adecuación funcional | Completitud funcional | Reclamos respondidos fuera del plazo legal | 0 | CA-RNF-LEG-03-1 |
| RNF-LEG-04 | Adecuación funcional | Pertinencia funcional | Política publicada y aplicada por el sistema | Sí | CA-RNF-LEG-04-1 |
| RNF-LEG-05 (D) | Seguridad | Responsabilidad | Incidentes notificados dentro del plazo | 100 % | A07 §2.16 |
| RNF-DAT-01 | Adecuación funcional | Corrección funcional | MAPE del modelo frente a la línea base | Menor | CA-RNF-DAT-01-1 |

Cómo defender la matriz ante el docente: cada fila responde tres preguntas. **¿Qué cualidad es?** (característica). **¿Cómo sé si la tengo?** (métrica y umbral). **¿Quién lo comprueba y cuándo?** (prueba automática o procedimiento con evidencia).
