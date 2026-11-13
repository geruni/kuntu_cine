import { ACCESO, type Operacion } from '../api/acceso'

/** Si alguna de las operaciones exige sesión según su x-kc-acceso (duda 48). */
export function exigeSesion(operaciones: readonly Operacion[]): boolean {
  return operaciones.some((op) => ACCESO[op] !== 'publico')
}
