// Catálogo, funciones y bloqueos (E07 §12; RF-OPE-01 a 03), sin React ni red. Solo se revisa la
// forma de lo que se escribe; RN-01 a 03 (horario, cruces, 3D) las valida el servidor.
import type { AsientoMapa, FuncionAdmin, MapaFuncion, PeliculaAdmin } from '../../../api/tipos'
import { hora } from '../../../componentes/formatos'
import { desdeLocalLima, normalizarEntero, normalizarOcupacion } from '../comun/logica'

export const CLASIFICACIONES = ['APT', 'M14', 'M18'] as const
export const TIPOS_SALA: Record<string, string> = { regular: 'Regular', '3d': '3D', prime: 'Prime' }
export const IDIOMAS_FUNCION = [
  { valor: 'doblada', texto: 'Doblada' },
  { valor: 'subtitulada', texto: 'Subtitulada' },
] as const

// --- películas ------------------------------------------------------------------------------

export interface FormPelicula {
  titulo: string
  sinopsis: string
  duracion_min: string
  clasificacion: string
  generos: string
  poster_url: string
  estreno_en: string
  popularidad_estimada: string
  activa: boolean
}

export function formDePelicula(p: PeliculaAdmin | null): FormPelicula {
  return {
    titulo: p?.titulo ?? '',
    sinopsis: p?.sinopsis ?? '',
    duracion_min: p ? String(p.duracion_min) : '',
    clasificacion: p?.clasificacion ?? 'APT',
    generos: p?.generos.join(', ') ?? '',
    poster_url: p?.poster_url ?? '',
    estreno_en: p?.estreno_en ?? '',
    popularidad_estimada: p?.popularidad_estimada ?? '0.50',
    activa: p?.activa ?? true,
  }
}

export function armarPelicula(f: FormPelicula):
  | {
      ok: true
      cuerpo: {
        titulo: string
        sinopsis: string
        duracion_min: number
        clasificacion: 'APT' | 'M14' | 'M18'
        generos: string[]
        poster_url: string
        estreno_en: string
        popularidad_estimada: string
      }
    }
  | { ok: false; errores: Record<string, string> } {
  const errores: Record<string, string> = {}
  if (!f.titulo.trim()) errores.titulo = 'Escribe el título.'
  if (!f.sinopsis.trim()) errores.sinopsis = 'Escribe la sinopsis.'
  const dur = normalizarEntero(f.duracion_min, 30, 300)
  if (dur === null) errores.duracion_min = 'Entre 30 y 300 minutos.'
  const generos = f.generos.split(',').map((g) => g.trim()).filter(Boolean)
  if (generos.length > 10) errores.generos = 'Hasta 10 géneros.'
  if (!f.poster_url.trim()) errores.poster_url = 'Escribe la dirección del póster.'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(f.estreno_en)) errores.estreno_en = 'Elige la fecha de estreno.'
  const pop = normalizarOcupacion(f.popularidad_estimada)
  if (!pop) errores.popularidad_estimada = 'Un número entre 0 y 1, como 0.50.'
  if (Object.keys(errores).length) return { ok: false, errores }
  return {
    ok: true,
    cuerpo: {
      titulo: f.titulo.trim(),
      sinopsis: f.sinopsis.trim(),
      duracion_min: dur!,
      clasificacion: f.clasificacion as 'APT' | 'M14' | 'M18',
      generos,
      poster_url: f.poster_url.trim(),
      estreno_en: f.estreno_en,
      popularidad_estimada: pop!,
    },
  }
}

// --- funciones ------------------------------------------------------------------------------

export interface FormFuncion {
  pelicula_id: string
  sala_id: string
  inicia_en: string
  formato: '2D' | '3D'
  idioma: 'doblada' | 'subtitulada'
}

export function armarFuncion(f: FormFuncion):
  | { ok: true; cuerpo: { pelicula_id: string; sala_id: string; inicia_en: string; formato: '2D' | '3D'; idioma: 'doblada' | 'subtitulada' } }
  | { ok: false; errores: Record<string, string> } {
  const errores: Record<string, string> = {}
  if (!f.pelicula_id) errores.pelicula_id = 'Elige la película.'
  if (!f.sala_id) errores.sala_id = 'Elige la sala.'
  const inicia = desdeLocalLima(f.inicia_en)
  if (!inicia) errores.inicia_en = 'Escribe el día y la hora de inicio.'
  if (Object.keys(errores).length) return { ok: false, errores }
  return { ok: true, cuerpo: { pelicula_id: f.pelicula_id, sala_id: f.sala_id, inicia_en: inicia!, formato: f.formato, idioma: f.idioma } }
}

/** Motivo de cancelación o reprogramación: lo exige E07 §12 (1 a 500 caracteres). */
export function motivoValido(texto: string): boolean {
  const t = texto.trim()
  return t.length >= 1 && t.length <= 500
}

// --- bloqueos -------------------------------------------------------------------------------

/** El motivo de un bloqueo: 3 a 200 caracteres (lo revisa también el servidor). */
export const motivoBloqueoValido = (texto: string) => texto.trim().length >= 3 && texto.trim().length <= 200

/** Asientos `bloqueado` del mapa (los que se pueden desbloquear), en orden de fila y número. */
export function bloqueadosDe(mapa: Pick<MapaFuncion, 'asientos'>): AsientoMapa[] {
  return mapa.asientos.filter((a) => a.estado === 'bloqueado')
}

/** Tras cancelar, con `compras_afectadas` de la respuesta (E07 §12): los avisos van en segundo plano. */
export function textoCancelada(titulo: string, iniciaEn: string, afectadas: number): string {
  // "p. m." ya termina en punto: no se duplica.
  const base = `Cancelamos «${titulo}» de las ${hora(iniciaEn)}`.replace(/\.?$/, '.')
  if (afectadas === 0) return `${base} No tenía compras.`
  const quien = afectadas === 1 ? '1 compra afectada: su comprador recibirá' : `${afectadas} compras afectadas: sus compradores recibirán`
  return `${base} ${quien} el aviso con la opción de reembolso o cambio en unos minutos.`
}

// --- Cronograma del día (Cronograma.tsx) ---------------------------------------------------------

const HORA = 3_600_000

export interface Tramo {
  id: string
  sala: number
  titulo: string
  estado: string
  /** Posiciones en % del ancho del eje. */
  inicio: number
  fin: number
  finLimpieza: number
}

/** Eje del día (en horas enteras) y tramos de cada función en % de ese eje. */
export function armarCronograma(funciones: Pick<FuncionAdmin, 'id' | 'sala_numero' | 'titulo' | 'estado' | 'inicia_en' | 'termina_en' | 'ocupa_sala_hasta'>[]) {
  if (funciones.length === 0) return null
  const t = (s: string) => new Date(s).getTime()
  const desde = Math.floor(Math.min(...funciones.map((f) => t(f.inicia_en))) / HORA) * HORA
  const hasta = Math.ceil(Math.max(...funciones.map((f) => t(f.ocupa_sala_hasta))) / HORA) * HORA
  const rango = Math.max(hasta - desde, HORA)
  const pct = (ms: number) => ((ms - desde) / rango) * 100
  const tramos: Tramo[] = funciones.map((f) => ({
    id: f.id,
    sala: f.sala_numero,
    titulo: f.titulo,
    estado: f.estado,
    inicio: pct(t(f.inicia_en)),
    fin: pct(t(f.termina_en)),
    finLimpieza: pct(t(f.ocupa_sala_hasta)),
  }))
  const salas = [...new Set(tramos.map((x) => x.sala))].sort((a, b) => a - b)
  const marcas = Array.from({ length: rango / HORA + 1 }, (_, i) => ({ en: (i * HORA * 100) / rango, instante: new Date(desde + i * HORA) }))
  return { salas, tramos, marcas }
}
