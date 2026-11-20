// Qué puede abrir la persona, según el acceso de cada operación (x-kc-acceso de openapi.json,
// generado en api/acceso.ts) y los permisos que `GET /yo` da para su rol (T-051). La web nunca
// compara roles: la tabla rol → permiso vive solo en el servidor (cuentas/permisos.py), que además
// vuelve a comprobar cada ruta. Esto solo decide qué pantallas y botones se muestran.
import { ACCESO, type Operacion } from '../api/acceso'
import type { Cuenta } from '../api/tipos'

type ConPermisos = Pick<Cuenta, 'tipo'> & { permisos?: string[] | null }

/** Si la cuenta puede usar esa operación. Sin cuenta, solo las públicas. */
export function puede(cuenta: ConPermisos | null | undefined, operacion: Operacion): boolean {
  const acceso: string = ACCESO[operacion]
  if (acceso === 'publico') return true
  if (!cuenta) return false
  if (acceso === 'sesion' || acceso === 'sesion_sin_mfa') return true
  if (acceso === 'cliente') return cuenta.tipo === 'cliente'
  if (acceso.startsWith('permiso:')) return (cuenta.permisos ?? []).includes(acceso.slice('permiso:'.length))
  return false
}

/** Si puede alguna de las operaciones (una pantalla que reúne varias, como "Funciones"). */
export function puedeAlguna(cuenta: ConPermisos | null | undefined, operaciones: readonly Operacion[]): boolean {
  return operaciones.some((op) => puede(cuenta, op))
}
