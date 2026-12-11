// T-055: la Pages Function que reemplaza a nginx en `demo` (web/functions/_proxy.ts).
import { describe, expect, it, vi } from 'vitest'
import { reenviar } from '../../functions/_proxy'

const OPCIONES = { destino: 'https://api.example', ahora: () => 1_733_000_000_123 }

function respuestaFalsa(estado = 200) {
  return vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () => new Response('{}', { status: estado, headers: { 'Set-Cookie': 'kc_sesion=x; Path=/' } }))
}

describe('Pages Function de /api', () => {
  it('pone el origen real y el instante de envío, y pisa los que mande el cliente', async () => {
    const traer = respuestaFalsa()
    const pedido = new Request('https://demo.pages.dev/api/v1/cartelera?a=1', {
      headers: {
        'CF-Connecting-IP': '203.0.113.7',
        'X-KC-Origen': 'falso',
        'X-KC-Enviada': '1',
        'X-KC-Origen-Simulado': 'otro',
        'X-Forwarded-For': '1.1.1.1',
      },
    })
    await reenviar(pedido, { ...OPCIONES, traer })
    const [url, init] = traer.mock.calls[0] as unknown as [string, RequestInit]
    expect(url).toBe('https://api.example/api/v1/cartelera?a=1')
    const h = new Headers(init.headers)
    expect(h.get('x-kc-origen')).toBe('203.0.113.7')
    expect(h.get('x-kc-enviada')).toBe('1733000000.123')
    expect(h.has('x-kc-origen-simulado')).toBe(false)
    expect(h.has('x-forwarded-for')).toBe(false)
  })

  it('responde con las cabeceras de E10 §8 y deja pasar la cookie', async () => {
    const r = await reenviar(new Request('https://demo.pages.dev/api/v1/yo'), { ...OPCIONES, traer: respuestaFalsa() })
    expect(r.headers.get('strict-transport-security')).toContain('max-age=31536000')
    expect(r.headers.get('content-security-policy')).toContain("connect-src 'self'")
    expect(r.headers.get('content-security-policy')).not.toContain('unsafe')
    expect(r.headers.get('x-frame-options')).toBe('DENY')
    expect(r.headers.get('set-cookie')).toContain('kc_sesion=x')
  })

  it('/api/prueba responde 404 sin llamar a Render (CS-35)', async () => {
    const traer = respuestaFalsa()
    for (const ruta of ['/api/prueba', '/api/prueba/reinicio']) {
      const r = await reenviar(new Request(`https://demo.pages.dev${ruta}`, { method: 'POST' }), { ...OPCIONES, traer })
      expect(r.status).toBe(404)
    }
    expect(traer).not.toHaveBeenCalled()
  })

  it('un cuerpo mayor de 1 MB se rechaza con VALIDACION', async () => {
    const traer = respuestaFalsa()
    const pedido = new Request('https://demo.pages.dev/api/v1/compras', {
      method: 'POST',
      headers: { 'content-length': String(2_000_000) },
      body: 'x',
    })
    const r = await reenviar(pedido, { ...OPCIONES, traer })
    expect(r.status).toBe(422)
    expect((await r.json()).codigo).toBe('VALIDACION')
    expect(traer).not.toHaveBeenCalled()
  })

  it('el tiempo agotado es un 504 ERROR_INTERNO; si Render no responde, 502', async () => {
    const agotado = vi.fn(async () => {
      throw new DOMException('t', 'TimeoutError')
    })
    const a = await reenviar(new Request('https://demo.pages.dev/api/v1/cartelera'), { ...OPCIONES, traer: agotado })
    expect(a.status).toBe(504)
    expect((await a.json()).codigo).toBe('ERROR_INTERNO')
    const caido = vi.fn(async () => {
      throw new TypeError('fetch failed https://api.example')
    })
    const c = await reenviar(new Request('https://demo.pages.dev/api/v1/cartelera'), { ...OPCIONES, traer: caido })
    expect(c.status).toBe(502)
    expect(JSON.stringify(await c.json())).not.toContain('api.example')
  })

  it('el SSE no lleva tiempo límite; lo demás, sí', async () => {
    const traer = respuestaFalsa()
    await reenviar(new Request('https://demo.pages.dev/api/v1/eventos'), { ...OPCIONES, traer })
    await reenviar(new Request('https://demo.pages.dev/api/v1/cartelera'), { ...OPCIONES, traer })
    const [sse, normal] = traer.mock.calls.map((c) => (c as unknown as [string, RequestInit])[1])
    expect(sse?.signal).toBeUndefined()
    expect(normal?.signal).toBeInstanceOf(AbortSignal)
  })

  it('/simulador quita el prefijo, como nginx', async () => {
    const traer = respuestaFalsa()
    await reenviar(new Request('https://demo.pages.dev/simulador/pasarela/v1/tokens', { method: 'POST', body: '{}' }), {
      ...OPCIONES,
      destino: 'https://sim.example',
      quitar: '/simulador',
      traer,
    })
    expect(traer.mock.calls[0]?.[0]).toBe('https://sim.example/pasarela/v1/tokens')
  })
})
