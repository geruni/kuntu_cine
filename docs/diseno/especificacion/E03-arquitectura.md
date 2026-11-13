# E03 · Arquitectura del software

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, estudiante
> **El porqué** de cada decisión está en [A02](../aprendizaje/A02-decisiones-adr.md). Aquí solo está **lo que se construye**.

## 1. Estilo

**Monolito modular** con **puertos y adaptadores** para los sistemas externos (ADR-01).

- Un solo código de servidor (`servidor/`), dividido en 24 módulos con fronteras verificadas automáticamente.
- Se despliega como dos tipos de proceso que comparten ese código: `api` (atiende HTTP y eventos en vivo; 2 réplicas) y `worker` (trabajos de fondo; 1 instancia).
- Una base de datos PostgreSQL es la **única fuente de verdad** de asientos, compras, pagos y entradas. Redis guarda solo estado que se puede reconstruir o perder (fila, cachés, límites, mensajería de eventos en vivo).
- Los sistemas externos (pasarela, comprobantes, correo) se usan a través de un puerto; cambiar de proveedor es escribir otro adaptador (RNF-COM-02).

## 2. Tecnología (decisiones cerradas)

| Capa | Elección | ADR |
|---|---|---|
| Lenguaje del servidor | Python 3.13 | ADR-02 |
| Marco web | FastAPI + Uvicorn (`uvloop`, `httptools`), todo asíncrono | ADR-02 |
| Acceso a datos | SQLAlchemy 2 (modo asíncrono) + `asyncpg`; migraciones con Alembic. Las consultas críticas se escriben en SQL explícito | ADR-03 |
| Validación y contratos | Pydantic 2; OpenAPI generado por FastAPI | — |
| Base de datos | PostgreSQL 17 con extensiones `pg_trgm`, `unaccent`, `btree_gist`, `citext` | ADR-03 |
| Estado efímero | Redis 7 (scripts Lua para la fila y los límites) | ADR-06 |
| Tiempo real | Server-Sent Events (SSE) sobre HTTP, con Redis Pub/Sub entre procesos | ADR-07 |
| Trabajos de fondo | Proceso `worker` propio (bucles `asyncio`) + bandeja de salida transaccional en PostgreSQL. Sin Celery ni cola externa | ADR-05 |
| Cliente HTTP | `httpx` (asíncrono) con tiempos límite, reintentos y cortacircuitos propios | ADR-09 |
| Criptografía | `cryptography` (Ed25519, AES-256-GCM, HMAC-SHA-256), `argon2-cffi`, `pyotp`, `webauthn` | ADR-10, 11, 12 |
| Aplicación web | React + TypeScript + Vite, PWA con `vite-plugin-pwa` (Workbox), TanStack Query, React Router, Tailwind CSS, componentes accesibles de Radix UI | ADR-13 |
| Web: utilidades | `zod`, `idb` (IndexedDB), `qrcode` (dibujar QR), `qr-scanner` (leer QR), `@noble/ed25519` (verificar firma sin conexión), `@simplewebauthn/browser` | ADR-10, 13 |
| Pronóstico | `pandas`, `scikit-learn` (solo en la imagen del `worker`) | ADR-14 |
| Proxy | Nginx (TLS, micro-caché, límite por origen, archivos estáticos) | ADR-08 |
| Observabilidad | OpenTelemetry (trazas y métricas), `structlog` (registros JSON) | ADR-16 |
| Pruebas | `pytest`, `pytest-asyncio`, `hypothesis`, `testcontainers`, `mutmut`; Vitest; Playwright + `axe-core`; generador de carga propio (`aiohttp`) y k6 | ADR-17 |
| Calidad estática | `ruff`, `mypy`, `import-linter`; ESLint, `tsc` | — |
| Gestores de paquetes | `uv` (Python), `pnpm` (web) | — |

Versiones: usar la última versión estable de cada librería al crear el repositorio y **fijarla** con los archivos de bloqueo (`uv.lock`, `pnpm-lock.yaml`).

## 3. Contexto del sistema

```plantuml
@startuml contexto
left to right direction
skinparam componentStyle rectangle
actor Cliente
actor Cajero
actor "Personal de ingreso" as Puerta
actor "Supervisor de sede" as Sup
actor "Operaciones" as Ope
actor "Gerencia comercial" as Ger
actor "Finanzas" as Fin
actor "Admin TI" as Adm

rectangle "Plataforma Kuntur Cines" as KC {
  component "Aplicación web (PWA)" as Web
  component "Servidor (api + worker)" as Srv
  database "PostgreSQL" as PG
  database "Redis" as RD
}
component "Pasarela de pagos\n(simulador o Mercado Pago)" as Pas
component "Proveedor de comprobantes\n(simulador)" as Comp
component "Servicio de correo" as Mail
component "Observabilidad\n(Grafana)" as Obs

Cliente --> Web
Cajero --> Web
Puerta --> Web
Sup --> Web
Ope --> Web
Ger --> Web
Fin --> Web
Adm --> Web
Web --> Srv : HTTPS (REST + SSE)
Web ..> Pas : tokeniza tarjeta o Yape\n(los datos de tarjeta no pasan por Kuntur)
Srv --> PG
Srv --> RD
Srv --> Pas : cobros, reembolsos, consultas
Pas --> Srv : avisos firmados (webhooks)
Srv --> Comp : emite comprobantes
Srv --> Mail : envía correos
Srv --> Obs : trazas, métricas, registros
@enduml
```

## 4. Componentes y niveles de dependencia

Regla: **un módulo solo puede llamar a la fachada (`fachada.py`) de módulos de un nivel inferior al suyo.** Hacia arriba o hacia los lados se comunica con eventos de dominio (bandeja de salida) o con funciones registradas al arrancar (§7.3). `import-linter` lo verifica en la integración continua.

| Nivel | Módulos |
|---|---|
| N0 | `plataforma` |
| N1 | `parametros`, `auditoria`, `cuentas` |
| N2 | `catalogo`, `notificaciones`, `antifraude`, `aprobaciones` |
| N3 | `pronostico`, `precios` |
| N4 | `inventario`, `comprobantes`, `caja` |
| N5 | `fila`, `entradas`, `pagos` |
| N6 | `compras`, `ingreso`, `cortesias` |
| N7 | `reventa`, `cartelera`, `reclamos`, `reportes` |
| N8 | `soporte_pruebas` |

```plantuml
@startuml componentes
skinparam componentStyle rectangle
package "N7" {
  [reventa]
  [cartelera]
  [reclamos]
  [reportes]
}
package "N6" {
  [compras]
  [ingreso]
  [cortesias]
}
package "N5" {
  [fila]
  [entradas]
  [pagos]
}
package "N4" {
  [inventario]
  [comprobantes]
  [caja]
}
package "N3" {
  [precios]
  [pronostico]
}
package "N2" {
  [catalogo]
  [notificaciones]
  [antifraude]
  [aprobaciones]
}
package "N1" {
  [cuentas]
  [parametros]
  [auditoria]
}
package "N0" {
  [plataforma]
}
interface PasarelaPagos
interface ProveedorComprobantes
interface ServicioCorreo

[cartelera] --> [catalogo]
[cartelera] --> [precios]
[cartelera] --> [inventario]
[cartelera] --> [fila]
[reventa] --> [compras]
[reventa] --> [entradas]
[compras] --> [inventario]
[compras] --> [pagos]
[compras] --> [entradas]
[compras] --> [fila]
[compras] --> [caja]
[compras] --> [antifraude]
[ingreso] --> [entradas]
[cortesias] --> [inventario]
[cortesias] --> [entradas]
[cortesias] --> [aprobaciones]
[fila] --> [inventario]
[inventario] --> [precios]
[inventario] --> [catalogo]
[precios] --> [catalogo]
[precios] --> [pronostico]
[precios] --> [aprobaciones]
[pagos] ..> PasarelaPagos
[comprobantes] ..> ProveedorComprobantes
[notificaciones] ..> ServicioCorreo
note bottom of [plataforma]
  Todos los módulos usan plataforma,
  parametros, auditoria y cuentas
  (flechas omitidas).
end note
@enduml
```

## 5. Responsabilidades e interfaces de cada módulo

La "fachada" es la lista de funciones públicas (`<modulo>/fachada.py`). Los demás módulos **no** importan nada más de un módulo ajeno. Todas las funciones de fachada reciben la sesión de base de datos de la petición en curso (misma transacción), salvo que se indique.

| Módulo | Fachada (funciones principales) | Publica eventos | Se suscribe a |
|---|---|---|---|
| `plataforma` | `Reloj.ahora()`, `bd.transaccion()`, `outbox.publicar(evento)`, `vivo.publicar(canal, tipo, datos)`, `cripto.cifrar/descifrar`, `cripto.indice_ciego`, `fallas.punto(nombre)`, `errores.ErrorDeNegocio(codigo)` | — | — |
| `parametros` | `obtener(clave)`, `establecer(clave, valor, actor)` | — | — |
| `auditoria` | `registrar(actor, accion, entidad, entidad_id, datos)`, `verificar_cadena()` | — | — |
| `cuentas` | `obtener_cuenta(id)`, `usuario_actual(peticion)`, `exigir_permiso(usuario, permiso, sede_id)`, `correo_de(cuenta_id)` | `cuenta.eliminada` | — |
| `catalogo` | `obtener_funcion(id)`, `obtener_sala(id)`, `asientos_de_sala(sala_id)`, `funciones_de_pelicula(...)`, `cancelar_funcion(id, motivo, actor)` | `funcion.cancelada` | — |
| `notificaciones` | `notificar(cuenta_id, tipo, datos, canales)`, `enviar_correo(destino, plantilla, datos, clave_idempotencia)` (encola en `correo_saliente`; no envía) | — | Casi todos los eventos (tabla de E08 §2) |
| `antifraude` | `verificar_limite(alcance, sujeto)`, `registrar_fallo(tipo, sujeto)`, `esta_bloqueado(tipo, sujeto)`, `evaluar_compra(compra)` | `antifraude.alerta_creada` | `compra.completada`, `compra.fallida` |
| `aprobaciones` | `solicitar(tipo, referencia_id, solicitante, resumen)`, `registrar_resolutor(tipo, fn)` | `aprobacion.solicitada`, `aprobacion.resuelta` | — |
| `pronostico` | `ocupacion_esperada(funcion_id)`, `ejecutar_corrida(semana)` | — | — |
| `precios` | `calcular_precios(funcion, clase_precio, ocupacion_actual, ahora)` → tabla por tipo de entrada; `version_vigente(ahora)`, `tipos_entrada()` | — | — |
| `inventario` | `mapa(funcion_id)`, `apartar(funcion_id, asiento_ids, titular, canal)`, `liberar_apartado(id, motivo)`, `marcar_vendidos(apartado_id, {asiento: entrada})`, `liberar_asientos_vendidos(funcion_id, asiento_ids)`, `bloquear/desbloquear(...)`, `ocupacion(funcion_id)`, `disponibilidad(funcion_ids)`, `sugerir(funcion_id, cantidad, preferencia, presupuesto)`, `reasignar_entrada(funcion_id, asiento_id, entrada_nueva)` | `apartado.creado`, `apartado.liberado` | — |
| `comprobantes` | `solicitar_comprobante(compra)`, `solicitar_nota_credito(reembolso)`, `comprobantes_de(compra_id)` | `comprobante.emitido` | `compra.completada`, `reembolso.completado` |
| `caja` | `turno_abierto(cajero_id)`, `registrar_movimiento(turno_id, tipo, medio, monto, referencia)` | `caja.diferencia_registrada` | — |
| `fila` | `ambito_de(funcion)`, `verificar_pase(ambito, cuenta_id)`, `extender_cupo(ambito, cuenta_id, hasta)`, `liberar_cupo(ambito, cuenta_id)`, `limites_de_preventa(funcion)` | `preventa.agotada` | — |
| `entradas` | `emitir(compra_o_cortesia, items)`, `anular(entrada_ids, motivo)`, `regularizar(entrada_id)`, `marcar_en_reventa/retirar_de_reventa(entrada_id)`, `token_qr(entrada)`, `entradas_de_cuenta(cuenta_id)`, `entradas_de_funcion(funcion_id)` | `entrada.emitida`, `entrada.anulada` | `funcion.cancelada` |
| `pagos` | `cobrar(compra_ref, monto, medio, token, clave_idempotencia)`, `registrar_efectivo(...)`, `solicitar_reembolso(intento_pago_id, monto, motivo, entradas, clave)`, `registrar_pago_sin_compra(cargo)`, `registrar_receptor(fn)` | `reembolso.solicitado`, `reembolso.completado`, `conciliacion.diferencia_detectada` | — |
| `compras` | `crear_compra(...)`, `procesar_resultado_pago(intento)`, `cancelar_compra(id, actor)`, `registrar_finalizador(origen, fn)`, `compras_de_funcion(funcion_id)` | `compra.cobrada`, `compra.completada`, `compra.fallida`, `compra.expirada`, `compra.reembolsando`, `compra.reembolsada` | `funcion.cancelada`, `reembolso.completado`, `apartado.liberado` |
| `ingreso` | (solo HTTP) | `aforo.umbral_alcanzado` | — |
| `cortesias` | (solo HTTP) | — | — |
| `reventa` | (solo HTTP) | `oferta.publicada`, `oferta.vendida`, `oferta.retirada`, `oferta.expirada` | `funcion.cancelada` |
| `cartelera` | (solo HTTP, lectura) | — | — |
| `reclamos` | (solo HTTP) | `reclamo.registrado` | — |
| `reportes` | (solo HTTP, lectura) | — | — |
| `soporte_pruebas` | (solo HTTP; solo `local` y `prueba`) | — | — |

## 6. Puertos hacia sistemas externos

Definidos como `typing.Protocol` en el módulo dueño; el adaptador se elige por variable de entorno en `principal.py`.

```python
# pagos/puertos.py
class PasarelaPagos(Protocol):
    nombre: str  # 'simulada' | 'mercadopago'
    async def crear_cargo(self, *, clave_idempotencia: str, monto_centimos: int,
                          medio: str, token: str, referencia: str) -> ResultadoCargo: ...
    async def consultar_cargo(self, *, clave_idempotencia: str) -> ResultadoCargo | None: ...
    async def listar_cargos(self, *, desde: datetime, hasta: datetime) -> list[ResultadoCargo]: ...
    async def crear_reembolso(self, *, clave_idempotencia: str, referencia_pasarela: str,
                              monto_centimos: int) -> ResultadoReembolso: ...
    async def consultar_reembolso(self, *, clave_idempotencia: str) -> ResultadoReembolso | None: ...
    def verificar_aviso(self, *, cabeceras: Mapping[str, str], cuerpo: bytes) -> AvisoPasarela: ...
    #   lanza FirmaInvalida si la firma o la marca de tiempo no son válidas

@dataclass(frozen=True)
class ResultadoCargo:
    estado: Literal['aprobado', 'rechazado', 'pendiente']
    referencia_pasarela: str | None
    clave_idempotencia: str
    monto_centimos: int
    motivo: str | None          # p. ej. 'fondos_insuficientes'
    reintentable: bool

# comprobantes/puertos.py
class ProveedorComprobantes(Protocol):
    async def emitir(self, documento: DocumentoFiscal) -> ResultadoEmision: ...
    async def consultar(self, serie: str, numero: int) -> ResultadoEmision | None: ...

# notificaciones/puertos.py
class ServicioCorreo(Protocol):
    async def enviar(self, *, destino: str, asunto: str, html: str, texto: str,
                     adjuntos: list[Adjunto], clave_idempotencia: str) -> None: ...
```

Reglas para todo adaptador:

1. Ninguna excepción de la librería del proveedor sale del adaptador: se traduce a `ErrorDeProveedor(reintentable: bool)`.
2. Tiempos límite explícitos: conexión 3 s, respuesta 10 s (pasarela y comprobantes), 15 s (correo).
3. Toda operación que cambia algo lleva `clave_idempotencia`.
4. El adaptador no escribe en la base de datos.

## 7. Mecanismos transversales (en `plataforma`)

### 7.1 Transacciones

- Una petición HTTP que modifica datos usa **una transacción** de PostgreSQL (nivel `READ COMMITTED`), abierta por una dependencia de FastAPI y confirmada al terminar el manejador. Las excepciones la revierten.
- **Nunca se llama a un sistema externo dentro de una transacción abierta.** El patrón del cobro es: transacción 1 (registrar la intención) → llamada externa → transacción 2 (registrar el resultado). Ver E09 §5.
- Los bloqueos de fila se toman siempre en el mismo orden: `compra` → `apartado` → `asiento_funcion` (por `asiento_id` ascendente) → `entrada`.

### 7.2 Bandeja de salida (outbox)

- `outbox.publicar(evento)` inserta en `outbox_evento` **dentro de la transacción del cambio de estado**. Si la transacción se revierte, el evento no existe.
- El trabajo `despachar_outbox` lee con `FOR UPDATE SKIP LOCKED` en lotes de 100, procesa hasta 10 eventos en paralelo (cada uno en su propia transacción y conexión), llama a todos los suscriptores del tipo de evento y marca `procesado_en`. **Si el lote vino lleno, lee el siguiente sin esperar;** solo duerme 1 s cuando no quedan pendientes. Si un suscriptor falla, el evento se reintenta con espera exponencial (2, 4, 8… s, máximo 5 min; tras 10 intentos queda con `ultimo_error` y se alerta).
- **Capacidad necesaria:** a 500 compras/min se generan ≈ 55 eventos/s (por compra: `apartado.creado`, `compra.cobrada`, `compra.completada`, una `entrada.emitida` por entrada y `comprobante.emitido`). Por eso el despacho no puede ser "un lote de 50 por segundo".
- **Ningún suscriptor llama a un sistema externo** (pasarela, proveedor de comprobantes, correo). Deja el trabajo pendiente en su tabla (`comprobante` o `correo_saliente` con estado `pendiente`) y lo envían los trabajos `emitir_comprobantes` y `enviar_correos` (E02 §9). Así, un proveedor lento no frena la entrega de los demás eventos.
- Entrega **al menos una vez**: todo suscriptor debe ser **idempotente** (usa `evento.id` o la clave natural como clave de idempotencia).

### 7.3 Inversión de dependencias dentro del monolito

Tres registros que se llenan en `principal.py` al arrancar, para que un módulo inferior avise a uno superior sin importarlo:

| Registro | Quién registra | Para qué |
|---|---|---|
| `pagos.registrar_receptor(fn)` | `compras` | `pagos` llama `fn(intento_pago)` al conocer el resultado de un cobro (respuesta, aviso o conciliación) |
| `compras.registrar_finalizador(origen, fn)` | `reventa` (origen `reventa`) | Paso de emisión específico del origen de la compra |
| `aprobaciones.registrar_resolutor(tipo, fn)` | `precios` (`cambio_precio`), `cortesias` (`cortesia_masiva`) | Efecto de aprobar o rechazar, en la misma transacción |

### 7.4 Reloj

Toda la lógica de tiempo usa `Reloj.ahora()` y pasa el valor a SQL como parámetro `:ahora`. **Está prohibido usar `now()` o `CURRENT_TIMESTAMP` de SQL en lógica de negocio.** En `local` y `prueba`, el reloj suma el desfase guardado en `kc:prueba:reloj_desfase_seg` (lo leen `api` y `worker`), lo que permite probar vencimientos sin esperar.

| Usa `Reloj` (tiempo de negocio, controlable en pruebas) | Usa el reloj real del sistema |
|---|---|
| Vencimiento de apartados, pases, códigos de acceso y sesiones; ventanas de venta, ingreso, reembolso y reventa; estados que avanzan por tiempo; vigencia de precios; bloqueos; cubeta de fichas y cupo de la fila; plazos (48 h, días hábiles); `en_linea` de los lectores; apertura del cortacircuitos; marcas `*_en` que se guardan | Tiempos límite y reintentos de red; ventana de ± 300 s de los avisos de la pasarela (mide la frescura del transporte); TOTP; vencimiento de cachés y de la micro-caché; latido y agrupación de eventos en vivo; límites de peticiones por segundo |

### 7.5 Idempotencia de peticiones

Las peticiones `POST` marcadas "idempotente" en E07 exigen la cabecera `Idempotency-Key` (UUID). Regla: misma clave + mismo cuerpo → misma respuesta, sin repetir el efecto; misma clave + otro cuerpo → `IDEMPOTENCIA_CONFLICTO`. La clave se guarda en la entidad que crea la petición (por ejemplo `intento_pago.clave_idempotencia`, con restricción `UNIQUE`), no en una tabla genérica.

### 7.6 Eventos en vivo

`vivo.publicar(canal, tipo, datos)` se llama **después de confirmar** la transacción y publica en Redis Pub/Sub. Cada proceso `api` mantiene una suscripción y reparte a sus conexiones SSE locales. Es un canal **de mejor esfuerzo**: si se pierde un mensaje, el cliente se corrige con la siguiente instantánea (E08 §3). Lo que no puede perderse va por la bandeja de salida.

### 7.7 Errores

Los servicios lanzan `ErrorDeNegocio(codigo, detalle, **datos)` con un código de E02 §11. Un manejador global lo convierte al formato de E07 §2. Las excepciones no previstas devuelven `ERROR_INTERNO` sin detalles y se registran con su traza.

### 7.8 Puntos de falla

`fallas.punto("nombre")` no hace nada salvo que el nombre esté activo (variable `KC_FALLAS` o `kc:prueba:fallas`), en cuyo caso lanza una excepción, demora o termina el proceso. Solo existe en `local` y `prueba`. Los nombres están en E09 §5.6.

## 8. Capas dentro de un módulo

```
<modulo>/
  router.py        # HTTP: valida entrada, llama al servicio, arma la respuesta. Sin lógica de negocio
  esquemas.py      # modelos Pydantic de entrada y salida
  servicio.py      # casos de uso: orquesta dominio, repositorio y fachadas de otros módulos
  dominio.py       # reglas puras: sin base de datos, sin red, sin reloj implícito (todo llega por parámetro)
  repositorio.py   # SQL y mapeo; único lugar que toca las tablas del módulo
  modelos.py       # tablas SQLAlchemy del módulo
  eventos.py       # definiciones de eventos y suscriptores
  fachada.py       # lo único que otros módulos pueden importar
  puertos.py       # (si aplica) interfaces hacia sistemas externos
  adaptadores/     # (si aplica) implementaciones de los puertos
  trabajos.py      # (si aplica) trabajos del worker
```

Dependencias permitidas dentro del módulo: `router → servicio → (dominio, repositorio, fachadas ajenas)`; `dominio` no importa nada del módulo salvo sus propios tipos. Las reglas con pruebas de mutación (`precios/dominio.py`) y las máquinas de estado viven en `dominio.py`.

## 9. Procesos y concurrencia

| Proceso | Modelo | Configuración |
|---|---|---|
| `api` | Uvicorn con 2 procesos por contenedor; cada proceso, un bucle `asyncio` | Grupo de conexiones a PostgreSQL: 10 + 5 de desborde por proceso. Límite de descriptores ≥ 65 536 |
| `worker` | Un proceso, un bucle `asyncio` con una tarea por trabajo de E02 §9 | Grupo de 5 conexiones. Cada trabajo captura sus errores y sigue en el siguiente ciclo |
| `simulador` | Uvicorn, 2 procesos; estado en memoria compartido vía Redis (base 1) | — |

Reglas:

1. Ningún manejador hace trabajo de CPU pesado; el pronóstico corre en el `worker` dentro de `asyncio.to_thread`.
2. El `worker` es **una** instancia (RF-SIS-04 es alcance D). Todos sus trabajos son idempotentes: si por error hubiera dos, el resultado sigue siendo correcto, solo se duplica trabajo.
3. Los procesos `api` no guardan estado propio entre peticiones, salvo las conexiones SSE abiertas: cualquier réplica puede atender cualquier petición (RNF-FIA-07).

## 10. Aplicación web

Una sola aplicación (PWA) con cuatro áreas cargadas bajo demanda según el rol:

| Área | Ruta | Usuarios |
|---|---|---|
| `cliente` | `/` | Cliente |
| `taquilla` | `/taquilla` | `cajero` |
| `puerta` | `/puerta` | `personal_ingreso`, `supervisor_sede` |
| `gestion` | `/gestion` | `supervisor_sede`, `operaciones`, `gerencia_comercial`, `finanzas`, `admin_ti` |

Detalle de pantallas, comportamiento sin conexión y accesibilidad en [E12](E12-ux-y-accesibilidad.md).
