// Sede elegida por última vez: comodidad de este dispositivo, no un dato de la cuenta.
const CLAVE = 'kc:sede'

export function sedeRecordada(): string | null {
  try {
    return localStorage.getItem(CLAVE)
  } catch {
    return null
  }
}

export function recordarSede(id: string): void {
  try {
    localStorage.setItem(CLAVE, id)
  } catch {
    // Almacenamiento bloqueado: se vuelve a elegir la próxima vez.
  }
}
