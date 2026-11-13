// Lógica de la pantalla "Asientos" (T-020): cambios por versión (E08 §3.3), contador (E12 §2),
// errores al apartar (E07 §6.1, E12 §6) y teclado del mapa (E12 §4).
import { describe, expect, it } from 'vitest'

import { ErrorApi } from '../api/cliente'
import type { Apartado, AsientoMapa, MapaFuncion } from '../api/tipos'
import {
  aplicarInstantanea,
  contadorEnPalabras,
  filasDe,
  formatoContador,
  interpretarRechazo,
  MAX_SELECCION,
  mensajeSugerencia,
  moverFoco,
  nivelContador,
  nombreAccesible,
  normalizarPresupuesto,
  reducir,
  segundosRestantes,
  vistaDe,
  type EstadoMapa,
} from '../areas/cliente/asientos/logica'

// Sala chica: A y B con un pasillo entre las columnas 2 y 4 (A tiene 1, 2, 4, 5; B tiene 1 a 5).
function asiento(fila: string, numero: number, columna: number, extra: Partial<AsientoMapa> = {}): AsientoMapa {
  return {
    id: `${fila}${numero}`,
    etiqueta: `${fila}-${numero}`,
    fila,
    numero,
    columna,
    tipo: 'regular',
    clase_precio: 'regular',
    pareja_asiento_id: null,
    estado: 'libre',
    version: 0,
    ...extra,
  }
}

function mapa(cambios: Partial<Record<string, Partial<AsientoMapa>>> = {}, extra: Partial<MapaFuncion> = {}): MapaFuncion {
  const base = [
    asiento('A', 1, 1),
    asiento('A', 2, 2),
    asiento('A', 3, 4),
    asiento('A', 4, 5),
    ...[1, 2, 3, 4, 5].map((n) => asiento('B', n, n)),
    asiento('B', 6, 6, { tipo: 'silla_ruedas' }),
  ]
  return {
    funcion_id: 'f1',
    generado_en: '2026-11-19T18:00:00-05:00',
    sala: { filas: ['A', 'B'], columnas: 6 },
    precios: { regular: { adulto: '22.00', nino: '15.50', adulto_mayor: '15.50', discapacidad: '15.50' } },
    asientos: base.map((a) => ({ ...a, ...cambios[a.id] })),
    mi_apartado: null,
    ...extra,
  }
}

const RECIBIDO = Date.parse('2026-11-19T18:00:00-05:00')
const inicial = (m: MapaFuncion = mapa()) => aplicarInstantanea(null, m, RECIBIDO)
const paso = (e: EstadoMapa | null, ...acciones: Parameters<typeof reducir>[1][]) =>
  acciones.reduce<EstadoMapa | null>((s, a) => reducir(s, a), e)!

describe('cambios en vivo por versión (E08 §3.3 regla 3)', () => {
  it('aplica un cambio con versión mayor e ignora uno con versión menor o igual', () => {
    const e0 = inicial(mapa({ B1: { version: 2 } }))
    const e1 = paso(e0, {
      tipo: 'cambios',
      cambios: [
        { asiento_id: 'B1', estado: 'apartado', version: 1 },
        { asiento_id: 'B1', estado: 'vendido', version: 2 },
        { asiento_id: 'B2', estado: 'apartado', version: 1 },
      ],
    })
    expect(e1.vivos.get('B1')).toEqual({ estado: 'libre', version: 2 })
    expect(e1.vivos.get('B2')).toEqual({ estado: 'apartado', version: 1 })
  })

  it('una instantánea más vieja que un cambio en vivo no lo deshace', () => {
    const e1 = paso(inicial(), { tipo: 'cambios', cambios: [{ asiento_id: 'B2', estado: 'apartado', version: 3 }] })
    const e2 = aplicarInstantanea(e1, mapa({ B2: { estado: 'libre', version: 2 } }), RECIBIDO)
    expect(e2.vivos.get('B2')).toEqual({ estado: 'apartado', version: 3 })
    const e3 = aplicarInstantanea(e2, mapa({ B2: { estado: 'libre', version: 4 } }), RECIBIDO)
    expect(e3.vivos.get('B2')).toEqual({ estado: 'libre', version: 4 })
  })

  it('si un asiento elegido deja de estar libre, sale de la selección y se anuncia', () => {
    const e1 = paso(inicial(), { tipo: 'alternar', id: 'B2' }, { tipo: 'alternar', id: 'B3' })
    const e2 = paso(e1, { tipo: 'cambios', cambios: [{ asiento_id: 'B2', estado: 'apartado', version: 1 }] })
    expect(e2.seleccion).toEqual(['B3'])
    expect(e2.anuncio).toBe('El asiento B-2 ya no está disponible.')
  })

  it('los cambios que no tocan la selección no se anuncian', () => {
    const e1 = paso(inicial(), { tipo: 'alternar', id: 'B2' })
    const e2 = paso(e1, { tipo: 'cambios', cambios: [{ asiento_id: 'A1', estado: 'vendido', version: 1 }] })
    expect(e2.anuncio).toBe('')
    expect(e2.seleccion).toEqual(['B2'])
  })

  it('la instantánea también depura la selección', () => {
    const e1 = paso(inicial(), { tipo: 'alternar', id: 'B2' }, { tipo: 'alternar', id: 'B3' })
    const e2 = aplicarInstantanea(e1, mapa({ B2: { estado: 'vendido', version: 2 }, B3: { estado: 'bloqueado', version: 1 } }), RECIBIDO)
    expect(e2.seleccion).toEqual([])
    expect(e2.anuncio).toBe('Los asientos B-2 y B-3 ya no están disponibles.')
  })
})

describe('selección local', () => {
  it('solo se eligen asientos libres, y como máximo 10', () => {
    const e = paso(inicial(mapa({ A1: { estado: 'vendido' } })), { tipo: 'alternar', id: 'A1' })
    expect(e.seleccion).toEqual([])
    const ids = e.asientos.filter((a) => a.id !== 'A1').map((a) => a.id)
    const lleno = paso(e, ...ids.map((id) => ({ tipo: 'alternar' as const, id })))
    expect(lleno.seleccion).toHaveLength(Math.min(MAX_SELECCION, ids.length))
  })

  it('alternar dos veces quita el asiento', () => {
    const e = paso(inicial(), { tipo: 'alternar', id: 'B2' }, { tipo: 'alternar', id: 'B2' })
    expect(e.seleccion).toEqual([])
  })

  it('con un apartado activo no se elige nada más', () => {
    const e = inicial(mapa({ B1: { estado: 'apartado', version: 1 } }, { mi_apartado: { id: 'ap', vence_en: '2026-11-19T18:08:00-05:00', asiento_ids: ['B1'] } }))
    expect(paso(e, { tipo: 'alternar', id: 'B2' }).seleccion).toEqual([])
    expect(vistaDe(e, 'B1')).toBe('mio')
  })
})

describe('nombre accesible (E12 §4)', () => {
  const e = inicial(mapa({ A1: { estado: 'apartado' }, A2: { estado: 'vendido' }, A3: { estado: 'bloqueado' } }))
  const de = (id: string, s: EstadoMapa = e) => nombreAccesible(s, s.porId.get(id)!)

  it('libre con precio de adulto', () => {
    expect(de('B2')).toBe('Fila B, asiento 2, libre, S/ 22.00')
  })
  it('estados de los demás, sin precio', () => {
    expect(de('A1')).toBe('Fila A, asiento 1, apartado por otra persona')
    expect(de('A2')).toBe('Fila A, asiento 2, vendido')
    expect(de('A3')).toBe('Fila A, asiento 3, no disponible')
  })
  it('elegido sigue diciendo libre (aria-pressed lo marca)', () => {
    expect(de('B2', paso(e, { tipo: 'alternar', id: 'B2' }))).toBe('Fila B, asiento 2, libre, S/ 22.00')
  })
  it('silla de ruedas: precio de discapacidad y su tipo', () => {
    expect(de('B6')).toBe('Fila B, asiento 6, libre, S/ 15.50, espacio para silla de ruedas')
  })
})

describe('teclado del mapa (E12 §4)', () => {
  const filas = filasDe(inicial())

  it('izquierda y derecha saltan el pasillo y se detienen en los bordes', () => {
    expect(moverFoco(filas, 'A2', 'ArrowRight')).toBe('A3')
    expect(moverFoco(filas, 'A3', 'ArrowLeft')).toBe('A2')
    expect(moverFoco(filas, 'A1', 'ArrowLeft')).toBe('A1')
    expect(moverFoco(filas, 'B6', 'ArrowRight')).toBe('B6')
  })
  it('arriba y abajo van a la misma columna o a la más cercana', () => {
    expect(moverFoco(filas, 'A3', 'ArrowDown')).toBe('B4') // columna 4
    expect(moverFoco(filas, 'B3', 'ArrowUp')).toBe('A2') // columna 3 no existe en A: la 2 está a la misma distancia que la 4, gana la primera
    expect(moverFoco(filas, 'B6', 'ArrowUp')).toBe('A4')
    expect(moverFoco(filas, 'A1', 'ArrowUp')).toBe('A1')
    expect(moverFoco(filas, 'B1', 'ArrowDown')).toBe('B1')
  })
  it('Inicio y Fin van a los extremos de la fila; con Control, del mapa', () => {
    expect(moverFoco(filas, 'B3', 'Home')).toBe('B1')
    expect(moverFoco(filas, 'B3', 'End')).toBe('B6')
    expect(moverFoco(filas, 'B3', 'Home', true)).toBe('A1')
    expect(moverFoco(filas, 'A1', 'End', true)).toBe('B6')
  })
  it('un asiento desconocido no mueve el foco', () => {
    expect(moverFoco(filas, 'Z9', 'ArrowRight')).toBeNull()
  })
})

describe('contador del apartado', () => {
  const vence = '2026-11-19T18:08:00-05:00'
  const ahora = Date.parse('2026-11-19T18:00:00-05:00')

  it('cuenta con la hora del servidor (desfase)', () => {
    expect(segundosRestantes(vence, ahora, 0)).toBe(480)
    expect(segundosRestantes(vence, ahora, 30_000)).toBe(450) // el servidor va 30 s adelante
    expect(segundosRestantes(vence, ahora + 479_100, 0)).toBe(1) // redondea hacia arriba
    expect(segundosRestantes(vence, ahora + 600_000, 0)).toBe(0)
    expect(segundosRestantes('no es fecha', ahora, 0)).toBe(0)
  })
  it('formato y niveles: urgente desde 60 s, vencido en 0', () => {
    expect(formatoContador(479)).toBe('7:59')
    expect(formatoContador(5)).toBe('0:05')
    expect(nivelContador(61)).toBe('normal')
    expect(nivelContador(60)).toBe('urgente')
    expect(nivelContador(0)).toBe('vencido')
    expect(contadorEnPalabras(61)).toBe('1 minuto y 1 segundo')
    expect(contadorEnPalabras(120)).toBe('2 minutos')
    expect(contadorEnPalabras(45)).toBe('45 segundos')
  })
  it('el desfase sale de generado_en del mapa y de creado_en del apartado', () => {
    const e = aplicarInstantanea(null, mapa(), RECIBIDO - 2000)
    expect(e.desfaseMs).toBe(2000)
    const ap: Apartado = {
      id: 'ap',
      funcion_id: 'f1',
      estado: 'activo',
      creado_en: '2026-11-19T18:00:05-05:00',
      vence_en: '2026-11-19T18:08:05-05:00',
      asientos: [{ asiento_id: 'B2', etiqueta: 'B-2', tipo: 'regular', precios_por_tipo: {}, tipos_permitidos: [] }],
    }
    const e2 = paso(e, { tipo: 'alternar', id: 'B2' }, { tipo: 'apartado', apartado: ap, recibidoMs: RECIBIDO })
    expect(e2.desfaseMs).toBe(5000)
    expect(e2.miApartado?.asiento_ids).toEqual(['B2'])
    expect(e2.seleccion).toEqual([])
    expect(vistaDe(e2, 'B2')).toBe('mio')
    // El evento en vivo de su propio apartado (versión mayor) se sigue aplicando.
    const e3 = paso(e2, { tipo: 'cambios', cambios: [{ asiento_id: 'B2', estado: 'apartado', version: 1 }] })
    expect(e3.vivos.get('B2')).toEqual({ estado: 'apartado', version: 1 })
  })
})

describe('errores al apartar (E07 §6.1, E12 §6)', () => {
  const e = paso(inicial(), { tipo: 'alternar', id: 'B2' }, { tipo: 'alternar', id: 'B3' })
  const err = (codigo: string, datos: Record<string, unknown> = {}) => new ErrorApi(409, codigo, 't-1', datos)

  it('ASIENTO_NO_DISPONIBLE: marca los de datos.asiento_ids, los quita y pide refrescar', () => {
    const r = interpretarRechazo(err('ASIENTO_NO_DISPONIBLE', { asiento_ids: ['B2', 'B3'] }), e)
    expect(r.perdidos).toEqual(['B2', 'B3'])
    expect(r.refrescar).toBe(true)
    expect(r.mensaje).toBe('Alguien tomó los asientos B-2 y B-3 un instante antes. No se apartó ninguno. Elige otros.')
    const e2 = paso(e, { tipo: 'rechazo', perdidos: r.perdidos, aislados: r.aislados })
    expect(e2.seleccion).toEqual([])
    expect(e2.perdidos).toEqual(['B2', 'B3'])
    expect(vistaDe(e2, 'B2')).toBe('apartado')
  })

  it('ASIENTO_NO_DISPONIBLE ignora ids que no son de este mapa', () => {
    const r = interpretarRechazo(err('ASIENTO_NO_DISPONIBLE', { asiento_ids: ['B2', 'otro'] }), e)
    expect(r.perdidos).toEqual(['B2'])
    expect(r.mensaje).toContain('el asiento B-2')
  })

  it('ASIENTO_AISLADO: señala datos.asientos_aislados y propone incluirlo', () => {
    const r = interpretarRechazo(err('ASIENTO_AISLADO', { asientos_aislados: ['B-4'] }), e)
    expect(r.aislados).toEqual(['B4'])
    expect(r.refrescar).toBe(false)
    expect(r.mensaje).toBe('Tu selección deja un asiento solo (B-4). Mueve tu selección un lugar o incluye ese asiento.')
    const e2 = paso(e, { tipo: 'rechazo', perdidos: [], aislados: r.aislados })
    expect(e2.seleccion).toEqual(['B2', 'B3'])
    const e3 = paso(e2, { tipo: 'elegir', ids: [...e2.seleccion, ...r.aislados] })
    expect(e3.seleccion).toEqual(['B2', 'B3', 'B4'])
    expect(e3.aislados).toEqual([])
  })

  it('PASE_REQUERIDO, LIMITE_ASIENTOS y errores sin código', () => {
    expect(interpretarRechazo(err('PASE_REQUERIDO'), e).sinPase).toBe(true)
    expect(interpretarRechazo(err('LIMITE_ASIENTOS', { maximo: 10 }), e).mensaje).toBe(
      'Puedes elegir hasta 10 asientos por compra. No se apartó ninguno. Quita alguno e inténtalo de nuevo.',
    )
    expect(interpretarRechazo(err('APARTADO_ACTIVO_EXISTENTE'), e).refrescar).toBe(true)
    expect(interpretarRechazo(new Error('x'), e).mensaje).toContain('No pudimos completar')
  })
})

describe('sugerencia', () => {
  it('mensajes de SIN_BLOQUE y PRESUPUESTO_INSUFICIENTE', () => {
    expect(mensajeSugerencia('SIN_BLOQUE', 4)).toContain('4 asientos libres juntos')
    expect(mensajeSugerencia('PRESUPUESTO_INSUFICIENTE', 2)).toContain('dentro de tu presupuesto')
  })
  it('el presupuesto se normaliza como texto decimal', () => {
    expect(normalizarPresupuesto('')).toBeNull()
    expect(normalizarPresupuesto(' 50 ')).toBe('50.00')
    expect(normalizarPresupuesto('S/ 44.5')).toBe('44.50')
    expect(normalizarPresupuesto('44,50')).toBe('44.50')
    expect(normalizarPresupuesto('007.10')).toBe('7.10')
    expect(normalizarPresupuesto('-3')).toBeUndefined()
    expect(normalizarPresupuesto('12.345')).toBeUndefined()
    expect(normalizarPresupuesto('abc')).toBeUndefined()
  })
  it('elegir la sugerencia descarta lo que ya no está libre', () => {
    const e = paso(inicial(mapa({ B3: { estado: 'vendido' } })), { tipo: 'elegir', ids: ['B2', 'B3', 'B4'] })
    expect(e.seleccion).toEqual(['B2', 'B4'])
  })
})
