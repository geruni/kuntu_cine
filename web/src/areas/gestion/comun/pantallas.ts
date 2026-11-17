// Pantallas de gestión (E12 §3) que ya existen. Sin dependencias: la portada (paquete inicial) y
// la navegación de cada pantalla (bajo demanda) usan la misma lista.

/** Las pantallas de E12 §3 que ya existen, en el orden de la portada. */
export const PANTALLAS_GESTION: { ruta: string; nombre: string; descripcion: string }[] = [
  { ruta: 'aforo', nombre: 'Aforo', descripcion: 'personas dentro de cada sala en vivo, alertas y estado de los lectores de la puerta' },
  { ruta: 'funciones', nombre: 'Funciones', descripcion: 'programar, cancelar y reprogramar funciones; bloquear asientos' },
  { ruta: 'peliculas', nombre: 'Películas', descripcion: 'el catálogo de películas' },
  { ruta: 'salas', nombre: 'Salas', descripcion: 'las salas de tu sede' },
  { ruta: 'cortesias', nombre: 'Cortesías', descripcion: 'entradas de cortesía con cupo por función' },
  { ruta: 'precios', nombre: 'Precios', descripcion: 'versiones, reglas, simulación y publicación' },
  { ruta: 'tipos-entrada', nombre: 'Tipos de entrada', descripcion: 'tarifas con descuento y el documento que piden' },
  { ruta: 'parametros', nombre: 'Parámetros', descripcion: 'valores del sistema con su mínimo y máximo' },
  { ruta: 'preventas', nombre: 'Preventas', descripcion: 'fila virtual de un estreno: inicio, ritmo y límites' },
  { ruta: 'aprobaciones', nombre: 'Aprobaciones', descripcion: 'cambios grandes de precio y cortesías masivas que pidió otra persona' },
]
