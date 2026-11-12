# E04 · Estructura del repositorio

> **Tipo:** especificación normativa · **Lectores:** IA implementadora, IA verificadora
> La estructura **refleja la arquitectura**: cada módulo de E03 es una carpeta; cada unidad de despliegue tiene su carpeta raíz; las pruebas de caja negra están separadas del código.

## 1. Árbol

```
kuntur-cines/
├── CLAUDE.md                      # guía para las IA (propuesta en gestion/G02)
├── README.md                      # cómo levantar el proyecto en 5 minutos
├── Makefile                       # comandos únicos (ver §3)
├── docker-compose.yml             # entorno local completo
├── docker-compose.carga.yml       # ajustes para pruebas de carga (2 api, sin recarga en caliente)
├── .env.ejemplo                   # variables KC_* sin secretos reales
├── .github/workflows/
│   ├── ci.yml                     # análisis estático + pruebas + construcción
│   ├── seguridad.yml              # SAST, SCA, secretos, imágenes, DAST
│   └── despliegue.yml             # despliegue de la rama principal
├── docs/
│   ├── entrada/                   # requerimientos (no se editan)
│   ├── diseno/                    # este diseño
│   ├── api/openapi.json           # generado por el servidor; se versiona
│   └── evidencias/                # informes de pruebas, capturas, resultados de carga
├── servidor/                      # unidades `api` y `worker`
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migraciones/               # Alembic (una migración por tarea que cambie tablas)
│   ├── kuntur/
│   │   ├── principal.py           # crea la app FastAPI, conecta routers, registros y adaptadores
│   │   ├── worker.py              # arranca los trabajos de fondo
│   │   ├── plataforma/
│   │   │   ├── config.py          # lectura de KC_*
│   │   │   ├── bd.py              # motor, sesiones, transacción por petición
│   │   │   ├── redis.py
│   │   │   ├── reloj.py
│   │   │   ├── errores.py
│   │   │   ├── outbox.py
│   │   │   ├── vivo.py            # publicación y reparto de eventos en vivo (SSE)
│   │   │   ├── cripto.py          # AES-GCM, índice ciego, firmas
│   │   │   ├── fallas.py          # puntos de falla
│   │   │   ├── cortacircuitos.py
│   │   │   ├── dinero.py          # céntimos <-> texto, redondeos
│   │   │   ├── registros.py       # structlog con filtro de datos personales
│   │   │   └── telemetria.py      # OpenTelemetry
│   │   ├── parametros/  auditoria/  cuentas/  catalogo/  notificaciones/
│   │   ├── antifraude/  aprobaciones/  pronostico/  precios/  inventario/
│   │   ├── comprobantes/  caja/  fila/  entradas/  pagos/  compras/
│   │   ├── ingreso/  cortesias/  reventa/  cartelera/  reclamos/  reportes/
│   │   └── soporte_pruebas/
│   ├── semilla/                   # datos iniciales deterministas (V03 §3)
│   │   ├── catalogo.py            # 6 sedes, 42 salas, 6 300 butacas, películas, funciones
│   │   ├── cuentas.py             # personal y clientes de prueba
│   │   └── historial.py           # generador del historial sintético (104 semanas)
│   └── pruebas/                   # pruebas de caja blanca (las escribe la IA implementadora)
│       ├── unitarias/             # dominio puro, sin base de datos
│       └── integracion/           # contra PostgreSQL y Redis reales (testcontainers)
├── simulador/                     # unidad `simulador`
│   ├── pyproject.toml
│   ├── Dockerfile
│   └── simulador/
│       ├── principal.py
│       ├── pasarela.py            # /pasarela/v1/*
│       ├── comprobantes.py        # /comprobantes/v1/*
│       └── control.py             # /control/* (inyección de fallas)
├── web/                           # unidad `web`
│   ├── package.json
│   ├── pnpm-lock.yaml
│   ├── vite.config.ts
│   ├── public/                    # manifiesto, iconos
│   ├── functions/api/[[ruta]].ts  # proxy de /api en Cloudflare Pages (solo nube)
│   └── src/
│       ├── principal.tsx
│       ├── rutas.tsx
│       ├── api/                   # cliente HTTP tipado (generado desde openapi.json) y SSE
│       ├── componentes/           # componentes compartidos (mapa de asientos, QR, formularios)
│       ├── areas/
│       │   ├── cliente/
│       │   ├── taquilla/
│       │   ├── puerta/            # lector: verificación local, IndexedDB, sincronización
│       │   └── gestion/
│       ├── sin_conexion/          # service worker, almacenamiento local
│       ├── estilos/
│       └── pruebas/               # Vitest (unitarias de componentes y de la verificación del QR)
├── pruebas/                       # pruebas de caja negra (las escribe la IA verificadora)
│   ├── aceptacion/                # pytest + httpx contra el sistema levantado
│   ├── e2e/                       # Playwright + axe-core
│   ├── carga/                     # generador de carga en Python (usuarios con SSE) y guiones de k6
│   ├── caos/                      # guiones que apagan componentes durante la carga
│   └── invariantes/               # consultas SQL de V03 §5
├── infra/
│   ├── nginx/nginx.conf
│   ├── postgres/                  # postgresql.conf, guiones de respaldo y restauración
│   ├── observabilidad/            # tableros y reglas de alerta de Grafana
│   └── render.yaml                # definición del despliegue en la nube
└── guiones/                       # utilidades (generar llaves, exportar openapi, sembrar)
```

## 2. Quién escribe qué

| Carpeta | Dueño | Regla |
|---|---|---|
| `servidor/`, `simulador/`, `web/`, `infra/`, `guiones/` | IA implementadora | Sigue `especificacion/` y el plan G01 |
| `servidor/pruebas/`, `web/src/pruebas/` | IA implementadora | Pruebas de caja blanca de lo que implementa |
| `pruebas/` | IA verificadora | Solo usa `especificacion/` y `verificacion/`; **no lee** `servidor/`, `simulador/` ni `web/src/` |
| `docs/diseno/` | Estudiante (con la IA de diseño) | La IA implementadora no lo edita; si encuentra un error, lo reporta |
| `docs/evidencias/` | Ambas IA | Resultados de pruebas e informes |

La IA implementadora **no modifica** `pruebas/` para hacer pasar una prueba. Si una prueba de la verificadora parece incorrecta, lo reporta al estudiante citando el documento de especificación.

## 3. Comandos (`Makefile`)

Un solo punto de entrada para personas, IA e integración continua.

| Comando | Qué hace |
|---|---|
| `make preparar` | Instala dependencias (`uv sync`, `pnpm install`), genera llaves locales y `.env` |
| `make levantar` | `docker compose up` del entorno local completo con datos semilla |
| `make bajar` | Detiene y borra contenedores y volúmenes |
| `make migrar` | Aplica migraciones de Alembic |
| `make sembrar` | Carga los datos semilla (idempotente) |
| `make revisar` | `ruff`, `mypy`, `import-linter`, ESLint, `tsc` |
| `make probar-unitarias` | Pruebas unitarias del servidor y de la web |
| `make probar-integracion` | Pruebas de integración (levanta PostgreSQL y Redis con testcontainers) |
| `make probar-aceptacion` | `pruebas/aceptacion` contra el entorno levantado |
| `make probar-e2e` | Playwright |
| `make probar-mutacion` | `mutmut` sobre `precios/dominio.py` |
| `make probar-todo` | Las cinco anteriores menos mutación |
| `make carga-<nombre>` | Ejecuta una prueba de V01 §4 (`sostenida`, `llegada`, `mismo-asiento`, `fallas`, `caida`, `estres`) |
| `make openapi` | Regenera `docs/api/openapi.json` |
| `make invariantes` | Ejecuta las consultas de `pruebas/invariantes` y falla si alguna devuelve filas |

## 4. Reglas de estructura

1. Un módulo del servidor = una carpeta con las capas de E03 §8. No hay carpetas "utils" ni "helpers" fuera de `plataforma`.
2. Las tablas de un módulo solo se leen y escriben desde su `repositorio.py`. Excepción: `reportes` y `cartelera` pueden leer (solo `SELECT`) tablas de otros módulos a través de consultas declaradas en su propio `repositorio.py`.
3. Cada migración de Alembic lleva en el nombre la tarea que la origina (`T-018_inventario.py`).
4. `docs/api/openapi.json` se regenera y se confirma en cada cambio de la API; la integración continua falla si difiere del generado.
5. Ningún secreto en el repositorio (RNF-SEG-06): `.env` está ignorado; `gitleaks` corre en cada cambio.
6. Las pruebas de `pruebas/` se comunican con el sistema solo por HTTP (API pública, API de `soporte_pruebas`, API del `simulador`) y por SQL de solo lectura para los invariantes.
