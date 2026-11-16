// Sonido y vibración del resultado (E12 §8), donde el navegador los permita.
let audio: AudioContext | null = null

/** El navegador solo deja sonar después de un toque: se prepara al pulsar "Empezar". */
export function prepararSonido(): void {
  try {
    const Contexto = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!audio && Contexto) audio = new Contexto()
    void audio?.resume()
  } catch {
    audio = null
  }
}

/** Sonido y vibración distintos para aceptar y rechazar (E12 §8), donde el navegador los permita. */
export function avisar(aceptada: boolean): void {
  try {
    navigator.vibrate?.(aceptada ? 120 : [250, 120, 250])
  } catch {
    // Sin vibración.
  }
  if (!audio || audio.state !== 'running') return
  try {
    const ahora = audio.currentTime
    const tonos: [number, number, number][] = aceptada ? [[880, 0, 0.12]] : [[220, 0, 0.18], [220, 0.26, 0.18]]
    for (const [frecuencia, desde, dura] of tonos) {
      const o = audio.createOscillator()
      const v = audio.createGain()
      o.type = aceptada ? 'sine' : 'square'
      o.frequency.value = frecuencia
      v.gain.value = 0.2
      o.connect(v).connect(audio.destination)
      o.start(ahora + desde)
      o.stop(ahora + desde + dura)
    }
  } catch {
    // Sin sonido.
  }
}
