// Reembolsos manuales (E12 §3; RF-FIN-02; E07 §14; duda 305). Busca la compra por su id (lo dan el
// CSV de ventas, la conciliación y los reclamos: no hay búsqueda por código para finanzas), elige
// entradas o un monto parcial, y pide el reembolso con una clave de idempotencia que solo cambia si
// cambia lo pedido: un reintento usa la misma (CLAUDE.md). Debajo, la lista de reembolsos
// (`GET /admin/reembolsos` no pagina: hasta 500, duda 311).
import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'

import { api } from '../../../api/cliente'
import type { Compra } from '../../../api/tipos'
import { useAccion } from '../../../componentes/accion'
import { Confirmar } from '../../../componentes/Confirmar'
import { useDatos } from '../../../componentes/datos'
import { mensajeDeError } from '../../../componentes/errores'
import { ErrorConReintento, Esqueleto, Vacio } from '../../../componentes/Estados'
import { diaYHora, soles, solesDeCentimos } from '../../../componentes/formatos'
import { Titulo } from '../../../componentes/Titulo'
import { AreaTexto, Campo } from '../comun/Campo'
import { normalizarMonto } from '../comun/logica'
import {
  armarReembolso,
  esUuid,
  ESTADO_REEMBOLSO,
  firmaReembolso,
  MOTIVO_REEMBOLSO,
  saldoReembolsable,
  sumaEntradas,
  type PedidoReembolso,
} from './logica'

export default function Reembolsos() {
  const [parametros] = useSearchParams()
  const [vuelta, setVuelta] = useState(0)
  return (
    <>
      <Titulo texto="Reembolsos manuales">Reembolsos manuales</Titulo>
      <NuevoReembolso compraInicial={parametros.get('compra') ?? ''} alCrear={() => setVuelta((v) => v + 1)} />
      <ListaReembolsos vuelta={vuelta} />
    </>
  )
}

function NuevoReembolso({ compraInicial, alCrear }: { compraInicial: string; alCrear: () => void }) {
  const [texto, setTexto] = useState(compraInicial)
  const [compraId, setCompraId] = useState(esUuid(compraInicial) ? compraInicial.trim() : '')
  const [errorId, setErrorId] = useState<string | null>(null)
  const [vuelta, setVuelta] = useState(0)
  const compra = useDatos(
    (senal) =>
      compraId
        ? api.get('/api/v1/compras/{compra_id}', { ruta: { compra_id: compraId }, senal })
        : Promise.resolve(null),
    [compraId, vuelta],
  )

  function buscar(e: FormEvent) {
    e.preventDefault()
    if (!esUuid(texto)) {
      setErrorId('Pega el identificador de la compra (36 caracteres, como en el CSV de ventas o en la conciliación).')
      return
    }
    setErrorId(null)
    setCompraId(texto.trim())
  }

  return (
    <section className="bloque-gestion" aria-labelledby="titulo-nuevo-reembolso">
      <h2 id="titulo-nuevo-reembolso">Nuevo reembolso</h2>
      <form className="acciones-gestion alinear-abajo-gestion" noValidate onSubmit={buscar}>
        <Campo
          id="reembolso-compra"
          etiqueta="Id de la compra"
          valor={texto}
          alCambiar={setTexto}
          error={errorId ?? undefined}
          ayuda="Está en el CSV de ventas (columna compra_id), en la conciliación y en los reclamos."
        />
        <button type="submit" className="boton secundario">
          Buscar la compra
        </button>
      </form>
      {compra.carga.estado === 'cargando' && compraId && <Esqueleto filas={1} etiqueta="Buscando la compra" />}
      {compra.carga.estado === 'error' && (
        <ErrorConReintento error={compra.carga.error} reintentar={compra.reintentar} />
      )}
      {compra.carga.estado === 'listo' && compra.carga.datos && (
        <FormularioReembolso
          key={`${compra.carga.datos.id}-${vuelta}`}
          compra={compra.carga.datos}
          alCrear={() => {
            setVuelta((v) => v + 1)
            alCrear()
          }}
        />
      )}
    </section>
  )
}

function nuevaClave(): string {
  return crypto.randomUUID()
}

function FormularioReembolso({ compra, alCrear }: { compra: Compra; alCrear: () => void }) {
  const vigentes = compra.entradas.filter((e) => e.estado === 'vigente')
  const saldo = saldoReembolsable(compra)
  const [elegidas, setElegidas] = useState<string[]>([])
  const [montoTexto, setMontoTexto] = useState('')
  const [motivo, setMotivo] = useState('')
  const [errores, setErrores] = useState<{ monto?: string; motivo?: string; entradas?: string }>({})
  const [porConfirmar, setPorConfirmar] = useState<PedidoReembolso | null>(null)
  // Clave por contenido: el mismo pedido reintentado lleva la misma clave (E03 §7.5).
  const [clave, setClave] = useState<{ firma: string; valor: string } | null>(null)
  const [hecho, setHecho] = useState<string | null>(null)
  const accion = useAccion()

  function revisar(e: FormEvent) {
    e.preventDefault()
    setHecho(null)
    const monto = montoTexto.trim() === '' ? null : (normalizarMonto(montoTexto) ?? undefined)
    const { cuerpo, errores: encontrados } = armarReembolso(compra.id, elegidas, monto, motivo, saldo)
    setErrores(encontrados)
    if (cuerpo) setPorConfirmar(cuerpo)
  }

  async function enviar() {
    if (!porConfirmar) return
    const cuerpo = porConfirmar
    setPorConfirmar(null)
    const firma = firmaReembolso(cuerpo)
    const llave = clave?.firma === firma ? clave.valor : nuevaClave()
    setClave({ firma, valor: llave })
    const r = await accion.ejecutar(() =>
      api.post('/api/v1/admin/reembolsos-manuales', { cuerpo, cabeceras: { 'Idempotency-Key': llave } }),
    )
    if (r.ok) {
      setHecho(
        `Pediste un reembolso de ${soles(r.valor.monto)} (${ESTADO_REEMBOLSO[r.valor.estado] ?? r.valor.estado}). La pasarela lo procesa en unos minutos; síguelo en la lista.`,
      )
      alCrear()
    }
  }

  const montoPedido = porConfirmar?.monto
    ? soles(porConfirmar.monto)
    : solesDeCentimos(sumaEntradas(compra, porConfirmar?.entrada_ids ?? []))

  return (
    <form className="formulario-gestion" noValidate onSubmit={revisar} aria-labelledby="titulo-compra-reembolso">
      <h3 id="titulo-compra-reembolso">Compra {compra.codigo}</h3>
      <dl className="resumen-gestion">
        <div>
          <dt>Estado</dt>
          <dd>{compra.estado}</dd>
        </div>
        <div>
          <dt>Total cobrado</dt>
          <dd>{soles(compra.total)}</dd>
        </div>
        <div>
          <dt>Queda por devolver</dt>
          <dd>{solesDeCentimos(saldo)}</dd>
        </div>
        <div>
          <dt>Reembolsos previos</dt>
          <dd>{compra.reembolsos.length}</dd>
        </div>
      </dl>
      {compra.estado !== 'completada' ? (
        <p className="alerta aviso-gestion">
          Solo se reembolsa a mano una compra completada. Esta está «{compra.estado}»: no se puede reembolsar desde aquí.
        </p>
      ) : (
        <>
          <fieldset className="casillas-gestion">
            <legend>Entradas que se anulan</legend>
            {vigentes.length === 0 ? (
              <p className="meta">No quedan entradas vigentes: solo puedes devolver un monto parcial.</p>
            ) : (
              <div className="opciones-gestion">
                {vigentes.map((e) => (
                  <label key={e.id}>
                    <input
                      type="checkbox"
                      checked={elegidas.includes(e.id)}
                      onChange={(ev) =>
                        setElegidas(ev.target.checked ? [...elegidas, e.id] : elegidas.filter((x) => x !== e.id))
                      }
                    />
                    {e.asiento_etiqueta} · {soles(e.precio)}
                  </label>
                ))}
              </div>
            )}
            {errores.entradas && <p className="error-campo">{errores.entradas}</p>}
          </fieldset>
          <Campo
            id="reembolso-monto"
            etiqueta="Monto a devolver en soles (opcional)"
            modo="decimal"
            valor={montoTexto}
            alCambiar={setMontoTexto}
            error={errores.monto}
            ayuda="Vacío: se devuelve el precio de las entradas elegidas. Con monto y sin entradas: reembolso parcial que no anula nada."
          />
          <AreaTexto
            id="reembolso-motivo"
            etiqueta="Motivo"
            valor={motivo}
            alCambiar={setMotivo}
            error={errores.motivo}
            maximo={500}
            ayuda="Al menos 10 caracteres. Por ejemplo, el número de reclamo que lo origina."
          />
          {accion.error !== null && (
            <p className="alerta error" role="alert">
              {mensajeDeError(accion.error, { accion: 'reembolso_manual' })}
            </p>
          )}
          <div className="acciones-gestion">
            <button type="submit" className="boton" disabled={accion.ocupado}>
              {accion.ocupado ? 'Enviando…' : 'Revisar y reembolsar'}
            </button>
          </div>
        </>
      )}
      <div role="status" aria-live="polite">
        {hecho && <p className="alerta info">{hecho}</p>}
      </div>
      <Confirmar
        abierto={porConfirmar !== null}
        titulo="¿Reembolsar?"
        textoConfirmar="Sí, reembolsar"
        textoVolver="No, revisar"
        peligro
        ocupado={accion.ocupado}
        alConfirmar={() => void enviar()}
        alCerrar={() => setPorConfirmar(null)}
      >
        <p>
          Se devolverá <strong>{montoPedido}</strong> de la compra {compra.codigo} al mismo medio con que se pagó.
          {porConfirmar?.entrada_ids?.length
            ? ` Se anulan ${porConfirmar.entrada_ids.length === 1 ? '1 entrada' : `${porConfirmar.entrada_ids.length} entradas`} y sus asientos quedan libres.`
            : ' No se anula ninguna entrada.'}
        </p>
        <p>No se puede deshacer.</p>
      </Confirmar>
    </form>
  )
}

function ListaReembolsos({ vuelta }: { vuelta: number }) {
  const [estado, setEstado] = useState('')
  const { carga, reintentar } = useDatos(
    (senal) => api.get('/api/v1/admin/reembolsos', { consulta: estado ? { estado } : {}, senal }),
    [estado, vuelta],
  )
  return (
    <section className="bloque-gestion" aria-labelledby="titulo-reembolsos">
      <h2 id="titulo-reembolsos">Reembolsos</h2>
      <div className="campo campo-corto-gestion">
        <label htmlFor="reembolsos-estado">Estado</label>
        <select id="reembolsos-estado" value={estado} onChange={(e) => setEstado(e.target.value)}>
          <option value="">Todos</option>
          {Object.entries(ESTADO_REEMBOLSO).map(([valor, texto]) => (
            <option key={valor} value={valor}>
              {texto}
            </option>
          ))}
        </select>
      </div>
      {carga.estado === 'cargando' && <Esqueleto filas={2} etiqueta="Cargando los reembolsos" />}
      {carga.estado === 'error' && <ErrorConReintento error={carga.error} reintentar={reintentar} />}
      {carga.estado === 'listo' &&
        (carga.datos.items.length === 0 ? (
          <Vacio titulo="No hay reembolsos">
            <p>Con este filtro no hay reembolsos. Prueba con "Todos".</p>
          </Vacio>
        ) : (
          <>
            {carga.datos.items.length >= 500 && <p className="meta">Se muestran los 500 más recientes.</p>}
            <div className="desplazable-gestion" tabIndex={0} role="region" aria-label="Tabla de reembolsos">
              <table className="tabla-gestion">
                <thead>
                  <tr>
                    <th scope="col">Pedido</th>
                    <th scope="col">Motivo</th>
                    <th scope="col">Monto</th>
                    <th scope="col">Medio</th>
                    <th scope="col">Estado</th>
                    <th scope="col">Compra</th>
                  </tr>
                </thead>
                <tbody>
                  {carga.datos.items.map((r) => (
                    <tr key={r.id}>
                      <th scope="row" className="cifra-gestion">
                        {diaYHora(r.creado_en)}
                      </th>
                      <td>
                        {MOTIVO_REEMBOLSO[r.motivo] ?? r.motivo}
                        {r.motivo_texto && <span className="meta"> · {r.motivo_texto}</span>}
                      </td>
                      <td className="cifra-gestion">{soles(r.monto)}</td>
                      <td>{r.medio}</td>
                      <td>
                        <span className={r.estado === 'requiere_revision' ? 'estado-gestion atencion-gestion' : 'estado-gestion'}>
                          {ESTADO_REEMBOLSO[r.estado] ?? r.estado}
                        </span>
                        {r.intentos > 1 && <span className="meta"> · {r.intentos} intentos</span>}
                      </td>
                      <td className="texto-largo-gestion">
                        <span className="cifra-gestion">{r.compra_id ? r.compra_id.slice(0, 8) : '—'}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ))}
    </section>
  )
}
