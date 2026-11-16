// Cámara y lectura del QR en el navegador. Cada cuadro del video se decodifica aquí con jsQR:
// ninguna imagen sale del dispositivo. BarcodeDetector no existe en Firefox ni en WebKit, por eso
// se usa un decodificador en JavaScript que funciona igual en los tres.
import jsQR from 'jsqr'

export async function abrirCamara(video: HTMLVideoElement): Promise<MediaStream> {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('sin cámara')
  let flujo: MediaStream
  try {
    flujo = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
    })
  } catch (e) {
    // Algunas cámaras (y WebKit sin cámara trasera) rechazan las preferencias: se pide cualquiera.
    if (!(e instanceof DOMException) || e.name !== 'OverconstrainedError') throw e
    flujo = await navigator.mediaDevices.getUserMedia({ audio: false, video: true })
  }
  video.srcObject = flujo
  video.muted = true
  video.playsInline = true
  await video.play().catch(() => undefined)
  return flujo
}

export function cerrarCamara(flujo: MediaStream | null, video: HTMLVideoElement | null): void {
  for (const pista of flujo?.getTracks() ?? []) pista.stop()
  if (video) video.srcObject = null
}

/** Cada cuánto se mira un cuadro. jsQR tarda unas decenas de ms en un celular. */
const PAUSA_MS = 60
/** Cuadros más grandes se reducen: jsQR es lineal en píxeles y el QR sigue legible. */
const LADO_MAX = 800

/**
 * Lee cuadros hasta que se detenga. `alLeer` recibe el texto del QR o `null` si el cuadro no tiene
 * ninguno (así quien llama sabe que la persona retiró la entrada). Devuelve la función que detiene.
 */
export function leerCuadros(video: HTMLVideoElement, alLeer: (texto: string | null) => void): () => void {
  const lienzo = document.createElement('canvas')
  const g = lienzo.getContext('2d', { willReadFrequently: true })
  let activo = true
  let espera: ReturnType<typeof setTimeout> | null = null

  const vuelta = () => {
    if (!activo) return
    try {
      const w = video.videoWidth
      const h = video.videoHeight
      if (g && w > 0 && h > 0 && video.readyState >= 2) {
        const escala = Math.min(1, LADO_MAX / Math.max(w, h))
        lienzo.width = Math.round(w * escala)
        lienzo.height = Math.round(h * escala)
        g.drawImage(video, 0, 0, lienzo.width, lienzo.height)
        const cuadro = g.getImageData(0, 0, lienzo.width, lienzo.height)
        const codigo = jsQR(cuadro.data, cuadro.width, cuadro.height, { inversionAttempts: 'dontInvert' })
        alLeer(codigo?.data ? codigo.data : null)
      }
    } catch {
      // Un cuadro que no se pudo leer (p. ej. el video aún no tiene datos) se salta.
    }
    espera = setTimeout(vuelta, PAUSA_MS)
  }
  espera = setTimeout(vuelta, 0)
  return () => {
    activo = false
    if (espera) clearTimeout(espera)
  }
}
