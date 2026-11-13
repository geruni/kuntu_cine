import { createBrowserRouter } from 'react-router'

import { Inicio } from './areas/cliente/Inicio'

// Las cuatro areas de E03 §10 se cargan bajo demanda a partir de T-014.
export const enrutador = createBrowserRouter([{ path: '/', element: <Inicio /> }])
