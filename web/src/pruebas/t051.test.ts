// T-051: gestión II y cuenta (E12 §3, §11; E07 §3, §10, §14; dudas 305 a 350).
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ErrorApi, nombreDeArchivo } from '../api/cliente'
import type { Compra, CorridaPronostico, Panel, ReclamoCompleto, SesionAbierta } from '../api/tipos'
import { mensajeDeError } from '../componentes/errores'
import { puede, puedeAlguna } from '../componentes/permisos'
import { contadorVisible, limiteDeBandeja, nombreEnlaceAvisos } from '../areas/cliente/avisos/contexto'
import { codigoDeAcceso, nombreArchivoDatos, ordenarSesiones, SE_CONSERVA } from '../areas/cliente/cuenta/logica'
import {
  cuerpoReclamo,
  erroresDelServidor,
  HOJA_VACIA,
  montoReclamado,
  normalizarCodigoSeguimiento,
  normalizarNumeroReclamo,
  numeroReclamoValido,
  revisarHoja,
  type HojaReclamo,
} from '../areas/cliente/reclamos/logica'
import { detalleEnPalabras } from '../areas/gestion/antifraude/logica'
import { errorDeFiltros, FILTROS_VACIOS } from '../areas/gestion/auditoria/logica'
import { pantallasDe } from '../areas/gestion/comun/pantallas'
import { armarReembolso, ayerLima, firmaReembolso, saldoReembolsable, sumaEntradas } from '../areas/gestion/finanzas/logica'
import {
  anchoBarra,
  corridasSinSuperar,
  decimas,
  diasDelRango,
  errorDeRango,
  juevesDe,
  MAX_DIAS_PANEL,
  ocupacionTotal,
  porcentaje,
  pronosticoPorDia,
  rellenarDias,
  semanaActual,
  semanaSiguiente,
  textoDecimas,
  totalesVentas,
} from '../areas/gestion/panel/logica'
import { esFinal, porcentajeMetrica, porcentajeOcupacion, sondearCorrida, veredicto } from '../areas/gestion/pronostico/logica'
import { filtrarReclamos, plazoDe, revisarRespuesta } from '../areas/gestion/reclamos/logica'
import { erroresDePersonal } from '../areas/gestion/personal/logica'

// Permisos por rol de E10 §4, copiados a mano: lo que `GET /yo` devuelve para cada uno.
const PERMISOS: Record<string, string[]> = {
  supervisor_sede: ['aforo.ver', 'cortesia.emitir', 'ingreso.validar', 'lectores.ver', 'reclamo.gestionar'],
  operaciones: [
    'aforo.ver', 'asiento.bloquear', 'catalogo.administrar', 'funcion.cancelar', 'pelicula.administrar',
    'pronostico.ver', 'sede.administrar',
  ],
  gerencia_comercial: [
    'aforo.ver', 'aprobacion.resolver', 'auditoria.ver', 'cortesia.emitir', 'panel.ver', 'parametro.administrar',
    'precio.administrar', 'preventa.administrar', 'pronostico.ver',
  ],
  finanzas: ['antifraude.ver', 'auditoria.ver', 'conciliacion.gestionar', 'reclamo.gestionar', 'reembolso.manual', 'reporte.exportar'],
  admin_ti: ['antifraude.ver', 'auditoria.ver', 'personal.administrar'],
  cajero: ['caja.operar', 'taquilla.vender'],
}
const personal = (rol: string) => ({ tipo: 'personal' as const, permisos: PERMISOS[rol] ?? [] })
const rutas = (rol: string) => pantallasDe(personal(rol)).map((p) => p.ruta)

describe('qué ve cada rol (acceso.ts + permisos de GET /yo)', () => {
  it('puede: público, sesión, cliente y permiso', () => {
    expect(puede(null, 'POST /api/v1/reclamos')).toBe(true)
    expect(puede(null, 'GET /api/v1/yo/notificaciones')).toBe(false)
    expect(puede({ tipo: 'cliente', permisos: [] }, 'GET /api/v1/yo/notificaciones')).toBe(true)
    expect(puede({ tipo: 'cliente', permisos: [] }, 'GET /api/v1/yo/datos')).toBe(true)
    expect(puede(personal('finanzas'), 'GET /api/v1/yo/datos')).toBe(false)
    expect(puede(personal('gerencia_comercial'), 'GET /api/v1/admin/panel')).toBe(true)
    expect(puede(personal('finanzas'), 'GET /api/v1/admin/panel')).toBe(false)
    // Un cliente nunca tiene permisos de personal, aunque viniera la lista.
    expect(puede({ tipo: 'cliente', permisos: [] }, 'GET /api/v1/admin/reclamos')).toBe(false)
    expect(puedeAlguna(personal('operaciones'), ['GET /api/v1/admin/panel', 'GET /api/v1/admin/salas'])).toBe(true)
  })

  it('gerencia ve el panel y el pronóstico, pero no finanzas ni personal', () => {
    const r = rutas('gerencia_comercial')
    expect(r).toEqual(expect.arrayContaining(['panel', 'pronostico', 'aforo', 'precios', 'aprobaciones', 'auditoria', 'cortesias']))
    for (const no of ['conciliacion', 'reembolsos', 'reportes', 'reclamos', 'antifraude', 'personal', 'funciones', 'salas']) {
      expect(r).not.toContain(no)
    }
  })

  it('finanzas ve conciliación, reembolsos, reportes, reclamos, auditoría y antifraude', () => {
    expect(rutas('finanzas')).toEqual(['conciliacion', 'reembolsos', 'reportes', 'reclamos', 'auditoria', 'antifraude'])
  })

  it('admin TI ve personal, auditoría y antifraude; el supervisor, sus reclamos', () => {
    expect(rutas('admin_ti')).toEqual(['auditoria', 'antifraude', 'personal'])
    expect(rutas('supervisor_sede')).toEqual(['aforo', 'cortesias', 'reclamos'])
    expect(rutas('operaciones')).toEqual(['aforo', 'funciones', 'peliculas', 'salas', 'pronostico'])
    expect(rutas('cajero')).toEqual([])
  })

  it('sin sesión de personal se listan todas (cada una pide ingresar)', () => {
    expect(pantallasDe(null).length).toBe(19)
    expect(pantallasDe({ tipo: 'cliente', permisos: [] }).length).toBe(19)
  })
})

describe('panel: rango, relleno de días y cifras sin float', () => {
  it('semana de cine: jueves a miércoles; la siguiente es la que propone el panel (duda 342)', () => {
    expect(juevesDe('2026-11-20')).toBe('2026-11-19') // viernes → jueves
    expect(juevesDe('2026-11-19')).toBe('2026-11-19')
    expect(juevesDe('2026-11-25')).toBe('2026-11-19') // miércoles
    // 20 nov 2026 a las 23:30 de Lima ya es 21 nov en UTC: manda el día de Lima.
    const ahora = new Date('2026-11-21T04:30:00Z')
    expect(semanaActual(ahora)).toEqual({ desde: '2026-11-19', hasta: '2026-11-25' })
    expect(semanaSiguiente(ahora)).toEqual({ desde: '2026-11-26', hasta: '2026-12-02' })
  })

  it('rellena con cero los días sin ventas y suma en céntimos', () => {
    const ventas: Panel['ventas_por_dia'] = [
      { fecha: '2026-11-19', compras: 2, entradas: 3, total: '37.50' },
      { fecha: '2026-11-22', compras: 1, entradas: 1, total: '0.10' },
    ]
    const dias = rellenarDias(ventas, '2026-11-18', '2026-11-22')
    expect(dias.map((d) => d.fecha)).toEqual(['2026-11-18', '2026-11-19', '2026-11-20', '2026-11-21', '2026-11-22'])
    expect(dias.map((d) => d.centimos)).toEqual([0, 3750, 0, 0, 10])
    expect(totalesVentas(dias)).toEqual({ compras: 3, entradas: 4, centimos: 3760 })
    // 0.1 + 0.2 en float da 0.30000000000000004; en céntimos, exacto.
    const tres = rellenarDias(
      [
        { fecha: '2026-11-01', compras: 1, entradas: 1, total: '0.10' },
        { fecha: '2026-11-02', compras: 1, entradas: 1, total: '0.20' },
      ],
      '2026-11-01',
      '2026-11-02',
    )
    expect(totalesVentas(tres).centimos).toBe(30)
  })

  it('cruza el fin de mes y el fin de año', () => {
    expect(diasDelRango('2026-12-30', '2027-01-02')).toEqual(['2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'])
  })

  it('pide siempre un rango válido y acotado (duda 350)', () => {
    expect(errorDeRango('', '2026-11-20')).toMatch(/dos fechas/)
    expect(errorDeRango('2026-11-21', '2026-11-20')).toMatch(/anterior/)
    expect(errorDeRango('2026-11-01', '2026-11-30')).toBeNull()
    expect(errorDeRango('2026-01-01', '2026-12-31')).toMatch(String(MAX_DIAS_PANEL))
  })

  it('ocupación: fracción de 3 decimales a porcentaje en milésimas enteras', () => {
    expect(porcentaje('0.027')).toBe('2.7 %')
    expect(porcentaje('0.5')).toBe('50.0 %')
    expect(porcentaje('1.000')).toBe('100.0 %')
    expect(porcentaje('0.000')).toBe('0.0 %')
    expect(porcentaje('basura')).toBe('—')
    // Total de sedes: 1/3 → 0.333; 2/3 → 0.667 (empate hacia arriba, como el servidor).
    const sede = (vendidas: number, capacidad: number) => ({
      sede_id: 'x', sede_codigo: 'X', funciones: 1, capacidad, vendidas, ocupacion: '0',
    })
    expect(ocupacionTotal([sede(1, 3)]).fraccion).toBe('0.333')
    expect(ocupacionTotal([sede(1, 3), sede(1, 0)]).fraccion).toBe('0.667')
    expect(ocupacionTotal([sede(1, 2000)]).fraccion).toBe('0.001') // 0.0005 → hacia arriba
    expect(ocupacionTotal([]).fraccion).toBe('0.000')
  })

  it('entradas esperadas en décimas enteras', () => {
    expect(decimas('35.3')).toBe(353)
    expect(decimas('-4.7')).toBe(-47)
    expect(decimas('12')).toBe(120)
    expect(textoDecimas(353)).toBe('35.3')
    expect(textoDecimas(-47)).toBe('-4.7')
    expect(textoDecimas(30, { signo: true })).toBe('+3.0')
    expect(anchoBarra(0, 10)).toBe(0)
    expect(anchoBarra(1, 1000)).toBe(1) // visible aunque sea poco
    expect(anchoBarra(10, 10)).toBe(100)
  })

  it('pronóstico frente a lo real, por día de Lima, y las corridas que no superan la línea base', () => {
    const fila = (inicia_en: string, esperadas: string, vendidas: number, supera: boolean) => ({
      funcion_id: inicia_en, sede_id: 's', sede_codigo: 'LOL', pelicula_titulo: 'P', inicia_en, capacidad: 100,
      corrida_id: supera ? 'c1' : 'c2', supera_linea_base: supera, entradas_esperadas: esperadas,
      entradas_vendidas: vendidas, diferencia: '0.0',
    })
    const dias = pronosticoPorDia([
      fila('2026-11-26T22:00:00-05:00', '10.1', 3, true),
      fila('2026-11-26T23:30:00-05:00', '0.2', 1, true), // 04:30 UTC del 27: sigue siendo el 26 en Lima
      fila('2026-11-27T15:00:00-05:00', '5.0', 9, false),
    ])
    expect(dias).toEqual([
      { fecha: '2026-11-26', funciones: 2, esperadasDecimas: 103, vendidas: 4 },
      { fecha: '2026-11-27', funciones: 1, esperadasDecimas: 50, vendidas: 9 },
    ])
    const corridas = [
      { id: 'c1', semana_inicio: '2026-11-26', ejecutada_en: '', estado: 'completada', modelo: 'm', supera_linea_base: true },
      { id: 'c2', semana_inicio: '2026-12-03', ejecutada_en: '', estado: 'completada', modelo: 'm', supera_linea_base: false },
    ] as CorridaPronostico[]
    expect(corridasSinSuperar(corridas).map((c) => c.id)).toEqual(['c2'])
  })
})

describe('pronóstico: sondeo de la corrida y métricas', () => {
  afterEach(() => vi.useRealTimers())
  const corrida = (estado: CorridaPronostico['estado'], supera: boolean | null = null): CorridaPronostico => ({
    id: 'c', semana_inicio: '2026-11-26', ejecutada_en: '2026-11-20T10:00:00-05:00', estado, modelo: null, supera_linea_base: supera,
  })

  it('vuelve a pedir hasta que la corrida queda completada', async () => {
    vi.useFakeTimers()
    const respuestas = [[corrida('pendiente')], [corrida('pendiente')], [corrida('completada', true)]]
    const pedir = vi.fn(async () => respuestas.shift() ?? [])
    const alCambiar = vi.fn()
    const alTerminar = vi.fn()
    sondearCorrida({ id: 'c', pedir, alCambiar, alTerminar, intervaloMs: 2000 })
    expect(pedir).not.toHaveBeenCalled() // la primera vuelta espera: el POST acaba de responder
    await vi.advanceTimersByTimeAsync(2000)
    await vi.advanceTimersByTimeAsync(2000)
    expect(alTerminar).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(2000)
    expect(pedir).toHaveBeenCalledTimes(3)
    expect(alTerminar).toHaveBeenCalledWith('final')
    expect(alCambiar).toHaveBeenLastCalledWith(expect.objectContaining({ estado: 'completada' }))
    await vi.advanceTimersByTimeAsync(10_000)
    expect(pedir).toHaveBeenCalledTimes(3) // ya no pide más
  })

  it('un error de red no corta el sondeo; se rinde tras el máximo de intentos', async () => {
    vi.useFakeTimers()
    const pedir = vi.fn().mockRejectedValueOnce(new Error('sin red')).mockResolvedValue([corrida('pendiente')])
    const alTerminar = vi.fn()
    sondearCorrida({ id: 'c', pedir, alCambiar: () => undefined, alTerminar, intervaloMs: 1000, maxIntentos: 3 })
    await vi.advanceTimersByTimeAsync(3000)
    expect(pedir).toHaveBeenCalledTimes(3)
    expect(alTerminar).toHaveBeenCalledWith('agotado')
  })

  it('cancelar detiene el sondeo (al salir de la pantalla)', async () => {
    vi.useFakeTimers()
    const pedir = vi.fn(async () => [corrida('pendiente')])
    const s = sondearCorrida({ id: 'c', pedir, alCambiar: () => undefined, alTerminar: () => undefined, intervaloMs: 1000 })
    await vi.advanceTimersByTimeAsync(1000)
    s.cancelar()
    await vi.advanceTimersByTimeAsync(5000)
    expect(pedir).toHaveBeenCalledTimes(1)
  })

  it('una fallida también termina', async () => {
    vi.useFakeTimers()
    const alTerminar = vi.fn()
    sondearCorrida({ id: 'c', pedir: async () => [corrida('fallida')], alCambiar: () => undefined, alTerminar, intervaloMs: 10 })
    await vi.advanceTimersByTimeAsync(10)
    expect(alTerminar).toHaveBeenCalledWith('final')
    expect(esFinal('fallida')).toBe(true)
    expect(esFinal('pendiente')).toBe(false)
  })

  it('métricas y ocupación esperada como porcentaje; veredicto frente a la línea base', () => {
    expect(porcentajeMetrica(0.2123)).toBe('21.2 %')
    expect(porcentajeMetrica(0.9031)).toBe('90.3 %')
    expect(porcentajeMetrica(0.00049)).toBe('0.0 %')
    expect(porcentajeMetrica(0.0005)).toBe('0.1 %')
    expect(porcentajeMetrica(undefined)).toBe('—')
    expect(porcentajeOcupacion('0.235')).toBe('23.5 %')
    expect(veredicto(corrida('completada', false))).toMatch(/no supera/i)
    expect(veredicto(corrida('completada', true))).toMatch(/supera/i)
    expect(veredicto(corrida('pendiente'))).toMatch(/calculando/i)
  })
})

describe('Libro de Reclamaciones (cliente)', () => {
  const llena: HojaReclamo = {
    ...HOJA_VACIA,
    tipo: 'reclamo',
    sede_id: 'sede',
    nombre: ' Rosa Ccori ',
    doc_numero: '41234567',
    domicilio: 'Jr. Las Retamas 245',
    correo: 'rosa@prueba.kuntur',
    bien_tipo: 'servicio',
    monto_reclamado: '18',
    descripcion: 'Empezó tarde.',
    pedido: 'Devolución.',
    codigo_compra: 'kc-7h2k9qxm',
  }

  it('exige los campos obligatorios de E07 §10.1', () => {
    const errores = revisarHoja(HOJA_VACIA)
    expect(Object.keys(errores).sort()).toEqual(
      ['bien_tipo', 'correo', 'descripcion', 'doc_numero', 'domicilio', 'nombre', 'pedido', 'sede_id', 'tipo'].sort(),
    )
    expect(revisarHoja(llena)).toEqual({})
    expect(revisarHoja({ ...llena, es_menor: true })).toHaveProperty('apoderado_nombre')
    expect(revisarHoja({ ...llena, doc_numero: '123' })).toHaveProperty('doc_numero')
    expect(revisarHoja({ ...llena, doc_tipo: 'ruc', doc_numero: '20123456789' })).toEqual({})
    expect(revisarHoja({ ...llena, telefono: 'abc' })).toHaveProperty('telefono')
  })

  it('monto en texto de dos decimales, sin float', () => {
    expect(montoReclamado('18')).toBe('18.00')
    expect(montoReclamado('18,5')).toBe('18.50')
    expect(montoReclamado('S/ 37.50')).toBe('37.50')
    expect(montoReclamado('')).toBeNull()
    expect(montoReclamado('0')).toBeUndefined()
    expect(montoReclamado('1.234')).toBeUndefined()
  })

  it('arma el cuerpo: recorta, pone en mayúsculas el código de compra y no envía opcionales vacíos', () => {
    const c = cuerpoReclamo(llena)
    expect(c).toMatchObject({ nombre: 'Rosa Ccori', monto_reclamado: '18.00', codigo_compra: 'KC-7H2K9QXM', telefono: null, apoderado_nombre: null })
  })

  it('lleva los errores de VALIDACION del servidor a su campo', () => {
    const e = new ErrorApi(422, 'VALIDACION', null, { errores: [{ campo: 'body.doc_numero', mensaje: 'x' }, { campo: 'otro', mensaje: 'y' }] })
    expect(erroresDelServidor(e)).toEqual({ doc_numero: 'Revisa este dato.' })
  })

  it('el código de seguimiento distingue mayúsculas: se convierte al escribirlo (duda 321)', () => {
    expect(normalizarCodigoSeguimiento('pwka-egt4 pmgq')).toBe('PWKA-EGT4PMGQ')
    expect(normalizarNumeroReclamo(' lr-2026-000012 ')).toBe('LR-2026-000012')
    expect(numeroReclamoValido('LR-2026-000012')).toBe(true)
    expect(numeroReclamoValido('LR-26-12')).toBe(false)
  })
})

describe('reclamos (gestión): plazo visible y respuesta', () => {
  const ahora = new Date('2026-11-20T15:00:00-05:00')
  const reclamo = (estado: ReclamoCompleto['estado'], vence: string, respondido: string | null = null) =>
    ({ estado, vence_en: vence, respondido_en: respondido, id: vence }) as ReclamoCompleto

  it('dice cuánto falta, si vence hoy o si ya venció', () => {
    expect(plazoDe(reclamo('registrado', '2026-11-27T10:00:00-05:00'), ahora)).toEqual({ texto: 'Vence en 7 días', urge: false })
    expect(plazoDe(reclamo('en_atencion', '2026-11-21T10:00:00-05:00'), ahora)).toEqual({ texto: 'Vence mañana', urge: true })
    expect(plazoDe(reclamo('registrado', '2026-11-20T18:00:00-05:00'), ahora)).toEqual({ texto: 'Vence hoy', urge: true })
    expect(plazoDe(reclamo('registrado', '2026-11-18T10:00:00-05:00'), ahora)).toEqual({ texto: 'Venció hace 2 días', urge: true })
    expect(plazoDe(reclamo('respondido', '2026-11-18T10:00:00-05:00', '2026-11-17T10:00:00-05:00'), ahora).texto).toBe('Respondido a tiempo')
    expect(plazoDe(reclamo('respondido', '2026-11-18T10:00:00-05:00', '2026-11-19T10:00:00-05:00'), ahora).texto).toBe('Respondido fuera de plazo')
  })

  it('sin responder: el más urgente primero', () => {
    const lista = [
      reclamo('registrado', '2026-11-30T10:00:00-05:00'),
      reclamo('respondido', '2026-11-01T10:00:00-05:00', '2026-11-01T09:00:00-05:00'),
      reclamo('en_atencion', '2026-11-22T10:00:00-05:00'),
    ]
    expect(filtrarReclamos(lista, 'pendientes').map((r) => r.vence_en)).toEqual(['2026-11-22T10:00:00-05:00', '2026-11-30T10:00:00-05:00'])
    expect(filtrarReclamos(lista, 'respondidos')).toHaveLength(1)
    expect(filtrarReclamos(lista, 'todos')).toHaveLength(3)
  })

  it('la respuesta tiene al menos 20 caracteres (E07 §10)', () => {
    expect(revisarRespuesta('   ')).toMatch(/Escribe/)
    expect(revisarRespuesta('Muy corta')).toMatch(/20/)
    expect(revisarRespuesta('Lamentamos la demora; devolvimos el importe.')).toBeNull()
  })
})

describe('reembolso manual (duda 305)', () => {
  const compra = {
    id: 'c', total: '37.50',
    reembolsos: [{ id: 'r', motivo: 'manual_reclamo', monto: '10.00', medio: 'yape', estado: 'completado', creado_en: '', completado_en: null }],
    entradas: [
      { id: 'e1', precio: '18.75', estado: 'vigente' },
      { id: 'e2', precio: '18.75', estado: 'vigente' },
    ],
  } as unknown as Compra

  it('saldo y suma de entradas en céntimos', () => {
    expect(saldoReembolsable(compra)).toBe(2750)
    expect(sumaEntradas(compra, ['e1', 'e2'])).toBe(3750)
  })

  it('exige motivo, y entradas o monto; el monto no pasa del saldo', () => {
    expect(armarReembolso('c', [], null, 'corto', 2750).errores).toMatchObject({ motivo: expect.any(String), entradas: expect.any(String) })
    expect(armarReembolso('c', [], '30.00', 'Reclamo LR-2026-000001', 2750).errores.monto).toMatch(/27.50/)
    expect(armarReembolso('c', [], '0.00', 'Reclamo LR-2026-000001', 2750).errores.monto).toMatch(/mayor que cero/)
    expect(armarReembolso('c', [], undefined, 'Reclamo LR-2026-000001', 2750).errores.monto).toBeDefined()
    const ok = armarReembolso('c', ['e2', 'e1'], null, '  Reclamo LR-2026-000001 ', 2750)
    expect(ok.cuerpo).toEqual({ compra_id: 'c', entrada_ids: ['e1', 'e2'], motivo_texto: 'Reclamo LR-2026-000001' })
  })

  it('la misma solicitud da la misma firma (misma clave de idempotencia al reintentar)', () => {
    const a = armarReembolso('c', ['e2', 'e1'], '5.00', 'Reclamo LR-2026-000001', 2750).cuerpo!
    const b = armarReembolso('c', ['e1', 'e2'], '5.00', 'Reclamo LR-2026-000001', 2750).cuerpo!
    const c = armarReembolso('c', ['e1'], '5.00', 'Reclamo LR-2026-000001', 2750).cuerpo!
    expect(firmaReembolso(a)).toBe(firmaReembolso(b))
    expect(firmaReembolso(a)).not.toBe(firmaReembolso(c))
  })

  it('ayer en Lima para conciliar', () => {
    expect(ayerLima(new Date('2026-11-20T03:30:00Z'))).toBe('2026-11-18') // aún 19 nov en Lima
  })
})

describe('cuenta, privacidad y notificaciones', () => {
  it('sesiones: la actual primero y luego por último uso', () => {
    const s = (id: string, actual: boolean, uso: string) => ({ id, actual, ultimo_uso_en: uso }) as SesionAbierta
    expect(
      ordenarSesiones([s('a', false, '2026-11-01T00:00:00Z'), s('b', false, '2026-11-10T00:00:00Z'), s('c', true, '2026-10-01T00:00:00Z')]).map(
        (x) => x.id,
      ),
    ).toEqual(['c', 'b', 'a'])
  })

  it('código de borrado de 6 cifras; nombre del archivo de datos', () => {
    expect(codigoDeAcceso(' 123 456 ')).toBe('123456')
    expect(codigoDeAcceso('12345')).toBeNull()
    expect(nombreArchivoDatos(null, new Date('2026-11-21T03:00:00Z'))).toBe('kuntur-mis-datos-2026-11-20.json')
    expect(nombreArchivoDatos('kuntur-mis-datos-2026-11-19.json', new Date())).toBe('kuntur-mis-datos-2026-11-19.json')
    expect(nombreDeArchivo('attachment; filename="kuntur-mis-datos-2026-11-20.json"')).toBe('kuntur-mis-datos-2026-11-20.json')
    expect(nombreDeArchivo('attachment; filename="../../etc/passwd"')).toBe('passwd')
    expect(nombreDeArchivo(null)).toBeNull()
  })

  it('el borrado explica que los comprobantes se conservan por obligación tributaria (E12 §11)', () => {
    expect(SE_CONSERVA.join(' ')).toMatch(/comprobantes/i)
    expect(SE_CONSERVA.join(' ')).toMatch(/tributari/i)
    const e = new ErrorApi(409, 'CUENTA_CON_ENTRADAS_VIGENTES', null, {})
    expect(mensajeDeError(e)).toMatch(/No se borró nada/)
  })

  it('enlace de notificaciones con el número de no leídas', () => {
    expect(nombreEnlaceAvisos(null)).toBe('Notificaciones')
    expect(nombreEnlaceAvisos(0)).toBe('Notificaciones')
    expect(nombreEnlaceAvisos(3)).toBe('Notificaciones, 3 sin leer')
    expect(contadorVisible(0)).toBeNull()
    expect(contadorVisible(150)).toBe('99+')
    expect(limiteDeBandeja(0)).toBe(50)
    expect(limiteDeBandeja(120)).toBe(120)
    expect(limiteDeBandeja(500)).toBe(200)
  })
})

describe('auditoría, personal y antifraude', () => {
  it('filtros de auditoría', () => {
    expect(errorDeFiltros(FILTROS_VACIOS)).toBeNull()
    expect(errorDeFiltros({ ...FILTROS_VACIOS, actorId: 'abc' })).toMatch(/36/)
    expect(errorDeFiltros({ ...FILTROS_VACIOS, desde: '2026-11-20', hasta: '2026-11-01' })).toMatch(/anterior/)
    // La auditoría no tiene tope de días.
    expect(errorDeFiltros({ ...FILTROS_VACIOS, desde: '2025-01-01', hasta: '2026-11-01' })).toBeNull()
  })

  it('errores de personal por campo', () => {
    const e = new ErrorApi(422, 'VALIDACION', null, { errores: [{ campo: 'sede_id', mensaje: 'x' }] })
    expect(erroresDePersonal(e).sede_id).toMatch(/sede/)
    expect(erroresDePersonal(new Error('x'))).toEqual({})
  })

  it('el detalle de cada regla en palabras', () => {
    expect(detalleEnPalabras({ regla: 'acaparamiento', detalle: { entradas_vivas: 12, funcion_id: 'f' } })).toMatch(/12 entradas/)
    expect(detalleEnPalabras({ regla: 'velocidad_compras', detalle: { compras_completadas: 6, maximo: 5, ventana_min: 60 } })).toMatch(
      /6 compras completadas en 60 minutos \(el máximo es 5\)/,
    )
    expect(detalleEnPalabras({ regla: 'nueva', detalle: { algo_raro: 1 } })).toBe('algo raro: 1')
  })
})
