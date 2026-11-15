// Pantalla "Tu apartado venció" (E12 §2), con el botón para volver a elegir.
import { Link } from 'react-router'

import { ErrorApi } from '../../../api/cliente'
import { mensajeDeError } from '../../../componentes/errores'
import { Titulo } from '../../../componentes/Titulo'

export function Vencido({ funcionId }: { funcionId: string | null }) {
  return (
    <>
      <Titulo texto="Apartado vencido">Tu apartado venció</Titulo>
      <div className="estado-error" role="alert">
        <p>{mensajeDeError(new ErrorApi(410, 'APARTADO_VENCIDO', null, {}))}</p>
        <Link to={funcionId ? `/funcion/${funcionId}/asientos` : '/'} className="boton">
          Volver a elegir
        </Link>
      </div>
    </>
  )
}
