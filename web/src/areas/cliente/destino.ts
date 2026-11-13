/** Solo rutas internas: evita que `?volver=` lleve a otro sitio. */
export function destinoSeguro(volver: string | null): string {
  if (!volver || !volver.startsWith('/') || volver.startsWith('//') || volver.startsWith('/\\')) return '/'
  return volver.startsWith('/ingresar') ? '/' : volver
}
