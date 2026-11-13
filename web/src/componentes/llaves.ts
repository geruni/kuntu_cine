// Llaves de acceso (WebAuthn, E10 §2.1). @simplewebauthn/browser se carga solo al usarla, para no
// pesar en el paquete inicial.
import { api } from '../api/cliente'
import type { Cuenta } from '../api/tipos'

type Biblioteca = typeof import('@simplewebauthn/browser')
const cargar = (): Promise<Biblioteca> => import('@simplewebauthn/browser')

/** El navegador puede usar llaves de acceso (sin cargar la biblioteca). */
export function admiteLlaves(): boolean {
  return typeof window !== 'undefined' && typeof window.PublicKeyCredential === 'function'
}

/** La persona canceló o el navegador no dejó usar la llave: no es un error del servidor. */
export class LlaveCancelada extends Error {
  constructor() {
    super('llave_cancelada')
    this.name = 'LlaveCancelada'
  }
}

function esCancelacion(e: unknown): boolean {
  const nombre = (e as { name?: string } | null)?.name
  return nombre === 'NotAllowedError' || nombre === 'AbortError' || nombre === 'InvalidStateError'
}

export async function ingresarConLlave(): Promise<Cuenta> {
  const { startAuthentication } = await cargar()
  const opciones = await api.post('/api/v1/autenticacion/passkeys/acceso/opciones', { cuerpo: {} })
  let respuesta
  try {
    respuesta = await startAuthentication({ optionsJSON: opciones as never })
  } catch (e) {
    if (esCancelacion(e)) throw new LlaveCancelada()
    throw e
  }
  return api.post('/api/v1/autenticacion/passkeys/acceso', { cuerpo: respuesta as never })
}

export async function crearLlave(nombre: string): Promise<{ id: string; nombre: string }> {
  const { startRegistration } = await cargar()
  const opciones = await api.post('/api/v1/autenticacion/passkeys/registro/opciones', { cuerpo: {} })
  let respuesta
  try {
    respuesta = await startRegistration({ optionsJSON: opciones as never })
  } catch (e) {
    if (esCancelacion(e)) throw new LlaveCancelada()
    throw e
  }
  return api.post('/api/v1/autenticacion/passkeys/registro', { cuerpo: { ...respuesta, nombre } as never })
}

/** Nombre sugerido para la llave, como "Chrome en Android", a partir del navegador. */
export function nombreSugerido(agente: string = typeof navigator === 'undefined' ? '' : navigator.userAgent): string {
  const navegador = /Edg\//.test(agente)
    ? 'Edge'
    : /Firefox\//.test(agente)
      ? 'Firefox'
      : /Chrome\//.test(agente)
        ? 'Chrome'
        : /Safari\//.test(agente)
          ? 'Safari'
          : 'Navegador'
  const sistema = /Android/.test(agente)
    ? 'Android'
    : /iPhone|iPad/.test(agente)
      ? 'iPhone'
      : /Mac OS X/.test(agente)
        ? 'Mac'
        : /Windows/.test(agente)
          ? 'Windows'
          : /Linux/.test(agente)
            ? 'Linux'
            : 'este dispositivo'
  return `${navegador} en ${sistema}`
}

export const MENSAJE_LLAVE_CANCELADA =
  'No se usó la llave de acceso. Puedes intentarlo otra vez o ingresar con un código por correo.'
