# Cómo repetir el recorrido con teclado

Con el entorno local levantado (`make levantar`) y la web compilada:

```bash
cd docs/evidencias/accesibilidad/guiones
ln -s ../../../../pruebas/e2e/node_modules node_modules   # Playwright y las ayudas de pruebas/e2e
KC_SALIDA=/tmp/teclado.json pnpm --dir ../../../../pruebas/e2e exec playwright test \
  --config "$PWD/playwright.config.ts"
rm node_modules
```

`KC_SALIDA` recibe, por pantalla, cada parada del tabulador (rol y nombre), el contorno de foco,
si quedó a la vista y los problemas encontrados. El resumen de la última corrida está en
[`../teclado.md`](../teclado.md).

El guion **reinicia la base de prueba** (`POST /api/prueba/reinicio`, escenario `base`): no lo
corras a la vez que otras pruebas E2E.
