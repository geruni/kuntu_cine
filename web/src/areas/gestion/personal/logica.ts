// Lógica de la pantalla de personal (RF-ADM-01), sin React. Los roles son los de E02 §5: solo se
// usan para el desplegable y para nombrarlos en palabras, nunca para decidir permisos.
import { ErrorApi } from '../../../api/cliente'

export const ROLES = [
  'cajero',
  'personal_ingreso',
  'supervisor_sede',
  'operaciones',
  'gerencia_comercial',
  'finanzas',
  'admin_ti',
] as const

export const NOMBRE_ROL: Record<string, string> = {
  cajero: 'Cajero',
  personal_ingreso: 'Personal de ingreso',
  supervisor_sede: 'Supervisor de sede',
  operaciones: 'Operaciones',
  gerencia_comercial: 'Gerencia comercial',
  finanzas: 'Finanzas',
  admin_ti: 'Administración de TI',
}

/** `VALIDACION` del servidor por campo (`correo`, `nombre`, `sede_id`, `contrasena_inicial`…). */
export function erroresDePersonal(error: unknown): Record<string, string> {
  if (!(error instanceof ErrorApi) || error.codigo !== 'VALIDACION') return {}
  const errores = Array.isArray(error.datos.errores) ? (error.datos.errores as { campo?: unknown }[]) : []
  const salida: Record<string, string> = {}
  for (const e of errores) {
    const campo = typeof e.campo === 'string' ? e.campo.split('.').pop() : undefined
    if (!campo) continue
    salida[campo] =
      campo === 'sede_id'
        ? 'Ese rol no va con esa sede: cajero, ingreso, supervisor y operaciones llevan sede; los demás, ninguna.'
        : campo === 'contrasena_inicial'
          ? 'Usa al menos 12 caracteres y que no sea una contraseña común.'
          : campo === 'correo'
            ? 'Escribe un correo válido que no tenga ya una cuenta.'
            : 'Revisa este dato.'
  }
  return salida
}
