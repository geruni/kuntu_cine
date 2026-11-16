// Taquilla (E12 §3) e ingreso del personal (E07 §3). Solo lógica pura.
import { describe, expect, it } from 'vitest'

import { ErrorApi, SinConexion } from '../api/cliente'
import type { Compra, Entrada, FuncionResumen } from '../api/tipos'
import {
  accionDeTecla,
  ATAJOS,
  cobroPendiente,
  desenlaceCobro,
  esCompra,
  fijarCuerpo,
  mensajeCierre,
  mensajeCobro,
  mensajeVenta,
  montosIguales,
  nombreQr,
  normalizarCodigoCompra,
  normalizarMonto,
  olvidarCobro,
  ordenarFunciones,
  reembolsosPorPagar,
  regularizables,
  renovarCobro,
  soltarCuerpo,
  tokenReutilizable,
} from '../areas/taquilla/logica'
import { codigoTotpValido, mensajeIngresoPersonal, normalizarCodigo } from '../componentes/personal/logica'
import { esRutaDeCartelera, esRutaDeEntradas } from '../sin_conexion/caches'

function almacen() {
  const m = new Map<string, string>()
  return {
    m,
    getItem: (k: string) => m.get(k) ?? null,
    setItem: (k: string, v: string) => void m.set(k, v),
    removeItem: (k: string) => void m.delete(k),
  }
}

const error = (codigo: string, datos: Record<string, unknown> = {}, estado = 422) => new ErrorApi(estado, codigo, 'traza-1', datos)

describe('montos que escribe el cajero', () => {
  it('normaliza a texto de dos decimales sin pasar por float', () => {
    expect(normalizarMonto('50')).toBe('50.00')
    expect(normalizarMonto(' S/ 12,5 ')).toBe('12.50')
    expect(normalizarMonto('0')).toBe('0.00')
    expect(normalizarMonto('1,234.50')).toBe('1234.50')
    expect(normalizarMonto('007.1')).toBe('7.10')
    // 0.1 + 0.2 en float no es 0.3; aquí nunca se suma.
    expect(normalizarMonto('0.30')).toBe('0.30')
  })

  it('vacío es null y lo inválido es undefined', () => {
    expect(normalizarMonto('')).toBeNull()
    expect(normalizarMonto('   ')).toBeNull()
    for (const malo of ['abc', '-5', '1.234', '5.', '1e3', '12345678']) expect(normalizarMonto(malo)).toBeUndefined()
  })

  it('compara al céntimo', () => {
    expect(montosIguales('244.00', '244')).toBe(true)
    expect(montosIguales('244.00', '244.01')).toBe(false)
    expect(montosIguales('0.30', '0.3')).toBe(true)
  })
})

describe('clave de idempotencia del cobro (una por compra)', () => {
  let n = 0
  const nueva = () => `clave-${++n}`

  it('se crea una vez y se reutiliza en cada reintento', () => {
    const a = almacen()
    const p = cobroPendiente(a, 'c1', nueva)
    expect(cobroPendiente(a, 'c1', nueva).clave).toBe(p.clave)
    expect(cobroPendiente(a, 'c2', nueva).clave).not.toBe(p.clave)
  })

  it('guarda el cuerpo enviado para repetir lo mismo y solo un rechazo trae clave nueva', () => {
    const a = almacen()
    const p = cobroPendiente(a, 'c1', nueva)
    fijarCuerpo(a, 'c1', p, { medio: 'tarjeta', token: 'tok_1' })
    const otra = cobroPendiente(a, 'c1', nueva)
    expect(otra.clave).toBe(p.clave)
    expect(tokenReutilizable(otra, 'tarjeta')).toBe('tok_1')
    expect(tokenReutilizable(otra, 'yape')).toBeNull()
    soltarCuerpo(a, 'c1', otra)
    expect(cobroPendiente(a, 'c1', nueva)).toEqual({ clave: p.clave })
    const renovada = renovarCobro(a, 'c1', nueva)
    expect(renovada.clave).not.toBe(p.clave)
    olvidarCobro(a, 'c1')
    expect(a.m.size).toBe(0)
  })

  it('no guarda datos personales: solo la clave, el medio y el monto o el token', () => {
    const a = almacen()
    const p = cobroPendiente(a, 'c1', nueva)
    fijarCuerpo(a, 'c1', p, { medio: 'efectivo', monto_recibido: '50.00' })
    expect(Object.keys(JSON.parse([...a.m.values()][0]!))).toEqual(['clave', 'cuerpo'])
    expect([...a.m.values()][0]).not.toMatch(/@|correo/)
  })

  it('un almacenamiento roto no impide cobrar', () => {
    const roto = {
      getItem: () => {
        throw new Error('bloqueado')
      },
      setItem: () => {
        throw new Error('lleno')
      },
      removeItem: () => {},
    }
    expect(cobroPendiente(roto, 'c1', () => 'k').clave).toBe('k')
  })
})

describe('qué hacer con la respuesta del cobro', () => {
  const compra = { total: '44.00', vence_en: '2026-11-19T23:09:40Z' }

  it('monto menor al total: VALIDACION sin intento, se corrige y se cobra con la misma clave', () => {
    const e = error('VALIDACION', { errores: [{ campo: 'monto_recibido', mensaje: 'Menor al total' }] })
    const d = desenlaceCobro(e)
    expect(d).toEqual({ tipo: 'corregir', campo: 'monto_recibido' })
    expect(mensajeCobro(d, e, compra)).toBe('El monto recibido no alcanza el total de S/ 44.00. No se cobró nada. Corrige el monto y vuelve a cobrar.')
  })

  it('sin respuesta: misma clave; nunca se da por rechazado', () => {
    for (const e of [new SinConexion(), error('ERROR_INTERNO', {}, 500)]) {
      const d = desenlaceCobro(e)
      expect(d.tipo).toBe('misma_clave')
      expect(mensajeCobro(d, e, compra)).toMatch(/nunca se cobra dos veces/)
    }
  })

  it('rechazo reintentable y definitivo', () => {
    const r = error('PAGO_RECHAZADO', { motivo: 'fondos_insuficientes', reintentable: true, intentos_restantes: 2, compra_estado: 'iniciada' }, 402)
    const d = desenlaceCobro(r)
    expect(d).toMatchObject({ tipo: 'rechazo', reintentable: true })
    expect(mensajeCobro(d, r, compra)).toMatch(/fondos insuficientes.*Te quedan 2 intentos/)
    const f = error('PAGO_RECHAZADO', { reintentable: false, compra_estado: 'fallida' }, 402)
    expect(desenlaceCobro(f)).toMatchObject({ tipo: 'rechazo', reintentable: false })
  })

  it('otro cuerpo con la misma clave: mirar la compra', () => {
    expect(desenlaceCobro(error('IDEMPOTENCIA_CONFLICTO')).tipo).toBe('ver_compra')
  })
})

describe('atajos de teclado', () => {
  const tecla = (key: string, mod: Partial<KeyboardEvent> = {}) => ({ key, altKey: false, ctrlKey: false, metaKey: false, shiftKey: false, ...mod })

  it('teclas de función sin modificadores', () => {
    expect(accionDeTecla(tecla('F2'))).toBe('funcion')
    expect(accionDeTecla(tecla('F4'))).toBe('asientos')
    expect(accionDeTecla(tecla('F7'))).toBe('monto')
    expect(accionDeTecla(tecla('F8'))).toBe('cobrar')
    expect(accionDeTecla(tecla('F9'))).toBe('buscar')
  })

  it('no se adueñan de lo que usa el navegador, el mapa ni los campos', () => {
    for (const k of ['F1', 'F3', 'F5', 'F6', 'F10', 'F11', 'F12', 'Enter', ' ', 'ArrowLeft', 'Home', 'End', 'Tab', 'a', '5'])
      expect(accionDeTecla(tecla(k))).toBeNull()
    expect(accionDeTecla(tecla('F8', { ctrlKey: true }))).toBeNull()
    expect(accionDeTecla(tecla('F2', { shiftKey: true }))).toBeNull()
  })

  it('cada atajo tiene tecla única y texto para mostrarlo en pantalla', () => {
    expect(new Set(ATAJOS.map((a) => a.tecla)).size).toBe(ATAJOS.length)
    for (const a of ATAJOS) expect(a.texto.length).toBeGreaterThan(3)
  })
})

describe('mensajes de la taquilla (plantilla de E12 §6)', () => {
  it('venta', () => {
    expect(mensajeVenta(error('VENTA_CERRADA'))).toMatch(/^La venta en taquilla para esta función ya cerró\. No se apartó/)
    expect(mensajeVenta(error('TURNO_CAJA_REQUERIDO'))).toMatch(/turno de caja abierto/)
    expect(mensajeVenta(error('ASIENTO_NO_DISPONIBLE'), ['A-1'])).toBe('Alguien tomó el asiento A-1 un instante antes. No se apartó ninguno. Elige otros.')
    expect(mensajeVenta(error('DOCUMENTO_REQUERIDO'))).toMatch(/DNI del comprador/)
  })

  it('cierre: apartados activos y diferencia sin motivo', () => {
    expect(mensajeCierre(error('ESTADO_INVALIDO', {}, 409))).toMatch(/asientos apartados.*sigue abierto/)
    expect(mensajeCierre(error('VALIDACION'))).toMatch(/motivo de la diferencia/)
  })

  it('ninguno muestra el detalle técnico ni la palabra del estado final del turno', () => {
    // El turno solo se da por cerrado cuando la API lo confirma.
    for (const m of [mensajeCierre(error('ESTADO_INVALIDO')), mensajeCierre(error('VALIDACION')), mensajeVenta(error('VENTA_CERRADA'))])
      expect(m).not.toMatch(/cerrad/i)
  })
})

describe('búsqueda, reembolsos y regularización', () => {
  it('código de compra', () => {
    expect(normalizarCodigoCompra('kc-7h2k9qxm')).toBe('KC-7H2K9QXM')
    expect(normalizarCodigoCompra(' 7H2K 9QXM ')).toBe('KC-7H2K9QXM')
    expect(normalizarCodigoCompra('KC-123')).toBeNull()
  })

  const entrada = (x: Partial<Entrada>): Entrada => ({
    id: 'e', estado: 'vigente', compra_id: 'c', codigo_compra: 'KC-1', funcion: { id: 'f' }, asiento_etiqueta: 'A-1',
    tipo_entrada: 'adulto', es_cortesia: false, precio: '22.00', requiere_documento: false, documento_texto: null,
    token_qr: 'KC1.x', revendible: true, oferta_reventa_id: null, emitida_en: '', ...x,
  })

  it('solo se regularizan las reducidas vigentes que no son cortesía', () => {
    const c = {
      entradas: [
        entrada({ id: '1' }),
        entrada({ id: '2', tipo_entrada: 'nino' }),
        entrada({ id: '3', tipo_entrada: 'nino', estado: 'usada' }),
        entrada({ id: '4', tipo_entrada: 'nino', es_cortesia: true }),
      ],
    }
    expect(regularizables(c).map((e) => e.id)).toEqual(['2'])
  })

  it('solo se pagan en caja los reembolsos pendiente_en_taquilla', () => {
    const r = (id: string, estado: string) => ({ id, motivo: 'cancelacion_cliente', monto: '10.00', medio: 'efectivo', estado, creado_en: '', completado_en: null })
    expect(reembolsosPorPagar({ reembolsos: [r('a', 'pendiente_en_taquilla'), r('b', 'completado'), r('c', 'pendiente')] }).map((x) => x.id)).toEqual(['a'])
  })

  it('la regularización responde una compra o la entrada', () => {
    expect(esCompra({ id: 'c', codigo: 'KC-1', items: [] } as unknown as Compra)).toBe(true)
    expect(esCompra(entrada({}))).toBe(false)
  })

  it('el QR se nombra como pide E12 §5', () => {
    expect(nombreQr('F-12')).toBe('Código QR de la entrada, asiento F-12')
  })

  it('las funciones se ordenan por hora y sala', () => {
    const f = (id: string, inicia_en: string, sala: number) => ({ id, inicia_en, sala: { numero: sala } }) as unknown as FuncionResumen
    expect(ordenarFunciones([f('b', '2026-11-19T20:00:00-05:00', 1), f('c', '2026-11-19T19:00:00-05:00', 5), f('a', '2026-11-19T19:00:00-05:00', 2)]).map((x) => x.id)).toEqual(['a', 'c', 'b'])
  })
})

describe('ingreso del personal', () => {
  it('código TOTP de 6 dígitos, con espacios o guion', () => {
    expect(codigoTotpValido(normalizarCodigo('123 456'))).toBe(true)
    expect(codigoTotpValido(normalizarCodigo('123-456'))).toBe(true)
    expect(codigoTotpValido('12345')).toBe(false)
    expect(codigoTotpValido('12345a')).toBe(false)
  })

  it('CODIGO_INVALIDO se explica según el paso', () => {
    expect(mensajeIngresoPersonal(error('CODIGO_INVALIDO'), 'contrasena')).toMatch(/correo o la contraseña/)
    expect(mensajeIngresoPersonal(error('CODIGO_INVALIDO'), 'codigo')).toMatch(/código no es correcto/)
    expect(mensajeIngresoPersonal(error('CUENTA_BLOQUEADA', {}, 423), 'contrasena')).toMatch(/15 minutos/)
  })
})

describe('service worker (E12 §7)', () => {
  it('nada de taquilla, apartados ni compras se cachea', () => {
    for (const r of [
      '/api/v1/taquilla/turnos/actual',
      '/api/v1/taquilla/compras',
      '/api/v1/taquilla/turnos/actual/cierre',
      '/api/v1/apartados',
      '/api/v1/compras/abc/pagos',
      '/api/v1/autenticacion/personal/sesiones',
      '/api/v1/funciones',
    ]) {
      expect(esRutaDeEntradas(r)).toBe(false)
      expect(esRutaDeCartelera(r)).toBe(false)
    }
  })
})
