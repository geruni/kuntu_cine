// Área `gestion` (E03 §10, E12 §3). Sus pantallas se cargan bajo demanda (rutas.tsx); la portada
// (`/gestion`) va aparte, en Portada.tsx. Por ahora: el aforo en vivo del supervisor (T-035); las
// demás pantallas de E12 §3 llegan en otras tareas.
import { Navigate, Route, Routes } from 'react-router'

import { AccesoPersonal } from '../../componentes/personal/AccesoPersonal'
import { MarcoPersonal } from '../../componentes/personal/Marco'
import { Aforo } from './aforo/Aforo'

export function Area() {
  return (
    <Routes>
      <Route
        path="aforo"
        element={
          <MarcoPersonal area="Gestión" ancho>
            <AccesoPersonal area="Gestión">
              <Aforo />
            </AccesoPersonal>
          </MarcoPersonal>
        }
      />
      <Route path="*" element={<Navigate to="/gestion" replace />} />
    </Routes>
  )
}
