import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api, armarUrl, ErrorApi, SinConexion } from '../api/cliente'

function respuesta(estado: number, cuerpo?: unknown, cabeceras: Record<string, string> = {}) {
  return new Response(cuerpo === undefined ? null : JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'Content-Type': 'application/json', ...cabeceras },
  })
}

describe('armarUrl', () => {
  it('reemplaza parámetros de ruta y omite consultas vacías', () => {
    expect(armarUrl('/api/v1/peliculas/{pelicula_id}', { pelicula_id: 'a b' }, { sede_id: 'x', fecha: undefined, q: '' })).toBe(
      '/api/v1/peliculas/a%20b?sede_id=x',
    )
    expect(armarUrl('/api/v1/eventos', {}, { canal: ['funcion:1', 'compra:2'] })).toBe(
      '/api/v1/eventos?canal=funcion%3A1&canal=compra%3A2',
    )
    expect(() => armarUrl('/api/v1/peliculas/{pelicula_id}', {})).toThrow()
  })
})

describe('api', () => {
  const llamadas: { url: string; init: RequestInit }[] = []
  let siguiente: () => Promise<Response>

  beforeEach(() => {
    llamadas.length = 0
    vi.stubGlobal('document', { cookie: 'otra=1; kc_csrf=token%20csrf' })
    vi.stubGlobal('fetch', (url: string, init: RequestInit) => {
      llamadas.push({ url, init })
      return siguiente()
    })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('GET no lleva CSRF ni cuerpo', async () => {
    siguiente = async () => respuesta(200, { items: [] })
    await expect(api.get('/api/v1/sedes')).resolves.toEqual({ items: [] })
    const [{ url, init }] = llamadas as [{ url: string; init: RequestInit }]
    expect(url).toBe('/api/v1/sedes')
    expect(init.method).toBe('GET')
    expect((init.headers as Record<string, string>)['X-KC-CSRF']).toBeUndefined()
    expect(init.credentials).toBe('same-origin')
  })

  it('POST copia kc_csrf en X-KC-CSRF (E10 §2.3) y envía JSON', async () => {
    siguiente = async () => respuesta(202, {})
    await api.post('/api/v1/autenticacion/codigos', { cuerpo: { correo: 'a@b.pe' } })
    const init = llamadas[0]!.init
    const cabeceras = init.headers as Record<string, string>
    expect(cabeceras['X-KC-CSRF']).toBe('token csrf')
    expect(cabeceras['Content-Type']).toBe('application/json')
    expect(init.body).toBe('{"correo":"a@b.pe"}')
  })

  it('204 devuelve undefined', async () => {
    siguiente = async () => new Response(null, { status: 204 })
    await expect(api.delete('/api/v1/autenticacion/sesiones/actual')).resolves.toBeUndefined()
  })

  it('problem+json se convierte en ErrorApi con su código y traza', async () => {
    siguiente = async () =>
      respuesta(422, { codigo: 'CODIGO_INVALIDO', traza_id: 't-1', detalle: 'interno', datos: { x: 1 } })
    const e = await api.post('/api/v1/autenticacion/sesiones', { cuerpo: { correo: 'a@b.pe', codigo: '1' } }).catch((x) => x)
    expect(e).toBeInstanceOf(ErrorApi)
    expect(e).toMatchObject({ estado: 422, codigo: 'CODIGO_INVALIDO', trazaId: 't-1', datos: { x: 1 } })
  })

  it('una respuesta sin cuerpo JSON es ERROR_INTERNO con la traza de la cabecera', async () => {
    siguiente = async () => new Response('Bad Gateway', { status: 502, headers: { 'X-Traza-Id': 't-9' } })
    const e = await api.get('/api/v1/sedes').catch((x) => x)
    expect(e).toMatchObject({ codigo: 'ERROR_INTERNO', trazaId: 't-9' })
  })

  it('sin red es SinConexion, no un código de negocio', async () => {
    siguiente = async () => {
      throw new TypeError('Failed to fetch')
    }
    await expect(api.get('/api/v1/sedes')).rejects.toBeInstanceOf(SinConexion)
  })
})
