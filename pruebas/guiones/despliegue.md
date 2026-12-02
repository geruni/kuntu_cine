# Despliegue (T-055): CA-RNF-OPE-02-1 y 02-2

## Prueba de humo automática

```bash
cd pruebas/e2e
KC_URL_DEMO=https://<proyecto>.pages.dev pnpm exec playwright test fase8-humo-demo
# compra completa: además una cuenta de cliente ya registrada en demo
KC_URL_DEMO=... KC_DEMO_SESION=<cookie kc_sesion> KC_DEMO_CSRF=<cookie kc_csrf> pnpm exec playwright test fase8-humo-demo
```

## CA-RNF-OPE-02-1 (despliegue sin intervención)

1. Integrar en `main` un cambio pequeño con todas las pruebas en verde. Anotar el commit.
2. Ver que `despliegue.yml` corre solo después de `ci` y termina en verde; la versión nueva
   responde en `demo`.
3. Integrar (en una rama de práctica) un cambio con una prueba en rojo: `ci` falla y
   `despliegue.yml` no corre. Revertir.
4. Evidencia en `docs/evidencias/despliegue/` (un `.md` que diga "CA-RNF-OPE-02-1" con los dos
   enlaces a las ejecuciones y capturas).

## CA-RNF-OPE-02-2 (PC limpia)

1. Una PC (o máquina virtual) con solo Docker, git, uv y pnpm. Clonar el repositorio.
2. `make preparar && make levantar`. Anotar el tiempo total.
3. `curl -k https://localhost:8443/api/v1/salud/listo` → 200; la cartelera de la web muestra
   las películas semilla; `cd pruebas && uv run pytest aceptacion -m "fase1 and not lento"` pasa.
4. Evidencia: un `.md` que diga "CA-RNF-OPE-02-2" en `docs/evidencias/despliegue/`.
