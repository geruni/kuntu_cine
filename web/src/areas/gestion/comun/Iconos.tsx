// Iconos del índice de gestión: trazos propios de 24 × 24 (sin librerías ni recursos externos, por la
// CSP). Son decorativos: el nombre de la pantalla siempre va en texto al lado.

const TRAZOS: Record<string, string> = {
  inicio: 'M4 11l8-7 8 7M6 9.5V20h4v-5h4v5h4V9.5',
  panel: 'M4 20V10M10 20V4M16 20v-7M22 20H2',
  aforo: 'M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2.5 20a5.5 5.5 0 0 1 11 0M17 11a2.5 2.5 0 1 0 0-5M16 14.5a4.5 4.5 0 0 1 5.5 5.5',
  pronostico: 'M3 17l5-5 4 3 8-8M15 7h5v5',
  funciones: 'M4 6h16v13H4zM4 10h16M8 3v4M16 3v4M8 14h3',
  peliculas: 'M4 5h16v14H4zM8 5v14M16 5v14M4 9h4M4 15h4M16 9h4M16 15h4',
  salas: 'M3 19v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4M5 13V9M19 13V9M4 5h16',
  preventas: 'M12 7v5l3 2M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  precios: 'M3 12V4h8l10 10-8 8zM7.5 8.5h.01',
  'tipos-entrada': 'M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3zM13 4v12',
  cortesias: 'M4 11h16v9H4zM3 7h18v4H3zM12 7v13M12 7c-2-4-6-3-5 0M12 7c2-4 6-3 5 0',
  aprobaciones: 'M9 12l2 2 4-4M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z',
  conciliacion: 'M4 7h13l-3-3M20 17H7l3 3',
  reembolsos: 'M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3',
  reportes: 'M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h5',
  reclamos: 'M4 5h16v11H9l-5 4zM8 9h8M8 12h5',
  auditoria: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5',
  antifraude: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM12 9v4M12 16h.01',
  parametros: 'M4 7h10M18 7h2M4 17h2M10 17h10M14 4v6M6 14v6',
  personal: 'M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0',
}

export function IconoPantalla({ ruta, tamano = 20 }: { ruta: string; tamano?: number }) {
  return (
    <svg
      className="icono-gestion"
      viewBox="0 0 24 24"
      width={tamano}
      height={tamano}
      aria-hidden="true"
      focusable="false"
    >
      <path d={TRAZOS[ruta] ?? TRAZOS.inicio} />
    </svg>
  )
}
