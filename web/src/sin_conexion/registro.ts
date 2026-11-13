// Registro del service worker. Una versión nueva espera a que la persona pulse "Actualizar"
// (E12 §7): nunca se recarga sola, por ejemplo durante una compra.
import { Workbox } from 'workbox-window'

export function registrarServiceWorker(alHaberVersionNueva: (actualizar: () => void) => void): void {
  if (!('serviceWorker' in navigator) || import.meta.env.DEV) return
  const wb = new Workbox('/sw.js', { scope: '/' })
  wb.addEventListener('waiting', () => {
    alHaberVersionNueva(() => {
      wb.addEventListener('controlling', () => window.location.reload())
      wb.messageSkipWaiting()
    })
  })
  void wb.register()
}
