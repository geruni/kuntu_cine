// T-044: reventa y cancelaciones (E12 §3, §6; E07 §6 y §9; E09 §7, §8 y §11).
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import { ErrorApi } from '../api/cliente'
import type { Compra, Entrada, FuncionResumen, OpcionCancelacion } from '../api/tipos'
import { esperaHasta } from '../componentes/accion'
import { mensajeDeError } from '../componentes/errores'
import { CancelarCompra, OpcionesFuncionCancelada } from '../areas/cliente/compra/Cancelaciones'
import { pagoPendiente, renovarPago, type Almacen } from '../areas/cliente/compra/logica'
import {
  cancelable,
  destinosDeCambio,
  detalleOferta,
  errorDeCambio,
  errorDePrecio,
  ESTADO_OFERTA,
  ESTADO_OPCION,
  estimarMontos,
  normalizarPrecio,
  opcionDe,
  pendientes,
  puedeRevender,
  reembolsoDeCancelacion,
  sedesYDias,
} from '../areas/cliente/reventa/logica'

const funcion = (id: string, extra: Partial<FuncionResumen> = {}): FuncionResumen => ({
  id,
  pelicula: { id: 'andes', titulo: 'Los Andes en llamas', clasificacion: 'M14', duracion_min: 124, poster_url: '' },
  sede: { id: 'lol', codigo: 'LOL', nombre: 'Los Olivos' },
  sala: { id: 's2', numero: 2, tipo: 'regular' },
  formato: '2D',
  idioma: 'doblada',
  inicia_en: '2026-11-19T17:00:00-05:00',
  termina_en: '2026-11-19T19:19:00-05:00',
  estado: 'en_venta',
  venta_web_abierta: true,
  precio_desde: '12.50',
  disponibilidad: { libres: 150, capacidad: 150 },
  ...extra,
})

const entrada = (extra: Partial<Entrada> = {}): Entrada => ({
  id: 'e1',
  estado: 'vigente',
  compra_id: 'c1',
  codigo_compra: 'KC-AAAA1111',
  funcion: funcion('f1'),
  asiento_etiqueta: 'A-1',
  tipo_entrada: 'adulto',
  es_cortesia: false,
  precio: '18.00',
  requiere_documento: false,
  documento_texto: null,
  token_qr: 'KC1.x',
  revendible: true,
  oferta_reventa_id: null,
  emitida_en: '2026-11-16T10:00:00-05:00',
  ...extra,
})

const compra = (extra: Partial<Compra> = {}): Compra => ({
  id: 'c1',
  codigo: 'KC-AAAA1111',
  canal: 'web',
  origen: 'venta',
  estado: 'completada',
  funcion: funcion('f1'),
  total: '37.50',
  vence_en: '2026-11-16T10:08:00-05:00',
  items: [
    { asiento_id: 'a1', etiqueta: 'A-1', tipo_entrada: 'adulto', precio: '22.00' },
    { asiento_id: 'a2', etiqueta: 'A-2', tipo_entrada: 'nino', precio: '15.50' },
  ],
  comprobante_solicitado: { tipo: 'boleta' },
  pago: null,
  intentos_restantes: 3,
  entradas: [
    entrada({ id: 'e1', precio: '22.00' }),
    entrada({ id: 'e2', asiento_etiqueta: 'A-2', tipo_entrada: 'nino', precio: '15.50', revendible: false }),
  ],
  reembolsos: [],
  comprobantes: [],
  motivo_fin: null,
  ...extra,
})

const opcion = (extra: Partial<OpcionCancelacion> = {}): OpcionCancelacion => ({
  id: 'o1',
  compra_id: 'c1',
  codigo_compra: 'KC-AAAA1111',
  funcion_id: 'f1',
  funcion: funcion('f1', { estado: 'cancelada' }),
  funcion_sugerida_id: null,
  funcion_sugerida: null,
  estado: 'pendiente',
  monto: '37.50',
  entradas: ['e1', 'e2'],
  funcion_destino_id: null,
  vence_en: '2026-11-18T10:00:00-05:00',
  resuelta_en: null,
  ...extra,
})

const error = (codigo: string, datos: Record<string, unknown> = {}, reintentar: number | null = null) =>
  new ErrorApi(409, codigo, 'traza-1', datos, reintentar)

describe('precio de reventa (E09 §11.1)', () => {
  it('normaliza lo que escribe la persona', () => {
    expect(normalizarPrecio('18')).toBe('18.00')
    expect(normalizarPrecio('18,5')).toBe('18.50')
    expect(normalizarPrecio(' 18.50 ')).toBe('18.50')
    expect(normalizarPrecio('18.505')).toBeNull()
    expect(normalizarPrecio('-1')).toBeNull()
    expect(normalizarPrecio('abc')).toBeNull()
  })

  it('múltiplo de 0,50, mayor que 0 y no más de lo pagado', () => {
    expect(errorDePrecio('', '18.00')).toMatch(/escribe/i)
    expect(errorDePrecio('0', '18.00')).toMatch(/mayor a S\/ 0.00/)
    expect(errorDePrecio('17.20', '18.00')).toMatch(/\.00 o \.50/)
    expect(errorDePrecio('18.50', '18.00')).toBe('No puede ser mayor a lo que pagaste (S/ 18.00).')
    expect(errorDePrecio('18', '18.00')).toBeNull()
    expect(errorDePrecio('9.50', '18.00')).toBeNull()
  })

  it('estima la comisión en céntimos enteros, como el servidor (E07 §9: 18.00 → 1.80 y 16.20)', () => {
    expect(estimarMontos('18.00')).toEqual({ comision: '1.80', neto: '16.20' })
    expect(estimarMontos('0.50')).toEqual({ comision: '0.05', neto: '0.45' })
    // Redondeo al céntimo, mitad hacia arriba, con otro porcentaje.
    expect(estimarMontos('0.50', 15)).toEqual({ comision: '0.08', neto: '0.42' })
    expect(estimarMontos('1234.50')).toEqual({ comision: '123.45', neto: '1111.05' })
  })

  it('solo se ofrece revender lo vigente y revendible (RN-31)', () => {
    expect(puedeRevender(entrada())).toBe(true)
    expect(puedeRevender(entrada({ revendible: false }))).toBe(false)
    expect(puedeRevender(entrada({ estado: 'en_reventa' }))).toBe(false)
    expect(puedeRevender(entrada({ estado: 'usada' }))).toBe(false)
  })
})

describe('estados de la oferta y de la opción (E02 §5, E05)', () => {
  it('cada estado de la oferta tiene nombre y explicación', () => {
    for (const estado of ['publicada', 'vendida', 'retirada', 'expirada'] as const) {
      expect(ESTADO_OFERTA[estado]).toBeTruthy()
      expect(detalleOferta({ estado, neto: '16.20' })).toBeTruthy()
    }
    expect(detalleOferta({ estado: 'vendida', neto: '16.20' })).toContain('S/ 16.20')
    expect(detalleOferta({ estado: 'publicada', neto: '16.20' })).toMatch(/no muestra su QR/)
  })

  it('cada estado de la opción tiene nombre', () => {
    for (const estado of ['pendiente', 'reembolso_elegido', 'cambio_elegido', 'reembolso_automatico'] as const) {
      expect(ESTADO_OPCION[estado]).toBeTruthy()
    }
  })

  it('la opción de una compra: la pendiente primero', () => {
    const lista = [
      opcion({ id: 'vieja', estado: 'cambio_elegido' }),
      opcion({ id: 'nueva' }),
      opcion({ id: 'otra', compra_id: 'c2' }),
    ]
    expect(opcionDe(lista, 'c1')?.id).toBe('nueva')
    expect(opcionDe(lista, 'c3')).toBeNull()
    expect(opcionDe([opcion({ estado: 'reembolso_automatico' })], 'c1')?.estado).toBe('reembolso_automatico')
    expect(pendientes(lista).map((o) => o.id)).toEqual(['nueva', 'otra'])
  })
})

describe('cancelar una compra (E09 §7, CB-29)', () => {
  it('con todas las entradas vigentes, el monto es el total que dio el servidor', () => {
    expect(cancelable(compra())).toEqual({ tipo: 'si', monto: '37.50' })
  })

  it('tras un cambio de función no se suma nada: se listan las entradas vigentes', () => {
    const c = compra({
      entradas: [
        entrada({ id: 'e1', estado: 'anulada', precio: '22.00' }),
        entrada({ id: 'e2', estado: 'anulada', precio: '15.50' }),
        entrada({ id: 'e3', precio: '22.00' }),
        entrada({ id: 'e4', precio: '15.50' }),
      ],
    })
    expect(cancelable(c)).toEqual({ tipo: 'si', monto: null })
  })

  it('no se ofrece con una entrada en reventa, sin vigentes, ya cancelada o de regularización', () => {
    expect(cancelable(compra({ entradas: [entrada({ estado: 'en_reventa' })] })).tipo).toBe('en_reventa')
    expect(cancelable(compra({ entradas: [entrada({ estado: 'usada' })] })).tipo).toBe('no')
    expect(cancelable(compra({ estado: 'reembolsada' })).tipo).toBe('no')
    expect(cancelable(compra({ origen: 'regularizacion' })).tipo).toBe('no')
    const r = { id: 'r', motivo: 'cancelacion_cliente', monto: '37.50', medio: 'yape', estado: 'pendiente', creado_en: '', completado_en: null }
    expect(cancelable(compra({ reembolsos: [r] })).tipo).toBe('no')
    expect(reembolsoDeCancelacion(compra({ reembolsos: [r] }))?.monto).toBe('37.50')
  })
})

describe('confirmaciones con los montos del servidor', () => {
  const html = (nodo: React.ReactNode) => renderToStaticMarkup(<MemoryRouter>{nodo}</MemoryRouter>)

  it('cancelar muestra el total de la compra en la confirmación', () => {
    const texto = html(<CancelarCompra compra={compra()} alCancelar={() => undefined} />)
    expect(texto).toContain('Cancelar compra')
    expect(texto).toContain('S/ 37.50')
    expect(texto).toMatch(/Sí, cancelar la compra/)
  })

  it('tras un cambio, la confirmación lista el precio de cada entrada vigente', () => {
    const c = compra({
      entradas: [entrada({ id: 'e1', estado: 'anulada', precio: '22.00' }), entrada({ id: 'e3', asiento_etiqueta: 'H-1', precio: '22.00' })],
      items: [{ asiento_id: 'a1', etiqueta: 'A-1', tipo_entrada: 'adulto', precio: '22.00' }],
      total: '22.00',
    })
    const texto = html(<CancelarCompra compra={c} alCancelar={() => undefined} />)
    expect(texto).toContain('Asiento H-1: <span class="precio">S/ 22.00</span>')
    expect(texto).not.toContain('Asiento A-1:')
  })

  it('la opción ofrece el reembolso del monto de la opción y el cambio', () => {
    const texto = html(<OpcionesFuncionCancelada compra={compra()} opcion={opcion()} alResolver={() => undefined} />)
    expect(texto).toContain('Quiero el reembolso de S/ 37.50')
    expect(texto).toContain('Cambiar a otra función')
    expect(texto).toContain('Sí, quiero el reembolso')
  })

  it('una opción resuelta ya no ofrece elegir', () => {
    const texto = html(
      <OpcionesFuncionCancelada compra={compra()} opcion={opcion({ estado: 'reembolso_elegido' })} alResolver={() => undefined} />,
    )
    expect(texto).toContain('Elegiste el reembolso')
    expect(texto).not.toContain('Cambiar a otra función')
  })
})

describe('cambio de función (E09 §8)', () => {
  it('destinos: misma película en venta web, sin la cancelada, la sugerida primero', () => {
    const lista = [
      funcion('f1', { estado: 'cancelada', venta_web_abierta: false }),
      funcion('f2'),
      funcion('f3', { venta_web_abierta: false }),
      funcion('f4'),
    ]
    expect(destinosDeCambio(lista, { funcion_id: 'f1', funcion_sugerida_id: 'f4' }).map((f) => f.id)).toEqual(['f4', 'f2'])
  })

  it('agrupa por sede (la de la cancelada primero) y por día de Lima', () => {
    const lista = [
      funcion('a', { sede: { id: 'sur', codigo: 'SUR', nombre: 'Lima Sur' } }),
      funcion('b', { inicia_en: '2026-11-18T23:30:00-05:00' }),
      funcion('c', { inicia_en: '2026-11-19T00:30:00-05:00' }),
    ]
    const r = sedesYDias(lista, 'lol', null)
    expect(r.sedes.map((s) => s.id)).toEqual(['lol', 'sur'])
    expect(r.dias).toEqual(['2026-11-18', '2026-11-19'])
    expect(sedesYDias(lista, 'lol', 'sur').deSede.map((f) => f.id)).toEqual(['a'])
  })

  it('exige tantos asientos como entradas anuladas', () => {
    expect(errorDeCambio(0, 1)).toBe('Elige 1 asiento más.')
    expect(errorDeCambio(1, 3)).toBe('Elige 2 asientos más.')
    expect(errorDeCambio(3, 2)).toBe('Elige solo 2 asientos.')
    expect(errorDeCambio(2, 2)).toBeNull()
  })
})

describe('mensajes de la fase 6 (E12 §6 y su plantilla)', () => {
  it('FUERA_DE_PLAZO es el de E12 §6; al elegir, explica el reembolso automático', () => {
    expect(mensajeDeError(error('FUERA_DE_PLAZO'))).toBe(
      'Solo se puede cancelar hasta 2 horas antes de la función. Aún puedes revender tu entrada.',
    )
    expect(mensajeDeError(error('FUERA_DE_PLAZO'), { accion: 'elegir' })).toMatch(/automáticamente/)
  })

  it('NO_REVENDIBLE según el motivo', () => {
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'tipo_entrada' }))).toMatch(/tarifa adulto/)
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'cortesia' }))).toMatch(/cortesías/)
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'funcion_iniciada' }))).toMatch(/ya empezó/)
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'maximo_ofertas' }))).toMatch(/máximo/)
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'precio_mayor_al_pagado' }), { precioPagado: '18.00' })).toContain(
      '(S/ 18.00)',
    )
    expect(mensajeDeError(error('NO_REVENDIBLE', { motivo: 'otro' }))).toMatch(/no se puede revender/)
  })

  it('OFERTA_NO_DISPONIBLE: al comprar y al retirar', () => {
    expect(mensajeDeError(error('OFERTA_NO_DISPONIBLE'))).toMatch(/No se hizo ningún cobro/)
    expect(mensajeDeError(error('OFERTA_NO_DISPONIBLE'), { accion: 'retirar' })).toMatch(/no se puede retirar/)
  })

  it('ESTADO_INVALIDO depende de la acción; PAGOS_BLOQUEADOS y LIMITE_DE_PETICIONES tienen texto', () => {
    expect(mensajeDeError(error('ESTADO_INVALIDO'), { accion: 'cancelar' })).toMatch(/retírala primero/)
    expect(mensajeDeError(error('ESTADO_INVALIDO'), { accion: 'elegir' })).toMatch(/Ya elegiste/)
    expect(mensajeDeError(error('ESTADO_INVALIDO'))).toMatch(/Actualiza la pantalla/)
    expect(mensajeDeError(error('PAGOS_BLOQUEADOS'))).toMatch(/30 minutos/)
    expect(mensajeDeError(error('LIMITE_DE_PETICIONES'))).toBe('Estás yendo muy rápido. Espera unos segundos e inténtalo de nuevo.')
  })
})

describe('429: se respeta el Retry-After (T-043)', () => {
  it('espera lo que dice el servidor; sin cabecera, 5 s; otros errores no esperan', () => {
    expect(esperaHasta(error('LIMITE_DE_PETICIONES', {}, 7), 1_000)).toBe(8_000)
    expect(esperaHasta(error('LIMITE_DE_PETICIONES'), 1_000)).toBe(6_000)
    expect(esperaHasta(error('LIMITE_DE_PETICIONES', {}, 0), 1_000)).toBe(2_000)
    expect(esperaHasta(error('OFERTA_NO_DISPONIBLE'), 1_000)).toBeNull()
  })
})

describe('pagar una oferta reutiliza el pago de T-028', () => {
  const almacen = (): Almacen => {
    const m = new Map<string, string>()
    return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k) }
  }

  it('un reintento de la compra de reventa usa la misma Idempotency-Key; solo un rechazo trae otra', () => {
    const a = almacen()
    let n = 0
    const nueva = () => `clave-${++n}`
    const primera = pagoPendiente(a, 'compra-reventa', nueva)
    expect(pagoPendiente(a, 'compra-reventa', nueva).clave).toBe(primera.clave)
    expect(renovarPago(a, 'compra-reventa', nueva).clave).not.toBe(primera.clave)
  })
})
