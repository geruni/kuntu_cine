import './estilos/base.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'

import { ListaDeSelect } from './componentes/ListaDeSelect'
import { ProveedorSesion } from './componentes/sesion'
import { enrutador } from './rutas'

const raiz = document.getElementById('raiz')
if (!raiz) throw new Error('Falta el elemento #raiz')

createRoot(raiz).render(
  <StrictMode>
    <ProveedorSesion>
      <RouterProvider router={enrutador} />
      <ListaDeSelect />
    </ProveedorSesion>
  </StrictMode>,
)
