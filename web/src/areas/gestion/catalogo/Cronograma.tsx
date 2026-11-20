// Cronograma del día por sala: cada función es una barra de su inicio a su fin, y la limpieza (hasta
// `ocupa_sala_hasta`) va rayada detrás. Sirve para ver huecos y cruces de un vistazo. Es un apoyo
// visual: la tabla de abajo tiene los mismos datos en texto, así que aquí todo es decorativo para
// los lectores de pantalla.
import type { FuncionAdmin } from '../../../api/tipos'
import { hora } from '../../../componentes/formatos'
import { armarCronograma } from './logica'

export function Cronograma({ funciones }: { funciones: FuncionAdmin[] }) {
  const c = armarCronograma(funciones)
  if (!c) return null
  // Con muchas horas, una marca cada dos para que las etiquetas no se encimen.
  const paso = c.marcas.length > 12 ? 2 : 1
  return (
    <div className="cronograma-gestion" aria-hidden="true">
      <div className="cronograma-eje-gestion">
        <span />
        <div className="cronograma-pista-gestion">
          {c.marcas.map((m, i) =>
            i % paso === 0 ? (
              <span key={i} className="cronograma-marca-gestion" style={{ left: `${m.en}%` }}>
                {hora(m.instante).replace(/:00/, '')}
              </span>
            ) : null,
          )}
        </div>
      </div>
      {c.salas.map((sala) => (
        <div key={sala} className="cronograma-fila-gestion">
          <span className="cronograma-sala-gestion">Sala {sala}</span>
          <div className="cronograma-pista-gestion">
            {c.marcas.map((m, i) => (
              <span key={i} className="cronograma-linea-gestion" style={{ left: `${m.en}%` }} />
            ))}
            {c.tramos
              .filter((x) => x.sala === sala)
              .map((x) => (
                <span key={x.id}>
                  <span
                    className="cronograma-limpieza-gestion"
                    style={{ left: `${x.fin}%`, width: `${Math.max(0, x.finLimpieza - x.fin)}%` }}
                  />
                  <span
                    className="cronograma-barra-gestion"
                    data-estado={x.estado}
                    style={{ left: `${x.inicio}%`, width: `${Math.max(0.5, x.fin - x.inicio)}%` }}
                    title={x.titulo}
                  >
                    {x.titulo}
                  </span>
                </span>
              ))}
          </div>
        </div>
      ))}
      <div className="cronograma-leyenda-gestion">
        <span className="muestra-funcion-gestion">Película</span>
        <span className="muestra-encurso-gestion">En curso o terminada</span>
        <span className="muestra-limpieza-gestion">Limpieza</span>
      </div>
    </div>
  )
}
