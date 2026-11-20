// Rutas de la aplicación. Cada área (E03 §10) y cada pantalla se cargan bajo demanda: el
// paquete inicial solo trae React, el enrutador y la sesión (E12 §7, ≤ 200 KB).
import { createBrowserRouter, type RouteObject } from 'react-router'

import { ErrorDeRuta } from './componentes/ErrorDeRuta'
import { Esqueleto } from './componentes/Estados'
import { DatosCuenta, MarcoCuenta, PrivacidadCuenta, SesionesCuenta } from './areas/cliente/cuenta/MarcoCuenta'

const cliente: RouteObject = {
  path: '/',
  lazy: async () => ({ Component: (await import('./areas/cliente/Diseno')).Diseno }),
  hydrateFallbackElement: <Esqueleto />,
  errorElement: <ErrorDeRuta />,
  children: [
    { index: true, lazy: async () => ({ Component: (await import('./areas/cliente/Cartelera')).Cartelera }) },
    { path: 'buscar', lazy: async () => ({ Component: (await import('./areas/cliente/Busqueda')).Busqueda }) },
    { path: 'pelicula/:id', lazy: async () => ({ Component: (await import('./areas/cliente/Ficha')).Ficha }) },
    { path: 'fila/:ambito', lazy: async () => ({ Component: (await import('./areas/cliente/fila/Fila')).Fila }) },
    { path: 'funcion/:id/asientos', lazy: async () => ({ Component: (await import('./areas/cliente/asientos/Asientos')).Asientos }) },
    { path: 'funcion/:id/reventa', lazy: async () => ({ Component: (await import('./areas/cliente/reventa/OfertasFuncion')).OfertasFuncion }) },
    { path: 'reventas', lazy: async () => ({ Component: (await import('./areas/cliente/reventa/MisOfertas')).MisOfertas }) },
    { path: 'compra/entradas', lazy: async () => ({ Component: (await import('./areas/cliente/compra/PasoEntradas')).PasoEntradas }) },
    { path: 'compra/:id/pago', lazy: async () => ({ Component: (await import('./areas/cliente/compra/PasoPago')).PasoPago }) },
    { path: 'compra/:id', lazy: async () => ({ Component: (await import('./areas/cliente/compra/PasoConfirmacion')).PasoConfirmacion }) },
    { path: 'entradas', lazy: async () => ({ Component: (await import('./areas/cliente/entradas/MisEntradas')).MisEntradas }) },
    { path: 'entradas/:id', lazy: async () => ({ Component: (await import('./areas/cliente/entradas/DetalleEntrada')).DetalleEntrada }) },
    { path: 'compras', lazy: async () => ({ Component: (await import('./areas/cliente/entradas/MisCompras')).MisCompras }) },
    { path: 'ingresar', lazy: async () => ({ Component: (await import('./areas/cliente/Ingresar')).Ingresar }) },
    // Marco en el paquete inicial y secciones bajo demanda dentro (cuenta/MarcoCuenta.tsx).
    {
      path: 'cuenta',
      Component: MarcoCuenta,
      children: [
        { index: true, Component: DatosCuenta },
        { path: 'sesiones', Component: SesionesCuenta },
        { path: 'privacidad', Component: PrivacidadCuenta },
      ],
    },
    { path: 'notificaciones', lazy: async () => ({ Component: (await import('./areas/cliente/avisos/Notificaciones')).Notificaciones }) },
    { path: 'libro-reclamaciones', lazy: async () => ({ Component: (await import('./areas/cliente/reclamos/Libro')).Libro }) },
    { path: 'libro-reclamaciones/seguimiento', lazy: async () => ({ Component: (await import('./areas/cliente/reclamos/Seguimiento')).Seguimiento }) },
    { path: 'legal/:tipo', lazy: async () => ({ Component: (await import('./areas/cliente/Documento')).Documento }) },
    { path: '*', lazy: async () => ({ Component: (await import('./areas/cliente/NoEncontrada')).NoEncontrada }) },
  ].map((r): RouteObject => ({ ...r, errorElement: <ErrorDeRuta dentro /> })),
}

const otrasAreas: RouteObject[] = [
  // Portada con el índice y los accesos del rol: bajo demanda, en el mismo trozo que el área.
  { path: '/gestion', lazy: async () => ({ Component: (await import('./areas/gestion/Portada')).PortadaGestion }) },
  { path: '/taquilla/*', lazy: async () => ({ Component: (await import('./areas/taquilla/Area')).Area }) },
  { path: '/puerta/*', lazy: async () => ({ Component: (await import('./areas/puerta/Area')).Area }) },
  { path: '/gestion/*', lazy: async () => ({ Component: (await import('./areas/gestion/Area')).Area }) },
].map((r) => ({ ...r, errorElement: <ErrorDeRuta /> }))

export const enrutador = createBrowserRouter([cliente, ...otrasAreas])
