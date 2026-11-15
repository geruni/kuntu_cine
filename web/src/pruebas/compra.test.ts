// Pasos 3 a 5 (E12 §2), tokenización (E08 §5.1), QR y Mis entradas (E12 §7). Solo lógica pura.
import { describe, expect, it } from 'vitest'
import { encode } from 'uqr'

import { ErrorApi, SinConexion } from '../api/cliente'
import { DatosRechazados, PasarelaSinRespuesta, tokenizar, URL_TOKENS } from '../api/pasarela'
import type { Apartado, Entrada } from '../api/tipos'
import {
  COMPROBANTE_INICIAL,
  datosParaTokenizar,
  desenlaceDeError,
  documentoDe,
  eleccionInicial,
  erroresComprobante,
  erroresPago,
  esFinal,
  guardarToken,
  leerEnCurso,
  guardarEnCurso,
  luhn,
  olvidarPago,
  PAGO_INICIAL,
  pagoPendiente,
  pedidoCompra,
  renovarPago,
  rucValido,
  totalCentimos,
  vistaCompra,
  type Almacen,
} from '../areas/cliente/compra/logica'
import { ordenarEntradas } from '../areas/cliente/entradas/orden'
import { caminoDeMatriz, MARGEN, matrizQr, pixelesPorModulo } from '../areas/cliente/entradas/qr'
import { mensajeDeError } from '../componentes/errores'
import { esRutaDeCartelera, esRutaDeEntradas } from '../sin_conexion/caches'

function memoria(): Almacen & { datos: Map<string, string> } {
  const datos = new Map<string, string>()
  return {
    datos,
    getItem: (k) => datos.get(k) ?? null,
    setItem: (k, v) => void datos.set(k, v),
    removeItem: (k) => void datos.delete(k),
  }
}

const apartado: Apartado = {
  id: 'ap1',
  funcion_id: 'f1',
  estado: 'activo',
  creado_en: '2026-11-19T18:01:40-05:00',
  vence_en: '2026-11-19T18:09:40-05:00',
  asientos: [
    {
      asiento_id: 'a1',
      etiqueta: 'F-12',
      tipo: 'regular',
      precios_por_tipo: { adulto: '22.00', nino: '15.50', adulto_mayor: '15.50', discapacidad: '15.50' },
      tipos_permitidos: ['adulto', 'nino', 'adulto_mayor', 'discapacidad'],
    },
    {
      asiento_id: 'a2',
      etiqueta: 'A-1',
      tipo: 'silla_ruedas',
      precios_por_tipo: { discapacidad: '15.50' },
      tipos_permitidos: ['discapacidad'],
    },
  ],
}

describe('paso 3: tipos de entrada y total', () => {
  it('adulto por defecto; un espacio para silla de ruedas solo permite discapacidad', () => {
    expect(eleccionInicial(apartado)).toEqual({ a1: 'adulto', a2: 'discapacidad' })
  })

  it('conserva lo elegido antes si el tipo sigue permitido (E12 §5, 2.2.1)', () => {
    expect(eleccionInicial(apartado, { a1: 'nino', a2: 'adulto' })).toEqual({ a1: 'nino', a2: 'discapacidad' })
  })

  it('el total suma los precios del apartado en céntimos, sin float', () => {
    expect(totalCentimos(apartado, { a1: 'adulto', a2: 'discapacidad' })).toBe(3750)
    expect(totalCentimos(apartado, { a1: 'nino', a2: 'discapacidad' })).toBe(3100)
  })

  it('las tarifas reducidas avisan el documento (RN-17)', () => {
    expect(documentoDe('adulto')).toBeNull()
    expect(documentoDe('adulto_mayor')).toMatch(/60 años/)
    expect(documentoDe('discapacidad')).toMatch(/CONADIS/)
  })

  it('el pedido no lleva precios, estados ni totales (RN-16)', () => {
    const cuerpo = pedidoCompra(apartado, { a1: 'nino', a2: 'discapacidad' }, COMPROBANTE_INICIAL)
    expect(cuerpo).toEqual({
      apartado_id: 'ap1',
      items: [
        { asiento_id: 'a1', tipo_entrada: 'nino' },
        { asiento_id: 'a2', tipo_entrada: 'discapacidad' },
      ],
      comprobante: { tipo: 'boleta', dni: null },
      correo_entrega: null,
    })
    expect(JSON.stringify(cuerpo)).not.toMatch(/precio|total|estado/)
  })

  it('factura con RUC y razón social', () => {
    const f = { ...COMPROBANTE_INICIAL, tipo: 'factura' as const, ruc: ' 20131312955 ', razonSocial: ' ACME SAC ' }
    expect(pedidoCompra(apartado, {}, f).comprobante).toEqual({ tipo: 'factura', ruc: '20131312955', razon_social: 'ACME SAC' })
  })
})

describe('paso 3: comprobante (RN-25)', () => {
  it('RUC con dígito verificador', () => {
    expect(rucValido('20131312955')).toBe(true)
    expect(rucValido('10467793549')).toBe(true)
    expect(rucValido('20131312956')).toBe(false)
    expect(rucValido('30131312955')).toBe(false)
    expect(rucValido('2013131295')).toBe(false)
  })

  it('boleta sin DNI está bien, salvo que el total pase de S/ 700', () => {
    expect(erroresComprobante(COMPROBANTE_INICIAL, false)).toEqual({})
    expect(Object.keys(erroresComprobante(COMPROBANTE_INICIAL, true))).toEqual(['dni'])
    expect(erroresComprobante({ ...COMPROBANTE_INICIAL, dni: '1234567' }, false).dni).toMatch(/8 dígitos/)
    expect(erroresComprobante({ ...COMPROBANTE_INICIAL, dni: '12345678' }, true)).toEqual({})
  })

  it('factura exige RUC válido y razón social', () => {
    const e = erroresComprobante({ ...COMPROBANTE_INICIAL, tipo: 'factura', ruc: '20123456789' }, false)
    expect(Object.keys(e).sort()).toEqual(['razon_social', 'ruc'])
  })
})

describe('paso 4: clave de idempotencia (E12 §2)', () => {
  const generador = () => {
    let n = 0
    return () => `clave-${++n}`
  }

  it('se genera una vez y se reutiliza al volver a entrar o recargar', () => {
    const a = memoria()
    const nueva = generador()
    const p1 = pagoPendiente(a, 'c1', nueva)
    const p2 = pagoPendiente(a, 'c1', nueva)
    expect(p1.clave).toBe('clave-1')
    expect(p2.clave).toBe('clave-1')
    // Por compra.
    expect(pagoPendiente(a, 'c2', nueva).clave).toBe('clave-2')
  })

  it('el token queda con la clave: un reintento manda lo mismo', () => {
    const a = memoria()
    const nueva = generador()
    const p = guardarToken(a, 'c1', pagoPendiente(a, 'c1', nueva), 'yape', 'tok_yape_1')
    expect(pagoPendiente(a, 'c1', nueva)).toEqual({ clave: 'clave-1', medio: 'yape', token: 'tok_yape_1' })
    expect(p.clave).toBe('clave-1')
  })

  it('solo un rechazo trae una clave nueva, y sin el token usado', () => {
    const a = memoria()
    const nueva = generador()
    guardarToken(a, 'c1', pagoPendiente(a, 'c1', nueva), 'tarjeta', 'tok_1', '1111')
    expect(renovarPago(a, 'c1', nueva)).toEqual({ clave: 'clave-2' })
    expect(pagoPendiente(a, 'c1', nueva)).toEqual({ clave: 'clave-2' })
    olvidarPago(a, 'c1')
    expect(pagoPendiente(a, 'c1', nueva).clave).toBe('clave-3')
  })

  it('un valor dañado en el almacén no rompe la pantalla: se genera otra', () => {
    const a = memoria()
    a.setItem('kc-pago:c1', '{no es json')
    expect(pagoPendiente(a, 'c1', () => 'nueva').clave).toBe('nueva')
  })

  it('la compra en curso sobrevive a una recarga', () => {
    const a = memoria()
    guardarEnCurso(a, { apartadoId: 'ap1', funcionId: 'f1', desfaseMs: -250 })
    expect(leerEnCurso(a)).toEqual({ apartadoId: 'ap1', funcionId: 'f1', desfaseMs: -250 })
  })
})

describe('paso 4: qué hacer con cada respuesta (E07 §6.3)', () => {
  const error = (estado: number, codigo: string, datos: Record<string, unknown> = {}) => new ErrorApi(estado, codigo, null, datos)

  it('rechazo reintentable: clave nueva y los intentos que quedan', () => {
    const d = desenlaceDeError(error(402, 'PAGO_RECHAZADO', { motivo: 'fondos_insuficientes', reintentable: true, intentos_restantes: 2, compra_estado: 'iniciada' }))
    expect(d).toEqual({ tipo: 'rechazo', reintentable: true, motivo: 'fondos insuficientes', intentosRestantes: 2 })
  })

  it('rechazo definitivo: no reintentable o la compra fallida', () => {
    expect(desenlaceDeError(error(402, 'PAGO_RECHAZADO', { reintentable: false, compra_estado: 'fallida' }))).toMatchObject({ tipo: 'rechazo', reintentable: false })
    expect(desenlaceDeError(error(402, 'PAGO_RECHAZADO', { reintentable: true, intentos_restantes: 0 }))).toMatchObject({ tipo: 'rechazo', reintentable: false })
  })

  it('sin respuesta, pasarela caída o error del servidor: la MISMA clave', () => {
    for (const e of [new SinConexion(), new PasarelaSinRespuesta(), error(503, 'PASARELA_NO_DISPONIBLE'), error(500, 'ERROR_INTERNO'), error(502, 'ERROR_INTERNO')]) {
      expect(desenlaceDeError(e).tipo).toBe('misma_clave')
    }
  })

  it('peticiones cruzadas, apartado vencido, conflicto y datos de la tarjeta', () => {
    expect(desenlaceDeError(error(409, 'IDEMPOTENCIA_EN_CURSO')).tipo).toBe('en_curso')
    expect(desenlaceDeError(error(410, 'APARTADO_VENCIDO')).tipo).toBe('vencido')
    expect(desenlaceDeError(error(409, 'ESTADO_INVALIDO')).tipo).toBe('ver_compra')
    expect(desenlaceDeError(error(422, 'IDEMPOTENCIA_CONFLICTO')).tipo).toBe('ver_compra')
    expect(desenlaceDeError(new DatosRechazados()).tipo).toBe('datos')
  })

  it('PASARELA_NO_DISPONIBLE dice hasta qué hora siguen apartados (CA-RF-SIS-03-4)', () => {
    const texto = mensajeDeError(error(503, 'PASARELA_NO_DISPONIBLE'), { apartadoHasta: '2026-11-19T19:09:40-05:00' })
    expect(texto).toBe('El sistema de pagos no responde. Tus asientos siguen apartados hasta las 7:09 p. m. Vuelve a intentar en unos segundos.')
  })
})

describe('paso 5: estado de la compra', () => {
  it('un pago en proceso se muestra como "confirmando", nunca como rechazado', () => {
    const pago = { intento_pago_id: 'i', medio: 'yape' as const, estado: 'en_proceso' as const, motivo_rechazo: null, reintentable: null }
    expect(vistaCompra({ estado: 'iniciada', pago })).toBe('confirmando')
    expect(vistaCompra({ estado: 'cobrada', pago: { ...pago, estado: 'aprobado' } })).toBe('confirmando')
    expect(esFinal('confirmando')).toBe(false)
  })

  it('sin pago o con un rechazo reintentable, la compra sigue por pagar', () => {
    expect(vistaCompra({ estado: 'iniciada', pago: null })).toBe('por_pagar')
    const rechazado = { intento_pago_id: 'i', medio: 'tarjeta' as const, estado: 'rechazado' as const, motivo_rechazo: 'fondos_insuficientes', reintentable: true }
    expect(vistaCompra({ estado: 'iniciada', pago: rechazado })).toBe('por_pagar')
  })

  it('los estados finales se muestran tal cual', () => {
    for (const e of ['completada', 'reembolsando', 'reembolsada', 'fallida', 'expirada'] as const) {
      expect(vistaCompra({ estado: e, pago: null })).toBe(e)
      expect(esFinal(vistaCompra({ estado: e, pago: null }))).toBe(true)
    }
  })
})

describe('datos del medio de pago', () => {
  const ahora = new Date('2026-11-19T12:00:00-05:00')

  it('Yape: celular de 9 dígitos y código de 6', () => {
    expect(erroresPago({ ...PAGO_INICIAL, celular: '987 654 321', codigo: '123456' }, ahora)).toEqual({})
    expect(Object.keys(erroresPago({ ...PAGO_INICIAL, celular: '87654321', codigo: '12345' }, ahora)).sort()).toEqual(['celular', 'codigo'])
  })

  it('tarjeta: Luhn, vencimiento y CVV', () => {
    expect(luhn('4111111111111111')).toBe(true)
    expect(luhn('4111111111111112')).toBe(false)
    const buena = { ...PAGO_INICIAL, medio: 'tarjeta' as const, numero: '4111 1111 1111 1111', vencimiento: '12/30', cvv: '123', titular: 'Ana Quispe' }
    expect(erroresPago(buena, ahora)).toEqual({})
    expect(erroresPago({ ...buena, vencimiento: '10/26' }, ahora).vencimiento).toMatch(/venció/)
    expect(erroresPago({ ...buena, vencimiento: '11/26' }, ahora)).toEqual({})
    expect(erroresPago({ ...buena, vencimiento: '13/30' }, ahora).vencimiento).toBeDefined()
  })

  it('a la pasarela van solo los datos limpios (E08 §5.1)', () => {
    expect(datosParaTokenizar({ ...PAGO_INICIAL, celular: '987-654-321', codigo: '123456' })).toEqual({ medio: 'yape', celular: '987654321', codigo: '123456' })
    expect(
      datosParaTokenizar({ ...PAGO_INICIAL, medio: 'tarjeta', numero: '4111 1111 1111 1111', vencimiento: '12 / 30', cvv: '123', titular: 'Ana Quispe' }),
    ).toEqual({ medio: 'tarjeta', numero: '4111111111111111', vencimiento: '12/30', cvv: '123', titular: 'ANA QUISPE' })
  })
})

describe('tokenización en la pasarela (E08 §5.1)', () => {
  type Llamada = { url: string; init: RequestInit }
  const falsa = (respuesta: () => Response | Promise<Response>) => {
    const llamadas: Llamada[] = []
    const f = (async (url: string, init: RequestInit) => {
      llamadas.push({ url, init })
      return respuesta()
    }) as unknown as typeof fetch
    return { f, llamadas }
  }
  const yape = { medio: 'yape' as const, celular: '987654321', codigo: '123456' }

  it('manda la clave pública, sin cookies, y devuelve el token', async () => {
    const { f, llamadas } = falsa(() => new Response(JSON.stringify({ token: 'tok_yape_1', medio: 'yape', vence_en: 'x' }), { status: 201 }))
    const t = await tokenizar(yape, { clave: 'pk_prueba', fetch: f })
    expect(t.token).toBe('tok_yape_1')
    expect(llamadas[0]?.url).toBe(URL_TOKENS)
    expect(llamadas[0]?.init.credentials).toBe('omit')
    expect((llamadas[0]?.init.headers as Record<string, string>).Authorization).toBe('Bearer pk_prueba')
    expect(JSON.parse(String(llamadas[0]?.init.body))).toEqual(yape)
  })

  it('4xx: datos rechazados; 5xx, 401 o red: sin respuesta', async () => {
    await expect(tokenizar(yape, { clave: 'k', fetch: falsa(() => new Response('{}', { status: 422 })).f })).rejects.toBeInstanceOf(DatosRechazados)
    await expect(tokenizar(yape, { clave: 'k', fetch: falsa(() => new Response('{}', { status: 500 })).f })).rejects.toBeInstanceOf(PasarelaSinRespuesta)
    await expect(tokenizar(yape, { clave: 'k', fetch: falsa(() => new Response('{}', { status: 401 })).f })).rejects.toBeInstanceOf(PasarelaSinRespuesta)
    await expect(tokenizar(yape, { clave: 'k', fetch: falsa(() => Promise.reject(new TypeError('red'))).f })).rejects.toBeInstanceOf(PasarelaSinRespuesta)
  })
})

describe('QR dibujado en el dispositivo (E12 §7)', () => {
  const token = 'KC1.k1.eyJlIjoiMDFhMWRkYmQifQ.2QEEg7PmPlzRqqoEP13bXcl5hE0D-CVS_Mcx2EyYbkOy1tS8QA1c2HeXzba4bsMKr7AVeDXUgi13tdMqcBmfBg'

  it('el trazo junta los tramos oscuros de cada fila', () => {
    expect(caminoDeMatriz([[true, true, false, true], [false, false, false, false]])).toBe('M0 0h2v1h-2zM3 0h1v1h-1z')
  })

  it('cubre exactamente los módulos oscuros, con 4 de margen', () => {
    const qr = encode(token, { ecc: 'M', border: MARGEN })
    const m = matrizQr(token)
    expect(m.lado).toBe(qr.size)
    const oscuros = qr.data.flat().filter(Boolean).length
    const cubiertos = [...m.camino.matchAll(/h(\d+)v1/g)].reduce((s, x) => s + Number(x[1]), 0)
    expect(cubiertos).toBe(oscuros)
    // El margen queda blanco.
    expect(qr.data.slice(0, MARGEN).flat().some(Boolean)).toBe(false)
  })

  it('píxeles enteros por módulo y a lo más 288 px (no se reescala en un celular)', () => {
    for (const lado of [29, 57, 77, 101, 145]) {
      const px = pixelesPorModulo(lado)
      expect(Number.isInteger(px)).toBe(true)
      expect(px).toBeGreaterThanOrEqual(2)
      if (px > 2) expect(lado * px).toBeLessThanOrEqual(288)
    }
  })
})

describe('Mis entradas', () => {
  const funcion = (inicia: string, termina: string) =>
    ({ id: 'f', pelicula: { id: 'p', titulo: 'T', clasificacion: 'APT', duracion_min: 90, poster_url: null }, sede: { id: 's', codigo: 'LOL', nombre: 'Los Olivos' }, sala: { id: 'x', numero: 1, tipo: 'regular' }, inicia_en: inicia, termina_en: termina }) as unknown as Entrada['funcion']
  const entrada = (id: string, estado: string, inicia: string, termina: string, asiento = 'G-1'): Entrada => ({
    id, estado, compra_id: 'c', codigo_compra: 'KC-1', funcion: funcion(inicia, termina), asiento_etiqueta: asiento, tipo_entrada: 'adulto', es_cortesia: false, precio: '18.00',
    requiere_documento: false, documento_texto: null, token_qr: estado === 'vigente' ? 'KC1.x' : null, revendible: true, oferta_reventa_id: null, emitida_en: inicia,
  })
  const ahora = Date.parse('2026-11-19T12:00:00-05:00')

  it('próximas primero (de la más cercana), luego las demás (de la más reciente)', () => {
    const lista = [
      entrada('lejana', 'vigente', '2026-11-25T20:00:00-05:00', '2026-11-25T22:00:00-05:00'),
      entrada('cercana-g10', 'vigente', '2026-11-19T17:00:00-05:00', '2026-11-19T19:00:00-05:00', 'G-10'),
      entrada('cercana-g2', 'vigente', '2026-11-19T17:00:00-05:00', '2026-11-19T19:00:00-05:00', 'G-2'),
      entrada('pasada', 'vigente', '2026-11-10T17:00:00-05:00', '2026-11-10T19:00:00-05:00'),
      entrada('usada', 'usada', '2026-11-18T17:00:00-05:00', '2026-11-18T19:00:00-05:00'),
      entrada('anulada', 'anulada', '2026-11-26T17:00:00-05:00', '2026-11-26T19:00:00-05:00'),
    ]
    const { proximas, anteriores } = ordenarEntradas(lista, ahora)
    expect(proximas.map((e) => e.id)).toEqual(['cercana-g2', 'cercana-g10', 'lejana'])
    expect(anteriores.map((e) => e.id)).toEqual(['anulada', 'usada', 'pasada'])
  })
})

describe('service worker: la compra es solo red (E12 §7, trampa de T-034)', () => {
  it('ni compras, ni pagos, ni apartados, ni la tokenización se cachean', () => {
    for (const r of ['/api/v1/compras', '/api/v1/compras/c1', '/api/v1/compras/c1/pagos', '/api/v1/apartados', '/api/v1/yo/compras', '/simulador/pasarela/v1/tokens']) {
      expect(esRutaDeEntradas(r)).toBe(false)
      expect(esRutaDeCartelera(r)).toBe(false)
    }
  })
})
