# Avance de la IA implementadora

## Tareas terminadas

| Tarea | Fecha | Rama | Resultado |
|---|---|---|---|
| T-001 Repositorio y herramientas | 2026-11-12 | `t-001-repositorio` (fusionada) | `make preparar && make levantar` deja `GET https://localhost:8443/api/v1/salud/vivo` en `200`; `make revisar` pasa |

## Tarea siguiente

**T-002 — Plataforma, núcleo** (`config`, `bd`, `redis`, `reloj`, `errores`, `dinero`, `registros`, `telemetria`, `cripto`, rutas de salud). Lee: E03 §7, E07 §1–2, E09 §1, E10 §6, §7.3. Modelo según G01: **Sonnet**.

## Criterios de V02 pendientes de verificación

- T-001 no lista criterios de V02. Su "hecho cuando" (salud en 200 y `make revisar`) se comprobó a mano.
- Aún no existen `pruebas/aceptacion`, `pruebas/e2e` ni `pruebas/invariantes`: `make probar-aceptacion`, `make probar-e2e` y `make invariantes` informan que no hay pruebas y terminan en 0.

## Lo que quedó fuera de T-001 a propósito

- `docker-compose.yml` trae solo `db`, `redis`, `correo`, `api-1`, `api-2` y `proxy`. Los demás servicios se suman en sus tareas: `simulador` en T-008, `worker` en T-003, `migrar` cuando exista la primera migración y `observabilidad` en T-052.
- Alembic (`alembic.ini`, `migraciones/env.py`) no está configurado: depende de `config` y `bd` (T-002). `make migrar`, `make sembrar`, `make probar-mutacion` y `make carga-*` fallan con un mensaje "Pendiente: T-xxx".
- `/salud/listo` llega en T-002, con `bd` y `redis`.
- El `proxy` sirve `web/dist` compilado (`make levantar` ejecuta `pnpm build`). E11 §2.1 dice que en desarrollo `proxy` reenvía `/` a `pnpm dev`; para eso hay que llegar desde el contenedor al Vite del anfitrión, y se deja para T-014 (web base).
- Las cabeceras de seguridad, la microcaché, el límite por origen y la configuración SSE de Nginx son T-039.
- `make probar-integracion` termina en 0 sin pruebas: T-001 no tiene nada que probar contra PostgreSQL o Redis.

## Notas de entorno

- No hay BuildKit (`docker buildx`); el `Dockerfile` evita opciones que lo exigen (`COPY --chmod`). Con `buildx` las construcciones serían más rápidas, pero no es necesario.
- TypeScript quedó fijado en la serie 6 (`^6.0.3`): `typescript-eslint` 8.72 todavía no soporta TS 7.
- `.env` y `infra/nginx/certs/` se generan con `guiones/generar_llaves.sh` y están en `.gitignore`.

## Dudas del diseño

1. **E03 §4 — niveles y dependencias del mismo nivel.** La regla dice que un módulo solo usa fachadas "de un nivel inferior", pero el propio diseño pide dependencias dentro de un mismo nivel:
   - N3: el diagrama de E03 §4 dibuja `precios → pronostico`, y T-049 lo exige (ocupación esperada en las reglas de precio).
   - N1: `parametros.establecer` registra la acción de auditoría `parametro.modificado` (E02 §15), así que `parametros → auditoria`. `cuentas` usa parámetros (`acceso_max_intentos`) y auditoría (`personal.creado`), así que `cuentas → parametros, auditoria`.

   **Decisión conservadora:** el contrato `niveles` de `import-linter` divide esos niveles en subniveles estrictos: `precios` > `pronostico` y `cuentas` > `parametros` > `auditoria`. Solo permite esas direcciones, nunca la inversa. Los demás niveles tienen hermanos independientes. Se pide confirmar o corregir E03 §4.
2. **E03 §5 — "solo `fachada.py`".** `import-linter` no trae ese contrato. Se implementó como contrato propio en `guiones/contrato_fachada.py`, con estas excepciones: `kuntur.plataforma` se importa por submódulos (no tiene fachada) y `kuntur.principal` y `kuntur.worker` pueden importar `router` y `eventos` de cualquier módulo para conectarlos. Que E03 lo confirme.
3. **E07 §1 frente a §15 — ruta de salud.** G01 dice `GET /salud/vivo`. Se interpretó como relativa a la base de E07 §1 (`/api/v1`): la ruta real es `/api/v1/salud/vivo`, y `/salud/vivo` sin prefijo devuelve 404.
