import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { ACCESO } from '../api/acceso'
import { destinoSeguro } from '../areas/cliente/destino'
import { nombreSugerido } from '../componentes/llaves'
import { leerMarkdown } from '../componentes/markdown'
import { exigeSesion } from '../componentes/sesionRequerida'
import { esRutaDeCartelera, esRutaDeEntradas } from '../sin_conexion/caches'

describe('estrategias del service worker (E12 §7)', () => {
  it('entradas: network first', () => {
    expect(esRutaDeEntradas('/api/v1/yo/entradas')).toBe(true)
    expect(esRutaDeEntradas('/api/v1/entradas/0193')).toBe(true)
    expect(esRutaDeEntradas('/api/v1/entradas/0193/reventa')).toBe(false)
  })

  it('cartelera y fichas: stale while revalidate', () => {
    for (const r of ['/api/v1/cartelera', '/api/v1/sedes', '/api/v1/peliculas', '/api/v1/peliculas/0193']) {
      expect(esRutaDeCartelera(r)).toBe(true)
    }
  })

  it('compras, pagos, apartados, fila y eventos: solo red', () => {
    for (const r of ['/api/v1/compras', '/api/v1/compras/1/pagos', '/api/v1/apartados', '/api/v1/filas/general/turnos', '/api/v1/eventos', '/api/v1/yo']) {
      expect(esRutaDeEntradas(r) || esRutaDeCartelera(r)).toBe(false)
    }
  })

  it('el service worker no registra rutas con métodos que modifican', () => {
    const sw = readFileSync(fileURLToPath(new URL('../sin_conexion/sw.ts', import.meta.url)), 'utf-8')
    expect(sw).not.toMatch(/['"](POST|PUT|PATCH|DELETE)['"]/)
    expect(sw).not.toMatch(/BackgroundSync|backgroundSync/)
  })
})

describe('acceso de cada operación (x-kc-acceso)', () => {
  it('las pantallas públicas solo usan operaciones públicas', () => {
    for (const op of [
      'GET /api/v1/sedes',
      'GET /api/v1/cartelera',
      'GET /api/v1/peliculas',
      'GET /api/v1/peliculas/{pelicula_id}',
      'POST /api/v1/autenticacion/codigos',
      'POST /api/v1/autenticacion/sesiones',
      'POST /api/v1/cuentas',
      'GET /api/v1/documentos-legales/{tipo}',
    ] as const) {
      expect(ACCESO[op]).toBe('publico')
    }
    expect(ACCESO['GET /api/v1/yo']).toBe('sesion')
  })

  it('acceso.ts está al día con docs/api/openapi.json', () => {
    const esquema = JSON.parse(readFileSync(fileURLToPath(new URL('../../../docs/api/openapi.json', import.meta.url)), 'utf-8'))
    const esperado: Record<string, string> = {}
    for (const [ruta, ops] of Object.entries(esquema.paths as Record<string, Record<string, { 'x-kc-acceso': string }>>)) {
      for (const [metodo, op] of Object.entries(ops)) {
        if (['get', 'post', 'put', 'patch', 'delete'].includes(metodo)) esperado[`${metodo.toUpperCase()} ${ruta}`] = op['x-kc-acceso']
      }
    }
    expect(ACCESO).toEqual(esperado)
  })
})

describe('destino después de ingresar', () => {
  it('solo rutas internas', () => {
    expect(destinoSeguro('/pelicula/1?sede=2')).toBe('/pelicula/1?sede=2')
    expect(destinoSeguro(null)).toBe('/')
    expect(destinoSeguro('https://otro.sitio')).toBe('/')
    expect(destinoSeguro('//otro.sitio')).toBe('/')
    expect(destinoSeguro('/\\otro.sitio')).toBe('/')
    expect(destinoSeguro('/ingresar?volver=/x')).toBe('/')
  })
})

describe('documentos legales', () => {
  it('lee títulos, párrafos y listas numeradas con líneas que continúan', () => {
    const md = '# Términos\n\nVersión 1.0.\n\n1. Primera\n   sigue aquí.\n2. Segunda\n'
    expect(leerMarkdown(md)).toEqual([
      { tipo: 'titulo', nivel: 1, texto: 'Términos' },
      { tipo: 'parrafo', texto: 'Versión 1.0.' },
      { tipo: 'lista', ordenada: true, items: ['Primera sigue aquí.', 'Segunda'] },
    ])
  })

  it('no interpreta HTML', () => {
    expect(leerMarkdown('<script>x</script>')).toEqual([{ tipo: 'parrafo', texto: '<script>x</script>' }])
  })
})

describe('pantallas con sesión (x-kc-acceso)', () => {
  it('exige sesión si alguna operación no es pública', () => {
    expect(exigeSesion(['GET /api/v1/cartelera', 'GET /api/v1/sedes'])).toBe(false)
    expect(exigeSesion(['GET /api/v1/cartelera', 'GET /api/v1/yo/passkeys'])).toBe(true)
  })

  it('las rutas de llaves de acceso tienen el acceso de E07 §3', () => {
    expect(ACCESO['POST /api/v1/autenticacion/passkeys/registro/opciones']).toBe('cliente')
    expect(ACCESO['POST /api/v1/autenticacion/passkeys/registro']).toBe('cliente')
    expect(ACCESO['POST /api/v1/autenticacion/passkeys/acceso/opciones']).toBe('publico')
    expect(ACCESO['POST /api/v1/autenticacion/passkeys/acceso']).toBe('publico')
    expect(ACCESO['GET /api/v1/yo/passkeys']).toBe('cliente')
    expect(ACCESO['DELETE /api/v1/yo/passkeys/{passkey_id}']).toBe('cliente')
  })
})

describe('nombre sugerido de la llave', () => {
  it.each([
    ['Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36', 'Chrome en Android'],
    ['Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1', 'Safari en iPhone'],
    ['Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0', 'Firefox en Windows'],
    ['Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36 Edg/131.0', 'Edge en Windows'],
    ['', 'Navegador en este dispositivo'],
  ])('%s', (agente, nombre) => {
    expect(nombreSugerido(agente)).toBe(nombre)
  })
})
