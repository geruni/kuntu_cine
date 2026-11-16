import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// E12 §7: aplicación instalable; service worker con injectManifest (src/sin_conexion/sw.ts).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '..', 'KC_')
  const publica = env.KC_URL_PUBLICA ?? 'https://localhost:8443'
  return {
    // El navegador tokeniza la tarjeta o el Yape directo en la pasarela (E08 §5.1) con la clave
    // PÚBLICA. Solo esa variable entra al paquete: `envPrefix` expondría también la secreta.
    define: { __KC_PASARELA_CLAVE_PUBLICA__: JSON.stringify(env.KC_PASARELA_CLAVE_PUBLICA ?? '') },
    plugins: [
      react(),
      VitePWA({
        strategies: 'injectManifest',
        srcDir: 'src/sin_conexion',
        filename: 'sw.ts',
        registerType: 'prompt',
        injectRegister: false,
        manifestFilename: 'manifest.webmanifest',
        injectManifest: { globPatterns: ['**/*.{js,css,html,png,svg,woff2,webmanifest}'] },
        manifest: {
          name: 'Kuntur Cines',
          short_name: 'Kuntur',
          description: 'Cartelera, horarios y entradas de Kuntur Cines.',
          lang: 'es-PE',
          dir: 'ltr',
          start_url: '/',
          scope: '/',
          display: 'standalone',
          orientation: 'portrait',
          background_color: '#eeeae2',
          theme_color: '#eeeae2',
          icons: [
            { src: '/iconos/icono-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
            { src: '/iconos/icono-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
            { src: '/iconos/icono-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          ],
        },
      }),
    ],
    build: { target: 'es2022' },
    server: {
      // `pnpm dev` contra el entorno levantado (duda 63). La API exige Origin = KC_URL_PUBLICA en
      // las peticiones que modifican (E10 §2.3), así que el proxy de Vite la reescribe.
      proxy: {
        '/api': { target: publica, secure: false, headers: { Origin: publica } },
        '/simulador': { target: publica, secure: false },
      },
    },
  }
})
