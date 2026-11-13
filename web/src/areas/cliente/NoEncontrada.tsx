import { Link } from 'react-router'

import { Titulo } from '../../componentes/Titulo'

export function NoEncontrada() {
  return (
    <>
      <Titulo texto="Página no encontrada">Esta página no existe</Titulo>
      <p>Puede que el enlace esté incompleto o que la página ya no exista.</p>
      <p>
        <Link to="/" className="boton">
          Ir a la cartelera
        </Link>
      </p>
    </>
  )
}
