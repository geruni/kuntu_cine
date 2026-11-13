import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const startAuthentication = vi.fn()
const startRegistration = vi.fn()
vi.mock('@simplewebauthn/browser', () => ({ startAuthentication, startRegistration }))

const { crearLlave, ingresarConLlave, LlaveCancelada } = await import('../componentes/llaves')
const { mensajeDeError } = await import('../componentes/errores')

describe('llaves de acceso en la web', () => {
  const llamadas: { url: string; cuerpo: unknown }[] = []

  beforeEach(() => {
    llamadas.length = 0
    startAuthentication.mockReset()
    startRegistration.mockReset()
    vi.stubGlobal('document', { cookie: 'kc_csrf=c' })
    vi.stubGlobal('fetch', async (url: string, init: RequestInit) => {
      llamadas.push({ url, cuerpo: init.body ? JSON.parse(String(init.body)) : undefined })
      const cuerpo = url.endsWith('/opciones') ? { challenge: 'abc' } : { id: 'cuenta-1', nombre: 'Llave' }
      return new Response(JSON.stringify(cuerpo), { status: 200, headers: { 'Content-Type': 'application/json' } })
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('ingresar: pide opciones, firma con el autenticador y envía la respuesta tal cual', async () => {
    startAuthentication.mockResolvedValue({ id: 'cred', rawId: 'cred', type: 'public-key', response: {} })
    await expect(ingresarConLlave()).resolves.toMatchObject({ id: 'cuenta-1' })
    expect(startAuthentication).toHaveBeenCalledWith({ optionsJSON: { challenge: 'abc' } })
    expect(llamadas.map((l) => l.url)).toEqual([
      '/api/v1/autenticacion/passkeys/acceso/opciones',
      '/api/v1/autenticacion/passkeys/acceso',
    ])
    expect(llamadas[1]!.cuerpo).toEqual({ id: 'cred', rawId: 'cred', type: 'public-key', response: {} })
  })

  it('crear: agrega el nombre a la respuesta del autenticador', async () => {
    startRegistration.mockResolvedValue({ id: 'cred', rawId: 'cred', type: 'public-key', response: {} })
    await crearLlave('Chrome en Android')
    expect(llamadas[1]).toEqual({
      url: '/api/v1/autenticacion/passkeys/registro',
      cuerpo: { id: 'cred', rawId: 'cred', type: 'public-key', response: {}, nombre: 'Chrome en Android' },
    })
  })

  it('si la persona cancela no se llama al servidor y el mensaje lo explica', async () => {
    startAuthentication.mockRejectedValue(Object.assign(new Error('x'), { name: 'NotAllowedError' }))
    const error = await ingresarConLlave().catch((e: unknown) => e)
    expect(error).toBeInstanceOf(LlaveCancelada)
    expect(llamadas).toHaveLength(1)
    expect(mensajeDeError(error)).toMatch(/^No se usó la llave de acceso/)
  })
})
