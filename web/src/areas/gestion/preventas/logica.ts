// Preventas (E07 §5; E05 estados auxiliares; RF-GER-10; RNF-ESP-02), sin React ni red.
import { desdeLocalLima, normalizarEntero } from '../comun/logica'

/** Qué se ofrece según el estado: `programada → abierta → agotada`, `abierta|agotada → cerrada`. */
export function accionesPreventa(estado: string) {
  return {
    editar: estado === 'programada',
    ritmo: estado !== 'cerrada',
    cerrar: estado === 'abierta' || estado === 'agotada',
  }
}

export interface FormPreventa {
  pelicula_id: string
  nombre: string
  inicia_en: string
  ritmo: string
  max_compra: string
  max_cuenta: string
  funcion_ids: string[]
}

export type PedidoPreventa =
  | {
      ok: true
      cuerpo: {
        pelicula_id: string
        nombre: string
        inicia_en: string
        ritmo_admision_por_min: number
        max_asientos_por_compra: number
        max_asientos_por_cuenta: number
        funcion_ids: string[]
      }
    }
  | { ok: false; errores: Record<string, string> }

/** Los límites de E07 §5 (los mismos que revisa el servidor): ritmo 1–5000, por compra 1–10. */
export function armarPreventa(f: FormPreventa): PedidoPreventa {
  const errores: Record<string, string> = {}
  if (!f.pelicula_id) errores.pelicula_id = 'Elige la película.'
  if (!f.nombre.trim()) errores.nombre = 'Ponle un nombre, como «Preventa del estreno».'
  const inicia = desdeLocalLima(f.inicia_en)
  if (!inicia) errores.inicia_en = 'Escribe la fecha y la hora de apertura.'
  const ritmo = normalizarEntero(f.ritmo, 1, 5000)
  if (ritmo === null) errores.ritmo_admision_por_min = 'Un número entero de 1 a 5000 personas por minuto.'
  const porCompra = normalizarEntero(f.max_compra, 1, 10)
  if (porCompra === null) errores.max_asientos_por_compra = 'Un número entero de 1 a 10.'
  const porCuenta = normalizarEntero(f.max_cuenta, 1)
  if (porCuenta === null) errores.max_asientos_por_cuenta = 'Un número entero desde 1.'
  if (f.funcion_ids.length === 0) errores.funcion_ids = 'Elige al menos una función programada de la película.'
  if (Object.keys(errores).length) return { ok: false, errores }
  return {
    ok: true,
    cuerpo: {
      pelicula_id: f.pelicula_id,
      nombre: f.nombre.trim(),
      inicia_en: inicia!,
      ritmo_admision_por_min: ritmo!,
      max_asientos_por_compra: porCompra!,
      max_asientos_por_cuenta: porCuenta!,
      funcion_ids: [...f.funcion_ids],
    },
  }
}
