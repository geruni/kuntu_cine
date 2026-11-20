// Ofrece un archivo ya descargado (CSV de reportes, "Descargar mis datos") con el diálogo de
// descarga del navegador. El contenido nunca se registra en la consola: puede traer datos personales.

export function guardarArchivo(contenido: Blob, nombre: string): void {
  const url = URL.createObjectURL(contenido)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  enlace.rel = 'noopener'
  enlace.style.display = 'none'
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  // Algunos navegadores leen la URL después del clic: se libera un poco más tarde.
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
