// Lector de puerta (E09 §9.2 y §10.2, E12 §8). Lógica pura y el motor con una red falsa.
// G01 pide la "tabla de decisión sin conexión completa": está en `describe('decisión sin conexión')`.
import { keygenAsync, signAsync } from '@noble/ed25519'
import { describe, expect, it } from 'vitest'

import { ErrorApi, SinConexion } from '../api/cliente'
import type { Dispositivo, Manifiesto, ResultadoValidacion } from '../api/tipos'
import type { Guardado, SesionLector } from '../areas/puerta/almacen'
import {
  aplicarCambios,
  claveAsiento,
  confirmados,
  decidirSinConexion,
  desdeManifiesto,
  formatoHlc,
  loteParaSincronizar,
  MAX_LOTE,
  pendienteBienFormado,
  siguienteHlc,
  verificarSinConexion,
  type EntradaLocal,
  type EstadoLocal,
  type FuncionLocal,
  type Pendiente,
} from '../areas/puerta/decision'
import { LIMITE_VALIDACION_MS, MotorLector, type Red } from '../areas/puerta/motor'
import { franjas, nombreFuncion, textoConexion, textoDocumento, textoResultado, type DatosResultado } from '../areas/puerta/textos'
import { aB64url, desdeB64url, leerCarga, llavesDesde, verificarToken, type CargaQR } from '../areas/puerta/token'
import { esRutaDeCartelera, esRutaDeEntradas } from '../sin_conexion/caches'

const MIN = 60_000
const F = '0193a5b2-7c3e-7d4f-8a1b-000000000f01'
const F2 = '0193a5b2-7c3e-7d4f-8a1b-000000000f02'
const E = '0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6071'
const E2 = '0193a5b2-7c3e-7d4f-8a1b-2c3d4e5f6072'
const DISP = '0193a5b2-7c3e-7d4f-8a1b-00000000d001'
// 2026-11-19 19:30 de Lima; el manifiesto se bajó a las 19:02.
const INICIO = Date.parse('2026-11-19T19:30:00-05:00')
const GENERADO = Date.parse('2026-11-19T19:02:00-05:00')
const TERMINA = Date.parse('2026-11-19T21:30:00-05:00')
const AHORA = INICIO - 10 * MIN

const carga = (x: Partial<CargaQR> = {}): CargaQR => ({
  e: E,
  f: F,
  s: 'LOL',
  l: 3,
  a: 'F-12',
  t: 'AD',
  d: 0,
  i: INICIO / 1000,
  m: (GENERADO - 3600_000) / 1000,
  ...x,
})

const entrada = (x: Partial<EntradaLocal> = {}): EntradaLocal => ({
  id: E,
  asiento_etiqueta: 'F-12',
  estado: 'vigente',
  tipo_entrada: 'adulto',
  requiere_documento: false,
  fuera: false,
  ...x,
})

const funcion = (entradas: EntradaLocal[], x: Partial<FuncionLocal> = {}): FuncionLocal => ({
  id: F,
  sede_codigo: 'LOL',
  sala_numero: 3,
  pelicula_titulo: 'Los Andes en llamas',
  clasificacion: 'APT',
  inicia_en: new Date(INICIO).toISOString(),
  termina_en: new Date(TERMINA).toISOString(),
  generado_ms: GENERADO,
  entradas: Object.fromEntries(entradas.map((e) => [e.id, e])),
  ...x,
})

const estado = (x: Partial<EstadoLocal> = {}, entradas: EntradaLocal[] = [entrada()]): EstadoLocal => ({
  sedeCodigo: 'LOL',
  activas: [F],
  abreMinAntes: 30,
  cierraMinDespues: 30,
  manifiesto: { [F]: funcion(entradas) },
  usadas: {},
  asientos: {},
  ...x,
})

const motivo = (d: ReturnType<typeof decidirSinConexion>) => (d.resultado === 'rechazada' ? d.motivo : 'ACEPTADA')

// --- firma (E09 §9.2) -------------------------------------------------------------------------

const enc = new TextEncoder()
const json = (c: Record<string, unknown>) => enc.encode(JSON.stringify(c))

async function firmar(cargaBytes: Uint8Array, kid: string, secreta: Uint8Array): Promise<string> {
  const mensaje = `KC1.${kid}.${aB64url(cargaBytes)}`
  return `${mensaje}.${aB64url(await signAsync(enc.encode(mensaje), secreta))}`
}

async function llaves() {
  const k1 = await keygenAsync()
  const otra = await keygenAsync()
  const mapa = new Map([['k1', k1.publicKey]])
  return { k1, otra, mapa }
}

describe('verificación del token (E09 §9.2)', () => {
  it('acepta un token bien firmado y devuelve la carga', async () => {
    const { k1, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k1', k1.secretKey)
    const r = await verificarToken(token, mapa)
    expect(r).toEqual({ ok: true, carga: carga(), kid: 'k1' })
  })

  it('token alterado (otro asiento con la firma original) → FIRMA_INVALIDA', async () => {
    const { k1, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k1', k1.secretKey)
    const [pre, kid, , firma] = token.split('.')
    const alterado = `${pre}.${kid}.${aB64url(json({ ...carga({ a: 'Z-99' }) }))}.${firma}`
    expect(await verificarToken(alterado, mapa)).toMatchObject({ ok: false, motivo: 'FIRMA_INVALIDA' })
  })

  it('firmado con otra llave → FIRMA_INVALIDA', async () => {
    const { otra, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k1', otra.secretKey)
    expect(await verificarToken(token, mapa)).toMatchObject({ ok: false, motivo: 'FIRMA_INVALIDA' })
  })

  it('kid desconocido → FIRMA_INVALIDA (y dice qué kid era)', async () => {
    const { k1, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k9', k1.secretKey)
    expect(await verificarToken(token, mapa)).toEqual({ ok: false, motivo: 'FIRMA_INVALIDA', kid: 'k9' })
  })

  it('firma en base64url no canónico (bits sobrantes cambiados) → FIRMA_INVALIDA', async () => {
    const { k1, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k1', k1.secretKey)
    const alfabeto = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
    const ultimo = token.at(-1)!
    const otro = alfabeto[alfabeto.indexOf(ultimo) ^ 1]!
    const raro = token.slice(0, -1) + otro
    // Los dos textos dan los mismos 64 bytes; solo el canónico vale.
    expect(desdeB64url(raro.split('.')[3]!)).toBeNull()
    expect(await verificarToken(raro, mapa)).toMatchObject({ ok: false, motivo: 'FIRMA_INVALIDA' })
  })

  it('firma de largo distinto de 64 bytes → FIRMA_INVALIDA', async () => {
    const { k1, mapa } = await llaves()
    const token = await firmar(json({ ...carga() }), 'k1', k1.secretKey)
    const corta = token.split('.').slice(0, 3).join('.') + '.' + aB64url(new Uint8Array(32))
    expect(await verificarToken(corta, mapa)).toMatchObject({ ok: false, motivo: 'FIRMA_INVALIDA' })
  })

  it('lo que no tiene forma de token → QR_ILEGIBLE', async () => {
    const { mapa } = await llaves()
    for (const texto of ['https://kuntur.example', 'KC2.k1.a.b', 'KC1.k1.a', 'KC1.k1.a.b.c', '']) {
      expect(await verificarToken(texto, mapa)).toMatchObject({ ok: false, motivo: 'QR_ILEGIBLE' })
    }
  })

  it('firma válida sobre una carga que no es de Kuntur → QR_ILEGIBLE', async () => {
    const { k1, mapa } = await llaves()
    const malas: Uint8Array[] = [
      enc.encode('no es json'),
      json({ f: F, e: E, s: 'LOL', l: 3, a: 'F-12', t: 'AD', d: 0, i: 1, m: 1 }), // otro orden
      json({ ...carga(), l: '3' }), // tipo
      json({ ...carga(), d: 1.5 }),
      json({ ...carga(), e: 'no-es-uuid' }),
      json({ ...carga(), x: 1 }),
    ]
    for (const bytes of malas) {
      expect(await verificarToken(await firmar(bytes, 'k1', k1.secretKey), mapa)).toMatchObject({
        ok: false,
        motivo: 'QR_ILEGIBLE',
      })
    }
  })

  it('leerCarga pasa los ids a minúsculas; llavesDesde descarta llaves que no miden 32 bytes', async () => {
    expect(leerCarga(json({ ...carga({ e: E.toUpperCase() }) }))?.e).toBe(E)
    const { k1 } = await llaves()
    const mapa = llavesDesde([
      { kid: 'k1', clave_publica: aB64url(k1.publicKey) },
      { kid: 'k2', clave_publica: aB64url(new Uint8Array(31)) },
      { kid: 'k3', clave_publica: 'no=b64' },
    ])
    expect([...mapa.keys()]).toEqual(['k1'])
  })
})

// --- decisión sin conexión (E09 §10.2, paso 3) ------------------------------------------------

describe('decisión sin conexión: ingreso', () => {
  const casos: [string, EstadoLocal, Partial<CargaQR>, number, string][] = [
    ['vigente → aceptar', estado(), {}, AHORA, 'ACEPTADA'],
    ['otra sede', estado(), { s: 'SMG' }, AHORA, 'OTRA_SEDE'],
    ['lector sin sede conocida', estado({ sedeCodigo: null }), {}, AHORA, 'OTRA_SEDE'],
    ['la sede va antes que la función', estado(), { s: 'SMG', f: F2 }, AHORA, 'OTRA_SEDE'],
    ['función no activa', estado(), { f: F2 }, AHORA, 'OTRA_FUNCION'],
    ['antes de abrir el ingreso', estado(), {}, INICIO - 30 * MIN - 1, 'FUERA_DE_HORARIO'],
    ['justo al abrir (borde incluido)', estado(), {}, INICIO - 30 * MIN, 'ACEPTADA'],
    ['justo al cerrar (borde incluido)', estado(), {}, INICIO + 30 * MIN, 'ACEPTADA'],
    ['después de cerrar', estado(), {}, INICIO + 30 * MIN + 1, 'FUERA_DE_HORARIO'],
    ['el horario va antes que el estado', estado({}, [entrada({ estado: 'anulada' })]), {}, INICIO + 31 * MIN, 'FUERA_DE_HORARIO'],
    ['anulada en el manifiesto', estado({}, [entrada({ estado: 'anulada' })]), {}, AHORA, 'ENTRADA_ANULADA'],
    ['en reventa en el manifiesto', estado({}, [entrada({ estado: 'en_reventa' })]), {}, AHORA, 'ENTRADA_EN_REVENTA'],
    ['vencida en el manifiesto', estado({}, [entrada({ estado: 'vencida' })]), {}, AHORA, 'ENTRADA_VENCIDA'],
    ['usada en el manifiesto', estado({}, [entrada({ estado: 'usada' })]), {}, AHORA, 'ENTRADA_YA_USADA'],
    [
      'usada en el manifiesto aunque tenga salida',
      estado({}, [entrada({ estado: 'usada', fuera: true })]),
      {},
      AHORA,
      'ENTRADA_YA_USADA',
    ],
    ['no está y se emitió antes de la descarga', estado({}, []), {}, AHORA, 'ENTRADA_DESCONOCIDA'],
    ['no está y se emitió el segundo anterior a la descarga', estado({}, []), { m: GENERADO / 1000 - 1 }, AHORA, 'ENTRADA_DESCONOCIDA'],
    ['no está y se emitió después (RN-39)', estado({}, []), { m: GENERADO / 1000 + 1 }, AHORA, 'ACEPTADA'],
    // m es el segundo truncado: con m = generado_en pudo emitirse después (duda 181).
    ['no está y se emitió en el mismo segundo que la descarga', estado({}, []), { m: GENERADO / 1000 }, AHORA, 'ACEPTADA'],
    [
      'no está, mismo segundo pero la descarga fue 0,7 s después: pudo emitirse después',
      estado({ manifiesto: { [F]: funcion([], { generado_ms: GENERADO + 700 }) } }, []),
      { m: GENERADO / 1000 },
      AHORA,
      'ACEPTADA',
    ],
    [
      'no está y la descarga fue 1 s después del segundo de emisión',
      estado({ manifiesto: { [F]: funcion([], { generado_ms: GENERADO + 1000 }) } }, []),
      { m: GENERADO / 1000 },
      AHORA,
      'ENTRADA_DESCONOCIDA',
    ],
    ['función activa sin manifiesto guardado', estado({ manifiesto: {} }), { m: GENERADO / 1000 + 1 }, AHORA, 'ENTRADA_DESCONOCIDA'],
    ['vigente en el manifiesto pero ya usada aquí', estado({ usadas: { [E]: { fuera: false, en_ms: AHORA - MIN } } }), {}, AHORA, 'ENTRADA_YA_USADA'],
    ['emitida después y ya usada aquí', estado({ usadas: { [E]: { fuera: false, en_ms: AHORA - MIN } } }, []), { m: GENERADO / 1000 + 1 }, AHORA, 'ENTRADA_YA_USADA'],
    ['su asiento ya entró con otra entrada', estado({ asientos: { [claveAsiento(F, 'F-12')]: E2 } }), {}, AHORA, 'ASIENTO_YA_INGRESADO'],
    ['otro asiento de la misma función ocupado no importa', estado({ asientos: { [claveAsiento(F, 'F-13')]: E2 } }), {}, AHORA, 'ACEPTADA'],
  ]
  it.each(casos)('%s', (_, est, c, ahora, esperado) => {
    expect(motivo(decidirSinConexion(est, carga(c), 'ingreso', ahora))).toBe(esperado)
  })

  it('al aceptar guarda la entrada en usadas y el asiento, con la hora', () => {
    const d = decidirSinConexion(estado(), carga(), 'ingreso', AHORA)
    expect(d).toEqual({
      resultado: 'aceptada',
      cambios: { usada: [E, { fuera: false, en_ms: AHORA }], asiento: [claveAsiento(F, 'F-12'), E] },
    })
  })

  it('"YA USADA" lleva la hora en que la usó este lector', () => {
    const d = decidirSinConexion(estado({ usadas: { [E]: { fuera: false, en_ms: AHORA - MIN } } }), carga(), 'ingreso', AHORA)
    expect(d).toEqual({ resultado: 'rechazada', motivo: 'ENTRADA_YA_USADA', usadaEnMs: AHORA - MIN })
  })
})

describe('decisión sin conexión: salida y reingreso (§10.1 con usadas[e].fuera)', () => {
  const dentro = { [E]: { fuera: false, en_ms: AHORA } }
  const afuera = { [E]: { fuera: true, en_ms: AHORA } }
  const casos: [string, 'salida' | 'reingreso', EstadoLocal, Partial<CargaQR>, number, string][] = [
    ['salida de una que entró aquí', 'salida', estado({ usadas: dentro }), {}, AHORA, 'ACEPTADA'],
    ['salida de una usada según el manifiesto', 'salida', estado({}, [entrada({ estado: 'usada' })]), {}, AHORA, 'ACEPTADA'],
    ['salida sin límite de hora', 'salida', estado({ usadas: dentro }), {}, TERMINA + 60 * MIN, 'ACEPTADA'],
    ['salida de una vigente', 'salida', estado(), {}, AHORA, 'ENTRADA_NO_INGRESADA'],
    ['salida de una que ya salió aquí', 'salida', estado({ usadas: afuera }), {}, AHORA, 'ENTRADA_NO_INGRESADA'],
    ['salida de una afuera según el manifiesto', 'salida', estado({}, [entrada({ estado: 'usada', fuera: true })]), {}, AHORA, 'ENTRADA_NO_INGRESADA'],
    ['salida de una anulada', 'salida', estado({}, [entrada({ estado: 'anulada' })]), {}, AHORA, 'ENTRADA_NO_INGRESADA'],
    ['salida de una que no está', 'salida', estado({}, []), {}, AHORA, 'ENTRADA_NO_INGRESADA'],
    ['lo de este lector manda sobre el manifiesto', 'salida', estado({ usadas: dentro }, [entrada({ estado: 'usada', fuera: true })]), {}, AHORA, 'ACEPTADA'],
    ['salida de otra sede', 'salida', estado({ usadas: dentro }), { s: 'SMG' }, AHORA, 'OTRA_SEDE'],
    ['salida de otra función', 'salida', estado({ usadas: dentro }), { f: F2 }, AHORA, 'OTRA_FUNCION'],
    ['reingreso de una que salió aquí', 'reingreso', estado({ usadas: afuera }), {}, AHORA, 'ACEPTADA'],
    ['reingreso de una afuera según el manifiesto', 'reingreso', estado({}, [entrada({ estado: 'usada', fuera: true })]), {}, AHORA, 'ACEPTADA'],
    ['reingreso justo a termina_en (incluido)', 'reingreso', estado({ usadas: afuera }), {}, TERMINA, 'ACEPTADA'],
    ['reingreso después de termina_en', 'reingreso', estado({ usadas: afuera }), {}, TERMINA + 1, 'FUERA_DE_HORARIO'],
    ['reingreso tarde: el horario va antes que el estado', 'reingreso', estado(), {}, TERMINA + 1, 'FUERA_DE_HORARIO'],
    ['reingreso sin salida', 'reingreso', estado({ usadas: dentro }), {}, AHORA, 'SIN_SALIDA_REGISTRADA'],
    ['reingreso de una vigente', 'reingreso', estado(), {}, AHORA, 'SIN_SALIDA_REGISTRADA'],
    ['reingreso de otra sede', 'reingreso', estado({ usadas: afuera }), { s: 'SMG' }, AHORA, 'OTRA_SEDE'],
    ['reingreso de otra función', 'reingreso', estado({ usadas: afuera }), { f: F2 }, AHORA, 'OTRA_FUNCION'],
  ]
  it.each(casos)('%s', (_, tipo, est, c, ahora, esperado) => {
    expect(motivo(decidirSinConexion(est, carga(c), tipo, ahora))).toBe(esperado)
  })

  it('ingreso → salida → reingreso → salida, y un segundo ingreso se rechaza', () => {
    let est = estado()
    const paso = (tipo: 'ingreso' | 'salida' | 'reingreso', ahora: number) => {
      const d = decidirSinConexion(est, carga(), tipo, ahora)
      if (d.resultado === 'aceptada') est = aplicarCambios(est, d.cambios)
      return motivo(d)
    }
    expect(paso('ingreso', AHORA)).toBe('ACEPTADA')
    expect(est.usadas[E]).toEqual({ fuera: false, en_ms: AHORA })
    expect(paso('salida', AHORA + MIN)).toBe('ACEPTADA')
    expect(est.usadas[E]).toEqual({ fuera: true, en_ms: AHORA }) // se conserva la hora del ingreso
    expect(paso('salida', AHORA + 2 * MIN)).toBe('ENTRADA_NO_INGRESADA')
    expect(paso('reingreso', AHORA + 3 * MIN)).toBe('ACEPTADA')
    expect(paso('reingreso', AHORA + 4 * MIN)).toBe('SIN_SALIDA_REGISTRADA')
    expect(paso('ingreso', AHORA + 5 * MIN)).toBe('ENTRADA_YA_USADA')
  })
})

describe('verificación de RF-ING-05 sin conexión', () => {
  it('el manifiesto manda sobre d & 1 (una regularizada ya no pide documento, duda 157)', () => {
    const est = estado({}, [entrada({ tipo_entrada: 'adulto', requiere_documento: false })])
    expect(verificarSinConexion(est, carga({ d: 1, t: 'AM' }))).toEqual({ documento: false, documentoTexto: null, edad18: false })
  })
  it('con el manifiesto: el tipo de entrada en palabras', () => {
    const est = estado({}, [entrada({ tipo_entrada: 'adulto_mayor', requiere_documento: true })])
    expect(verificarSinConexion(est, carga({ d: 1, t: 'AM' }))).toEqual({
      documento: true,
      documentoTexto: 'adulto mayor',
      edad18: false,
    })
  })
  it('sin la entrada en el manifiesto: d & 1 y la abreviatura', () => {
    expect(verificarSinConexion(estado({}, []), carga({ d: 1, t: 'NI' }))).toMatchObject({ documento: true, documentoTexto: 'niño' })
  })
  it('d & 2 o una función M18 → +18', () => {
    expect(verificarSinConexion(estado(), carga({ d: 2 })).edad18).toBe(true)
    const m18 = estado({ manifiesto: { [F]: funcion([entrada()], { clasificacion: 'M18' }) } })
    expect(verificarSinConexion(m18, carga()).edad18).toBe(true)
  })
})

// --- reloj lógico híbrido (E09 §10.2, E02 §14) ------------------------------------------------

describe('reloj lógico híbrido', () => {
  it('ms = max(local, servidor, último propio); el contador sube si ms no avanzó', () => {
    const a = siguienteHlc(null, 1_000, 0)
    expect(a).toEqual({ ms: 1_000, contador: 0 })
    const b = siguienteHlc(a, 1_000, 0)
    expect(b).toEqual({ ms: 1_000, contador: 1 })
    // El reloj local retrocede: se queda en el último ms propio y sube el contador.
    const c = siguienteHlc(b, 900, 0)
    expect(c).toEqual({ ms: 1_000, contador: 2 })
    // El servidor va adelante: se usa su ms y el contador vuelve a 0.
    const d = siguienteHlc(c, 900, 5_000)
    expect(d).toEqual({ ms: 5_000, contador: 0 })
    expect(siguienteHlc(d, 6_000, 5_000)).toEqual({ ms: 6_000, contador: 0 })
  })

  it('un millón en el mismo ms adelanta un ms y no se sale de los 6 dígitos', () => {
    expect(siguienteHlc({ ms: 7, contador: 999_999 }, 7, 0)).toEqual({ ms: 8, contador: 0 })
  })

  it('formato de ancho fijo que termina en el propio dispositivo (duda 168)', () => {
    const t = formatoHlc({ ms: 1795300364000, contador: 3 }, DISP.toUpperCase())
    expect(t).toBe(`1795300364000-000003-${DISP}`)
    expect(t).toMatch(/^\d{13}-\d{6}-[0-9a-f-]{36}$/)
    expect(t.slice(21)).toBe(DISP)
  })

  it('ordenar como texto es ordenar por el reloj', () => {
    const hlcs = [
      { ms: 1795300364000, contador: 10 },
      { ms: 999, contador: 0 },
      { ms: 1795300364000, contador: 2 },
      { ms: 1795300365000, contador: 0 },
    ]
    const porTexto = hlcs.map((h) => formatoHlc(h, DISP)).sort()
    const porReloj = [...hlcs].sort((x, y) => x.ms - y.ms || x.contador - y.contador).map((h) => formatoHlc(h, DISP))
    expect(porTexto).toEqual(porReloj)
  })
})

// --- sincronización (E07 §8.3) ----------------------------------------------------------------

const uuid = (n: number) => `0193a5b2-7c3e-7d4f-8a1b-${String(n).padStart(12, '0')}`
const pendiente = (n: number, x: Partial<Pendiente> = {}): Pendiente => ({
  id: uuid(n),
  tipo: 'ingreso',
  entrada_id: E,
  funcion_id: F,
  resultado: 'aceptada',
  motivo_rechazo: null,
  ocurrida_en: '2026-11-19T19:12:44-05:00',
  hlc: formatoHlc({ ms: 1795300364000 + n, contador: 0 }, DISP),
  ...x,
})

describe('sincronización', () => {
  it('lotes de hasta 500 en orden de hlc', () => {
    const todos = Array.from({ length: 1203 }, (_, i) => pendiente(1203 - i)) // al revés
    const lote = loteParaSincronizar(todos)
    expect(lote).toHaveLength(MAX_LOTE)
    expect(lote.map((p) => p.hlc)).toEqual([...lote.map((p) => p.hlc)].sort())
    expect(lote[0]!.id).toBe(uuid(1))
  })

  it('solo se confirman los ids enviados que el servidor registró', () => {
    const enviados = [pendiente(1), pendiente(2), pendiente(3)]
    expect(
      confirmados(enviados, [
        { id: uuid(1), estado: 'registrada' },
        { id: uuid(2), estado: 'ya_registrada' },
        { id: uuid(9), estado: 'registrada' },
        { id: uuid(3), estado: 'otra_cosa' },
      ]),
    ).toEqual([uuid(1), uuid(2)])
  })

  it('un ítem mal formado se detecta antes de mandarlo (el servidor rechazaría todo el lote)', () => {
    expect(pendienteBienFormado(pendiente(1), DISP)).toBe(true)
    expect(pendienteBienFormado(pendiente(1, { hlc: formatoHlc({ ms: 1, contador: 0 }, uuid(77)) }), DISP)).toBe(false)
    expect(pendienteBienFormado(pendiente(1, { entrada_id: null }), DISP)).toBe(false)
    expect(pendienteBienFormado(pendiente(1, { motivo_rechazo: 'OTRA_SEDE' }), DISP)).toBe(false)
    expect(pendienteBienFormado(pendiente(1, { resultado: 'rechazada' }), DISP)).toBe(false)
    expect(
      pendienteBienFormado(pendiente(1, { resultado: 'rechazada', motivo_rechazo: 'FIRMA_INVALIDA', entrada_id: null, funcion_id: null }), DISP),
    ).toBe(true)
  })
})

// --- textos (E12 §8) --------------------------------------------------------------------------

const datos = (x: Partial<DatosResultado>): DatosResultado => ({
  tipo: 'ingreso',
  resultado: 'rechazada',
  motivo: null,
  asiento: 'F-12',
  sala: 3,
  iniciaEn: null,
  sedeCodigo: 'LOL',
  usadaEnMs: null,
  verificar: null,
  ...x,
})

describe('textos del resultado', () => {
  it('verde "ADELANTE — F-12 · Sala 3"', () => {
    expect(textoResultado(datos({ resultado: 'aceptada' })).titulo).toBe('ADELANTE — F-12 · Sala 3')
  })
  it('"YA USADA a las 7:12 p. m." cuando se sabe la hora', () => {
    const t = textoResultado(datos({ motivo: 'ENTRADA_YA_USADA', usadaEnMs: Date.parse('2026-11-19T19:12:00-05:00') }))
    expect(t.titulo).toBe('YA USADA a las 7:12 p. m.')
    expect(textoResultado(datos({ motivo: 'ENTRADA_YA_USADA' })).titulo).toBe('YA USADA')
  })
  it('"ES DE OTRA FUNCIÓN: Sala 5, 9:40 p. m."', () => {
    const t = textoResultado(datos({ motivo: 'OTRA_FUNCION', sala: 5, iniciaEn: '2026-11-19T21:40:00-05:00' }))
    expect(t.titulo).toBe('ES DE OTRA FUNCIÓN: Sala 5, 9:40 p. m.')
  })
  it('todos los motivos tienen un texto propio; el QR falso nombra la firma', () => {
    const titulos = new Set<string>()
    for (const m of [
      'QR_ILEGIBLE', 'FIRMA_INVALIDA', 'OTRA_SEDE', 'OTRA_FUNCION', 'FUERA_DE_HORARIO', 'ENTRADA_ANULADA', 'ENTRADA_EN_REVENTA',
      'ENTRADA_YA_USADA', 'ENTRADA_VENCIDA', 'ENTRADA_DESCONOCIDA', 'ASIENTO_YA_INGRESADO', 'ENTRADA_NO_INGRESADA',
      'SIN_SALIDA_REGISTRADA',
    ] as const) {
      titulos.add(textoResultado(datos({ motivo: m })).titulo)
    }
    expect(titulos.size).toBe(13)
    expect(textoResultado(datos({ motivo: 'FIRMA_INVALIDA' })).detalle).toMatch(/firma/)
    expect(textoResultado(datos({ motivo: 'ENTRADA_DESCONOCIDA' })).detalle).toMatch(/supervisor/)
  })
  it('franjas: "Verificar DNI: adulto mayor" y "Verificar edad: +18"', () => {
    expect(franjas({ documento: true, documentoTexto: 'adulto mayor', edad18: true }).map((f) => f.texto)).toEqual([
      'Verificar DNI: adulto mayor',
      'Verificar edad: +18',
    ])
    expect(textoDocumento('DNI que acredite 60 años o más')).toBe('Verificar DNI que acredite 60 años o más')
    expect(franjas(null)).toEqual([])
    expect(franjas({ documento: false, documentoTexto: null, edad18: false })).toEqual([])
  })
  it('indicador "En línea" / "Sin conexión · N pendientes"', () => {
    expect(textoConexion(true, 0)).toBe('En línea')
    expect(textoConexion(false, 1)).toBe('Sin conexión · 1 pendiente')
    expect(textoConexion(false, 14)).toBe('Sin conexión · 14 pendientes')
    expect(textoConexion(true, 3)).toBe('En línea · 3 pendientes por enviar')
  })
  it('nombre de la función para la casilla', () => {
    expect(nombreFuncion({ sala_numero: 5, inicia_en: '2026-11-19T19:40:00-05:00', pelicula_titulo: 'El vuelo del Kuntur' })).toBe(
      'Sala 5 · 7:40 p. m. · El vuelo del Kuntur',
    )
  })
})

describe('el service worker no toca /ingreso (E12 §7)', () => {
  it.each(['/api/v1/ingreso/validaciones', '/api/v1/ingreso/manifiesto', '/api/v1/ingreso/sincronizaciones', '/api/v1/ingreso/latidos'])(
    '%s va solo a la red',
    (ruta) => {
      expect(esRutaDeEntradas(ruta)).toBe(false)
      expect(esRutaDeCartelera(ruta)).toBe(false)
    },
  )
})

// --- el motor con una red falsa -------------------------------------------------------------

const dispositivo: Dispositivo = { id: DISP, sede_id: 'sede-lol', nombre: 'Puerta 1' }

function manifiestoDe(est: EstadoLocal, llavesB64: { kid: string; clave_publica: string }[]): Manifiesto {
  const f = est.manifiesto[F]!
  return {
    generado_en: new Date(GENERADO).toISOString(),
    parametros: { ingreso_abre_min_antes: 30, ingreso_cierra_min_despues: 30 },
    llaves: llavesB64,
    funciones: [{ ...f, entradas: Object.values(f.entradas) }],
  }
}

interface Registro {
  validar: number
  sincronizar: Pendiente[][]
  guardados: Pendiente[]
  borrados: string[]
}

async function armarMotor(opciones: {
  enLinea?: boolean
  validar?: Red['validar']
  sincronizar?: Red['sincronizar']
  pendientes?: Pendiente[]
}) {
  const { k1, mapa } = await llaves()
  const llavesB64 = [{ kid: 'k1', clave_publica: aB64url(mapa.get('k1')!) }]
  const est = estado()
  const { funciones, sesion } = desdeManifiesto(manifiestoDe(est, llavesB64), [F])
  const reg: Registro = { validar: 0, sincronizar: [], guardados: [], borrados: [] }
  let n = 0
  const red: Red = {
    validar: (c, s) => {
      reg.validar += 1
      return opciones.validar ? opciones.validar(c, s) : Promise.reject(new SinConexion())
    },
    sincronizar: (c) => {
      reg.sincronizar.push(c.validaciones)
      return opciones.sincronizar
        ? opciones.sincronizar(c)
        : Promise.resolve({ resultados: c.validaciones.map((v) => ({ id: v.id, estado: 'registrada' as const, conflicto: 'ninguno' })) })
    },
    latido: () => Promise.resolve(),
    manifiesto: () => Promise.resolve(manifiestoDe(est, llavesB64)),
    llaves: () => Promise.resolve(llavesB64),
  }
  const guardado: Guardado & { sesion: SesionLector } = {
    dispositivo,
    sesion,
    hlc: null,
    estado: { ...est, manifiesto: Object.fromEntries(funciones.map((f) => [f.id, f])) },
    llaves: llavesB64,
    pendientes: opciones.pendientes ?? [],
  }
  let enLinea = opciones.enLinea ?? false
  const motor = new MotorLector(dispositivo, guardado, {
    red,
    persistencia: {
      registrarDecision: async (_c, p) => {
        if (p) reg.guardados.push(p)
      },
      borrarPendientes: async (ids) => {
        reg.borrados.push(...ids)
      },
      guardarManifiesto: async () => undefined,
    },
    reloj: () => AHORA,
    navegadorEnLinea: () => enLinea,
    uuid: () => uuid(++n),
  })
  const token = (c: Partial<CargaQR> = {}) => firmar(json({ ...carga(c) }), 'k1', k1.secretKey)
  return { motor, reg, token, ponerEnLinea: (v: boolean) => (enLinea = v) }
}

const respuesta = (x: Partial<ResultadoValidacion> = {}): ResultadoValidacion => ({
  id: uuid(1),
  resultado: 'aceptada',
  motivo_rechazo: null,
  entrada: { id: E, asiento_etiqueta: 'F-12', sala_numero: 3, tipo_entrada: 'adulto', inicia_en: new Date(INICIO).toISOString() },
  verificar: { documento: false, documento_texto: null, edad_18: false },
  aforo: { dentro: 1, capacidad: 180 },
  ...x,
})

describe('motor del lector', () => {
  it('sin red: decide aquí, encola con hlc propio y la segunda lectura es YA USADA', async () => {
    const { motor, reg, token } = await armarMotor({})
    const t = await token()
    const a = await motor.procesar(t, 'ingreso')
    expect(a).toMatchObject({ origen: 'local', datos: { resultado: 'aceptada', asiento: 'F-12', sala: 3 } })
    const b = await motor.procesar(t, 'ingreso')
    expect(b.datos).toMatchObject({ resultado: 'rechazada', motivo: 'ENTRADA_YA_USADA', usadaEnMs: AHORA })
    expect(reg.validar).toBe(0)
    expect(reg.guardados.map((p) => [p.resultado, p.motivo_rechazo])).toEqual([
      ['aceptada', null],
      ['rechazada', 'ENTRADA_YA_USADA'],
    ])
    expect(reg.guardados.every((p) => p.hlc.endsWith(`-${DISP}`))).toBe(true)
    expect(reg.guardados[0]!.hlc < reg.guardados[1]!.hlc).toBe(true)
    expect(motor.instantanea()).toMatchObject({ enLinea: false, pendientes: 2 })
  })

  it('QR falso: se rechaza aquí sin preguntar al servidor y se encola sin entrada', async () => {
    const { motor, reg, token } = await armarMotor({ enLinea: true, validar: async () => respuesta() })
    const t = await token()
    const [pre, kid, , firma] = t.split('.')
    const falso = `${pre}.${kid}.${aB64url(json({ ...carga({ a: 'Z-99' }) }))}.${firma}`
    const r = await motor.procesar(falso, 'ingreso')
    expect(r.datos).toMatchObject({ resultado: 'rechazada', motivo: 'FIRMA_INVALIDA' })
    expect(reg.validar).toBe(0)
    expect(reg.guardados[0]).toMatchObject({ entrada_id: null, funcion_id: null, motivo_rechazo: 'FIRMA_INVALIDA' })
  })

  it('con red: decide el servidor y no queda pendiente', async () => {
    const { motor, reg, token } = await armarMotor({ enLinea: true, validar: async () => respuesta() })
    const r = await motor.procesar(await token(), 'ingreso')
    expect(r).toMatchObject({ origen: 'servidor', datos: { resultado: 'aceptada', asiento: 'F-12' } })
    expect(reg.guardados).toHaveLength(0)
    expect(motor.instantanea().pendientes).toBe(0)
  })

  it('con red, el servidor rechaza: se muestra su motivo con la sala y la hora correctas', async () => {
    const { motor, token } = await armarMotor({
      enLinea: true,
      validar: async () =>
        respuesta({ resultado: 'rechazada', motivo_rechazo: 'OTRA_FUNCION', entrada: { id: E, asiento_etiqueta: 'F-12', sala_numero: 5, tipo_entrada: 'adulto', inicia_en: '2026-11-19T21:40:00-05:00' } }),
    })
    const r = await motor.procesar(await token(), 'ingreso')
    expect(textoResultado(r.datos).titulo).toBe('ES DE OTRA FUNCIÓN: Sala 5, 9:40 p. m.')
  })

  it(`sin respuesta en ${LIMITE_VALIDACION_MS} ms: sigue sin conexión con el mismo id y lo encola`, async () => {
    let id = ''
    let hlc = ''
    const { motor, reg, token } = await armarMotor({
      enLinea: true,
      validar: (c, senal) => {
        id = c.id
        hlc = c.hlc
        return new Promise((_, mal) => senal.addEventListener('abort', () => mal(new DOMException('fin', 'AbortError'))))
      },
      sincronizar: () => Promise.reject(new SinConexion()),
    })
    const t0 = performance.now()
    const r = await motor.procesar(await token(), 'ingreso')
    const ms = performance.now() - t0
    expect(ms).toBeGreaterThanOrEqual(LIMITE_VALIDACION_MS - 20)
    expect(ms).toBeLessThan(1000) // E12 §8: el resultado en ≤ 1 s
    expect(r).toMatchObject({ origen: 'local', datos: { resultado: 'aceptada' } })
    expect(reg.guardados).toEqual([expect.objectContaining({ id, hlc, resultado: 'aceptada' })])
    expect(motor.instantanea().enLinea).toBe(false)
  })

  it('un error de negocio del servidor (sesión vencida) no deja la puerta trabada: decide aquí', async () => {
    const { motor, reg, token } = await armarMotor({
      enLinea: true,
      validar: () => Promise.reject(new ErrorApi(401, 'NO_AUTENTICADO', null, {})),
      sincronizar: () => Promise.reject(new ErrorApi(401, 'NO_AUTENTICADO', null, {})),
    })
    const r = await motor.procesar(await token(), 'ingreso')
    expect(r.origen).toBe('local')
    expect(reg.guardados).toHaveLength(1)
    expect(motor.instantanea().problema).toMatch(/sesión terminó/)
  })

  it('sincroniza en lotes de 500 en orden de hlc y borra solo lo confirmado', async () => {
    const pendientes = Array.from({ length: 1203 }, (_, i) => pendiente(1203 - i))
    const { motor, reg } = await armarMotor({ enLinea: true, pendientes })
    expect(await motor.sincronizar()).toBe(true)
    expect(reg.sincronizar.map((l) => l.length)).toEqual([500, 500, 203])
    const hlcs = reg.sincronizar.flat().map((p) => p.hlc)
    expect(hlcs).toEqual([...hlcs].sort())
    expect(new Set(reg.borrados).size).toBe(1203)
    expect(motor.instantanea().pendientes).toBe(0)
  })

  it('si el servidor confirma solo una parte, el resto se queda', async () => {
    const pendientes = [pendiente(1), pendiente(2), pendiente(3)]
    const { motor, reg } = await armarMotor({
      enLinea: true,
      pendientes,
      sincronizar: async (c) => ({
        resultados: c.validaciones.filter((v) => v.id !== uuid(3)).map((v) => ({ id: v.id, estado: 'registrada' as const, conflicto: 'ninguno' })),
      }),
    })
    expect(await motor.sincronizar()).toBe(false)
    expect(reg.borrados).toEqual([uuid(1), uuid(2)])
    // Lo que no se confirmó se vuelve a mandar en otro lote, y sigue en la cola.
    expect(reg.sincronizar.map((l) => l.map((p) => p.id))).toEqual([[uuid(1), uuid(2), uuid(3)], [uuid(3)]])
    expect(motor.instantanea().pendientes).toBe(1)
  })

  it('422 o sin red: no se borra nada', async () => {
    for (const falla of [new ErrorApi(422, 'VALIDACION', null, {}), new SinConexion()]) {
      const { motor, reg } = await armarMotor({ enLinea: true, pendientes: [pendiente(1)], sincronizar: () => Promise.reject(falla) })
      expect(await motor.sincronizar()).toBe(false)
      expect(reg.borrados).toEqual([])
      expect(motor.instantanea().pendientes).toBe(1)
    }
  })

  it('un pendiente mal formado no se manda (trabaría el lote) y se avisa', async () => {
    const malo = pendiente(2, { hlc: formatoHlc({ ms: 1, contador: 0 }, uuid(99)) })
    const { motor, reg } = await armarMotor({ enLinea: true, pendientes: [pendiente(1), malo] })
    expect(await motor.sincronizar()).toBe(false)
    expect(reg.sincronizar).toEqual([[pendiente(1)]])
    expect(motor.instantanea()).toMatchObject({ pendientes: 1, problema: expect.stringMatching(/no se pueden enviar/) })
  })
})
