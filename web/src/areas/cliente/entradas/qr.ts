// Dibujo del QR de una entrada en el dispositivo (E12 §7): el `token_qr` se codifica aquí, sin
// pedir una imagen al servidor, así que funciona sin conexión.
import { encode } from 'uqr'

/** Módulos de margen blanco alrededor (la norma pide 4 para que los lectores lo encuentren). */
export const MARGEN = 4

export interface MatrizQr {
  /** Lado en módulos, margen incluido. */
  lado: number
  /** Trazo SVG de los módulos oscuros, en unidades de módulo. */
  camino: string
}

/** Junta los módulos oscuros de cada fila en tramos: un solo `<path>` liviano. */
export function caminoDeMatriz(filas: readonly (readonly boolean[])[]): string {
  const partes: string[] = []
  filas.forEach((fila, y) => {
    let x = 0
    while (x < fila.length) {
      if (!fila[x]) {
        x++
        continue
      }
      const inicio = x
      while (x < fila.length && fila[x]) x++
      partes.push(`M${inicio} ${y}h${x - inicio}v1h${inicio - x}z`)
    }
  })
  return partes.join('')
}

/** Corrección de errores M (15 %): aguanta una pantalla rayada o con reflejos en la puerta. */
export function matrizQr(texto: string): MatrizQr {
  const qr = encode(texto, { ecc: 'M', border: MARGEN })
  return { lado: qr.size, camino: caminoDeMatriz(qr.data) }
}

/**
 * Píxeles por módulo: siempre enteros. Si el navegador reescala el SVG a un tamaño fraccionario
 * (p. ej. 77 módulos en 298 px), los bordes se suavizan y un lector puede no encontrarlo. Con
 * 288 px como máximo cabe sin reescalar en la tarjeta de un celular de 320 px de ancho.
 */
export const pixelesPorModulo = (lado: number) => Math.max(2, Math.min(5, Math.floor(288 / lado)))
