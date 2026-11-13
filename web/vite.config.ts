import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// La PWA (vite-plugin-pwa) y el cliente tipado llegan en T-014.
export default defineConfig({
  plugins: [react()],
  server: {
    // En desarrollo, /api va al proxy local (E11 §2.1).
    proxy: { '/api': { target: 'https://localhost:8443', secure: false } },
  },
})
