// T-045: web de gestión (E12 §3, §6; E07 §5, §12 a §14; E09 §2.5, §2.6, §8; E10 §5).
import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'

import { ErrorApi } from '../api/cliente'
import type { SolicitudAprobacion, VersionPrecios } from '../api/tipos'
import { Confirmar } from '../componentes/Confirmar'
import { mensajeDeError } from '../componentes/errores'
import { FilaSolicitud } from '../areas/gestion/aprobaciones/Aprobaciones'
import { describir, puedeResolver, textoResuelta } from '../areas/gestion/aprobaciones/logica'
import { armarFuncion, armarPelicula, bloqueadosDe, formDePelicula, motivoBloqueoValido, textoCancelada } from '../areas/gestion/catalogo/logica'
import {
  accionesDeFuncion,
  aLocalLima,
  desdeLocalLima,
  erroresDeVersion,
  ESTADO_CORTESIA,
  ESTADO_PREVENTA,
  ESTADO_SOLICITUD,
  ESTADO_VERSION,
  normalizarEntero,
  normalizarMonto,
  normalizarOcupacion,
  normalizarPorcentaje,
  rangoDe,
  textoEstado,
} from '../areas/gestion/comun/logica'
import { alternarLibre } from '../areas/gestion/comun/mapa'
import { PANTALLAS_GESTION } from '../areas/gestion/comun/pantallas'
import { entradasConQr, quedoPendiente, validarCortesia } from '../areas/gestion/cortesias/logica'
import {
  armarPedido,
  conNombresDeSede,
  editable,
  esPendiente,
  formDesdeVersion,
  hayCambios,
  proximoJueves,
  publicable,
  reglaNueva,
  textoPorcentaje,
} from '../areas/gestion/precios/logica'
import { accionesPreventa, armarPreventa } from '../areas/gestion/preventas/logica'
import { aplicarInstantanea } from '../areas/cliente/asientos/logica'

const LOL = '11111111-1111-5111-8111-111111111111'
const CUS = '22222222-2222-5222-8222-222222222222'
const nombres: Record<string, string> = { [LOL]: 'Los Olivos', [CUS]: 'Cusco' }
const nombreSede = (id: string) => nombres[id] ?? 'Sede sin nombre'

const version = (extra: Partial<VersionPrecios> = {}): VersionPrecios => ({
  id: 'v2',
  numero: 2,
  estado: 'borrador',
  nota: '',
  tope_descuento_pct: '50.00',
  vigente_desde: null,
  vigente_hasta: null,
  basada_en_id: 'v1',
  creado_en: '2026-11-16T10:00:00-05:00',
  precios_base: [
    { sede_id: LOL, formato: '2D', clase_precio: 'regular', monto: '18.00', piso: '9.00', techo: '27.00' },
    { sede_id: CUS, formato: '2D', clase_precio: 'regular', monto: '15.00', piso: '7.50', techo: '22.50' },
    { sede_id: LOL, formato: '2D', clase_precio: 'prime', monto: '35.00', piso: '17.50', techo: '52.50' },
  ],
  reglas: [
    {
      id: 'r1',
      nombre: 'Lunes a miércoles',
      prioridad: 10,
      ajuste_pct: '-30.00',
      activa: true,
      condiciones: { dias_semana: [3, 1, 2], ocupacion_esperada_max: 0.4, sede_ids: null },
    },
  ],
  ...extra,
})

describe('montos y porcentajes como texto (E07 §1; nunca float)', () => {
  it('normaliza montos a dos decimales', () => {
    expect(normalizarMonto('24')).toBe('24.00')
    expect(normalizarMonto(' 18,5 ')).toBe('18.50')
    expect(normalizarMonto('007.05')).toBe('7.05')
    expect(normalizarMonto('1234567.89')).toBe('1234567.89')
  })
  it('rechaza lo que no tiene la forma ^\\d{1,7}\\.\\d{2}$', () => {
    for (const malo of ['', 'abc', '18.505', '-1.00', '12345678', '1e3', '18.']) expect(normalizarMonto(malo)).toBeNull()
  })
  it('no decide reglas de negocio: 18.30 (no múltiplo de 0,50) pasa y lo rechaza el servidor', () => {
    expect(normalizarMonto('18.30')).toBe('18.30')
  })
  it('porcentajes con signo, también el menos tipográfico', () => {
    expect(normalizarPorcentaje('-30')).toBe('-30.00')
    expect(normalizarPorcentaje('−45,5')).toBe('-45.50')
    expect(normalizarPorcentaje('-0')).toBe('0.00')
    expect(normalizarPorcentaje('-10', { conSigno: false })).toBeNull()
    expect(normalizarPorcentaje('2000')).toBeNull()
  })
  it('ocupación entre 0 y 1; vacío no restringe', () => {
    expect(normalizarOcupacion('0,4')).toBe('0.40')
    expect(normalizarOcupacion('1')).toBe('1.00')
    expect(normalizarOcupacion('')).toBeNull()
    expect(normalizarOcupacion('1.2')).toBeUndefined()
    expect(normalizarOcupacion('40')).toBeUndefined()
  })
  it('enteros con rango', () => {
    expect(normalizarEntero('600', 60, 900)).toBe(600)
    expect(normalizarEntero('59', 60, 900)).toBeNull()
    expect(normalizarEntero('1.5')).toBeNull()
    expect(rangoDe({ minimo: 60, maximo: 900 })).toBe('de 60 a 900')
    expect(rangoDe({ minimo: null, maximo: null })).toBe('sin límites')
  })
})

describe('fechas en hora de Lima (−05:00 siempre)', () => {
  it('ida y vuelta de un datetime-local', () => {
    const instante = '2026-11-19T19:30:15-05:00'
    expect(aLocalLima(instante)).toBe('2026-11-19T19:30')
    expect(aLocalLima(instante, { segundos: true })).toBe('2026-11-19T19:30:15')
    expect(desdeLocalLima('2026-11-19T19:30')).toBe('2026-11-19T19:30:00-05:00')
    expect(desdeLocalLima('2026-11-19T19:30:15')).toBe('2026-11-19T19:30:15-05:00')
    expect(Date.parse(desdeLocalLima(aLocalLima(instante, { segundos: true }))!)).toBe(Date.parse(instante))
  })
  it('medianoche UTC sigue siendo el día anterior en Lima', () => {
    expect(aLocalLima('2026-11-20T03:00:00Z')).toBe('2026-11-19T22:00')
  })
  it('rechaza valores incompletos', () => {
    expect(desdeLocalLima('')).toBeNull()
    expect(desdeLocalLima('2026-11-19')).toBeNull()
  })
  it('la semana que se simula empieza el próximo jueves (o hoy si es jueves)', () => {
    expect(proximoJueves(new Date('2026-11-17T12:00:00-05:00'))).toBe('2026-11-19')
    expect(proximoJueves(new Date('2026-11-19T23:59:00-05:00'))).toBe('2026-11-19')
    expect(proximoJueves(new Date('2026-11-20T00:30:00-05:00'))).toBe('2026-11-26')
  })
})

describe('formulario de versión (E07 §13.1)', () => {
  it('ordena por sede, formato y clase, y el PUT conserva ese orden (los errores van por índice)', () => {
    const f = formDesdeVersion(version(), nombreSede)
    expect(f.precios.map((p) => `${nombreSede(p.sede_id)} ${p.formato} ${p.clase_precio}`)).toEqual([
      'Cusco 2D regular',
      'Los Olivos 2D prime',
      'Los Olivos 2D regular',
    ])
    const p = armarPedido({ ...f, precios: f.precios.map((x, i) => (i === 2 ? { ...x, monto: '24' } : x)) })
    expect(p.ok).toBe(true)
    if (p.ok) {
      expect(p.cuerpo.precios_base[2]).toMatchObject({ sede_id: LOL, monto: '24.00' })
      expect(typeof p.cuerpo.precios_base[2]!.monto).toBe('string')
    }
  })
  it('arma la regla con su id, días ordenados y ocupación como texto', () => {
    const p = armarPedido(formDesdeVersion(version(), nombreSede))
    expect(p.ok).toBe(true)
    if (!p.ok) return
    const r = p.cuerpo.reglas[0]!
    expect(r.id).toBe('r1')
    expect(r.ajuste_pct).toBe('-30.00')
    expect(r.condiciones.dias_semana).toEqual([1, 2, 3])
    expect(r.condiciones.ocupacion_esperada_max).toBe('0.40')
    expect(r.condiciones.sede_ids).toBeNull()
    expect(r.condiciones.hora_desde).toBeNull()
  })
  it('una regla nueva va sin id (el servidor le da uno)', () => {
    const f = formDesdeVersion(version({ reglas: [] }), nombreSede)
    const nueva = { ...reglaNueva(10), nombre: 'Noche', ajuste_pct: '15' }
    const p = armarPedido({ ...f, reglas: [nueva] })
    expect(p.ok && 'id' in p.cuerpo.reglas[0]!).toBe(false)
  })
  it('marca cada campo mal escrito con la clave del servidor y no arma el pedido', () => {
    const f = formDesdeVersion(version(), nombreSede)
    const p = armarPedido({
      ...f,
      tope_descuento_pct: 'x',
      precios: f.precios.map((x, i) => (i === 1 ? { ...x, piso: 'nueve' } : x)),
      reglas: [{ ...f.reglas[0]!, nombre: ' ', ajuste_pct: '', ocupacion_actual_min: '3' }],
    })
    expect(p.ok).toBe(false)
    if (p.ok) return
    expect(Object.keys(p.errores).sort()).toEqual([
      'precios_base[1].piso',
      'reglas[0].ajuste_pct',
      'reglas[0].condiciones.ocupacion_actual_min',
      'reglas[0].nombre',
      'tope_descuento_pct',
    ])
  })
  it('detecta cambios sin guardar, sin contar la clave local de las reglas', () => {
    const a = formDesdeVersion(version(), nombreSede)
    const b = formDesdeVersion(version(), nombreSede)
    expect(hayCambios(a, b)).toBe(false)
    expect(hayCambios({ ...a, nota: 'otra' }, b)).toBe(true)
  })
  it('estados: se edita borrador o rechazada; se publica solo un borrador', () => {
    expect([editable('borrador'), editable('rechazada'), editable('aprobada'), editable('pendiente_aprobacion')]).toEqual([true, true, false, false])
    expect([publicable('borrador'), publicable('rechazada')]).toEqual([true, false])
    expect(textoEstado(ESTADO_VERSION, 'pendiente_aprobacion')).toBe('Pendiente de aprobación')
  })
  it('202 REQUIERE_APROBACION se distingue de la versión aprobada', () => {
    expect(esPendiente({ codigo: 'REQUIERE_APROBACION', solicitud_aprobacion_id: 's1' })).toBe(true)
    expect(esPendiente(version({ estado: 'aprobada' }))).toBe(false)
  })
  it('errores de PRECIO_INVALIDO por campo, en palabras', () => {
    const e = new ErrorApi(422, 'PRECIO_INVALIDO', 't', {
      errores: [
        { campo: 'precios_base[0].monto', mensaje: 'Debe ser multiplo de 0.50' },
        { campo: 'precios_base[1].piso', mensaje: 'Con el tipo nino el precio quedaria en 0' },
        { campo: 'reglas[0].ajuste_pct', mensaje: 'Debe estar en (−100, 200] y no ser 0' },
        { campo: 'precios_base', mensaje: `Falta el precio base 3D regular de la sede ${LOL}` },
      ],
    })
    const r = erroresDeVersion(e)
    expect(r.porCampo['precios_base[0].monto']).toBe('Debe ser múltiplo de S/ 0.50.')
    expect(r.porCampo['precios_base[1].piso']).toMatch(/súbelo/)
    expect(r.porCampo['reglas[0].ajuste_pct']).toMatch(/−100 %/)
    expect(r.generales[0]).toMatch(/^Falta el precio base/)
    expect(r.generales[0]).not.toContain(LOL)
    expect(erroresDeVersion(new ErrorApi(409, 'ESTADO_INVALIDO', null, {}))).toEqual({ porCampo: {}, generales: [] })
  })
  it('nombres de sede en los cambios grandes del servidor', () => {
    expect(conNombresDeSede(`2D regular de la sede ${LOL}`, (id) => nombres[id])).toBe('2D regular de Los Olivos')
    expect(textoPorcentaje('33.33')).toBe('+33.33 %')
    expect(textoPorcentaje('-45.00')).toBe('−45.00 %')
  })
})

const solicitud = (extra: Partial<SolicitudAprobacion> = {}): SolicitudAprobacion => ({
  id: 's1',
  tipo: 'cambio_precio',
  referencia_id: 'v2',
  solicitante: { id: 'gerente1' },
  resumen: {
    numero: 2,
    nota: 'Verano',
    vigente_desde: '2026-11-19T00:00:00-05:00',
    cambios_grandes: [{ tipo: 'precio_base', nombre: `2D regular de la sede ${LOL}`, cambio_pct: '33.33' }],
  },
  estado: 'pendiente',
  aprobador: null,
  comentario: null,
  creado_en: '2026-11-17T10:00:00-05:00',
  resuelta_en: null,
  ...extra,
})

describe('aprobaciones (E10 §5: quien pide no aprueba)', () => {
  it('solo otra persona resuelve una pendiente', () => {
    expect(puedeResolver(solicitud(), 'gerente2')).toBe(true)
    expect(puedeResolver(solicitud(), 'gerente1')).toBe(false)
    expect(puedeResolver(solicitud({ estado: 'aprobada' }), 'gerente2')).toBe(false)
    expect(puedeResolver(solicitud(), null)).toBe(false)
  })
  const fila = (cuentaId: string, s = solicitud()) =>
    renderToStaticMarkup(
      <MemoryRouter>
        <table>
          <tbody>
            <FilaSolicitud solicitud={s} cuentaId={cuentaId} nombreSede={(id) => nombres[id]} ocupado={false} alResolver={() => {}} />
          </tbody>
        </table>
      </MemoryRouter>,
    )
  it('quien pidió no ve "Aprobar" ni "Rechazar"', () => {
    const html = fila('gerente1')
    expect(html).not.toMatch(/>Aprobar</)
    expect(html).not.toMatch(/>Rechazar</)
    expect(html).toContain('La pediste tú')
  })
  it('otro gerente sí, con el resumen del servidor en palabras', () => {
    const html = fila('gerente2')
    expect(html).toMatch(/>Aprobar</)
    expect(html).toMatch(/>Rechazar</)
    expect(html).toContain('Cambio de precios · versión 2')
    expect(html).toContain('Precio base 2D regular de Los Olivos: +33.33 %')
    expect(html).toContain('por otra persona')
  })
  it('antes de la respuesta no hay ningún texto de éxito (duda 293)', () => {
    expect(fila('gerente2')).not.toMatch(/aprobad/i)
    const d = describir(solicitud(), (id) => nombres[id])
    expect(d.alAprobar).not.toMatch(/aprobad/i)
  })
  it('la confirmación muestra lo que dio el servidor (desde cuándo rige)', () => {
    const d = describir(solicitud(), (id) => nombres[id])
    const html = renderToStaticMarkup(
      <Confirmar abierto={false} titulo="Aprobar" textoConfirmar="Aprobar" textoVolver="Volver" alConfirmar={() => {}} alCerrar={() => {}}>
        <p>{d.alAprobar}</p>
      </Confirmar>,
    )
    expect(html).toContain('jue 19 nov · 12:00 a. m.')
  })
  it('cortesía masiva: motivo, funciones y cantidad', () => {
    const d = describir(
      solicitud({
        tipo: 'cortesia_masiva',
        resumen: { cantidad: 25, motivo: 'Prensa local', funciones: [{ pelicula: 'Los Andes', inicia_en: '2026-11-19T19:30:00-05:00', asientos: 25 }] },
      }),
      () => undefined,
    )
    expect(d.titulo).toBe('Cortesías masivas · 25 entradas')
    expect(d.detalle).toContain('Los Andes · jue 19 nov · 7:30 p. m. · 25 asientos')
  })
  it('el texto tras resolver sale del estado que respondió el servidor', () => {
    const d = describir(solicitud(), () => undefined)
    expect(textoResuelta(solicitud({ estado: 'aprobada' }), d)).toMatch(/^Solicitud aprobada/)
    expect(textoResuelta(solicitud({ estado: 'rechazada' }), d)).toMatch(/^Solicitud rechazada/)
    expect(textoEstado(ESTADO_SOLICITUD, 'cancelada')).toBe('Cancelada')
  })
})

describe('mensajes por código (E12 §6, plantilla; duda 300)', () => {
  const e = (codigo: string, datos = {}) => new ErrorApi(409, codigo, 'traza', datos)
  it('AUTOAPROBACION_PROHIBIDA dice que debe resolverlo otro gerente', () => {
    expect(mensajeDeError(e('AUTOAPROBACION_PROHIBIDA'), { accion: 'resolver' })).toMatch(/otro gerente/)
  })
  it('PRECIO_INVALIDO según lo que se intentaba', () => {
    expect(mensajeDeError(e('PRECIO_INVALIDO'), { accion: 'guardar_version' })).toMatch(/No se guardó nada/)
    expect(mensajeDeError(e('PRECIO_INVALIDO'), { accion: 'publicar_version' })).toMatch(/No se publicó nada/)
    expect(mensajeDeError(e('PRECIO_INVALIDO'), { accion: 'resolver' })).toMatch(/No se aprobó/)
  })
  it('ESTADO_INVALIDO de gestión', () => {
    expect(mensajeDeError(e('ESTADO_INVALIDO'), { accion: 'resolver' })).toMatch(/ya se resolvió/)
    expect(mensajeDeError(e('ESTADO_INVALIDO'), { accion: 'cancelar_funcion' })).toMatch(/No se canceló nada/)
    expect(mensajeDeError(e('ESTADO_INVALIDO'), { accion: 'preventa' })).toMatch(/programada/)
    expect(mensajeDeError(e('ESTADO_INVALIDO'), { accion: 'desbloquear' })).toMatch(/No se desbloqueó ninguno/)
  })
  it('ASIENTO_NO_DISPONIBLE al bloquear o emitir cortesías', () => {
    expect(mensajeDeError(e('ASIENTO_NO_DISPONIBLE'), { accion: 'bloquear' })).toMatch(/No se bloqueó ninguno/)
    expect(mensajeDeError(e('ASIENTO_NO_DISPONIBLE'), { accion: 'cortesia' })).toMatch(/No se emitió ninguna cortesía/)
    expect(mensajeDeError(e('ASIENTO_NO_DISPONIBLE'), { asientos: ['F-1'] })).toMatch(/^Alguien tomó el asiento F-1/)
  })
  it('catálogo y cortesías', () => {
    expect(mensajeDeError(e('FUNCION_SE_CRUZA'))).toMatch(/otra función a esa hora/)
    expect(mensajeDeError(e('SALA_SIN_3D'))).toMatch(/3D/)
    expect(mensajeDeError(e('CUPO_CORTESIA_EXCEDIDO'))).toMatch(/cupo de cortesías/)
  })
  it('SIN_PERMISO y NO_ENCONTRADO en gestión no mandan a la cartelera', () => {
    expect(mensajeDeError(e('SIN_PERMISO'), { accion: 'gestion' })).toMatch(/rol o tu sede/)
    expect(mensajeDeError(e('NO_ENCONTRADO'), { accion: 'gestion' })).not.toMatch(/cartelera/)
    expect(mensajeDeError(e('SIN_PERMISO'))).toBe('No tienes permiso para hacer esto con tu cuenta.')
  })
})

describe('preventas (E07 §5)', () => {
  it('acciones según el estado', () => {
    expect(accionesPreventa('programada')).toEqual({ editar: true, ritmo: true, cerrar: false })
    expect(accionesPreventa('abierta')).toEqual({ editar: false, ritmo: true, cerrar: true })
    expect(accionesPreventa('agotada').cerrar).toBe(true)
    expect(accionesPreventa('cerrada')).toEqual({ editar: false, ritmo: false, cerrar: false })
    expect(textoEstado(ESTADO_PREVENTA, 'agotada')).toBe('Agotada')
  })
  it('valida límites y arma el cuerpo con la apertura en hora de Lima', () => {
    const base = {
      pelicula_id: 'p1',
      nombre: ' Estreno ',
      inicia_en: '2026-12-01T10:00',
      ritmo: '500',
      max_compra: '6',
      max_cuenta: '6',
      funcion_ids: ['f1'],
    }
    const ok = armarPreventa(base)
    expect(ok.ok && ok.cuerpo).toMatchObject({ nombre: 'Estreno', inicia_en: '2026-12-01T10:00:00-05:00', ritmo_admision_por_min: 500 })
    const mal = armarPreventa({ ...base, ritmo: '0', max_compra: '11', funcion_ids: [] })
    expect(!mal.ok && Object.keys(mal.errores).sort()).toEqual(['funcion_ids', 'max_asientos_por_compra', 'ritmo_admision_por_min'])
  })
})

describe('catálogo, funciones y bloqueos', () => {
  it('qué se ofrece con cada estado de función (E05 §2.4)', () => {
    expect(accionesDeFuncion('en_venta')).toEqual({ cancelar: true, reprogramar: true, bloquear: true, editar: false })
    expect(accionesDeFuncion('en_curso').cancelar).toBe(false)
    expect(accionesDeFuncion('cancelada').bloquear).toBe(false)
  })
  it('la cancelación muestra compras_afectadas de la respuesta', () => {
    expect(textoCancelada('Los Andes', '2026-11-19T19:30:00-05:00', 3)).toBe(
      'Cancelamos «Los Andes» de las 7:30 p. m. 3 compras afectadas: sus compradores recibirán el aviso con la opción de reembolso o cambio en unos minutos.',
    )
    expect(textoCancelada('Los Andes', '2026-11-19T19:30:00-05:00', 0)).toMatch(/No tenía compras\.$/)
  })
  it('función nueva con inicio en hora de Lima', () => {
    const r = armarFuncion({ pelicula_id: 'p', sala_id: 's', inicia_en: '2026-11-19T19:30', formato: '2D', idioma: 'doblada' })
    expect(r.ok && r.cuerpo.inicia_en).toBe('2026-11-19T19:30:00-05:00')
    const mal = armarFuncion({ pelicula_id: '', sala_id: '', inicia_en: '', formato: '2D', idioma: 'doblada' })
    expect(!mal.ok && Object.keys(mal.errores).length).toBe(3)
  })
  it('película: popularidad como texto y géneros separados', () => {
    const r = armarPelicula({ ...formDePelicula(null), titulo: 'X', sinopsis: 'Y', duracion_min: '120', generos: 'drama, , aventura', poster_url: '/p.webp', estreno_en: '2026-12-01' })
    expect(r.ok && r.cuerpo).toMatchObject({ generos: ['drama', 'aventura'], popularidad_estimada: '0.50', duracion_min: 120 })
    expect(armarPelicula(formDePelicula(null)).ok).toBe(false)
  })
  it('motivo del bloqueo y lista de bloqueados', () => {
    expect(motivoBloqueoValido('ab')).toBe(false)
    expect(motivoBloqueoValido('Butaca rota')).toBe(true)
    const a = (id: string, estado: 'libre' | 'bloqueado') => ({ id, etiqueta: id, fila: 'A', numero: 1, columna: 1, tipo: 'regular' as const, clase_precio: 'regular', pareja_asiento_id: null, estado, version: 1 })
    expect(bloqueadosDe({ asientos: [a('A-1', 'libre'), a('A-2', 'bloqueado')] }).map((x) => x.id)).toEqual(['A-2'])
  })
  it('el mapa de gestión elige solo libres y sin el tope de 10 del cliente', () => {
    const asientos = Array.from({ length: 12 }, (_, i) => ({
      id: `a${i}`, etiqueta: `A-${i + 1}`, fila: 'A', numero: i + 1, columna: i + 1, tipo: 'regular' as const,
      clase_precio: 'regular', pareja_asiento_id: null, estado: (i === 11 ? 'vendido' : 'libre') as 'libre', version: 1,
    }))
    let e = aplicarInstantanea(null, { funcion_id: 'f', generado_en: '2026-11-17T10:00:00-05:00', sala: { filas: ['A'], columnas: 12 }, precios: {}, asientos, mi_apartado: null }, 0)
    for (let i = 0; i < 12; i += 1) e = alternarLibre(e, `a${i}`)
    expect(e.seleccion).toHaveLength(11)
    expect(alternarLibre(e, 'a0').seleccion).toHaveLength(10)
  })
})

describe('cortesías (E07 §14)', () => {
  it('valida asientos, motivo de 10 caracteres y correo opcional', () => {
    expect(Object.keys(validarCortesia('corto', 'x@', 0)).sort()).toEqual(['asientos', 'destinatario_correo', 'motivo'])
    expect(validarCortesia('Invitación a la prensa', '', 2)).toEqual({})
  })
  it('202 queda pendiente; solo las vigentes muestran QR', () => {
    expect(quedoPendiente({ codigo: 'REQUIERE_APROBACION', solicitud_aprobacion_id: 's', cortesia_id: 'c' })).toBe(true)
    const entrada = (estado: string, token: string | null) => ({ estado, token_qr: token }) as never
    expect(entradasConQr({ entradas: [entrada('vigente', 'q'), entrada('anulada', null)] })).toHaveLength(1)
    expect(textoEstado(ESTADO_CORTESIA, 'pendiente_aprobacion')).toBe('Pendiente de aprobación')
  })
})

describe('portada', () => {
  it('enlaza Precios y Aprobaciones (duda 84) y ningún enlace anterior contiene "precios"', () => {
    const nombresP = PANTALLAS_GESTION.map((p) => p.nombre)
    expect(nombresP).toContain('Precios')
    expect(nombresP).toContain('Aprobaciones')
    const i = nombresP.findIndex((n) => /precios/i.test(n))
    expect(nombresP[i]).toBe('Precios')
  })
})
