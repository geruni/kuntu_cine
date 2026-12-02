// Configuracion para correr recorrido-teclado.spec.ts con el Playwright de pruebas/e2e (ver LEEME.md).
import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: '.',
  timeout: 300_000,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.KC_URL_PUBLICA ?? 'https://localhost:8443',
    ignoreHTTPSErrors: true,
    locale: 'es-PE',
    ...devices['Desktop Chrome'],
    viewport: { width: 360, height: 640 },
    isMobile: true,
    hasTouch: true,
  },
});
