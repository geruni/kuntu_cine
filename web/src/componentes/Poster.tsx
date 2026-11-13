// Póster con texto alternativo = título (E12 §5, 1.1.1). Si la imagen no carga, queda un
// recuadro con el título para que la tarjeta no se rompa.
import { useState } from 'react'

export function Poster({ url, titulo }: { url: string | null; titulo: string }) {
  const [fallo, setFallo] = useState(false)
  return (
    <div className="poster">
      {url && !fallo ? (
        <img src={url} alt={titulo} loading="lazy" onError={() => setFallo(true)} />
      ) : (
        <span aria-hidden="true">{titulo}</span>
      )}
    </div>
  )
}
