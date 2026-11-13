# V03 · Entorno y soporte de pruebas

> **Tipo:** especificación normativa · **Lectores:** IA verificadora (principal), IA implementadora (debe construir lo que aquí se describe)
> Todo lo que la IA verificadora necesita para probar el sistema **sin ver el código**.

## 1. Reglas para la IA verificadora

1. **Fuentes permitidas:** `docs/entrada/`, `docs/diseno/especificacion/`, `docs/diseno/verificacion/` y `docs/api/openapi.json`. No leer `servidor/`, `simulador/` ni `web/src/`.
2. **Interfaces permitidas** para interactuar con el sistema:

| Interfaz | Dirección en `prueba` | Uso |
|---|---|---|
| API pública | `https://localhost:8443/api/v1` | Lo que haría un usuario |
| API de apoyo a pruebas | `https://localhost:8443/api/prueba` | Preparar datos, mover el reloj, activar fallas (§2) |
| API del simulador | `http://localhost:9000` | Tokenizar, inspeccionar cargos, inyectar fallas (E08 §5) |
| Mailpit | `http://localhost:8025/api/v1/messages` | Leer los correos enviados |
| SQL de solo lectura | `postgresql://kuntur_lectura@localhost:5432/kuntur` | **Solo** para los invariantes de §5 |
| Docker | `docker compose kill|pause|restart <servicio>` | Pruebas de caos |
| Registros | `docker compose logs <servicio>` | Verificar RNF-SEG-08 |
| Aplicación web | `https://localhost:8443/` | Pruebas de extremo a extremo con Playwright |

3. Las pruebas viven en `pruebas/` (E04). Cada prueba cita en su nombre o en un comentario el criterio que verifica (`CA-…` de V02).
4. Una prueba que falla **no se ajusta para que pase**: se reporta con la petición, la respuesta y el criterio violado. Si la especificación es ambigua, se reporta la ambigüedad al estudiante.
5. Toda prueba deja el sistema en un estado conocido: empieza con `POST /api/prueba/reinicio` (por archivo o por grupo de pruebas) o usa datos propios creados con §2.
6. Esperar un resultado asíncrono = consultar hasta un tiempo máximo declarado (por ejemplo, "en ≤ 10 s"), nunca una pausa fija.

## 2. API de apoyo a pruebas (`/api/prueba/*`)

Existe solo con `KC_ENTORNO` = `local` o `prueba` (con `demo`, toda ruta `/api/prueba/*` responde `404`: CS-35). Exige la cabecera `X-KC-Clave-Prueba: <KC_CLAVE_PRUEBA>`.

| Método y ruta | Entrada | Efecto y respuesta |
|---|---|---|
| `POST /reinicio` | `{escenario: "base" \| "carga" \| "vacio"}` | Vacía la base, carga la semilla del escenario (§3), limpia Redis, reinicia el simulador, pone el reloj en desfase 0 y borra las fallas. `200 {escenario, generado_en}` |
| `GET /semilla` | — | Identificadores de los datos semilla por alias (§3.6) |
| `GET /reloj` | — | `{ahora, desfase_seg}` |
| `POST /reloj` | `{desfase_seg}` o `{avanzar_seg}` | Fija o incrementa el desfase del reloj de `api` y `worker`. Solo hacia adelante dentro de un mismo reinicio |
| `POST /sesiones` | `{correos: [...]}` o `{cantidad, prefijo}` | Crea las cuentas de cliente que falten y devuelve una sesión por cuenta: `{items: [{cuenta_id, correo, cookie_sesion, csrf}]}`. Hasta 25 000 por llamada |
| `POST /sesiones-personal` | `{correo}` (una cuenta de personal de la semilla) | Sesión con segundo factor ya verificado: `{cuenta_id, rol, sede_id, cookie_sesion, csrf}` |
| `GET /codigos-acceso?correo=` | — | Último código de acceso enviado a ese correo (atajo; también está en Mailpit) |
| `POST /funciones` | `{alias?, pelicula, sede_codigo, sala_numero, inicia_en_seg, formato?, idioma?, estado?, preventa?: {inicia_en_seg, ritmo_admision_por_min, max_asientos_por_compra, max_asientos_por_cuenta}}` | Crea una función que inicia en `ahora + inicia_en_seg` (acepta negativos y cualquier hora), en el `estado` indicado. Respeta RN-02 y RN-03. Devuelve `{funcion_id, preventa_id, ambito_fila, asientos: [{id, etiqueta, tipo, fila, columna}]}` |
| `POST /pases` | `{ambito, cuenta_ids: [...]}` | Otorga pase directo (para probar compra sin pasar por la fila) |
| `POST /compras-completadas` | `{cuenta_id, funcion_id, etiquetas: ["F-12"], tipos?: [...], medio?: "yape" \| "tarjeta" \| "efectivo"}` | Atajo: ejecuta el flujo real (apartar, comprar, pagar con el simulador) y devuelve la compra con sus entradas y `token_qr` |
| `POST /fallas` | `{puntos: {"despues_de_cobrar": "matar:una_vez"}}` | Activa puntos de falla (E09 §5.6) en `api` y `worker` |
| `DELETE /fallas` | — | Los desactiva |
| `POST /trabajos/{nombre}` | — | Ejecuta de inmediato un trabajo de E02 §9 y espera a que termine. `200 {duracion_ms}` |
| `GET /fila/{ambito}` | — | Estado interno de la fila: `{estado, en_espera, activos, previa, fichas, admitidos_hasta, seq}` |
| `GET /invariantes` | — | Ejecuta INV-01 a INV-18: `{ok: true}` o `{ok: false, violaciones: [{id, filas: [...]}]}` |
| `GET /cuadre-dinero` | — | Cruza los cargos y reembolsos del simulador con el sistema (§5.2): `{ok, cobros_sin_destino: [...], reembolsos_duplicados: [...]}` |
| `GET /outbox` | — | `{pendientes, con_error}` |

Notas:

- El reloj de prueba afecta **toda** la lógica de tiempo (E03 §7.4). El `simulador` usa el reloj real; por eso, tras `POST /reloj` conviene ejecutar el trabajo que corresponda con `POST /trabajos/{nombre}` en lugar de esperar.
- Los puntos de falla `matar` terminan el proceso; Docker lo reinicia (`restart: unless-stopped`). La prueba espera a `GET /salud/listo`.
- **Qué mueve el reloj de prueba y qué no** (E03 §7.4): mueve todos los plazos de negocio; **no** mueve los tiempos de red, la ventana de los avisos de la pasarela, el TOTP ni las cachés. Avanzar más de 12 h vence las sesiones de personal (pedir otra). El navegador y el lector usan la hora real del dispositivo: las pruebas del lector sin conexión **no** deben mover el reloj de prueba (usar `fn_ingreso` y `fn_m18`, cuya ventana de ingreso está abierta en tiempo real).

## 3. Datos semilla (deterministas)

### 3.1 Sedes y salas

| Sede | Código | Zona | Salas `regular` (150) | Salas `3d` (180) | Salas `prime` (60) | Total |
|---|---|---|---|---|---|---|
| Los Olivos | `LOL` | `lima` | 1 a 7 | 8 | 9 | 9 |
| San Miguel | `SMG` | `lima` | 1 a 6 | 7 | 8 | 8 |
| Surco | `SUR` | `lima` | 1 a 7 | 8 | — | 8 |
| Arequipa | `AQP` | `provincia` | 1 a 5 | 6 | — | 6 |
| Trujillo | `TRU` | `provincia` | 1 a 5 | 6 | — | 6 |
| Cusco | `CUS` | `provincia` | 1 a 4 | 5 | — | 5 |

Totales: 34 regulares, 6 con 3D, 2 Prime = 42 salas y 6 300 butacas.

### 3.2 Distribución de asientos

| Tipo de sala | Filas | Columnas por fila (los huecos son pasillos) | Segmentos | Silla de ruedas ↔ acompañante |
|---|---|---|---|---|
| `regular` (150) | A a J (10) | 1–4, 6–12, 14–17 (15 asientos; numerados 1 a 15 de izquierda a derecha) | 4 + 7 + 4 | `J-1` ↔ `J-2` y `J-15` ↔ `J-14` |
| `3d` (180) | A a L (12) | Igual que la regular | 4 + 7 + 4 | `L-1` ↔ `L-2` y `L-15` ↔ `L-14` |
| `prime` (60) | A a F (6) | 1–5, 7–11 (10 asientos; numerados 1 a 10); clase de precio `prime` | 5 + 5 | `F-1` ↔ `F-2` |

La fila A es la más cercana a la pantalla. El número de asiento (`numero`) es consecutivo; `columna` incluye los huecos (asiento 5 → columna 6 en salas regular y 3D).

### 3.3 Películas

| Alias | Título | Clasificación | Duración (min) | Popularidad |
|---|---|---|---|---|
| `andes` | Los Andes en llamas | `M14` | 124 | 0,70 |
| `kuntur` | El vuelo del Kuntur | `APT` | 98 | 0,55 |
| `noche` | Noche en Barranco | `M18` | 110 | 0,45 |
| `quipu` | El último quipu | `APT` | 132 | 0,60 |
| `selva` | Selva adentro | `M14` | 105 | 0,40 |
| `robotito` | Robotito y la luna | `APT` | 88 | 0,65 |
| `casona` | La casona | `M18` | 95 | 0,35 |
| `titicaca` | Guardianes del Titicaca | `M14` | 140 | 0,95 (estreno con preventa) |

### 3.4 Precios (versión 1, `aprobada`, vigente)

| Zona | Formato / clase | Base | Piso | Techo |
|---|---|---|---|---|
| Lima | 2D regular | 18,00 | 9,00 | 27,00 |
| Lima | 3D regular | 22,00 | 11,00 | 33,00 |
| Lima | 2D prime | 35,00 | 17,50 | 52,50 |
| Provincia | 2D regular | 15,00 | 7,50 | 22,50 |
| Provincia | 3D regular | 19,00 | 9,50 | 28,50 |

Tope de descuento: 50 %. Tipos de entrada: `adulto` 0 %, `nino` 30 %, `adulto_mayor` 30 %, `discapacidad` 30 % (los tres últimos exigen documento).

Reglas de la versión 1:

| Nombre | Ajuste | Condiciones |
|---|---|---|
| Lunes a miércoles | −30 % | `dias_semana: [1, 2, 3]` |
| Sábado noche | +15 % | `dias_semana: [6]`, `hora_desde: "18:00"` |
| Alta ocupación | +10 % | `ocupacion_actual_min: 0.80` |
| Baja demanda esperada | −15 % | `ocupacion_esperada_max: 0.30` |

Precios esperados sin pronóstico y con ocupación menor a 80 % (para verificar cálculos; "jueves" = día D a las 17:00):

| Caso | Adulto | Niño |
|---|---|---|
| Lima, 2D regular, jueves | 18,00 | 12,50 (12,60 redondeado) |
| Lima, 2D regular, lunes | 12,50 (12,60) | 9,00 (8,75 redondeado hacia arriba) |
| Lima, 3D regular, jueves | 22,00 | 15,50 (15,40) |
| Lima, 2D prime, jueves | 35,00 | 24,50 |
| Lima, 2D regular, sábado 20:00 | 20,50 (20,70) | 14,50 (14,35) |
| Lima, 2D regular, sábado 20:00, ocupación 85 % | 23,00 (22,77) | 16,00 (16,10) |
| Cusco, 2D regular, jueves | 15,00 | 10,50 |
| Cusco, 3D regular, lunes | 13,50 (13,30) | 9,50 (9,45) |

### 3.5 Cuentas

| Tipo | Correo | Rol / sede |
|---|---|---|
| Cliente | `cliente1@prueba.kuntur` … `cliente5@prueba.kuntur` | — |
| Personal | `cajero.lol@prueba.kuntur`, `cajero.cus@prueba.kuntur` | `cajero` en LOL / CUS |
| Personal | `ingreso.lol@prueba.kuntur`, `ingreso2.lol@prueba.kuntur` | `personal_ingreso` en LOL |
| Personal | `supervisor.lol@prueba.kuntur`, `supervisor.cus@prueba.kuntur` | `supervisor_sede` |
| Personal | `operaciones.lol@prueba.kuntur`, `operaciones.cus@prueba.kuntur` | `operaciones` |
| Personal | `gerente1@prueba.kuntur`, `gerente2@prueba.kuntur` | `gerencia_comercial` |
| Personal | `finanzas@prueba.kuntur` | `finanzas` |
| Personal | `admin@prueba.kuntur` | `admin_ti` |

Personal: contraseña `Kuntur-Prueba-2026!`, `debe_cambiar_contrasena = false`, secreto TOTP `JBSWY3DPEHPK3PXP` (solo en la semilla de `local` y `prueba`). Las pruebas del flujo real de ingreso calculan el código TOTP con ese secreto; las demás usan `POST /sesiones-personal`.

### 3.6 Escenario `base`

- Cartelera: desde hoy hasta el final de la semana de cine siguiente; 5 funciones por sala y día a las 11:00, 14:00, 17:00, 20:00 y 23:00 (hora de Lima); películas repartidas de forma determinista; `titicaca` solo en funciones de la semana siguiente con preventa.
- Historial sintético de 104 semanas y una corrida de pronóstico ya calculada.
- Funciones con alias para pruebas (creadas respecto del momento del reinicio; todas en `LOL` salvo indicación):

| Alias | Sala | Inicia | Estado | Para probar |
|---|---|---|---|---|
| `fn_normal` | 1 (regular) | Día D, 17:00 | `en_venta` | Compra estándar |
| `fn_segunda` | 2 (regular) | Día D, 17:00, misma película que `fn_normal` (`andes`) | `en_venta` | Segundo apartado en otra función; cambio de función |
| `fn_3d` | 8 (3D) | Día D, 17:00 | `en_venta` | Precio 3D |
| `fn_prime` | 9 (Prime) | Día D, 17:00 | `en_venta` | Precio Prime |
| `fn_lunes` | 3 | El próximo lunes, 17:00 | `en_venta` | Regla de día |
| `fn_sabado_noche` | 3 | El próximo sábado, 20:00 | `en_venta` | Regla de recargo |
| `fn_cusco` | CUS 1 | Día D, 17:00 | `en_venta` | Precios de provincia; alcance por sede |
| `fn_pronto` | 4 | En 90 min | `en_venta` | Fuera del plazo de reembolso; reventa |
| `fn_ingreso` | 5 | En 10 min, película `kuntur` (`APT`) | `en_venta` | Ventana de ingreso abierta |
| `fn_m18` | 6 | En 10 min, película `noche` (`M18`) | `en_venta` | Verificación de edad |
| `fn_empezada` | 7 | Hace 10 min | `en_curso` | Taquilla aún vende; web no |
| `fn_tardia` | CUS 2 | Hace 30 min | `en_curso` | Taquilla ya no vende |
| `fn_programada` | 1 | En 9 días | `programada` | Aún no se vende |
| `fn_preventa_futura` | 2, película `titicaca` | En 9 días; preventa abre en 1 h | `programada` | Sala previa de la fila |
| `fn_preventa` | 3, película `titicaca` | En 9 días; preventa abierta, ritmo 60/min, máx. 6 por cuenta | `en_preventa` | Fila, pase, límites |

**Día D** = el primer jueves o viernes que esté a 2 días o más del reinicio: a las 17:00 de esos días no aplica ninguna regla de la versión 1, así que el precio adulto es el precio base. Las funciones con alias **no tienen pronóstico** (la regla "Baja demanda esperada" no les aplica). Para verificar precios exactos usar solo `fn_normal`, `fn_3d`, `fn_prime`, `fn_cusco`, `fn_lunes` y `fn_sabado_noche`; en las demás el día de la semana depende de cuándo se ejecute la prueba.

`GET /api/prueba/semilla` devuelve `{sedes, salas, peliculas, funciones, cuentas, version_precios_id}` con el identificador de cada alias.

### 3.7 Escenario `carga`

- Sedes `LOL` y `SMG` completas; 160 funciones `en_venta` de salas regulares (24 000 asientos) en los próximos 7 días, ámbito `general`.
- Una preventa de `titicaca` con 130 funciones (≈ 19 500 asientos), ritmo 500/min, cupo 2 000, programada para abrir 2 min después del reinicio.
- 25 000 cuentas de cliente `carga00001@prueba.kuntur` … (las sesiones se piden con `POST /sesiones`).

### 3.8 Escenario `vacio`

Solo sedes, salas, asientos, tipos de entrada, parámetros, versión de precios y cuentas de personal. Sin películas ni funciones.

## 4. Recetas

| Necesidad | Cómo |
|---|---|
| Comprar como cliente | `POST /sesiones` → `POST /filas/general/turnos` → `GET …/mapa` → `POST /apartados` → `POST /compras` → `POST <simulador>/pasarela/v1/tokens` → `POST /compras/{id}/pagos` |
| Tener una compra hecha sin repetir el flujo | `POST /api/prueba/compras-completadas` |
| Probar el vencimiento del apartado | Apartar → `POST /reloj {avanzar_seg: 481}` → `POST /trabajos/expirar_apartados` → el mapa muestra `libre` |
| Probar "el servidor cae después de cobrar" | `POST /fallas {puntos: {"despues_de_cobrar": "matar:una_vez"}}` → pagar (la petición falla) → esperar `GET /salud/listo` → consultar `GET /compras/{id}` hasta `completada` o `reembolsada` (≤ 5 min; se acelera con `POST /trabajos/conciliar_pagos`) |
| Probar la pasarela caída | `POST <simulador>/control/fallas {alcance: "pasarela", modo: "caida"}` → 5 pagos fallidos abren el cortacircuitos → el sexto responde `503 PASARELA_NO_DISPONIBLE` sin llamar a la pasarela |
| Probar un aviso falso | Enviar `POST /api/v1/webhooks/pasarela/simulada` con una firma calculada con otro secreto → `401` y la compra no cambia |
| Probar un QR falsificado | Generar un par Ed25519 propio, firmar una carga válida con `kid` existente → `FIRMA_INVALIDA` |
| Validar sin conexión | Con Playwright: abrir `/puerta`, descargar el manifiesto, `context.setOffline(true)`, mostrar el QR a la cámara simulada (o inyectar el texto leído), verificar el resultado y la cola de pendientes; `setOffline(false)` y verificar la sincronización |
| Dos lectores sin conexión | Dos contextos de navegador con distinto `dispositivo`; o, a nivel de API, dos `POST /ingreso/sincronizaciones` con la misma entrada y distinto `dispositivo_id` |
| Probar permisos | Para cada ruta de `openapi.json` y cada rol de §3.5: la respuesta es la esperada según E10 §4 (permitido, `SIN_PERMISO` o `NO_ENCONTRADO`) |
| Leer un correo | `GET http://localhost:8025/api/v1/messages` y filtrar por destinatario |
| Verificar que los registros no tienen datos personales | Ejecutar un flujo con un correo, nombre, DNI y teléfono reconocibles; `docker compose logs` no debe contener ninguno de esos valores, ni cookies, ni tokens |

## 5. Invariantes

### 5.1 Consultas (cada una debe devolver **cero filas**)

`:ahora` = el valor de `GET /api/prueba/reloj`. Viven en `pruebas/invariantes/` y las ejecuta `make invariantes` y `GET /api/prueba/invariantes`.

```sql
-- INV-01: a lo sumo una entrada viva por asiento y función
SELECT funcion_id, asiento_id, count(*) FROM entrada
WHERE estado IN ('vigente','en_reventa','usada') GROUP BY 1, 2 HAVING count(*) > 1;

-- INV-02: asiento vendido <=> entrada viva de ese mismo asiento y función
SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
LEFT JOIN entrada e ON e.id = af.entrada_id
WHERE af.estado = 'vendido'
  AND (e.id IS NULL OR e.estado NOT IN ('vigente','en_reventa','usada')
       OR e.funcion_id <> af.funcion_id OR e.asiento_id <> af.asiento_id)
UNION ALL
SELECT e.funcion_id, e.asiento_id FROM entrada e
JOIN funcion f ON f.id = e.funcion_id
JOIN asiento_funcion af ON af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id
WHERE e.estado IN ('vigente','en_reventa') AND f.estado <> 'cancelada'
  AND (af.estado <> 'vendido' OR af.entrada_id <> e.id);

-- INV-03: asiento apartado <=> apartado activo de esa función
SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
LEFT JOIN apartado a ON a.id = af.apartado_id
WHERE af.estado = 'apartado' AND (a.id IS NULL OR a.estado <> 'activo' OR a.funcion_id <> af.funcion_id)
UNION ALL
SELECT a.funcion_id, NULL FROM apartado a
WHERE a.estado = 'activo' AND NOT EXISTS (SELECT 1 FROM asiento_funcion af WHERE af.apartado_id = a.id);

-- INV-04: a lo sumo un intento aprobado por compra
SELECT compra_id FROM intento_pago WHERE estado = 'aprobado' GROUP BY 1 HAVING count(*) > 1;

-- INV-05: ningún cobro aprobado hace más de 5 min sin entrada ni reembolso en marcha
SELECT i.id FROM intento_pago i JOIN compra c ON c.id = i.compra_id
WHERE i.estado = 'aprobado' AND i.resuelto_en < :ahora - interval '5 minutes'
  AND c.estado NOT IN ('completada','reembolsando','reembolsada');

-- INV-06: compra completada => entradas = ítems y total = suma de precios
SELECT c.id FROM compra c
WHERE c.estado = 'completada' AND c.origen = 'venta'
  AND ((SELECT count(*) FROM compra_item ci WHERE ci.compra_id = c.id)
         <> (SELECT count(*) FROM entrada e WHERE e.compra_id = c.id AND e.entrada_origen_id IS NULL)
    OR c.total_centimos <> (SELECT sum(ci.precio_centimos) FROM compra_item ci WHERE ci.compra_id = c.id));

-- INV-07: los reembolsos de un intento no superan su monto
SELECT i.id FROM intento_pago i JOIN reembolso r ON r.intento_pago_id = i.id
GROUP BY i.id, i.monto_centimos HAVING sum(r.monto_centimos) > i.monto_centimos;

-- INV-08: compra reembolsada => tiene reembolso completado y ninguna entrada utilizable
SELECT c.id FROM compra c
WHERE c.estado = 'reembolsada'
  AND (NOT EXISTS (SELECT 1 FROM reembolso r WHERE r.compra_id = c.id AND r.estado = 'completado')
    OR EXISTS (SELECT 1 FROM entrada e WHERE e.compra_id = c.id AND e.estado IN ('vigente','en_reventa')));

-- INV-09: ninguna compra atascada en un estado de paso
SELECT c.id, c.estado FROM compra c
WHERE c.estado IN ('iniciada','cobrada','reembolsando')
  AND COALESCE(c.cobrada_en, c.creado_en) < :ahora - interval '15 minutes'
  AND NOT EXISTS (SELECT 1 FROM reembolso r WHERE r.compra_id = c.id
                  AND r.estado IN ('pendiente_en_taquilla','requiere_revision'));

-- INV-10: precios válidos
SELECT id FROM compra_item WHERE precio_centimos <= 0 OR precio_centimos % 50 <> 0;

-- INV-11: un apartado activo por función y cuenta
SELECT funcion_id, cuenta_id FROM apartado
WHERE estado = 'activo' AND canal = 'web' GROUP BY 1, 2 HAVING count(*) > 1;

-- INV-12: funciones de una sala no se cruzan
SELECT a.id, b.id FROM funcion a JOIN funcion b
  ON a.sala_id = b.sala_id AND a.id < b.id
 AND tstzrange(a.inicia_en, a.ocupa_sala_hasta) && tstzrange(b.inicia_en, b.ocupa_sala_hasta)
WHERE a.estado <> 'cancelada' AND b.estado <> 'cancelada';

-- INV-13: oferta publicada <=> entrada en reventa
SELECT o.id FROM oferta_reventa o JOIN entrada e ON e.id = o.entrada_id
WHERE o.estado = 'publicada' AND e.estado <> 'en_reventa'
UNION ALL
SELECT e.id FROM entrada e
WHERE e.estado = 'en_reventa'
  AND NOT EXISTS (SELECT 1 FROM oferta_reventa o WHERE o.entrada_id = e.id AND o.estado = 'publicada');

-- INV-14: cortesías dentro del cupo de cada función
SELECT ca.funcion_id FROM cortesia_asiento ca
JOIN cortesia c ON c.id = ca.cortesia_id JOIN funcion f ON f.id = ca.funcion_id
WHERE c.estado IN ('emitida','pendiente_aprobacion')
GROUP BY ca.funcion_id, f.capacidad
HAVING count(*) > floor(f.capacidad *
       (SELECT (valor #>> '{}')::numeric FROM parametro WHERE clave = 'cortesia_cupo_pct') / 100);

-- INV-15: nadie aprobó su propia solicitud
SELECT id FROM solicitud_aprobacion
WHERE estado = 'aprobada' AND (aprobador_id IS NULL OR aprobador_id = solicitante_id);

-- INV-16: aforo coherente
SELECT funcion_id FROM aforo_funcion
WHERE dentro < 0 OR dentro <> GREATEST(ingresos + reingresos - salidas, 0);

-- INV-18: entrada usada => tiene un ingreso aceptado
SELECT e.id FROM entrada e
WHERE e.estado = 'usada'
  AND NOT EXISTS (SELECT 1 FROM validacion v WHERE v.entrada_id = e.id
                  AND v.tipo = 'ingreso' AND v.resultado = 'aceptada');
```

INV-17 (auditoría íntegra) se verifica con `GET /api/v1/admin/auditoria/verificacion` → `integra: true`.

### 5.2 Cuadre de dinero (RNF-FIA-02)

Además de los invariantes, tras cada prueba de fallas se compara el simulador con el sistema. Debe cumplirse, para **cada** cargo `aprobado` de `GET <simulador>/control/cargos`:

1. Existe un `intento_pago` cuyo `id` es la `clave_idempotencia` del cargo, **o** existe una `diferencia_conciliacion` de tipo `pago_sin_compra` para ese cargo con su reembolso `pago_sin_compra` (que, una vez completado, devuelve el monto total del cargo).
2. Su compra está `completada` con todas sus entradas emitidas, **o** la suma de reembolsos del simulador para ese cargo es igual al monto del cargo (compra `reembolsada`), **o** la compra está `completada` y los reembolsos parciales corresponden a entradas anuladas o a pagos a vendedores de reventa.
3. Ninguna `clave_idempotencia` aparece en más de un cargo, y ningún reembolso del sistema aparece dos veces en el simulador.

`GET /api/prueba/cuadre-dinero` hace esta comparación y devuelve las discrepancias.

## 6. Tiempos máximos de espera en las pruebas

| Hecho | Tiempo máximo |
|---|---|
| Un cambio de asiento visible en otro cliente (SSE) | 2 s |
| Liberación de un apartado vencido (sin forzar el trabajo) | 10 s |
| Compra `completada` tras pago aprobado sin fallas | 2 s |
| Compra en estado final tras una falla posterior al cobro | 5 min (forzando `conciliar_pagos`: 10 s) |
| Reembolso `completado` con la pasarela sana | 60 s |
| Comprobante `emitido` | 30 s |
| Correo recibido en Mailpit | 30 s |
| Aviso de agotado a quienes esperan | 10 s |
| Cambio de ritmo de la fila efectivo | 2 s |
| Decisión de una validación en puerta | 1 s |
| `GET /salud/listo` tras matar un proceso | 30 s |
