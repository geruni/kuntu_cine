# Guiones manuales de la fase 8

Lo que no puede hacer una prueba automática: necesita a una persona, un entorno que todavía no
existe (`demo`, el perfil `obs`) o una acción destructiva. Cada guion dice qué evidencia dejar y
dónde; `aceptacion/test_fase8_documentos.py` comprueba que esa evidencia exista.

| Guion | Criterios | Evidencia |
|---|---|---|
| [observabilidad.md](observabilidad.md) | CA-RNF-OPE-01-1, 01-2, 03-1 | `docs/evidencias/observabilidad/` |
| [despliegue.md](despliegue.md) | CA-RNF-OPE-02-1, 02-2 | `docs/evidencias/despliegue/` |
| [simulacro-respaldo.md](simulacro-respaldo.md) | CA-RNF-FIA-04-1 | `docs/evidencias/respaldo/` |
| [usabilidad-sus.md](usabilidad-sus.md) | CA-RNF-USA-02-1 | `docs/evidencias/usabilidad/sus.md` |
| [accesibilidad-manual.md](accesibilidad-manual.md) | CA-RNF-USA-03-1, 03-2 (parte manual de E12 §5) | `docs/evidencias/accesibilidad/` |
| [mutacion.md](mutacion.md) | CA-RNF-MAN-03-1 | `docs/evidencias/mutacion/` |
