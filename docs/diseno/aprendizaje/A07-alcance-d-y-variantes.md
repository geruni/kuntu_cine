# A07 · Diseños de alcance D y variantes avanzadas

> **Tipo:** explicación · **Lector:** estudiante
> ⚠️ **Nada de este documento se programa en este semestre.** La IA implementadora no debe crear tablas, rutas ni pantallas a partir de aquí.
> §2 contiene el diseño breve de cada requerimiento de **alcance D** (los requerimientos piden "diseño breve sin implementación"). §3 contiene **variantes avanzadas**: ideas que vale la pena entender aunque el proyecto no las necesite. Los requerimientos de alcance F no aparecen.

## 1. Cómo leer cada ficha

Cada ficha de §2 responde: **qué problema resuelve**, **la idea**, **cómo encajaría** en lo ya diseñado (sin romper nada), **qué concepto practica** y **por qué puede esperar**.

## 2. Requerimientos de alcance D

### 2.1 RF-CLI-18 · Segundo factor opcional para el cliente

- **Problema:** quien controla el correo del cliente controla su cuenta.
- **Idea:** el cliente activa un segundo factor: TOTP (el mismo mecanismo del personal) o una llave de acceso exigida además del código. Se pide en el ingreso y como **verificación reforzada** antes de acciones sensibles (revender, borrar la cuenta). Al activarlo recibe 8 códigos de recuperación de un solo uso (se guardan solo sus hash).
- **Encaje:** columnas `totp_*` en `cuenta` (hoy están en `personal`), y la marca `mfa_verificado_en` que ya existe en `sesion`.
- **Concepto:** autenticación multifactor; verificación reforzada; recuperación de cuenta (el eslabón más débil de todo esquema de segundo factor).
- **Puede esperar porque:** el cliente no tiene poderes administrativos y el respaldo por correo ya está limitado y bloqueado ante intentos fallidos.

### 2.2 RF-CLI-23 · Recomendación de películas

- **Problema:** sugerir películas según lo que compraron clientes parecidos.
- **Idea:** **filtrado colaborativo basado en ítems**. Con la matriz cuenta × película (1 si compró), se calcula la similitud del coseno entre películas (`sim(a, b) = compradores de ambas ÷ √(compradores de a × compradores de b)`). Para un cliente, se puntúan las películas en cartelera no vistas sumando su similitud con las que sí compró. Cálculo nocturno; resultado en una tabla `recomendacion (cuenta_id, pelicula_id, puntaje)`.
- **Arranque en frío:** cliente nuevo → las más populares de su sede; película nueva → similitud por género.
- **Evaluación:** ocultar la última compra de cada cliente y medir si aparece entre las 5 recomendadas (precisión en k), frente a recomendar siempre las más populares.
- **Privacidad:** es un tratamiento de datos con finalidad distinta a la venta: requiere informarlo y permitir oponerse.
- **Concepto:** sistemas de recomendación; línea base de popularidad; arranque en frío.
- **Puede esperar porque:** con datos sintéticos no hay gustos reales que descubrir.

### 2.3 RF-ING-03 · Detectar dos lectores que aceptaron la misma entrada (con orden causal)

- **Lo que ya existe (C):** al sincronizar, el servidor marca `conflicto = 'duplicada'` en la validación que llega segunda (RN-39).
- **Lo que falta (D):** decidir cuál ocurrió **primero en la realidad** y presentar el informe al supervisor.
- **Problema de fondo:** "llegó primero al servidor" no es "ocurrió primero"; el lector que recuperó la red antes sincroniza antes. Y los relojes de los celulares difieren.
- **Idea:** ordenar por el **reloj lógico híbrido** (`hlc`) que cada validación ya guarda: hora física corregida para no retroceder y para no quedar detrás de la última hora vista del servidor, más un contador. Si dos validaciones quedan a menos del desfase máximo tolerado entre relojes (por ejemplo, 2 min), el orden es **indeterminado** y se informa así, en lugar de inventar un culpable.
- **Informe:** por función, lista de entradas con más de un ingreso aceptado: lectores, personal, horas, orden estimado y si es determinado.
- **Concepto:** relojes físicos y lógicos; orden parcial de eventos; por qué no existe un "ahora" global en un sistema distribuido.
- **Puede esperar porque:** el registro del conflicto y el aforo correcto ya están; falta la interpretación.

### 2.4 RF-GER-11 · Promociones y cupones

- **Idea:** tablas `promocion` (vigencia, descuento fijo o porcentual, condiciones) y `cupon` (código, límite de usos, usos); `compra.cupon_id` y `compra.descuento_centimos`.
- **Reglas (RN-19):** un cupón por compra; no aplica a cortesías ni, salvo configuración, a preventas.
- **El punto delicado es la concurrencia:** dos compras usan a la vez el último uso de un cupón. Solución: `UPDATE cupon SET usos = usos + 1 WHERE id = :c AND usos < limite_usos` dentro de la transacción de crear la compra (si afecta 0 filas, el cupón se agotó); si la compra falla o expira, se devuelve el uso.
- **Interacción con precios:** el cupón descuenta sobre el total ya calculado; el total no puede ser ≤ 0; el piso del motor de precios no aplica al cupón (decisión de negocio que habría que confirmar).
- **Concepto:** el mismo patrón "actualización condicional" de los asientos, aplicado a un contador.
- **Puede esperar porque:** es comercial, no estructural.

### 2.5 RF-GER-13 · Propuesta de programación de funciones

- **Problema:** qué película poner en qué sala y a qué hora para maximizar el ingreso esperado.
- **Idea: programación lineal entera.**
  - Variables: `x[p, s, t] ∈ {0, 1}` = la película `p` se proyecta en la sala `s` en la franja `t`.
  - Objetivo: maximizar `Σ ingreso_esperado[p, s, t] × x[p, s, t]`, con `ingreso_esperado = min(demanda pronosticada, capacidad de s) × precio`.
  - Restricciones: una función por sala y franja; una película 3D solo en salas con equipo (RN-03); duración + publicidad + limpieza caben antes de la franja siguiente (RN-01, RN-02); mínimo y máximo de funciones por película (acuerdos con distribuidoras); una película no ocupa dos salas de la sede en la misma franja salvo estreno.
  - Tamaño: 9 salas × 5 franjas × 8 películas = 360 variables por sede y día: se resuelve en milisegundos con CBC (librería PuLP) u OR-Tools.
- **Encaje:** entra el pronóstico (`pronostico`), sale una **propuesta** que operaciones acepta o edita; nunca programa sola.
- **Límite del modelo:** la demanda de una función depende de las demás (dos funciones seguidas de la misma película se reparten al público). Ignorarlo sobreestima el ingreso; modelarlo vuelve el problema no lineal.
- **Concepto:** modelar un problema como variables, objetivo y restricciones; relajación lineal; heurística frente a óptimo.

### 2.6 RF-OPE-05 · Reposición de dulcería

- **Problema:** cuándo y cuánto comprar (P-05: 8 % de merma y quiebres en estrenos).
- **Idea, según el tipo de producto:**
  - **No perecibles** (gaseosas, golosinas): revisión periódica con nivel objetivo. Cada `R` días se pide hasta `S = demanda esperada en (R + L) + z × σ × √(R + L)`, donde `L` es el plazo de entrega, `σ` la desviación del error del pronóstico y `z` el factor del nivel de servicio deseado (1,65 para 95 %).
  - **Perecibles** (maíz ya preparado, hot dogs): **modelo del vendedor de periódicos**. Se prepara la cantidad cuya probabilidad de no faltar sea `Cf ÷ (Cf + Cs)`, donde `Cf` es lo que se deja de ganar por unidad faltante y `Cs` lo que se pierde por unidad sobrante.
- **Encaje:** usa `pronostico_dulceria` (C) y el error histórico del pronóstico.
- **Concepto:** inventarios; existencias de seguridad; por qué el **error** del pronóstico importa tanto como el pronóstico.

### 2.7 RF-ADM-05 · Detección de compras anómalas con aprendizaje

- **Lo que ya existe (C):** seis reglas fijas (E09 §13).
- **Idea:** un modelo **no supervisado** (no hay etiquetas de fraude): bosque de aislamiento (*Isolation Forest*) sobre características por compra: compras de la cuenta en la última hora y día, antigüedad de la cuenta, segundos entre admisión y apartado (un bot es demasiado rápido y regular), número de cuentas que comparten medio de pago, rechazos previos, hora, cantidad de asientos. El modelo da un puntaje de rareza; lo más raro genera una alerta para **revisión humana**.
- **Evaluación:** sembrar en los datos sintéticos comportamientos de bot y medir cuántos aparecen entre las 100 alertas con mayor puntaje.
- **Regla de diseño:** el modelo **no bloquea** por sí solo: un falso positivo castiga a un cliente legítimo. Las reglas fijas siguen siendo la primera barrera.
- **Concepto:** detección de anomalías; aprendizaje no supervisado; costo de falsos positivos y falsos negativos.

### 2.8 RF-ADM-06 · Cambiar las llaves de firma sin invalidar entradas

- **Lo que ya existe (C):** el QR lleva `kid`; `llave_firma` tiene estados; los lectores descargan **todas** las llaves públicas.
- **Procedimiento de rotación planificada:**
  1. Crear la llave nueva (`k2`) en estado `solo_verificacion` y esperar a que todos los lectores la descarguen (≥ 1 día).
  2. Pasar `k2` a `activa` y `k1` a `solo_verificacion`: las entradas nuevas se firman con `k2`; las de `k1` siguen verificándose.
  3. Cuando terminó la última función con entradas firmadas por `k1`, pasar `k1` a `retirada` y borrar su llave privada.
- **Rotación de emergencia** (llave privada comprometida): retirar `k1` de inmediato; las entradas vigentes firmadas con ella dejan de verificarse; la aplicación regenera el `token_qr` con `k2` al abrir "Mis entradas" y se avisa por correo a quienes tengan el QR guardado o impreso.
- **Concepto:** ciclo de vida de una llave; por qué un identificador de llave en el mensaje hace posible la rotación.

### 2.9 RF-ADM-07 · Registro de incidentes de seguridad

- **Idea:** tabla `incidente_seguridad` (tipo, severidad, detectado en, detectado por, descripción, datos y personas afectadas, estado, acciones, cierre, lecciones) con las fases de respuesta: preparación → detección y análisis → contención → erradicación → recuperación → lecciones aprendidas.
- **Fuentes:** las alertas de E11 §6.5 (firmas inválidas, bloqueos masivos), `alerta_antifraude`, hallazgos del flujo de seguridad, reportes de personas.
- **Guías por tipo:** llave de firma comprometida (→ §2.8), secreto filtrado (rotar y revisar accesos), cuenta de personal comprometida (revocar sesiones, restablecer el segundo factor, revisar la auditoría de esa cuenta).
- **Encaje:** se enlaza con la obligación de notificar (§2.16) y con la auditoría.
- **Concepto:** respuesta a incidentes como proceso, no como improvisación.

### 2.10 RF-SIS-04 · Que la fila la administre un solo proceso aunque haya varios servidores

- **Lo que ya existe (C):** hay **un** `worker`; sus trabajos son idempotentes y la admisión es un script atómico. Con dos `worker` por error, el orden seguiría correcto pero el ritmo se duplicaría.
- **Idea: elección de líder con arrendamiento.** Cada `worker` intenta `SET kc:lider:fila <id> NX PX 5000` en Redis; quien lo logra es el líder y lo renueva cada 2 s; si muere, el arrendamiento vence y otro lo toma.
- **El detalle que casi todos olvidan: la ficha de cercado (*fencing token*).** Un líder puede quedar pausado (recolección de memoria, máquina virtual detenida), perder el arrendamiento sin enterarse y, al despertar, seguir actuando como líder. Solución: cada arrendamiento trae un número creciente y el script de admisión **rechaza** cualquier llamada con un número menor al último visto.
- **Alternativa:** `pg_try_advisory_lock` de PostgreSQL (el candado se libera solo si la conexión muere).
- **Concepto:** coordinación distribuida; arrendamientos; por qué un candado distribuido sin cercado no es seguro.

### 2.11 RF-SIS-05 · Almacén de datos con modelo estrella

- **Idea:** una base (o esquema) aparte para análisis, cargada cada noche.

| Tabla | Contenido |
|---|---|
| `hecho_venta` | Grano: **una entrada vendida**. Medidas: precio, descuento, comisión. Claves a las dimensiones |
| `hecho_funcion` | Grano: una función. Medidas: capacidad, vendidas, ingresos, asistentes, cortesías |
| `dim_fecha` | Día, día de la semana, semana de cine, feriado |
| `dim_hora` | Franja horaria |
| `dim_sede`, `dim_sala` | Sede, zona de precio, tipo de sala |
| `dim_pelicula` | Título, género, clasificación, semana desde el estreno |
| `dim_tipo_entrada`, `dim_canal`, `dim_medio_pago` | — |

- **Carga:** incremental por `completada_en`; las dimensiones que cambian (precio base de una sede) guardan historia con fechas de vigencia.
- **Por qué aparte:** las consultas de análisis (sumar millones de filas) compiten con la venta por la misma base; y el modelo relacional normalizado es bueno para escribir, no para sumar.
- **Concepto:** modelo dimensional; grano; hechos y dimensiones; separación entre procesamiento transaccional y analítico.

### 2.12 RF-SIS-06 · Retención y anonimización automáticas

- **Lo que ya existe (C):** el borrado de cuenta a pedido (E10 §7.2).
- **Idea:** un trabajo mensual que aplica una **tabla de política**: cuentas sin actividad por `cuenta_inactividad_dias` (3 años, RN-45) → la misma rutina de anonimización del borrado; códigos y sesiones vencidos → borrar; validaciones y notificaciones con más de 1 año → borrar; registros técnicos → 30 días.
- **Cuidados:** avisar por correo 30 días antes de anonimizar; nunca tocar comprobantes ni reclamos dentro de su plazo legal; dejar constancia en la auditoría (cantidades, no personas).
- **Concepto:** minimización en el tiempo; "el dato que no guardas no se puede filtrar".

### 2.13 RNF-FIA-08 · Escalado horizontal (≥ 70 % por réplica)

- **Qué se mediría:** capacidad máxima sostenida (compras/min con apartar p95 < 300 ms) con 1, 2 y 3 réplicas de `api`. Eficiencia de la réplica `n` = (capacidad con `n` − capacidad con `n − 1`) ÷ capacidad con 1.
- **Qué lo permite ya:** las réplicas no guardan estado; cualquier petición va a cualquier réplica; los eventos en vivo se reparten por Redis.
- **Qué lo limita:** la base de datos (única), el reparto de eventos (cada réplica recibe todos los mensajes) y, en una sola PC, los núcleos disponibles.
- **Modelo:** ajustar los tres puntos a la ley universal de escalabilidad para estimar contención y coherencia, y predecir cuándo añadir réplicas deja de servir.
- **Concepto:** escalado horizontal y vertical; ley de Amdahl; por qué "sin estado" es el requisito previo.

### 2.14 RNF-OPE-04 · Infraestructura como código

- **Lo que ya existe (C):** `docker-compose.yml` y `render.yaml` describen los servicios.
- **Idea:** OpenTofu (o Terraform) con los proveedores de Cloudflare, Render y Neon: un módulo por pieza (sitio, función de borde, servicios, base, almacén clave-valor, variables y secretos). El flujo de integración muestra el plan en cada solicitud de integración y lo aplica al integrar. El estado se guarda cifrado en un almacenamiento remoto.
- **Concepto:** infraestructura declarativa, reproducible y revisable como cualquier cambio de código; deriva entre lo declarado y lo real.

### 2.15 RNF-OPE-05 · Despliegue sin caída del servicio

- **Idea: actualización escalonada.** Con dos réplicas detrás del proxy: sacar una de la rotación (su `/salud/listo` responde `503`), esperar a que termine sus peticiones, cerrar sus conexiones en vivo con el evento `fin` (los clientes reconectan a la otra), actualizarla, comprobar su salud, devolverla; repetir con la otra.
- **La parte difícil son las migraciones:** durante el despliegue conviven la versión vieja y la nueva del código con **una** base. Regla "expandir y contraer": primero una migración que solo **añade** (compatible con el código viejo); luego el código nuevo; en un despliegue posterior, la migración que **quita**.
- **Alternativa:** despliegue azul-verde (dos entornos completos y un cambio de tráfico).
- **Concepto:** disponibilidad durante los cambios; compatibilidad hacia atrás del esquema.

### 2.16 RNF-LEG-05 · Notificar incidentes de datos personales a la autoridad

- **Procedimiento:** (1) al detectar un incidente (§2.9), clasificar si afecta datos personales y en qué volumen; (2) si corresponde, notificar a la autoridad dentro del plazo legal (48 h desde que se conoce, **[A VERIFICAR: AV-08]**) con: naturaleza del incidente, tipos de datos, número aproximado de afectados, consecuencias probables, medidas tomadas y contacto; (3) informar a los afectados cuando sus derechos estén en riesgo; (4) documentar todo, también lo que se decidió **no** notificar y por qué.
- **Encaje:** campos `notificacion_autoridad_en` y `afectados_informados_en` en `incidente_seguridad`; una alerta cuando faltan 12 h para el plazo.
- **Concepto:** la seguridad también es un proceso con plazos legales.

## 3. Variantes avanzadas (para entender, no para construir)

### 3.1 QR dinámico

En vez de un QR fijo, la aplicación genera uno nuevo cada 30 s: `token base + código TOTP` derivado de un secreto que solo tiene ese dispositivo. Una captura deja de servir en segundos, lo que casi elimina el reenvío (CB-04). **Costo:** la entrada ya no se puede imprimir ni mostrar desde una captura; el lector sin conexión debe conocer el secreto de cada entrada (viajaría en el manifiesto: más datos sensibles en un dispositivo poco confiable) y los relojes deben estar sincronizados. Es el clásico intercambio entre seguridad y usabilidad.

### 3.2 Apartados en Redis y el problema de los candados distribuidos

Apartar con `SET asiento:F12 <cliente> NX EX 480` es rapidísimo y el vencimiento es automático. El problema aparece al vender: hay que pasar de "apartado en Redis" a "vendido en PostgreSQL", y entre ambos el apartado puede vencer. Además, un candado distribuido con vencimiento **no garantiza exclusión**: si el dueño se pausa más que el vencimiento, otro toma el candado y ambos creen tenerlo. La solución general es la ficha de cercado (§2.10). Lección: un candado en un sistema distinto del que guarda el dato protegido siempre necesita una verificación adicional en el lado del dato.

### 3.3 Microservicios con mensajería

Separar `pagos`, `inventario`, `entradas` y `notificaciones` en servicios con sus propias bases, comunicados por un registro de eventos (Kafka). La compra sería una saga **coreografiada** (cada servicio reacciona a eventos de los otros) u **orquestada** (un coordinador dirige los pasos). Se gana despliegue y escalado independientes; se paga con consistencia eventual en todas partes, trazas distribuidas obligatorias y pruebas mucho más difíciles. Tiene sentido con varios equipos y cargas muy distintas por componente.

### 3.4 Separación de lecturas y escrituras, y registro de eventos como fuente de verdad

- **CQRS:** un modelo para escribir (normalizado, con invariantes) y otro para leer (tablas ya combinadas para cada pantalla), actualizado por eventos. El mapa de asientos y la cartelera serían vistas precalculadas.
- **Fuente de eventos (*event sourcing*):** en vez de guardar el estado de la compra, guardar la lista de hechos (`CompraIniciada`, `PagoAprobado`, `EntradasEmitidas`) y reconstruir el estado al leer. Da una auditoría perfecta y permite "viajar en el tiempo"; a cambio, cambiar el formato de un evento antiguo es difícil y las consultas necesitan proyecciones.

La bandeja de salida de este diseño es un primer paso en esa dirección: ya se publican los hechos, aunque la fuente de verdad siga siendo el estado.

### 3.5 Réplicas de lectura y particionamiento

- **Réplica de lectura:** una copia de PostgreSQL para reportes y cartelera. Cuidado: la réplica va unos milisegundos atrás; leer de ella justo después de escribir puede mostrar datos viejos ("leer tus propias escrituras").
- **Particionar `asiento_funcion` por fecha:** borrar las funciones antiguas sería quitar una partición (instantáneo) en lugar de borrar millones de filas.

### 3.6 Contadores que se combinan sin conflicto

El aforo con lectores sin conexión es un caso de libro para un **contador que solo crece por réplica** (cada lector lleva su propio contador de ingresos y de salidas; el total es la suma de los máximos de cada lector). Combinar dos copias nunca pierde ni duplica, sin importar el orden en que lleguen. Son los tipos de datos replicados sin conflictos (CRDT). El diseño consigue lo mismo de forma más simple con identificadores únicos por validación, porque necesita además el detalle de cada una.

### 3.7 Notificaciones del sistema operativo (Web Push)

El service worker puede recibir mensajes aunque la aplicación esté cerrada ("tu función fue cancelada"). Requiere pedir permiso (que muchos niegan), claves de servidor de aplicación y, en iOS, que la aplicación esté instalada. El diseño usa bandeja y correo, que no dependen de permisos.

### 3.8 La fila en el borde de la red

Los proveedores de CDN ofrecen salas de espera que se ejecutan en sus servidores de borde: el tráfico en exceso **nunca llega** al origen. Es la versión industrial de la micro-caché del estado de la fila. Con funciones de borde y un objeto con estado por fila, se podría reimplementar el mismo algoritmo (número de orden + admitidos hasta) fuera del servidor.

### 3.9 Volver a apartar antes de reembolsar

Hoy, si el pago se aprueba después de que los asientos se liberaron, se reembolsa (CB-07). Una mejora: en la emisión, intentar apartar **los mismos asientos** si siguen libres y completar la compra; reembolsar solo si alguien más los tomó. Reduce reembolsos a costa de un camino más en el punto más delicado del sistema. Buen ejercicio: escribir sus casos borde antes de decidir si vale la pena.

### 3.10 Verificar el diseño con un modelo formal

La máquina de estados de la compra, con sus tres caminos de resultado y sus fallas, se puede describir en un lenguaje de especificación (TLA+ o Alloy) y dejar que una herramienta explore **todos** los intercalados posibles buscando una violación de "nunca hay un cobro sin entrada ni reembolso". Encuentra errores de diseño que las pruebas tardarían años en topar por azar. Para este proyecto, las pruebas con puntos de falla dan una confianza razonable a mucho menor costo de aprendizaje.
