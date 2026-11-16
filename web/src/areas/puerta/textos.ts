// Textos del resultado a pantalla completa (E12 §8): verde "ADELANTE — F-12 · Sala 3" o rojo con el
// motivo en palabras. Lógica pura: se prueba con Vitest.
import { hora } from '../../componentes/formatos'
import type { Motivo, TipoValidacion, Verificar } from './decision'

/** Lo que el lector sabe de la entrada al mostrar el resultado (del servidor o del QR). */
export interface DatosResultado {
  tipo: TipoValidacion
  resultado: 'aceptada' | 'rechazada'
  motivo: Motivo | null
  asiento: string | null
  sala: number | null
  /** Inicio de la función de la entrada (ISO o ms). */
  iniciaEn: string | number | null
  sedeCodigo: string | null
  /** Cuándo la usó este lector, si lo sabe ("YA USADA a las 7:12 p. m."). */
  usadaEnMs: number | null
  verificar: Verificar | null
}

export interface TextoResultado {
  titulo: string
  detalle: string | null
}

const asientoYSala = (d: DatosResultado) =>
  [d.asiento, d.sala !== null ? `Sala ${d.sala}` : null].filter(Boolean).join(' · ') || null

const ACEPTADA: Record<TipoValidacion, string> = {
  ingreso: 'ADELANTE',
  salida: 'SALIDA REGISTRADA',
  reingreso: 'ADELANTE: REINGRESO',
}

export function textoResultado(d: DatosResultado): TextoResultado {
  const lugar = asientoYSala(d)
  if (d.resultado === 'aceptada') {
    const titulo = ACEPTADA[d.tipo]
    return { titulo: lugar ? `${titulo} — ${lugar}` : titulo, detalle: null }
  }
  const inicio = d.iniciaEn !== null ? hora(new Date(d.iniciaEn)) : null
  switch (d.motivo) {
    case 'ENTRADA_YA_USADA':
      return {
        titulo: d.usadaEnMs !== null ? `YA USADA a las ${hora(new Date(d.usadaEnMs))}` : 'YA USADA',
        detalle: lugar ? `${lugar}. Esta entrada ya ingresó.` : 'Esta entrada ya ingresó.',
      }
    case 'OTRA_FUNCION':
      return {
        titulo: `ES DE OTRA FUNCIÓN${d.sala !== null || inicio ? `: ${[d.sala !== null ? `Sala ${d.sala}` : null, inicio].filter(Boolean).join(', ')}` : ''}`,
        detalle: 'Indica a la persona la sala y la hora de su función.',
      }
    case 'OTRA_SEDE':
      return {
        titulo: 'ES DE OTRA SEDE',
        detalle: d.sedeCodigo ? `La entrada es de la sede ${d.sedeCodigo}.` : 'La entrada no es de esta sede.',
      }
    case 'FUERA_DE_HORARIO':
      return d.tipo === 'reingreso'
        ? { titulo: 'FUERA DE HORARIO', detalle: 'La función ya terminó: no se puede volver a entrar.' }
        : { titulo: 'FUERA DE HORARIO', detalle: inicio ? `La función empieza a las ${inicio}.` : 'El ingreso a esta función no está abierto.' }
    case 'ENTRADA_ANULADA':
      return { titulo: 'ENTRADA ANULADA', detalle: 'Se reembolsó o se revendió: no sirve para ingresar.' }
    case 'ENTRADA_EN_REVENTA':
      return { titulo: 'ENTRADA EN REVENTA', detalle: 'Está publicada para la venta: no sirve para ingresar.' }
    case 'ENTRADA_VENCIDA':
      return { titulo: 'ENTRADA VENCIDA', detalle: 'La función ya terminó.' }
    case 'ENTRADA_DESCONOCIDA':
      return { titulo: 'ENTRADA DESCONOCIDA', detalle: 'No figura en esta función. Llama al supervisor.' }
    case 'ASIENTO_YA_INGRESADO':
      return {
        titulo: 'ASIENTO YA INGRESADO',
        detalle: `${d.asiento ? `El asiento ${d.asiento}` : 'Ese asiento'} ya entró con otra entrada. Llama al supervisor.`,
      }
    case 'ENTRADA_NO_INGRESADA':
      return { titulo: 'NO HA INGRESADO', detalle: 'No hay ingreso de esta entrada: no se registra la salida.' }
    case 'SIN_SALIDA_REGISTRADA':
      return { titulo: 'SIN SALIDA REGISTRADA', detalle: 'No hay una salida de esta entrada: no se registra el reingreso.' }
    case 'FIRMA_INVALIDA':
      return { titulo: 'QR FALSO', detalle: 'La firma no es válida: este QR no lo emitió Kuntur Cines.' }
    case 'QR_ILEGIBLE':
    default:
      return { titulo: 'QR NO RECONOCIDO', detalle: 'No es una entrada de Kuntur Cines. Pide el QR de la entrada.' }
  }
}

/**
 * "Verificar DNI: adulto mayor" (E12 §8; sin conexión se sabe el tipo de entrada) o, con el texto
 * del servidor, "Verificar DNI que acredite 60 años o más".
 */
export function textoDocumento(texto: string | null): string {
  if (!texto) return 'Verificar DNI: tarifa reducida'
  return /^dni\b/i.test(texto) ? `Verificar ${texto}` : `Verificar DNI: ${texto}`
}

/** Franjas ámbar que hay que tocar para seguir (RF-ING-05, E12 §8). */
export function franjas(v: Verificar | null): { clave: 'documento' | 'edad'; texto: string }[] {
  if (!v) return []
  const lista: { clave: 'documento' | 'edad'; texto: string }[] = []
  if (v.documento) lista.push({ clave: 'documento', texto: textoDocumento(v.documentoTexto) })
  if (v.edad18) lista.push({ clave: 'edad', texto: 'Verificar edad: +18' })
  return lista
}

/** "Sala 5 · 7:40 p. m. · El vuelo del Kuntur" (la casilla de cada función y la lista del lector). */
export function nombreFuncion(f: { sala_numero: number; inicia_en: string; pelicula_titulo: string }): string {
  return `Sala ${f.sala_numero} · ${hora(f.inicia_en)} · ${f.pelicula_titulo}`
}

/** Indicador permanente: "En línea" / "Sin conexión · 14 pendientes". */
export function textoConexion(enLinea: boolean, pendientes: number): string {
  const cuantos = pendientes === 1 ? '1 pendiente' : `${pendientes} pendientes`
  if (enLinea) return pendientes > 0 ? `En línea · ${cuantos} por enviar` : 'En línea'
  return `Sin conexión · ${cuantos}`
}
