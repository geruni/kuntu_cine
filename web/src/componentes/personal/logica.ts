// Lógica del ingreso del personal, sin React, para probarla con Vitest.
import { ErrorApi } from '../../api/cliente'
import { mensajeDeError } from '../errores'

/** Quita espacios y guiones: algunas aplicaciones muestran "123 456". */
export const normalizarCodigo = (texto: string) => texto.replace(/[\s-]/g, '')

export const codigoTotpValido = (codigo: string) => /^\d{6}$/.test(codigo)

/**
 * `CODIGO_INVALIDO` significa cosas distintas en cada paso (E07 §3): la contraseña o el código
 * TOTP. El mensaje de E12 §6 para ese código habla del correo del cliente, así que aquí se dice
 * qué pasó con las palabras del paso (duda 62: misma plantilla).
 */
export function mensajeIngresoPersonal(error: unknown, paso: 'contrasena' | 'codigo'): string {
  if (error instanceof ErrorApi) {
    if (error.codigo === 'CODIGO_INVALIDO') {
      return paso === 'contrasena'
        ? 'El correo o la contraseña no son correctos. Revísalos e inténtalo de nuevo.'
        : 'El código no es correcto o ya cambió. Escribe el código que tu aplicación muestra ahora.'
    }
    if (error.codigo === 'ESTADO_INVALIDO') {
      return 'Tu segundo factor ya estaba configurado. Vuelve a la contraseña e ingresa con el código de tu aplicación.'
    }
  }
  return mensajeDeError(error)
}
