# A04 · Planificación de capacidad y costos

> **Tipo:** explicación · **Lector:** estudiante
> Responde: ¿cabe la carga de laboratorio en una PC?, ¿dónde se romperá primero?, ¿cuánto cuesta una transacción? Incluye el entregable "costo por transacción y retorno de la inversión" (sección 12 de los requerimientos).
> **Todo número marcado "estimado" es una hipótesis que las pruebas de V01 §4 deben confirmar o corregir.** Planificar capacidad no es adivinar: es escribir la hipótesis antes de medir, para aprender de la diferencia.

## 1. El método

1. **Demanda:** convertir los supuestos de negocio en peticiones, transacciones y conexiones por segundo.
2. **Costo unitario:** estimar cuánto recurso consume cada tipo de petición.
3. **Oferta:** cuánto recurso hay (PC de referencia: 12 hilos, 12 GB; S-02).
4. **Margen:** oferta ÷ demanda. Por debajo de 2 hay riesgo.
5. **Hipótesis de cuello de botella:** qué recurso se agota primero.
6. **Medir y comparar** (prueba de estrés, RNF-REN-08).

## 2. La demanda

### 2.1 Carga sostenida (RNF-REN-01)

| Magnitud | Cálculo | Valor |
|---|---|---|
| Usuarios comprando a la vez | 500 compras/min × 4 min (ley de Little) | 2 000 |
| Peticiones por segundo | 2 000 × 0,2 | 400 (hasta 800 en ráfagas) |
| Compras por segundo | 500 ÷ 60 | 8,3 |
| Entradas por segundo | 8,3 × 2,5 | 20,8 |
| Peticiones por compra | 4 min ÷ 5 s | 48 |
| Conexiones en vivo | Una por usuario dentro del mapa o pagando | ≈ 2 000 |

### 2.2 Mezcla de peticiones de una compra (48 peticiones)

| Tipo | Peticiones | % | ¿Llega a Python? |
|---|---|---|---|
| Cartelera, fichas, lista de funciones | 26 | 54 % | Casi nunca: micro-caché del proxy (30 s) |
| Mapa de asientos (inicial + instantáneas) | 8 | 17 % | Sí |
| Turno y estado de la fila | 2 | 4 % | El estado, casi nunca (caché de 1 s) |
| Sugerencia | 2 | 4 % | Sí |
| Apartar | 1,2 | 2,5 % | Sí |
| Crear compra y pagar | 2 | 4 % | Sí |
| Consultar compra y entradas | 5 | 10 % | Sí |
| Otros (sesión, notificaciones) | 1,8 | 4 % | Sí |

Con una tasa de aciertos de caché ≥ 90 % en las lecturas públicas, **Python recibe ≈ 190 peticiones/s** de las 400 (≈ 380 en ráfaga). La caché no es una optimización tardía: es parte del dimensionamiento.

### 2.3 Escrituras en la base de datos

| Por cada compra | Filas escritas (aprox.) |
|---|---|
| Apartar: `apartado`, `apartado_asiento` × 2,5, `asiento_funcion` × 2,5 | 6 |
| Compra: `compra`, `compra_item` × 2,5 | 3,5 |
| Pago: `intento_pago` (insertar y actualizar), `compra` (2 cambios) | 4 |
| Emisión: `entrada` × 2,5, `asiento_funcion` × 2,5, `apartado`, eventos × 3 | 9 |
| Después: comprobante, notificación, correo, aviso de pasarela | 5 |
| **Total** | **≈ 28 filas, en ≈ 8 transacciones** |

A 8,3 compras/s: **≈ 230 filas/s y ≈ 70 transacciones de escritura/s**, más ≈ 250 lecturas/s. PostgreSQL en un portátil con disco de estado sólido sostiene miles de transacciones cortas por segundo: la base **no** debería ser el cuello de botella por volumen. Su riesgo es otro: transacciones largas o bloqueos mal ordenados.

## 3. Presupuesto de recursos (carga sostenida)

### 3.1 CPU

| Componente | Costo estimado | Demanda | Hilos asignados | Margen estimado |
|---|---|---|---|---|
| `api` (4 procesos Python) | ≈ 3 ms de CPU por petición que llega a Python (el demo mínimo medía 0,25 ms: la lógica de negocio cuesta ≈ 12 veces más) | 190 a 380 peticiones/s → 0,6 a 1,1 núcleos | 4 | × 3,5 a × 7 |
| Reparto de eventos en vivo (dentro de `api`) | ≈ 0,1 ms por mensaje | 700 a 4 000 mensajes/s → 0,1 a 0,4 núcleos | (los mismos 4) | Reduce el margen anterior a ≈ × 3 |
| `db` | ≈ 0,3 ms por consulta simple | ≈ 600 consultas/s → 0,2 núcleos | 2 | × 10 |
| `proxy` | TLS + caché | 400 a 800 peticiones/s + 2 000 conexiones | 1 | × 5 |
| `redis` | Microsegundos por operación | < 1 000 operaciones/s | 1 | × 50 |
| `worker`, `simulador` | ≈ 1 a 2 ms de CPU por evento despachado | 8,3 compras/s → ≈ 55 eventos/s de la bandeja de salida (unos 6 por compra), más comprobantes y correos | 1 | Holgado **solo si** el despacho no espera 1 s entre lotes ni llama a sistemas externos (E03 §7.2): con "un lote de 50 por segundo" la cola crecería sin parar |
| Generador de carga | Ver §3.4 | — | 2 a 3 | — |

Suma: ≈ 11 a 12 hilos. **La PC queda justa**, y el margen del sistema depende de cuánto consuma el generador.

### 3.2 Conexiones a la base

Conexiones en uso ≈ consultas por segundo × duración: `600 × 0,002 s ≈ 1,2`. Los grupos de 10 + 5 por proceso (60 en total) son para absorber ráfagas, no para el régimen. Si en la prueba ves el grupo agotado, **no lo agrandes**: significa que hay transacciones largas (casi siempre, una llamada externa dentro de una transacción).

### 3.3 Memoria

| Componente | Estimado |
|---|---|
| `api`: 4 procesos × 150 MB + 2 000 conexiones × ≈ 40 KB | ≈ 0,7 GB |
| `db` (`shared_buffers` 1 GB + conexiones) | ≈ 1,5 GB |
| `redis`, `proxy`, `worker`, `simulador` | ≈ 0,8 GB |
| Generador de carga | 0,5 a 1,5 GB |
| Observabilidad (si está encendida) | 1 a 2 GB |
| **Total** | **≈ 4 a 6,5 GB** |

En una PC de 12 GB con escritorio abierto es ajustado: cerrar el navegador y apagar la observabilidad durante las pruebas más pesadas.

### 3.4 El generador de carga también pesa

Dato que cambió una decisión del diseño: **k6 consume entre 1 y 5 MB por usuario virtual**. 20 000 usuarios virtuales serían 20 a 100 GB: imposible aquí. Por eso las pruebas con muchos usuarios con estado (4.1, 4.2, 4.5 y 4.6 de V01) usan un generador propio en Python donde cada usuario es una corrutina de ≈ 20 KB, y k6 queda para la prueba de "mismo asiento" (1 000 usuarios virtuales).

Aun así, generar 4 000 peticiones/s con TLS cuesta 3 a 4 núcleos. Si una prueba no pasa en una sola PC, **antes de concluir que el sistema no cumple**, repetirla con el generador en una segunda máquina de la misma red. Mide siempre la CPU del generador: si está al 100 %, estás midiendo al generador, no al sistema.

## 4. Llegada masiva y eventos en vivo

### 4.1 20 000 llegadas en un minuto (RNF-REN-06)

| Operación | Frecuencia | Quién la atiende | Costo |
|---|---|---|---|
| Pedir turno | 20 000 en 60 s; pico ≈ 800/s durante 10 s | Python + un script en Redis | ≈ 1 ms de CPU → 0,8 núcleos en el pico |
| Consultar el estado de la fila | 20 000 ÷ 6 s ≈ **3 300/s** | `proxy` (caché de 1 s) | Python recibe **1 por segundo** |
| Conocer su número tras el sorteo | 5 000 repartidas en 10 s = 500/s | Python + Redis | 0,5 núcleos durante 10 s |
| Compradores admitidos | Hasta 2 000 → 400 peticiones/s | Como en §3 | — |
| Conexiones TLS nuevas | ≈ 330/s | `proxy` | Usar certificado ECDSA (más barato que RSA) |

Sin la caché de 1 s, las 3 300 consultas por segundo llegarían a Python y consumirían ≈ 3 núcleos solo para repetir el mismo número. Con ella, el costo es casi cero. **Esta es la razón del diseño de la fila** (ADR-15).

Tiempo de espera del último: 20 000 personas a 500/min → 40 min. La preventa de la semilla tiene ≈ 19 500 asientos; a 1 250 entradas/min se agota en ≈ 16 min, y los que quedan reciben el aviso de agotado.

### 4.2 Reparto de eventos en vivo (RNF-REN-03, REN-07)

Cambios de asiento por segundo ≈ `8,3 × 2,5` (apartar) + `8,3 × 2,5` (vender) + liberaciones ≈ **60/s**.

| Situación | Mensajes por segundo | Comentario |
|---|---|---|
| Sin agrupar, 2 000 espectadores de una función | 60 × 2 000 = 120 000 | Inviable en Python |
| Agrupando cada 500 ms, una función | 2 × 2 000 = 4 000 | ≈ 1 000 por proceso: viable |
| Agrupando, 160 funciones (caso de la prueba 4.1) | ≈ 700 | Holgado |

Retraso máximo teórico de un cambio: confirmación + publicación (≈ 5 ms) + agrupación (≤ 500 ms) + red (≈ 50 ms) ≈ **0,6 s**, frente a la meta de 2 s.

## 5. Hipótesis de cuello de botella y márgenes

Escribe la hipótesis **antes** de la prueba de estrés:

| Orden | Recurso que se agota | Síntoma | Qué haría subir el límite |
|---|---|---|---|
| 1.º (hipótesis principal) | CPU de los procesos `api` (Python usa un núcleo por proceso) | CPU de `api` ≈ 100 %; p95 crece en todas las rutas a la vez; la base está ociosa | Más procesos o réplicas (si quedan núcleos); cachear la parte fija del mapa; serialización más rápida |
| 2.º | Reparto de eventos cuando todos miran pocas funciones | Sube el retraso de los eventos; `kc_vivo_resincronizaciones_total` crece | Ampliar la ventana de agrupación a 1 s; mover el reparto a un proceso dedicado |
| 3.º | Contención en `asiento_funcion` de una misma función | Esperas por bloqueo en `pg_stat_activity`; p99 de apartar crece solo en funciones calientes | Ya mitigado con `SKIP LOCKED`; revisar la duración de la transacción de apartar |
| 4.º | Disco (confirmaciones síncronas) | `IO wait` alto; latencia de `COMMIT` | Disco más rápido; nunca desactivar `synchronous_commit` |

**Margen esperado:** entre × 2 y × 3 sobre la carga de RNF-REN-01 antes de que apartar supere p95 = 600 ms. Si mides menos de × 1,5, revisa primero: la tasa de aciertos de la caché, si hay llamadas externas dentro de transacciones y la CPU del generador.

### Escalabilidad (para RNF-FIA-08, alcance D)

Añadir una réplica no da el 100 % de su capacidad: parte del trabajo es en serie (la base, los bloqueos) y parte es coordinación. La ley universal de escalabilidad (Gunther, 2007) lo modela con dos coeficientes, contención y coherencia. La meta de "≥ 70 % por réplica añadida" se mediría con 1, 2 y 3 réplicas de `api`. La hipótesis es que se cumple hasta que la base se convierta en el límite. Diseño de la medición en A07 §2.13.

## 6. Costo por transacción y retorno de la inversión

> Entregable de análisis de la sección 12 de los requerimientos. **Todas las cifras son ilustrativas**: Kuntur es ficticia. Lo que debes defender es el **método** y la sensibilidad a cada supuesto; reemplaza los valores por los que acuerdes con tu docente.

### 6.1 Costo por transacción

En el laboratorio el costo de infraestructura es **cero** (planes gratuitos y la PC). Para razonar como en producción, se supone un despliegue pequeño de pago:

| Concepto | Supuesto ilustrativo | Costo por compra (2,5 entradas, S/ 40) |
|---|---|---|
| Infraestructura (2 servidores pequeños, base administrada, Redis) | S/ 1 500 al mes | Con 130 000 compras/mes*: **S/ 0,012** |
| Observabilidad, correo, respaldo | S/ 400 al mes | S/ 0,003 |
| Comisión de la pasarela | ≈ 4 % del monto + IGV **[A VERIFICAR con el proveedor]** | **≈ S/ 1,90** |
| Comprobante electrónico | S/ 0,05 por documento **[A VERIFICAR]** | S/ 0,05 |
| **Total variable** | | **≈ S/ 1,97 por compra (≈ 4,9 % del monto)** |

\* 6 300 butacas × 5 funciones × 30 días × 35 % de ocupación ≈ 330 000 entradas/mes ÷ 2,5.

**Conclusión que importa:** el costo por transacción lo domina la **comisión de la pasarela**, no los servidores (≈ 150 veces más). Optimizar la infraestructura para ahorrar céntimos no cambia el negocio; negociar la comisión, o evitar reembolsos innecesarios (cada uno puede costar otra comisión), sí.

### 6.2 Beneficios (ligados a los problemas del caso)

| Problema | Mejora atribuible | Cómo se calcula | Ejemplo ilustrativo |
|---|---|---|---|
| P-01 Caída de 40 min en preventa | Ventas que no se pierden | min de caída × compras/min × monto medio × % que no vuelve | 40 × 100 × S/ 40 × 30 % = S/ 48 000 por preventa |
| P-02 Doble venta | Reclamos evitados | reclamos × (compensación + tiempo de atención) | 4 × 4,3 fines de semana × S/ 60 ≈ S/ 1 000 al mes |
| P-03 Cobros sin entrada | Reclamos y contracargos evitados | 120 × (S/ 25 de atención + riesgo de sanción) | ≈ S/ 3 000 al mes |
| P-04 Salas vacías entre semana | Ingreso adicional | Ver 6.3 | Depende de la elasticidad |
| P-05 Merma de dulcería | Menos desperdicio | compras de dulcería × (8 % − merma nueva) | S/ 200 000 × 3 % = S/ 6 000 al mes |
| P-06 Validación manual | Menos personal en puerta y menos fraude | horas ahorradas × costo por hora | — |

### 6.3 Un cálculo que debes saber hacer: ¿conviene bajar el precio entre semana?

Hoy: ocupación de 22 % a S/ 18. Se propone −30 % (S/ 12,60).

- Ingreso por butaca hoy: `0,22 × 18 = S/ 3,96`.
- Para **no perder**, la ocupación nueva `x` debe cumplir `x × 12,60 ≥ 3,96` → `x ≥ 31,4 %`.

Es decir, el descuento solo conviene si la ocupación sube de 22 % a más de 31 % (+43 % de asistentes por −30 % de precio: una elasticidad mayor que 1,4 en valor absoluto). Si además cada asistente deja un margen de dulcería de S/ 7:

- Hoy: `0,22 × (18 + 7) = S/ 5,50`. Nuevo punto de equilibrio: `x × (12,60 + 7) ≥ 5,50` → `x ≥ 28,1 %`.

La dulcería baja el umbral de 31,4 % a 28,1 %. **Por eso el sistema ofrece simulación antes de publicar y un piso de precio**: un descuento "obvio" puede reducir el ingreso. Este razonamiento es la base de RF-GER-14 (precio óptimo por elasticidad, alcance F).

### 6.4 Retorno de la inversión

```
inversión          = costo de construir el sistema (horas de personas e IA, licencias)
beneficio anual    = Σ beneficios mensuales × 12
costo anual        = costos fijos × 12 + costo variable × compras al año
retorno (ROI)      = (beneficio anual − costo anual) ÷ inversión
plazo de recupero  = inversión ÷ (beneficio mensual − costo mensual)
```

Ejemplo ilustrativo: inversión S/ 120 000; beneficios S/ 10 000 al mes más 6 preventas al año × S/ 48 000; costos fijos S/ 1 900 al mes (la comisión de la pasarela ya existía con la web antigua, así que no es un costo nuevo).

- Beneficio anual = 120 000 + 288 000 = S/ 408 000. Costo anual = S/ 22 800.
- ROI del primer año = (408 000 − 22 800) ÷ 120 000 ≈ **3,2**. Plazo de recupero ≈ 4 meses.

**Análisis de sensibilidad (obligatorio en tu informe):** el resultado depende casi por completo del supuesto de ventas recuperadas en preventas. Con la mitad (S/ 24 000 por preventa), el ROI baja a ≈ 2,0; sin preventas, a ≈ 0,8 (no se recupera en el primer año). Presenta siempre el caso pesimista junto al optimista.

## 7. Lo que debes medir tú

| Pregunta | Dónde mirar | Qué esperas (hipótesis) |
|---|---|---|
| ¿Cuánto cuesta de verdad una petición? | CPU de `api` ÷ peticiones/s en la prueba 4.1 | ≈ 3 ms |
| ¿La caché trabaja? | Cabecera de estado de caché de `proxy`; peticiones que llegan a `api` | ≥ 90 % de aciertos en lecturas públicas |
| ¿Cuánto dura la transacción de apartar? | Tramo `inventario.apartar` en las trazas | < 20 ms |
| ¿Hay esperas por bloqueo? | `pg_stat_activity` con `wait_event_type = 'Lock'` | Casi ninguna |
| ¿Cuánto tarda un evento en llegar? | El generador de carga (V01 §4.1) | p99 < 1 s |
| ¿Dónde se rompe? | Prueba de estrés | CPU de `api` |
| ¿Mi generador es el límite? | CPU de los procesos del generador | < 80 % |

Anota hipótesis y medición lado a lado en `docs/evidencias/carga/`. Una hipótesis equivocada y explicada vale más en tu defensa que un número que salió bien por casualidad.
