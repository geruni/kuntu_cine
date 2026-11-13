// Pantalla para un error inesperado al mostrar una página (también si falla la descarga de una
// parte de la aplicación). Reemplaza la pantalla por omisión de React Router, que está en inglés.
// `dentro`: se muestra dentro del marco del área (con encabezado y pie), no en su lugar.
export function ErrorDeRuta({ dentro = false }: { dentro?: boolean }) {
  const contenido = (
      <div className="estado-error" role="alert">
        <h1>Algo falló al mostrar esta página</h1>
        <p>No se hizo ningún cobro nuevo. Vuelve a cargar la página; si persiste, vuelve a la cartelera.</p>
        <button type="button" className="boton" onClick={() => window.location.reload()}>
          Volver a cargar
        </button>
        <a href="/">Ir a la cartelera</a>
      </div>
  )
  return dentro ? contenido : <main id="principal" className="contenido">{contenido}</main>
}
