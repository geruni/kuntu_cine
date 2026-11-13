// Pruebas de extremo a extremo (V01 §1). En solicitudes de integracion solo
// Chromium; con KC_E2E_TODOS=1, los tres motores (E11 §5.1, AV-19).
import { defineConfig, devices } from '@playwright/test';

const base = process.env.KC_URL_PUBLICA ?? 'https://localhost:8443';
const celular = { viewport: { width: 360, height: 640 }, isMobile: true, hasTouch: true };

const proyectos = [
  { name: 'chromium', use: { ...devices['Desktop Chrome'], ...celular } },
];
if (process.env.KC_E2E_TODOS === '1') {
  proyectos.push(
    { name: 'firefox', use: { ...devices['Desktop Firefox'], viewport: celular.viewport } as never },
    { name: 'webkit', use: { ...devices['Desktop Safari'], ...celular } },
  );
}

export default defineConfig({
  testDir: './pruebas',
  timeout: 120_000,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: base,
    ignoreHTTPSErrors: true,
    locale: 'es-PE',
    trace: 'retain-on-failure',
  },
  projects: proyectos,
});
