// Términos, privacidad y política de cancelación (E12 §3, RF-CLI-21).
import { Link, useParams } from 'react-router'

import { api } from '../../api/cliente'
import { useDatos } from '../../componentes/datos'
import { TextoMarkdown } from '../../componentes/Documento'
import { leerMarkdown } from '../../componentes/markdown'
import { ErrorConReintento, Esqueleto, Vacio } from '../../componentes/Estados'
import { dia } from '../../componentes/formatos'
import { Titulo } from '../../componentes/Titulo'

const TITULOS: Record<string, string> = {
  terminos: 'Términos y condiciones',
  privacidad: 'Política de privacidad',
  politica_cancelacion: 'Política de cancelación',
}

export function Documento() {
  const { tipo = '' } = useParams()
  const nombre = TITULOS[tipo]
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/documentos-legales/{tipo}', { ruta: { tipo }, senal }),
    [tipo],
  )

  if (!nombre) {
    return (
      <>
        <Titulo texto="Documento no encontrado">Documento no encontrado</Titulo>
        <Vacio titulo="No tenemos un documento con ese nombre">
          <Link to="/">Ir a la cartelera</Link>
        </Vacio>
      </>
    )
  }

  return (
    <>
      <Titulo texto={nombre}>{nombre}</Titulo>
      {carga.estado === 'cargando' && <Esqueleto filas={2} />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' && (
        <article className="documento">
          <p className="meta">
            Versión {carga.datos.version} · vigente desde el {dia(carga.datos.vigente_desde)}
          </p>
          <TextoMarkdown bloques={leerMarkdown(carga.datos.contenido_md).filter((b, i) => !(i === 0 && b.tipo === 'titulo'))} />
        </article>
      )}
    </>
  )
}
