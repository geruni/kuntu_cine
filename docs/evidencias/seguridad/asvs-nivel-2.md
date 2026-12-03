# Lista de verificación OWASP ASVS 4.0.3, nivel 2 (RNF-SEG-02, CA-RNF-SEG-02-1)

Revisada en T-054 (2026-12-02) contra el código de `main` de ese día. T-052 (2026-12-02) actualizó V1.7.2 y V11.1.8. E10 §12 fija la versión 4.0.3; la 5.0 reorganiza los capítulos y queda pendiente de confirmar con el docente (DT-14 de A10).

**Estados:** `cumple` (se cita el archivo o la prueba que lo demuestra) · `parcial` (se dice qué falta) · `no cumple` (con la razón; si es una decisión de diseño, se cita) · `no aplica` (con la razón) · `pendiente` (no se pudo comprobar o depende de otra tarea).

**Abreviaturas de rutas:** `ac/` = `pruebas/aceptacion/`, `e2e/` = `pruebas/e2e/pruebas/`, `su/` = `servidor/pruebas/unitarias/`, `si/` = `servidor/pruebas/integracion/`, `k/` = `servidor/kuntur/`, `ev/` = `docs/evidencias/seguridad/`.

Se incluyen todos los requisitos de nivel 1 y 2 de cada capítulo (los de solo nivel 3 se omiten). Resumen al final.

## V1 Arquitectura, diseño y modelado de amenazas

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V1.1.1 | Ciclo de desarrollo seguro | cumple | G01 (una tarea = una rama), `ci.yml`, `seguridad.yml`, `CLAUDE.md` (reglas que no se rompen) |
| V1.1.2 | Modelado de amenazas en cada cambio de diseño | parcial | A05 (STRIDE, 49 amenazas) y `ev/amenazas.md`; no se repite por cada cambio |
| V1.1.3 | Historias con restricciones de seguridad | cumple | V02 (criterios CA-RNF-SEG-*), E10 |
| V1.1.4 | Fronteras de confianza documentadas | cumple | E03 (unidades y puertos), A05 §2 (diagrama de flujos y fronteras) |
| V1.1.5 | Análisis de seguridad de la arquitectura | cumple | A05; E10 §11 (catálogo CS-01 a CS-37) |
| V1.1.6 | Controles de seguridad centralizados | cumple | `k/cuentas/permisos.py` (única tabla permiso→rol), `k/plataforma/cripto.py`, `k/plataforma/registros.py`, `k/plataforma/limites.py` |
| V1.1.7 | Lista de verificación de codificación segura | cumple | `CLAUDE.md` §"Reglas que no se rompen"; este documento |
| V1.2.1 | Cuentas de sistema operativo únicas y de bajo privilegio por componente | cumple | `servidor/Dockerfile` y `simulador/Dockerfile` (`USER` uid 10001); rol `kuntur_app` sin DDL (`servidor/migraciones/env.py`) |
| V1.2.2 | Comunicación entre componentes autenticada | parcial | BD y Redis con contraseña (`.env.ejemplo`); avisos de la pasarela con HMAC (`ac/test_fase3_avisos.py`). La red de compose entre `proxy` y `api` no se autentica (misma máquina) |
| V1.2.3 | Un solo mecanismo de autenticación probado | cumple | `k/cuentas/acceso.py` (sesión opaca para clientes y personal) |
| V1.2.4 | Todas las vías de autenticación con la misma fuerza | parcial | Personal: contraseña + TOTP (`ac/test_fase1_personal.py`). Clientes: código por correo o llave de acceso (E10 §2.1, decisión de diseño) |
| V1.4.1 | Puntos de control de acceso de confianza | cumple | Dependencia `exigir_permiso` en el servidor (`k/cuentas/fachada.py`); `su/cuentas/test_rutas_protegidas.py` |
| V1.4.4 | Un solo mecanismo de control de acceso | cumple | `k/cuentas/permisos.py`; `ac/test_fase8_permisos.py::test_E10_3_toda_ruta_declara_un_acceso_conocido` |
| V1.4.5 | Control por atributos o características | cumple | Alcance por sede leído del recurso (E10 §3); `ac/test_fase8_permisos.py::test_E10_4_sede_ajena_responde_SIN_PERMISO_y_no_cambia_nada` |
| V1.5.1 | Requisitos de entrada y salida definidos | cumple | E07 (contratos), E10 §9 |
| V1.5.2 | No se deserializa contenido no confiable | cumple | Solo JSON con Pydantic; sin `pickle` (bandit no lo encuentra: `ev/bandit.json`) |
| V1.5.3 | Validación en la capa de servicio de confianza | cumple | Modelos con `extra='forbid'` (`k/plataforma/esquemas.py`); `ac/test_fase1_cuentas_cliente.py::test_E07_1_campo_desconocido_en_registro_da_validacion` |
| V1.5.4 | Codificación de salida cerca del intérprete | cumple | React escapa por defecto; sin `dangerouslySetInnerHTML` (E10 §9; semgrep `p/react` sin hallazgos en `ev/semgrep.json`) |
| V1.6.1 | Política de gestión de llaves | cumple | E10 §6 y §10; `guiones/generar_llaves.sh` |
| V1.6.2 | Los consumidores protegen el material de llaves | cumple | Llaves en variables de entorno; la privada del QR cifrada en la base (`k/entradas/servicio.py`, `clave_privada_cifrada`) |
| V1.6.3 | Llaves y contraseñas reemplazables | parcial | Rotación por `kid` del QR (E09 §9); byte de versión en los valores cifrados (E10 §6). Sin procedimiento escrito para rotar `KC_CLAVE_DATOS` |
| V1.6.4 | Los secretos del cliente se tratan como inseguros | cumple | El navegador no tiene secretos: solo la llave pública del QR (`ac/test_fase4_ingreso.py`) |
| V1.7.1 | Formato común de registros | cumple | JSON con `structlog` (`k/plataforma/registros.py`) |
| V1.7.2 | Registros enviados a un sistema remoto de forma segura | parcial | Con el perfil `obs`, `k/plataforma/registros.py` (`ManejadorOtlp`) los envía a Loki por OTLP **después** del filtro de privacidad (`su/plataforma/test_observabilidad.py::test_lo_que_se_exporta_ya_paso_por_el_filtro_de_privacidad`). Dentro de compose va por HTTP sin TLS (igual que V1.2.2; decisión de E10) y sin el perfil no se envía nada; el envío cifrado a Grafana Cloud llega con T-055 |
| V1.8.1 | Datos sensibles identificados y clasificados | cumple | E10 §7.1 (inventario) |
| V1.8.2 | Niveles de protección por clase de dato | cumple | E10 §7.1 (columna "Protección") |
| V1.9.1 | Comunicación cifrada entre componentes | parcial | Exterior por TLS (`ac/test_fase5_proxy.py`). Dentro de la red de compose, HTTP y PostgreSQL sin TLS (una sola máquina, E11 §2) |
| V1.9.2 | Autenticidad de cada extremo | parcial | Mismo caso que V1.9.1 |
| V1.10.1 | Control de versiones con procedimiento de integración | cumple | Ramas por tarea y fusiones `--no-ff` (CLAUDE.md); `ci.yml` |
| V1.11.1 | Componentes definidos con su función de negocio | cumple | E03 |
| V1.11.2 | Flujos de alto valor sin estado compartido sin sincronizar | cumple | Bloqueos y `UPDATE … WHERE estado = <origen>` (E05); `ac/test_fase2_apartados.py` (CA-RNF-FIA-01-1, mismo asiento) |
| V1.12.2 | Archivos subidos servidos de forma segura | no aplica | No hay subida de archivos (E10 §9) |
| V1.14.1 | Segregación de componentes | cumple | `docker-compose.yml`: `proxy`, `api`, `worker`, `db`, `redis`, `simulador` aparte |
| V1.14.2 | Firmas binarias o conexiones de confianza | parcial | Imágenes base fijadas por versión (no por digest); dependencias con hash en `uv.lock` y `pnpm-lock.yaml` |
| V1.14.3 | El flujo avisa de componentes desactualizados | cumple | `seguridad.yml` (pip-audit, pnpm audit, trivy) y `.github/dependabot.yml` |
| V1.14.4 | Construcción y despliegue automatizados y verificables | parcial | `ci.yml` construye y prueba; `despliegue.yml` llega con T-055 |
| V1.14.5 | Despliegues en contenedores | cumple | `docker-compose.yml` |
| V1.14.6 | Sin tecnologías de cliente sin soporte | cumple | PWA en React y TypeScript; sin Flash, ActiveX ni applets |

## V2 Autenticación

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V2.1.1 | Contraseña de al menos 12 caracteres | cumple | `k/cuentas/contrasenas.py` (`LARGO_MINIMO = 12`); `su/cuentas/test_personal.py::test_contrasena_minimo_12_y_no_comun` |
| V2.1.2 | Se admiten 64 caracteres y se rechazan más de 128 | parcial | Se admiten hasta 200 (`k/cuentas/esquemas.py`, `max_length=200`): no se rechaza sobre 128 (duda 375) |
| V2.1.3 | Sin truncar la contraseña | cumple | Argon2id sobre la contraseña completa (`k/cuentas/contrasenas.py`) |
| V2.1.4 | Cualquier carácter Unicode imprimible | cumple | Solo se exige largo y que no sea común (`motivo_invalida`) |
| V2.1.5 | El usuario puede cambiar su contraseña | cumple | `PUT /yo/contrasena` (E07 §3); `k/cuentas/personal.py::cambiar_contrasena` |
| V2.1.6 | El cambio exige la actual y la nueva | cumple | `PedidoContrasena(actual, nueva)` en `k/cuentas/esquemas.py` |
| V2.1.7 | Se rechazan contraseñas filtradas o comunes | cumple | Lista local `k/cuentas/contrasenas_comunes.txt`; `su/cuentas/test_personal.py::test_contrasena_minimo_12_y_no_comun` |
| V2.1.8 | Medidor de fortaleza | no cumple | La pantalla de acceso del personal no lo tiene; E12 no lo pide |
| V2.1.9 | Sin reglas de composición | cumple | `motivo_invalida` no exige mayúsculas ni símbolos |
| V2.1.10 | Sin rotación periódica obligatoria | cumple | No existe vencimiento de contraseñas (E10 §2.2) |
| V2.1.11 | Se permite pegar y usar gestores de contraseñas | cumple | `web/src/componentes/personal/AccesoPersonal.tsx` (`autoComplete="current-password"`, sin bloquear el pegado) |
| V2.1.12 | Opción de ver la contraseña | no cumple | El campo no tiene botón "mostrar"; E12 no lo pide |
| V2.2.1 | Controles contra automatización (fuerza bruta) | cumple | E09 §13; `ac/test_fase5_proxy.py::test_CA_RNF_SEG_09_1_30_peticiones_en_1_s_desde_un_origen_dan_429_desde_la_21`; `ac/test_fase6_antifraude.py` (CA-RF-ADM-04-1, bloqueo por códigos fallidos) |
| V2.2.2 | Autenticadores débiles (correo) solo como secundarios | no cumple | Decisión de diseño E10 §2.1: el código por correo es el acceso principal del cliente (la llave de acceso es opcional) |
| V2.2.3 | Aviso al usuario tras cambiar datos de autenticación | pendiente | No se envía aviso al cambiar contraseña, segundo factor ni llaves de acceso; E10 no lo pide (duda 375) |
| V2.3.1 | Claves iniciales aleatorias y con vencimiento | parcial | `personal.debe_cambiar_contrasena` obliga a cambiarla (E10 §2.2); la contraseña inicial la elige `admin_ti` y no vence |
| V2.3.2 | Se admite registrar autenticadores FIDO | cumple | Llaves de acceso WebAuthn (`k/cuentas/passkeys.py`; `su/cuentas/test_passkeys.py`) |
| V2.3.3 | Instrucciones de renovación de autenticadores con vencimiento | no aplica | Ningún autenticador vence |
| V2.4.1 | Contraseñas con función de derivación lenta y sal | cumple | Argon2id (`k/cuentas/contrasenas.py`); `su/cuentas/test_personal.py::test_argon2id_con_los_parametros_de_E10` |
| V2.4.2 | Sal de al menos 32 bits, única | cumple | `os.urandom(16)` por contraseña (`k/cuentas/contrasenas.py`) |
| V2.4.3 | Iteraciones de PBKDF2 | no aplica | Se usa Argon2id, no PBKDF2 |
| V2.4.4 | Factor de trabajo de bcrypt | no aplica | Se usa Argon2id, no bcrypt |
| V2.4.5 | Iteración adicional con sal secreta (pimienta) | no cumple | E10 §2.2 no lo pide; el hash vive solo en la base |
| V2.5.1 | Secretos de activación o recuperación no se envían en claro | cumple | El código por correo es de un solo uso y vence en 10 min (`ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_17_2_codigo_vencido_a_los_11_min`); en la base solo su HMAC |
| V2.5.2 | Sin pistas ni preguntas secretas | cumple | No existen en E07 §3 |
| V2.5.3 | La recuperación no revela la contraseña actual | cumple | No hay recuperación por correo para el personal: la restablece `admin_ti` (E10 §2.2) |
| V2.5.4 | Sin cuentas compartidas ni por defecto | parcial | En producción no hay cuentas por defecto. La semilla de `local` y `prueba` trae personal con contraseña conocida (`servidor/semilla/cuentas.py`, V03 §3.5); solo se carga por la API de pruebas, ausente fuera de esos entornos (`ac/test_fase0_plataforma.py::test_T007_CS35_api_de_prueba_no_existe_en_demo`). La semilla de `demo` llega con T-055 |
| V2.5.5 | Aviso al cambiar un factor de autenticación | pendiente | Igual que V2.2.3 |
| V2.5.6 | Recuperación con un mecanismo seguro | cumple | Clientes: nuevo código por correo (`ac/test_fase1_cuentas_cliente.py`). Personal: restablecimiento por `admin_ti` (`ac/test_fase1_personal.py`) |
| V2.5.7 | Pérdida del segundo factor con verificación equivalente | cumple | Solo `admin_ti` lo restablece y queda en auditoría (`ac/test_fase1_personal.py::test_CA_RF_ADM_02_2_tras_restablecer_mfa_debe_enrolar_de_nuevo`) |
| V2.6.1 | Secretos de consulta de un solo uso | no aplica | No hay códigos de respaldo impresos |
| V2.6.2 | Aleatoriedad de los secretos de consulta | no aplica | Ídem |
| V2.6.3 | Resistencia a ataques fuera de línea | no aplica | Ídem |
| V2.7.1 | No se ofrece SMS por defecto | cumple | No hay SMS (E10 §2.1) |
| V2.7.2 | El código fuera de banda vence en 10 min | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_17_2_codigo_vencido_a_los_11_min` |
| V2.7.3 | El código fuera de banda sirve una vez | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_17_2_codigo_ya_usado` y `test_CB67_pedir_otro_codigo_invalida_el_anterior` |
| V2.7.4 | Canal fuera de banda seguro e independiente | parcial | Correo; el TLS hacia el servidor de correo depende del proveedor (en local, Mailpit sin TLS) |
| V2.7.5 | El verificador guarda solo un hash del código | cumple | `HMAC-SHA-256(KC_CLAVE_SESION, correo‖codigo)` (`k/cuentas/servicio.py`, `dominio.hash_codigo`) |
| V2.7.6 | Código inicial con 20 bits de entropía | cumple | 6 dígitos con `secrets` (E10 §2.1; `k/cuentas/dominio.py`) |
| V2.8.1 | OTP con vigencia definida | cumple | TOTP de 30 s ± 1 paso (`k/cuentas/totp.py`) |
| V2.8.2 | Secretos del OTP protegidos | cumple | `personal.totp_secreto_cifrado` con AES-256-GCM (E10 §6) |
| V2.8.3 | Algoritmos aprobados para OTP | cumple | RFC 6238 con `cryptography` (`k/cuentas/totp.py`); el SHA-1 de HMAC está justificado en `ev/excepciones.toml` |
| V2.8.4 | Un TOTP no se usa dos veces | cumple | `ac/test_fase1_personal.py::test_CA_RF_ADM_02_2_un_totp_usado_no_sirve_otra_vez` |
| V2.8.5 | El reúso de un OTP se registra y se avisa | parcial | Se rechaza y la petición queda en el registro con su código de error; no se avisa al usuario |
| V2.8.6 | Se puede revocar un generador perdido | cumple | `…/restablecimiento-mfa` (E10 §2.2; `ac/test_fase1_personal.py`) |
| V2.9.1 | Llaves criptográficas de verificación protegidas | cumple | El servidor solo guarda la llave pública de cada llave de acceso (`k/cuentas/passkeys.py`) |
| V2.9.2 | Desafío de al menos 64 bits, único | cumple | `generate_*_options` de `webauthn` (desafío aleatorio de 64 bytes); se consume con `GETDEL`, una vez (`k/cuentas/passkeys.py`) |
| V2.9.3 | Algoritmos aprobados | cumple | Librería `webauthn` 3.0.1 (E10 §2.1) |
| V2.10.1 | Secretos entre servicios no son credenciales fijas | parcial | Contraseñas de BD y Redis aleatorias por entorno (`guiones/generar_llaves.sh`), pero fijas durante la vida del entorno |
| V2.10.2 | Sin contraseñas por defecto entre servicios | cumple | `guiones/generar_llaves.sh` genera todas; `.env.ejemplo` solo lleva `__GENERAR__` |
| V2.10.3 | Credenciales de servicio protegidas | parcial | Variables de entorno; en la PC, archivo `.env` (ignorado por git, permisos 600). Gestor de secretos solo en la nube (T-055) |
| V2.10.4 | Secretos fuera del código fuente | cumple | gitleaks sin hallazgos en el historial (`ev/gitleaks.json`; `ac/test_fase8_seguridad.py::test_CA_RNF_SEG_06_1_gitleaks_sin_hallazgos_en_todo_el_historial`) |

## V3 Gestión de sesiones

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V3.1.1 | El token nunca va en la URL | cumple | Solo cookie `kc_sesion` (E10 §2.3; `k/cuentas/acceso.py`) |
| V3.2.1 | Token nuevo al autenticarse | cumple | Token nuevo al ingresar y otro al verificar el TOTP (E10 §2.2; `ac/test_fase1_personal.py::test_CA_RF_ADM_02_flujo_completo_con_totp_da_acceso`) |
| V3.2.2 | Al menos 64 bits de entropía | cumple | 256 bits aleatorios (E10 §2.3) |
| V3.2.3 | Token en cookie segura | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_17_1_cookie_de_sesion_httponly_secure_samesite` |
| V3.2.4 | Token generado con criptografía aprobada | cumple | `secrets` (E10 §6) |
| V3.3.1 | Cerrar sesión invalida el token | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_19_1_cerrar_sesion_actual` |
| V3.3.2 | Reautenticación: 12 h o 30 min de inactividad | parcial | Personal: 12 h absolutas (cumple). Clientes: 30 días desde el último uso, decisión de diseño E10 §2.3 (solo cumple el nivel 1) |
| V3.3.3 | Cerrar las demás sesiones tras cambiar la contraseña | cumple | `k/cuentas/personal.py::cambiar_contrasena` (`_revocar_todas(..., salvo=…)`) |
| V3.3.4 | El usuario ve y cierra sus sesiones activas | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_19_1_listar_y_cerrar_otra_sesion` |
| V3.4.1 | Atributo `Secure` | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_17_1_cookie_de_sesion_httponly_secure_samesite` |
| V3.4.2 | Atributo `HttpOnly` | cumple | Ídem |
| V3.4.3 | Atributo `SameSite` | cumple | Ídem (`Lax`) |
| V3.4.4 | Prefijo `__Host-` | no cumple | E10 §2.3 fija el nombre `kc_sesion`; con `Secure` y `Path=/` y sin `Domain` el efecto es casi el mismo (duda 375) |
| V3.4.5 | Atributo `Path` si se comparte dominio | cumple | `Path=/` en un dominio propio (E10 §2.3) |
| V3.5.1 | El usuario puede revocar tokens OAuth | no aplica | No hay OAuth |
| V3.5.2 | Tokens de sesión, no secretos estáticos de API | cumple | Sesión opaca; no hay llaves de API para usuarios |
| V3.5.3 | Tokens sin estado firmados | no aplica | Los tokens son opacos y con estado (en la base y en Redis) |
| V3.7.1 | Sesión válida o reautenticación antes de acciones sensibles | cumple | `DELETE /yo` exige un código reciente (`ac/test_fase7_privacidad.py::test_E10_2_3_borrar_exige_el_codigo_correcto`); el personal sin TOTP recibe `MFA_REQUERIDO` (`ac/test_fase8_permisos.py::test_V01_6_personal_sin_totp_recibe_MFA_REQUERIDO_en_toda_ruta_protegida`) |

## V4 Control de acceso

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V4.1.1 | Control de acceso en el servidor de confianza | cumple | `ac/test_fase8_permisos.py::test_CA_RF_ADM_01_1_matriz_de_permisos` |
| V4.1.2 | Los atributos de usuario no los puede cambiar el cliente | cumple | `ac/test_fase8_permisos.py::test_V01_6_precio_estado_y_cuenta_en_el_cuerpo_dan_VALIDACION` |
| V4.1.3 | Mínimo privilegio | cumple | Matriz de E10 §4 en `k/cuentas/permisos.py`; `ac/test_fase8_permisos.py::test_CA_RF_ADM_01_1_matriz_de_permisos` |
| V4.1.5 | Falla de forma segura | cumple | Negar por defecto (E10 §1); `ac/test_fase8_permisos.py::test_E10_3_toda_ruta_declara_un_acceso_conocido` |
| V4.2.1 | Protección contra IDOR | cumple | `ac/test_fase8_permisos.py::test_V01_6_recursos_de_otro_cliente_responden_404`; `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_19_1_no_puede_cerrar_sesion_de_otra_cuenta` |
| V4.2.2 | Protección CSRF | cumple | `ac/test_fase1_cuentas_cliente.py::test_E07_1_post_con_sesion_sin_csrf_responde_sin_permiso` |
| V4.3.1 | Interfaces de administración con segundo factor | cumple | `ac/test_fase1_personal.py::test_CA_RF_ADM_02_1_sin_totp_todo_responde_mfa_requerido` |
| V4.3.2 | Sin listado de directorios ni metadatos expuestos | cumple | nginx sin `autoindex`; solo sirve `web/dist` (`infra/nginx/nginx.conf`); ZAP sin hallazgos de exposición (`ev/zap.json`) |
| V4.3.3 | Autorización adicional o separación de funciones en operaciones de alto valor | cumple | E10 §5; `ac/test_fase2_precios.py` (CA-RF-GER-08-1 y 08-2, segundo gerente); `ac/test_fase6_cortesias.py` (CA-RF-GER-09-3) |

## V5 Validación, saneamiento y codificación

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V5.1.1 | Defensa contra contaminación de parámetros HTTP | cumple | Parámetros tipados por FastAPI y Pydantic; un parámetro repetido no se fusiona en un modelo |
| V5.1.2 | Protección contra asignación masiva | cumple | `extra='forbid'` (`k/plataforma/esquemas.py`); `ac/test_fase8_permisos.py::test_V01_6_precio_estado_y_cuenta_en_el_cuerpo_dan_VALIDACION` |
| V5.1.3 | Toda entrada validada (listas permitidas) | cumple | Modelos Pydantic con largos máximos y listas acotadas (E10 §9); `ac/test_fase1_cuentas_cliente.py::test_E07_1_campo_desconocido_en_registro_da_validacion` |
| V5.1.4 | Datos estructurados con tipos fuertes | cumple | Pydantic (UUID, enteros, enumeraciones) en cada `esquemas.py` |
| V5.1.5 | Redirecciones solo a destinos permitidos | cumple | No hay redirecciones con destino tomado de la petición; la única es HTTP→HTTPS del proxy |
| V5.2.1 | HTML de usuario saneado | cumple | No se acepta HTML; React escapa (`e2e/fase3-compra.spec.ts`, CA-RNF-SEG-03-2) |
| V5.2.2 | Datos no estructurados saneados | cumple | Textos con largo máximo y mostrados escapados |
| V5.2.3 | Entrada saneada antes de pasar al correo | cumple | Correos con plantillas que escapan (`k/notificaciones/`); sin cabeceras armadas con datos del usuario |
| V5.2.4 | Sin `eval` ni ejecución dinámica | cumple | semgrep `p/python` y `p/typescript` sin hallazgos de `eval` (`ev/semgrep.json`) |
| V5.2.5 | Inyección de plantillas | cumple | Plantillas fijas del repositorio; el usuario no aporta plantillas |
| V5.2.6 | SSRF | cumple | El servidor solo llama a URL de configuración (pasarela y comprobantes, `KC_*`), nunca a una URL de la petición |
| V5.2.7 | SVG de usuario saneado | no aplica | No se aceptan imágenes del usuario |
| V5.2.8 | Markdown o plantillas de usuario saneados | cumple | El contenido legal en Markdown es del repositorio y se convierte escapando HTML (E10 §9) |
| V5.3.1 | Codificación de salida según el intérprete | cumple | JSON con FastAPI; HTML con React |
| V5.3.2 | La codificación conserva el juego de caracteres | cumple | UTF-8 en toda la cadena |
| V5.3.3 | Escape según contexto contra XSS | cumple | React; CSP sin `unsafe-inline` (`ac/test_fase5_proxy.py::test_CA_RNF_SEG_03_1_toda_respuesta_trae_las_cabeceras_de_E10_8`) |
| V5.3.4 | Consultas parametrizadas | cumple | Todas con parámetros enlazados; cada SQL armado con texto revisado una por una en `ev/excepciones.toml` (bandit B608 y semgrep) |
| V5.3.5 | Codificación específica donde no hay parametrización | cumple | Nombres de tabla del `TRUNCATE` de la API de pruebas entre comillas dobles (`k/soporte_pruebas/servicio.py`) |
| V5.3.6 | Inyección JSON | cumple | JSON serializado por la librería, nunca armado con texto |
| V5.3.7 | Inyección LDAP | no aplica | No hay LDAP |
| V5.3.8 | Inyección de comandos del sistema | cumple | El servidor no ejecuta comandos; bandit sin B602/B605 (`ev/bandit.json`) |
| V5.3.9 | Inclusión de archivos locales o remotos | cumple | No se leen archivos con rutas de la petición |
| V5.3.10 | Inyección XPath o XML | no aplica | No se procesa XML |
| V5.4.1 | Cadenas y memoria seguras | no aplica | Python y TypeScript gestionan la memoria |
| V5.4.2 | Cadenas de formato | no aplica | Ídem |
| V5.4.3 | Desbordamiento de enteros | cumple | Dinero en céntimos enteros de Python (sin desborde) y `Decimal` (CLAUDE.md; `su/precios/`) |
| V5.5.1 | Integridad de objetos serializados | cumple | El QR firmado con Ed25519 (`ac/test_fase4_ingreso.py::test_CA_RF_CLI_09_2_carga_alterada_da_FIRMA_INVALIDA`) |
| V5.5.2 | Analizadores XML seguros | no aplica | No hay XML |
| V5.5.3 | No se deserializa contenido no confiable | cumple | Solo JSON; sin `pickle` ni `yaml.load` en `k/` |
| V5.5.4 | JSON con `JSON.parse`, no `eval` | cumple | `fetch().json()` en `web/src/api/cliente.ts` |

## V6 Criptografía almacenada

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V6.1.1 | Datos personales regulados cifrados en reposo | cumple | `ac/test_fase8_seguridad.py::test_CA_RNF_SEG_05_1_dni_y_telefono_cifrados_y_distintos_para_el_mismo_valor` |
| V6.1.2 | Datos de salud regulados cifrados | no aplica | No se guardan datos de salud (la tarifa por discapacidad no guarda diagnóstico, E10 §7.1) |
| V6.1.3 | Datos financieros regulados cifrados | cumple | No se guardan datos de tarjeta (`ac/test_fase8_seguridad.py::test_CA_RNF_SEG_04_1_ninguna_tabla_tiene_datos_de_pago`); RUC cifrado (E10 §7.1) |
| V6.2.1 | Los módulos criptográficos fallan de forma segura | cumple | AES-GCM autenticado: un valor alterado lanza error (`su/plataforma/test_cripto.py`) |
| V6.2.2 | Algoritmos probados por la industria | cumple | Solo `cryptography` (E10 §6); semgrep sin criptografía débil salvo el SHA-1 justificado de TOTP |
| V6.2.3 | IV, modo y relleno configurados de forma segura | cumple | AES-256-GCM con nonce de 96 bits aleatorio (`k/plataforma/cripto.py`; `su/plataforma/test_cripto.py`) |
| V6.2.4 | Algoritmos reemplazables | cumple | Byte de versión de la llave en cada valor cifrado (E10 §6); `kid` en el QR |
| V6.2.5 | Sin modos o algoritmos inseguros | cumple | semgrep y bandit: solo el SHA-1 de HMAC en TOTP, justificado (`ev/excepciones.toml`) |
| V6.2.6 | Nonces no reutilizados | cumple | `ac/test_fase8_seguridad.py::test_CA_RNF_SEG_05_1_dni_y_telefono_cifrados_y_distintos_para_el_mismo_valor` (dos cifrados del mismo valor difieren) |
| V6.3.1 | Números aleatorios con generador seguro | cumple | `secrets` y `os.urandom` en el servidor, `crypto.getRandomValues` en la web (E10 §6); bandit sin B311 en `k/` (`ev/bandit.json`) |
| V6.3.2 | GUID aleatorios con generador seguro | cumple | UUID v7 con `uuid6` (parte aleatoria de `os.urandom`); no sirven de secreto (E10 §9) |
| V6.4.1 | Solución de gestión de secretos | parcial | Variables de entorno; gestor de secretos del proveedor solo en la nube (T-055) |
| V6.4.2 | Material de llaves no expuesto a la aplicación | no cumple | Sin HSM ni KMS: la aplicación tiene las llaves en memoria (alcance del curso, E10 §6) |

## V7 Errores y registros

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V7.1.1 | Sin credenciales ni datos de pago en registros | cumple | `ac/test_fase8_seguridad.py::test_CA_RNF_SEG_04_1_ningun_registro_tiene_datos_de_pago`; `test_CA_RNF_SEG_08_1_registros_de_api_worker_proxy_y_simulador_limpios` |
| V7.1.2 | Sin otros datos sensibles en registros | cumple | `k/plataforma/registros.py` (lista permitida y red de seguridad); `su/plataforma/test_registros.py`; `ac/test_fase7_privacidad.py::test_RNF_SEG_08_ningun_dato_personal_ni_secreto_en_los_registros` |
| V7.1.3 | Se registran los eventos de seguridad | parcial | Cada petición se registra con ruta, estado y código de error (`k/plataforma/telemetria.py`), lo que deja ver accesos negados y fallos de ingreso; bloqueos y firmas inválidas tienen evento propio (`k/antifraude/servicio.py`, `k/pagos/avisos.py`). No hay un evento propio para cada ingreso correcto o fallido |
| V7.1.4 | Cada evento sirve para reconstruir la línea de tiempo | cumple | `traza_id`, `cuenta_id`, ruta, hora UTC (E10 §7.3) |
| V7.2.1 | Se registran las decisiones de autenticación | parcial | Igual que V7.1.3 |
| V7.2.2 | Se registran las decisiones de acceso fallidas | cumple | 403 `SIN_PERMISO` y `MFA_REQUERIDO` quedan en el registro de la petición (`k/plataforma/telemetria.py`) |
| V7.3.1 | Codificación que impide inyectar en los registros | cumple | Registros en JSON (`structlog`): un salto de línea no crea otra línea |
| V7.3.4 | Fuentes de hora sincronizadas | cumple | Hora del servidor en UTC por `Reloj` (`k/plataforma/reloj.py`); el contenedor usa el reloj del anfitrión |
| V7.4.1 | Mensaje genérico con un identificador | cumple | problem+json con `traza_id` y sin pila (`su/plataforma/test_errores_y_traza.py`; `ac/test_fase0_plataforma.py::test_E07_1_toda_respuesta_lleva_traza_id`) |
| V7.4.2 | Manejo de excepciones en todo el código | cumple | `k/plataforma/errores.py` (`instalar`) |
| V7.4.3 | Manejador de último recurso | cumple | `MiddlewareTraza` responde 500 `ERROR_INTERNO` ante una excepción no prevista (`k/plataforma/telemetria.py`; `su/plataforma/test_errores_y_traza.py`) |

## V8 Protección de datos

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V8.1.1 | Datos sensibles sin caché en componentes del servidor | cumple | `no-store` por defecto en la API (`k/plataforma/telemetria.py`); `ac/test_fase5_proxy.py::test_CA_RNF_OPE_06_1_assets_inmutables_y_yo_entradas_no_store` |
| V8.1.2 | Copias en caché o temporales protegidas o purgadas | cumple | La microcaché solo cubre rutas públicas `[cache]` de E07 (`infra/nginx/kc/micro.conf`) |
| V8.1.3 | Mínimos parámetros en la petición | cumple | E10 §1 (mínimos datos); `ac/test_fase7_privacidad.py::test_CA_RNF_LEG_01_1_registro_no_exige_dni_telefono_ni_nacimiento` |
| V8.1.4 | Detección de volúmenes anormales de peticiones | cumple | Límites por origen y por cuenta y alertas antifraude (E09 §13; `ac/test_fase6_antifraude.py`) |
| V8.2.1 | Cabeceras contra caché para datos sensibles | cumple | Ídem V8.1.1 |
| V8.2.2 | Almacenamiento del navegador sin datos sensibles | parcial | IndexedDB guarda las entradas con `token_qr` para mostrarlas sin conexión (E12 §7, decisión de diseño; `web/src/sin_conexion/entradas.ts`); `localStorage` solo guarda la sede elegida y un aviso visto |
| V8.2.3 | Se borra al cerrar sesión | cumple | `web/src/componentes/sesion.tsx` (`borrarDatosLocales` al salir) |
| V8.3.1 | Datos sensibles en el cuerpo o en cabeceras, no en la URL | cumple | Correos, documentos y códigos van en el cuerpo (E07) |
| V8.3.2 | El usuario puede exportar y borrar sus datos | cumple | `ac/test_fase7_privacidad.py::test_CA_RF_CLI_20_2_descarga_sus_datos_completos_y_nada_de_otros` y `test_CA_RF_CLI_20_3_borrar_cierra_sus_sesiones_y_anonimiza_la_cuenta` |
| V8.3.3 | Lenguaje claro sobre la recolección y el consentimiento | cumple | `ac/test_fase1_cuentas_cliente.py::test_CA_RF_CLI_21_1_al_aceptar_queda_consentimiento_con_version_vigente` |
| V8.3.4 | Datos sensibles identificados con política | cumple | E10 §7.1 |
| V8.3.5 | Acceso a datos sensibles auditado | parcial | Cambios auditados (`ac/test_fase7_auditoria.py`); las lecturas de datos personales (p. ej. un reclamo) no se auditan |
| V8.3.6 | Datos sensibles sobrescritos en memoria | no aplica | Python no permite sobrescribir cadenas inmutables; no se exige en E10 |
| V8.3.7 | Datos sensibles cifrados con algoritmos aprobados | cumple | AES-256-GCM (V6.1.1) |
| V8.3.8 | Conservación definida | cumple | E10 §7.1 (columna "Conservación") y E10 §7.2 (borrado) |

## V9 Comunicaciones

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V9.1.1 | TLS para todo cliente, sin caer a texto plano | cumple | `ac/test_fase5_proxy.py::test_CA_RNF_SEG_03_1_http_redirige_a_https`; HSTS (`test_CA_RNF_SEG_03_1_toda_respuesta_trae_las_cabeceras_de_E10_8`) |
| V9.1.2 | Solo suites de cifrado fuertes | cumple | `ac/test_fase8_seguridad.py::test_CA_RNF_SEG_03_1_cifrados_debiles_rechazados` |
| V9.1.3 | Solo TLS 1.2 y 1.3 | cumple | `ac/test_fase5_proxy.py::test_CA_RNF_SEG_03_1_tls_viejo_rechazado` y `test_CA_RNF_SEG_03_1_tls_1_2_y_1_3_aceptados` |
| V9.2.1 | Certificados de confianza | parcial | En local, `mkcert` o autofirmado (E10 §6); en la nube, el del proveedor (T-055) |
| V9.2.2 | TLS en toda conexión, también la base y el monitoreo | no cumple | Dentro de la red de compose no hay TLS (una sola máquina, E11 §2); se acepta para el nivel de laboratorio |
| V9.2.3 | Conexiones a sistemas externos autenticadas | parcial | El simulador se llama con secreto y HMAC (E08 §5); en local va por HTTP dentro de compose |
| V9.2.4 | Revocación de certificados (OCSP) | no aplica | Certificado local; en la nube lo gestiona el proveedor |

## V10 Código malicioso (E10 §12: solo el Top 10, no se alcanza nivel 2)

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V10.2.1 | Sin envío de datos a terceros no declarado | cumple | La CSP solo permite `connect-src 'self'` (`infra/nginx/kc/seguridad.conf`) |
| V10.2.2 | Sin permisos innecesarios | cumple | `Permissions-Policy: camera=(self), microphone=(), geolocation=()` (E10 §8) |
| V10.3.1 | Actualizaciones automáticas por canal seguro y firmadas | parcial | El service worker se actualiza por HTTPS desde el mismo origen; sin firma propia |
| V10.3.2 | Integridad de recursos (SRI) | no aplica | No se carga nada de CDN externos (todo desde el mismo origen) |
| V10.3.3 | Protección contra toma de subdominios | pendiente | Depende del dominio de `demo` (T-055) |

## V11 Lógica de negocio

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V11.1.1 | Flujos en orden | cumple | Transiciones de E05 con `UPDATE … WHERE estado = <origen>`; `ac/test_fase3_compras.py` |
| V11.1.2 | Límites de negocio por usuario | cumple | `ac/test_fase2_apartados.py` (CA-RF-CLI-05-4); `ac/test_fase5_preventas.py` (CA-RF-GER-10-2) |
| V11.1.3 | Tiempos humanos realistas | parcial | Límites por origen y por cuenta (E09 §13); no hay una regla de "demasiado rápido para ser humano" |
| V11.1.4 | Controles contra automatización | cumple | `ac/test_fase5_proxy.py::test_CA_RNF_SEG_09_1_30_peticiones_en_1_s_desde_un_origen_dan_429_desde_la_21`; fila virtual con pase (`ac/test_fase5_pase.py`) |
| V11.1.5 | Límites de negocio documentados | cumple | E09 §3 y §13, E02 (parámetros) |
| V11.1.6 | Sin carreras (TOCTOU) | cumple | `ac/test_fase2_apartados.py` (CA-RNF-FIA-01-1); `ac/test_fase3_pagos.py` (CA-RF-SIS-01-1) |
| V11.1.7 | Se vigilan eventos inusuales | cumple | Alertas antifraude (`ac/test_fase6_antifraude.py`) |
| V11.1.8 | Alertas configurables ante ataques automatizados | parcial | Reglas antifraude con parámetros (E02) y, con T-052, la alerta `FirmasInvalidas` y las métricas `kc_bloqueos_total` y `kc_accesos_denegados_total` (`infra/observabilidad/reglas.yml`; `ac/test_fase8_observabilidad.py::test_E11_6_5_las_alertas_estan_cargadas`). Falta una alerta sobre bloqueos y `403`: E11 §6.5 no la define (duda 378) |

## V12 Archivos y recursos (E10 §12: no aplica, no hay subida de archivos)

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V12.1.1 | No se aceptan archivos grandes | no aplica | No hay subida de archivos; el cuerpo de toda petición está limitado a 64 KB (`k/plataforma/limites.py`; `su/plataforma/test_limites.py`) |
| V12.1.2 | Archivos comprimidos revisados | no aplica | Sin subida de archivos |
| V12.1.3 | Cuota de archivos por usuario | no aplica | Sin subida de archivos |
| V12.2.1 | Tipo de archivo validado | no aplica | Sin subida de archivos |
| V12.3.1 | Nombres de archivo del usuario no llegan al sistema de archivos | no aplica | Sin subida de archivos |
| V12.3.2 | Rutas sin recorrido de directorios | no aplica | Sin subida de archivos |
| V12.3.3 | Sin inclusión remota de archivos | no aplica | Sin subida de archivos |
| V12.3.4 | Sin inyección en nombres de descarga | cumple | Los CSV de reportes llevan nombre armado por el servidor (`k/reportes/`) |
| V12.3.5 | Sin ejecución de archivos del usuario | no aplica | Sin subida de archivos |
| V12.3.6 | Sin incluir archivos de terceros desde rutas del usuario | no aplica | Sin subida de archivos |
| V12.4.1 | Archivos fuera de la raíz web | no aplica | Sin subida de archivos |
| V12.4.2 | Archivos subidos analizados con antivirus | no aplica | Sin subida de archivos |
| V12.5.1 | La capa web sirve solo extensiones esperadas | parcial | nginx sirve solo `web/dist` (salida de `vite build`); no hay una lista de extensiones |
| V12.5.2 | Archivos subidos no se ejecutan como HTML | no aplica | Sin subida de archivos |
| V12.6.1 | Sin SSRF desde recursos de archivos | no aplica | Sin subida de archivos |

## V13 API y servicios web

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V13.1.1 | Mismos codificadores y analizadores en todos los componentes | cumple | JSON UTF-8 en la API y en la web (`docs/api/openapi.json`) |
| V13.1.3 | La URL de la API no expone datos sensibles | cumple | Sin tokens ni llaves en la URL (E07); el token del QR viaja en el cuerpo |
| V13.1.4 | Autorización en la ruta y en el recurso | cumple | Permiso en la ruta (`su/cuentas/test_rutas_protegidas.py`) y sede o dueño leídos del recurso (`ac/test_fase8_permisos.py::test_E10_4_sede_ajena_responde_SIN_PERMISO_y_no_cambia_nada`) |
| V13.1.5 | Se rechazan tipos de contenido inesperados | cumple | Un `POST` con `text/plain` responde 422 `VALIDACION` (comprobado contra el entorno en T-054; FastAPI exige JSON en cuerpos con modelo) |
| V13.2.1 | Solo métodos HTTP válidos | cumple | Los métodos no declarados responden 404 o 405 (`TRACE` → 405, comprobado en T-054); ZAP sin hallazgos (`ev/zap.json`) |
| V13.2.2 | Validación de esquema JSON | cumple | Pydantic en cada ruta (`docs/api/openapi.json`) |
| V13.2.3 | Servicios con cookies protegidos contra CSRF | cumple | V4.2.2 |
| V13.2.5 | Se verifica el `Content-Type` | cumple | V13.1.5 |
| V13.2.6 | Cabeceras y cuerpo confiables e íntegros en tránsito | cumple | TLS (V9.1.1) y avisos firmados con HMAC (`ac/test_fase3_avisos.py::test_CA_RF_SIS_02_1_cuerpo_alterado_despues_de_firmar_es_firma_invalida`) |
| V13.3.1 | Validación con XSD (SOAP) | no aplica | No hay SOAP |
| V13.3.2 | Firma WS-Security | no aplica | No hay SOAP |
| V13.4.1 | Límites de consultas GraphQL | no aplica | No hay GraphQL |
| V13.4.2 | Autorización en GraphQL | no aplica | No hay GraphQL |

## V14 Configuración

| Req. | Requisito (resumen) | Estado | Evidencia o razón |
|---|---|---|---|
| V14.1.1 | Construcción y despliegue seguros y repetibles | parcial | `ci.yml` y `make levantar`; `despliegue.yml` llega con T-055 |
| V14.1.2 | Opciones del compilador contra desbordamientos | no aplica | Python y TypeScript |
| V14.1.3 | Servidor endurecido según recomendaciones | cumple | nginx: TLS 1.2+, `server_tokens off`, cabeceras de E10 §8 (`infra/nginx/nginx.conf`); imágenes sin `pip`, con parches y sin root (`servidor/Dockerfile`; `su/seguridad/test_endurecimiento.py`) |
| V14.1.4 | Se puede volver a desplegar con guiones | cumple | `make preparar`, `make levantar` (Makefile) |
| V14.2.1 | Componentes al día, con revisión de dependencias | cumple | `make seguridad-sca` y `seguridad-imagenes` (`ev/resumen.md`: 0 abiertos altos o críticos); Dependabot (`.github/dependabot.yml`) |
| V14.2.2 | Sin funciones, documentación o ejemplos innecesarios | cumple | `/api/v1/docs` y `/api/v1/openapi.json` solo existen en `local` y `prueba` (T-054; `su/plataforma/test_documentacion_api.py`); la API de pruebas tampoco existe fuera de esos entornos (`ac/test_fase0_plataforma.py::test_T007_CS35_api_de_prueba_no_existe_en_demo`) |
| V14.2.3 | SRI en recursos de CDN | no aplica | No se usan CDN externos |
| V14.2.4 | Componentes de repositorios de confianza | cumple | PyPI y npm con archivos de bloqueo con hash (`uv.lock`, `pnpm-lock.yaml`) |
| V14.2.5 | Inventario de componentes (SBOM) | parcial | Los archivos de bloqueo y los informes de trivy y pip-audit listan los componentes; no se genera un SBOM formal |
| V14.2.6 | Superficie de ataque reducida aislando librerías | parcial | Cada unidad en su contenedor sin root; sin aislamiento por librería |
| V14.3.2 | Modo de depuración apagado en producción | cumple | Uvicorn sin `--reload` ni `debug` (`servidor/arrancar.sh`); errores sin pila (V7.4.1) |
| V14.3.3 | Las cabeceras no revelan versiones | cumple | `Server: nginx` sin versión (`server_tokens off`, comprobado en T-054); la cabecera de uvicorn no pasa el proxy |
| V14.4.1 | `Content-Type` con juego de caracteres | parcial | Las respuestas JSON van como `application/json` sin `charset` (JSON es UTF-8 por norma, RFC 8259); el HTML lo declara |
| V14.4.2 | `Content-Disposition` en las respuestas de la API | parcial | Lo llevan las descargas (CSV, datos del titular: `ac/test_fase7_privacidad.py`); no las respuestas JSON |
| V14.4.3 | CSP | cumple | `ac/test_fase5_proxy.py::test_CA_RNF_SEG_03_1_toda_respuesta_trae_las_cabeceras_de_E10_8`; `e2e/fase3-compra.spec.ts` (CA-RNF-SEG-03-2) |
| V14.4.4 | `X-Content-Type-Options: nosniff` | cumple | Ídem |
| V14.4.5 | HSTS | cumple | Ídem |
| V14.4.6 | `Referrer-Policy` | cumple | Ídem |
| V14.4.7 | Contra *clickjacking* (`frame-ancestors`, `X-Frame-Options`) | cumple | Ídem |
| V14.5.1 | Solo los métodos HTTP en uso | cumple | V13.2.1 |
| V14.5.2 | `Origin` no se usa como única prueba de autenticación | cumple | `Origin` se exige además del token CSRF y de la sesión, nunca en su lugar (E10 §2.3) |
| V14.5.3 | CORS con lista estricta | cumple | La API no envía cabeceras CORS (mismo origen, E10 §8) |
| V14.5.4 | Cabeceras del proxy de confianza autenticadas | cumple | `X-KC-Origen` lo pone el proxy y pisa el del cliente (`infra/nginx/kc/api.conf`; `k/cuentas/acceso.py::origen_de`) |

## Resumen

| Capítulo | cumple | parcial | no cumple | no aplica | pendiente | Total |
|---|---|---|---|---|---|---|
| V1 | 28 | 9 | 0 | 1 | 0 | 38 |
| V2 | 33 | 7 | 4 | 6 | 2 | 52 |
| V3 | 14 | 1 | 1 | 2 | 0 | 18 |
| V4 | 9 | 0 | 0 | 0 | 0 | 9 |
| V5 | 24 | 0 | 0 | 6 | 0 | 30 |
| V6 | 10 | 1 | 1 | 1 | 0 | 13 |
| V7 | 9 | 2 | 0 | 0 | 0 | 11 |
| V8 | 12 | 2 | 0 | 1 | 0 | 15 |
| V9 | 3 | 2 | 1 | 1 | 0 | 7 |
| V10 | 2 | 1 | 0 | 1 | 1 | 5 |
| V11 | 6 | 2 | 0 | 0 | 0 | 8 |
| V12 | 1 | 1 | 0 | 13 | 0 | 15 |
| V13 | 9 | 0 | 0 | 4 | 0 | 13 |
| V14 | 16 | 5 | 0 | 2 | 0 | 23 |
| **Total** | **176** | **33** | **7** | **38** | **3** | **257** |

Los `no cumple` son decisiones de diseño de E10 (correo como factor principal del cliente, sin pimienta, sin HSM, sin TLS dentro de compose, nombre de la cookie) o mejoras de interfaz que E12 no pide (medidor de fortaleza, ver la contraseña). Los `pendiente` dependen de T-055 (dominio de `demo`) o de un aviso al usuario que E10 no especifica (duda 375).
