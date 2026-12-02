# gitleaks: los tres hallazgos del historial (CA-RNF-SEG-06-1)

Revisado en T-054 (2026-12-02) con gitleaks 8.30.1 (`gitleaks git --redact`, 117 commits). Antes de la revisión: 3 hallazgos, todos de la regla `generic-api-key`. Ninguno es un secreto: no se reescribió el historial ni hubo que rotar nada. Las tres huellas están en `.gitleaksignore`, cada una con su razón encima.

| Huella (commit:archivo:regla:línea) | Commit | Qué es | Por qué no es un secreto |
|---|---|---|---|
| `1ca49d7f…:web/src/pruebas/compra.test.ts:generic-api-key:292` | T-028 (2026-11-15) | Constante `token` de una prueba del dibujo del QR | Es un token QR de mentira: su carga decodificada es `{"e":"01a1ddbd"}` y su firma no sale de ninguna llave del sistema (las llaves de firma se generan por entorno y no se confirman) |
| `76547ddd…:servidor/kuntur/cuentas/esquemas.py:generic-api-key:106` | T-015 (2026-11-13) | `alias="authenticatorAttachment"` | Falso positivo: es el nombre de un campo de la norma WebAuthn |
| `20fc7324…:servidor/pruebas/unitarias/plataforma/test_registros.py:generic-api-key:41` | T-002 (2026-11-13) | `"token kc_sesion=…"` en una lista de textos de prueba | Cookie inventada para probar que el filtro de registros la borra (E10 §7.3); nunca fue una sesión |

**Cómo se revisó sin imprimir los valores:** informe con `--redact`; el contexto se leyó con `git show <commit>:<archivo>` recortando toda cadena larga a sus seis primeros caracteres, y la carga del token QR se decodificó sin mostrar la firma.

**Después:** `gitleaks git --redact --exit-code 1 .` → `no leaks found` (código 0). El informe crudo de la última corrida es `gitleaks.json` (lista vacía).

`gitleaks dir` sobre la carpeta de trabajo (no lo usa la prueba) encuentra además `.env` y `infra/nginx/certs/local-key.pem`: los dos están en `.gitignore` y nunca entraron al historial; son las llaves locales que genera `make preparar`.

**Prueba de la regla:** `servidor/pruebas/unitarias/seguridad/test_endurecimiento.py::test_cada_huella_de_gitleaksignore_lleva_su_razon` falla si alguien agrega una huella sin comentario.
