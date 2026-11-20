// Pantallas de gestión (E12 §3). Sin dependencias pesadas: la portada (paquete inicial) y la
// navegación de cada pantalla (bajo demanda) usan la misma lista. Cada pantalla dice qué
// operaciones de la API la justifican: se muestra solo a quien puede alguna (componentes/permisos.ts,
// con el x-kc-acceso generado y los permisos de `GET /yo`). El servidor vuelve a comprobar todo.
import type { Operacion } from '../../../api/acceso'
import type { Cuenta } from '../../../api/tipos'
import { puedeAlguna } from '../../../componentes/permisos'

export interface PantallaGestion {
  ruta: string
  nombre: string
  descripcion: string
  operaciones: readonly Operacion[]
}

/** Las pantallas de E12 §3, en el orden de la portada. */
export const PANTALLAS_GESTION: PantallaGestion[] = [
  { ruta: 'panel', nombre: 'Panel', descripcion: 'ventas, ocupación, medios de pago y pronóstico frente a lo real', operaciones: ['GET /api/v1/admin/panel'] },
  { ruta: 'aforo', nombre: 'Aforo', descripcion: 'personas dentro de cada sala en vivo, alertas y estado de los lectores de la puerta', operaciones: ['GET /api/v1/sedes/{sede_id}/aforo'] },
  {
    ruta: 'funciones',
    nombre: 'Funciones',
    descripcion: 'programar, cancelar y reprogramar funciones; bloquear asientos',
    operaciones: [
      'POST /api/v1/admin/funciones',
      'POST /api/v1/admin/funciones/{funcion_id}/cancelacion',
      'POST /api/v1/admin/funciones/{funcion_id}/bloqueos',
    ],
  },
  { ruta: 'peliculas', nombre: 'Películas', descripcion: 'el catálogo de películas', operaciones: ['GET /api/v1/admin/peliculas'] },
  { ruta: 'salas', nombre: 'Salas', descripcion: 'las salas de tu sede', operaciones: ['GET /api/v1/admin/salas'] },
  { ruta: 'pronostico', nombre: 'Pronóstico', descripcion: 'demanda esperada por función y dulcería; corridas del modelo', operaciones: ['GET /api/v1/admin/pronosticos/corridas'] },
  { ruta: 'cortesias', nombre: 'Cortesías', descripcion: 'entradas de cortesía con cupo por función', operaciones: ['GET /api/v1/admin/cortesias'] },
  { ruta: 'precios', nombre: 'Precios', descripcion: 'versiones, reglas, simulación y publicación', operaciones: ['GET /api/v1/admin/versiones-precios'] },
  { ruta: 'tipos-entrada', nombre: 'Tipos de entrada', descripcion: 'tarifas con descuento y el documento que piden', operaciones: ['GET /api/v1/admin/tipos-entrada'] },
  { ruta: 'parametros', nombre: 'Parámetros', descripcion: 'valores del sistema con su mínimo y máximo', operaciones: ['GET /api/v1/admin/parametros'] },
  { ruta: 'preventas', nombre: 'Preventas', descripcion: 'fila virtual de un estreno: inicio, ritmo y límites', operaciones: ['GET /api/v1/admin/preventas'] },
  { ruta: 'aprobaciones', nombre: 'Aprobaciones', descripcion: 'cambios grandes de precio y cortesías masivas que pidió otra persona', operaciones: ['GET /api/v1/admin/aprobaciones'] },
  { ruta: 'conciliacion', nombre: 'Conciliación', descripcion: 'diferencias entre la pasarela y el sistema, y cómo se resolvieron', operaciones: ['GET /api/v1/admin/conciliacion/diferencias'] },
  { ruta: 'reembolsos', nombre: 'Reembolsos manuales', descripcion: 'devolver una compra o parte de ella, y seguir los reembolsos', operaciones: ['GET /api/v1/admin/reembolsos'] },
  { ruta: 'reportes', nombre: 'Reportes', descripcion: 'ventas, reembolsos y cortesías en CSV', operaciones: ['GET /api/v1/admin/reportes/{tipo}.csv'] },
  { ruta: 'reclamos', nombre: 'Reclamos', descripcion: 'Libro de Reclamaciones: atender y responder dentro del plazo', operaciones: ['GET /api/v1/admin/reclamos'] },
  { ruta: 'auditoria', nombre: 'Auditoría', descripcion: 'registro de operaciones y verificación de la cadena', operaciones: ['GET /api/v1/admin/auditoria'] },
  { ruta: 'antifraude', nombre: 'Alertas antifraude', descripcion: 'compras y cuentas que una regla marcó para revisar', operaciones: ['GET /api/v1/admin/alertas-antifraude'] },
  { ruta: 'personal', nombre: 'Personal', descripcion: 'cuentas del personal: rol, sede, acceso y segundo factor', operaciones: ['GET /api/v1/admin/personal'] },
]

/**
 * Las pantallas que la cuenta puede abrir. Sin cuenta de personal (sin sesión todavía) se muestran
 * todas: cada una pide ingresar con segundo factor y, después, solo quedan las suyas.
 */
export function pantallasDe(cuenta: Pick<Cuenta, 'tipo' | 'permisos'> | null): PantallaGestion[] {
  if (!cuenta || cuenta.tipo !== 'personal') return PANTALLAS_GESTION
  return PANTALLAS_GESTION.filter((p) => puedeAlguna(cuenta, p.operaciones))
}
