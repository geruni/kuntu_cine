// Pantallas de gestión (E12 §3). Sin dependencias pesadas: la portada (paquete inicial) y la
// navegación de cada pantalla (bajo demanda) usan la misma lista. Cada pantalla dice qué
// operaciones de la API la justifican: se muestra solo a quien puede alguna (componentes/permisos.ts,
// con el x-kc-acceso generado y los permisos de `GET /yo`). El servidor vuelve a comprobar todo.
import type { Operacion } from '../../../api/acceso'
import type { Cuenta } from '../../../api/tipos'
import { puedeAlguna } from '../../../componentes/permisos'

/** Grupos del índice lateral, en orden: lo que se mira cada día arriba, lo del sistema al final. */
export const GRUPOS_GESTION = ['Resumen', 'Programación', 'Comercial', 'Finanzas', 'Atención y control', 'Sistema'] as const
export type GrupoGestion = (typeof GRUPOS_GESTION)[number]

export interface PantallaGestion {
  ruta: string
  nombre: string
  descripcion: string
  grupo: GrupoGestion
  operaciones: readonly Operacion[]
}

/** Las pantallas de E12 §3. */
const LISTA: PantallaGestion[] = [
  { ruta: 'panel', nombre: 'Panel', descripcion: 'ventas, ocupación, medios de pago y pronóstico frente a lo real', grupo: 'Resumen', operaciones: ['GET /api/v1/admin/panel'] },
  { ruta: 'aforo', nombre: 'Aforo', descripcion: 'personas dentro de cada sala en vivo, alertas y estado de los lectores de la puerta', grupo: 'Resumen', operaciones: ['GET /api/v1/sedes/{sede_id}/aforo'] },
  {
    ruta: 'funciones',
    nombre: 'Funciones',
    descripcion: 'programar, cancelar y reprogramar funciones; bloquear asientos',
    grupo: 'Programación',
    operaciones: [
      'POST /api/v1/admin/funciones',
      'POST /api/v1/admin/funciones/{funcion_id}/cancelacion',
      'POST /api/v1/admin/funciones/{funcion_id}/bloqueos',
    ],
  },
  { ruta: 'peliculas', nombre: 'Películas', descripcion: 'el catálogo de películas', grupo: 'Programación', operaciones: ['GET /api/v1/admin/peliculas'] },
  { ruta: 'salas', nombre: 'Salas', descripcion: 'las salas de tu sede', grupo: 'Programación', operaciones: ['GET /api/v1/admin/salas'] },
  { ruta: 'pronostico', nombre: 'Pronóstico', descripcion: 'demanda esperada por función y dulcería; corridas del modelo', grupo: 'Resumen', operaciones: ['GET /api/v1/admin/pronosticos/corridas'] },
  { ruta: 'cortesias', nombre: 'Cortesías', descripcion: 'entradas de cortesía con cupo por función', grupo: 'Comercial', operaciones: ['GET /api/v1/admin/cortesias'] },
  { ruta: 'precios', nombre: 'Precios', descripcion: 'versiones, reglas, simulación y publicación', grupo: 'Comercial', operaciones: ['GET /api/v1/admin/versiones-precios'] },
  { ruta: 'tipos-entrada', nombre: 'Tipos de entrada', descripcion: 'tarifas con descuento y el documento que piden', grupo: 'Comercial', operaciones: ['GET /api/v1/admin/tipos-entrada'] },
  { ruta: 'parametros', nombre: 'Parámetros', descripcion: 'valores del sistema con su mínimo y máximo', grupo: 'Sistema', operaciones: ['GET /api/v1/admin/parametros'] },
  { ruta: 'preventas', nombre: 'Preventas', descripcion: 'fila virtual de un estreno: inicio, ritmo y límites', grupo: 'Programación', operaciones: ['GET /api/v1/admin/preventas'] },
  { ruta: 'aprobaciones', nombre: 'Aprobaciones', descripcion: 'cambios grandes de precio y cortesías masivas que pidió otra persona', grupo: 'Comercial', operaciones: ['GET /api/v1/admin/aprobaciones'] },
  { ruta: 'conciliacion', nombre: 'Conciliación', descripcion: 'diferencias entre la pasarela y el sistema, y cómo se resolvieron', grupo: 'Finanzas', operaciones: ['GET /api/v1/admin/conciliacion/diferencias'] },
  { ruta: 'reembolsos', nombre: 'Reembolsos manuales', descripcion: 'devolver una compra o parte de ella, y seguir los reembolsos', grupo: 'Finanzas', operaciones: ['GET /api/v1/admin/reembolsos'] },
  { ruta: 'reportes', nombre: 'Reportes', descripcion: 'ventas, reembolsos y cortesías en CSV', grupo: 'Finanzas', operaciones: ['GET /api/v1/admin/reportes/{tipo}.csv'] },
  { ruta: 'reclamos', nombre: 'Reclamos', descripcion: 'Libro de Reclamaciones: atender y responder dentro del plazo', grupo: 'Atención y control', operaciones: ['GET /api/v1/admin/reclamos'] },
  { ruta: 'auditoria', nombre: 'Auditoría', descripcion: 'registro de operaciones y verificación de la cadena', grupo: 'Atención y control', operaciones: ['GET /api/v1/admin/auditoria'] },
  { ruta: 'antifraude', nombre: 'Alertas antifraude', descripcion: 'compras y cuentas que una regla marcó para revisar', grupo: 'Atención y control', operaciones: ['GET /api/v1/admin/alertas-antifraude'] },
  { ruta: 'personal', nombre: 'Personal', descripcion: 'cuentas del personal: rol, sede, acceso y segundo factor', grupo: 'Sistema', operaciones: ['GET /api/v1/admin/personal'] },
]

/** En el orden del índice: por grupo y, dentro del grupo, como están en LISTA. */
export const PANTALLAS_GESTION: PantallaGestion[] = GRUPOS_GESTION.flatMap((g) => LISTA.filter((p) => p.grupo === g))

/** La pantalla a la que pertenece una ruta (`/gestion/precios/123` → Precios). */
export function pantallaDeRuta(ruta: string): PantallaGestion | undefined {
  const tramo = ruta.replace(/^\/gestion\/?/, '').split('/')[0]
  return PANTALLAS_GESTION.find((p) => p.ruta === tramo)
}

/**
 * Las pantallas que la cuenta puede abrir. Sin cuenta de personal (sin sesión todavía) se muestran
 * todas: cada una pide ingresar con segundo factor y, después, solo quedan las suyas.
 */
export function pantallasDe(cuenta: Pick<Cuenta, 'tipo' | 'permisos'> | null): PantallaGestion[] {
  if (!cuenta || cuenta.tipo !== 'personal') return PANTALLAS_GESTION
  return PANTALLAS_GESTION.filter((p) => puedeAlguna(cuenta, p.operaciones))
}

/** Nombre visible del rol. Solo para mostrar: los permisos los decide el servidor. */
const NOMBRE_ROL: Record<string, string> = {
  cajero: 'Cajero',
  personal_ingreso: 'Personal de ingreso',
  supervisor_sede: 'Supervisor de sede',
  operaciones: 'Operaciones',
  gerencia_comercial: 'Gerencia comercial',
  finanzas: 'Finanzas',
  admin_ti: 'Administración de TI',
}

export function nombreDeRol(rol: string): string {
  return NOMBRE_ROL[rol] ?? rol
}
