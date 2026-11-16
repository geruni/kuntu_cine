// Verificación local del token del QR (E09 §9.2), igual que el servidor (entradas/dominio.py).
// La firma Ed25519 la verifica @noble/ed25519 (E10 §5): nada de criptografía propia ni de
// Ed25519 con crypto.subtle, que falta en algunos navegadores (G01). noble solo pide a
// crypto.subtle el SHA-512, que sí existe en todos.
//
// La firma prueba que Kuntur emitió la entrada; no que siga vigente: eso lo decide el servidor
// o, sin conexión, el manifiesto y el registro local (decision.ts).
import { verifyAsync } from '@noble/ed25519'

const PREFIJO = 'KC1'
const B64URL = /^[A-Za-z0-9_-]+$/
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const CLAVES = ['e', 'f', 's', 'l', 'a', 't', 'd', 'i', 'm'] as const

/** Carga del QR (E09 §9.1). `e` y `f` en minúsculas, como los ids del manifiesto. */
export interface CargaQR {
  e: string
  f: string
  s: string
  l: number
  a: string
  t: string
  d: number
  i: number
  m: number
}

export type MotivoToken = 'QR_ILEGIBLE' | 'FIRMA_INVALIDA'
export type TokenVerificado = { ok: true; carga: CargaQR; kid: string } | { ok: false; motivo: MotivoToken; kid: string | null }

/** `kid` → llave pública cruda (32 bytes). */
export type Llaves = ReadonlyMap<string, Uint8Array>

export function aB64url(bytes: Uint8Array): string {
  let binario = ''
  for (const b of bytes) binario += String.fromCharCode(b)
  return btoa(binario).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

/**
 * Solo la forma canónica, como el servidor: sin esto, los bits sobrantes del último carácter
 * dejarían varios textos para el mismo token y uno "alterado" seguiría verificando.
 */
export function desdeB64url(texto: string): Uint8Array | null {
  if (!B64URL.test(texto) || texto.length % 4 === 1) return null
  let binario: string
  try {
    binario = atob(texto.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (texto.length % 4)) % 4))
  } catch {
    return null
  }
  const bytes = Uint8Array.from(binario, (c) => c.charCodeAt(0))
  return aB64url(bytes) === texto ? bytes : null
}

function ascii(texto: string): Uint8Array | null {
  const bytes = new Uint8Array(texto.length)
  for (let i = 0; i < texto.length; i++) {
    const c = texto.charCodeAt(i)
    if (c > 0x7f) return null
    bytes[i] = c
  }
  return bytes
}

const entero = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v)

/** Valida los tipos de la carga (E09 §9.2, paso 4). `null` si no es una carga de Kuntur. */
export function leerCarga(bytes: Uint8Array): CargaQR | null {
  if (bytes.some((b) => b > 0x7f)) return null
  let datos: unknown
  try {
    datos = JSON.parse(String.fromCharCode(...bytes))
  } catch {
    return null
  }
  if (!datos || typeof datos !== 'object' || Array.isArray(datos)) return null
  const d = datos as Record<string, unknown>
  const claves = Object.keys(d)
  if (claves.length !== CLAVES.length || claves.some((k, i) => k !== CLAVES[i])) return null
  if (![d.l, d.d, d.i, d.m].every(entero)) return null
  if (![d.e, d.f, d.s, d.a, d.t].every((v) => typeof v === 'string')) return null
  if (!UUID.test(d.e as string) || !UUID.test(d.f as string)) return null
  return {
    e: (d.e as string).toLowerCase(),
    f: (d.f as string).toLowerCase(),
    s: d.s as string,
    l: d.l as number,
    a: d.a as string,
    t: d.t as string,
    d: d.d as number,
    i: d.i as number,
    m: d.m as number,
  }
}

/** E09 §9.2: forma → llave del `kid` → firma → carga. */
export async function verificarToken(token: string, llaves: Llaves): Promise<TokenVerificado> {
  const partes = token.split('.')
  if (partes.length !== 4 || partes[0] !== PREFIJO) return { ok: false, motivo: 'QR_ILEGIBLE', kid: null }
  const [, kid = '', carga = '', firma = ''] = partes
  const publica = llaves.get(kid)
  if (!publica) return { ok: false, motivo: 'FIRMA_INVALIDA', kid }
  const sello = desdeB64url(firma)
  const mensaje = ascii(`${PREFIJO}.${kid}.${carga}`)
  if (!sello || sello.length !== 64 || !mensaje) return { ok: false, motivo: 'FIRMA_INVALIDA', kid }
  let valida: boolean
  try {
    // zip215: false = RFC 8032 estricto, como la verificación del servidor.
    valida = await verifyAsync(sello, mensaje, publica, { zip215: false })
  } catch {
    valida = false
  }
  if (!valida) return { ok: false, motivo: 'FIRMA_INVALIDA', kid }
  const bytes = desdeB64url(carga)
  const leida = bytes && leerCarga(bytes)
  if (!leida) return { ok: false, motivo: 'QR_ILEGIBLE', kid }
  return { ok: true, carga: leida, kid }
}

/** Llaves del manifiesto o de `GET /entradas/llaves-publicas` (base64url) → mapa de bytes. */
export function llavesDesde(lista: readonly { kid: string; clave_publica: string }[]): Map<string, Uint8Array> {
  const mapa = new Map<string, Uint8Array>()
  for (const { kid, clave_publica } of lista) {
    const bytes = desdeB64url(clave_publica)
    if (bytes && bytes.length === 32) mapa.set(kid, bytes)
  }
  return mapa
}
