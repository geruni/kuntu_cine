// Prototipo de la portada: arma la sala del héroe, el QR del boleto, los pósters y la prueba de
// butacas. Sin dependencias; todo respeta prefers-reduced-motion.
;(function () {
  'use strict'
  document.documentElement.classList.add('js')
  document.body.classList.add('js')
  const quieto = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const finoPuntero = window.matchMedia('(hover: hover) and (pointer: fine)').matches

  // ---------- Sala del héroe ----------
  const sala = document.getElementById('sala-heroe')
  const FILAS = 9
  const COLS = 12
  const butacas = []
  for (let f = 0; f < FILAS; f++) {
    for (let c = 0; c < COLS; c++) {
      const b = document.createElement('span')
      b.className = 'b'
      if (c === 3 || c === 8) b.classList.add('hueco') // pasillos
      else if (f >= 5 && f <= 6 && c > 3 && c < 8) b.classList.add('prime')
      if (!b.classList.contains('hueco') && pseudoAzar(f * 31 + c * 7) < 0.28) b.classList.add('vendida')
      sala.appendChild(b)
      if (!b.classList.contains('hueco') && !b.classList.contains('vendida')) butacas.push(b)
    }
  }
  // Una butaca queda siempre "tuya" (la del boleto: fila F, asiento 7).
  const fija = sala.children[6 * COLS + 6]
  fija.classList.remove('vendida')
  fija.classList.add('encendida')

  // Otras se encienden y apagan: la sala se va llenando de gente que elige.
  if (!quieto) {
    setInterval(() => {
      const b = butacas[Math.floor(Math.random() * butacas.length)]
      if (b === fija) return
      b.classList.add('encendida')
      setTimeout(() => b.classList.remove('encendida'), 1600)
    }, 650)
  }

  // ---------- Escena: inclinación con el puntero ----------
  const escena = document.getElementById('escena')
  const boleto = document.getElementById('boleto3d')
  if (!quieto && finoPuntero) {
    escena.parentElement.addEventListener('pointermove', (e) => {
      const r = escena.getBoundingClientRect()
      const x = (e.clientX - (r.left + r.width / 2)) / r.width
      const y = (e.clientY - (r.top + r.height / 2)) / r.height
      escena.style.setProperty('--ry', (x * 22).toFixed(2) + 'deg')
      escena.style.setProperty('--rx', (-y * 16).toFixed(2) + 'deg')
    })
    escena.parentElement.addEventListener('pointerleave', () => {
      escena.style.setProperty('--ry', '0deg')
      escena.style.setProperty('--rx', '0deg')
    })
  }
  // El boleto se voltea solo de vez en cuando y al tocarlo, para mostrar el código de la puerta.
  boleto.addEventListener('click', () => boleto.classList.toggle('volteado'))
  if (!quieto) setInterval(() => boleto.classList.toggle('volteado'), 5200)

  // QR decorativo (no codifica nada): 21 módulos con los tres cuadros de posición.
  const qr = document.getElementById('boleto-qr')
  const NS = 'http://www.w3.org/2000/svg'
  const N = 21
  function modulo(x, y, w, h, clase) {
    const r = document.createElementNS(NS, 'rect')
    r.setAttribute('x', x + 2); r.setAttribute('y', y + 2)
    r.setAttribute('width', w); r.setAttribute('height', h)
    if (clase) r.setAttribute('class', clase)
    qr.appendChild(r)
  }
  const esOjo = (x, y) => (x < 8 && y < 8) || (x > N - 9 && y < 8) || (x < 8 && y > N - 9)
  for (const [ox, oy] of [[0, 0], [N - 7, 0], [0, N - 7]]) {
    modulo(ox, oy, 7, 1); modulo(ox, oy + 6, 7, 1); modulo(ox, oy, 1, 7); modulo(ox + 6, oy, 1, 7)
    modulo(ox + 2, oy + 2, 3, 3, 'o')
  }
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    if (!esOjo(x, y) && pseudoAzar(x * 13 + y * 29 + 5) < 0.47) modulo(x, y, 1, 1)
  }

  // ---------- Cartelera ----------
  // Títulos de la semilla. En la integración vendrán de la API de cartelera.
  const PELICULAS = [
    { t: 'Guardianes del Titicaca', c: 'M14', m: 'Acción · Fantasía · 2 h 20 min', a: 'titicaca', arte: arteTiticaca },
    { t: 'El vuelo del Kuntur', c: 'APT', m: 'Animación · Aventura · 1 h 38 min', a: 'kuntur', arte: arteKuntur },
    { t: 'Los Andes en llamas', c: 'M14', m: 'Acción · Drama · 2 h 4 min', a: 'andes', arte: arteAndes },
    { t: 'Robotito y la luna', c: 'APT', m: 'Animación · Familia · 1 h 28 min', a: 'robotito', arte: arteRobotito },
    { t: 'El último quipu', c: 'APT', m: 'Aventura · Historia · 2 h 12 min', a: 'quipu', arte: arteQuipu },
    { t: 'Noche en Barranco', c: 'M18', m: 'Suspenso · 1 h 50 min', a: 'noche', arte: arteBarranco },
    { t: 'Selva adentro', c: 'M14', m: 'Drama · 1 h 45 min', a: 'selva', arte: arteSelva },
    { t: 'La casona', c: 'M18', m: 'Terror · 1 h 35 min', a: 'casona', arte: arteCasona },
  ]
  const carrusel = document.getElementById('carrusel')
  for (const p of PELICULAS) {
    const li = document.createElement('li')
    li.className = 'cartel'
    li.innerHTML =
      '<a href="http://localhost:5173/buscar?q=' + encodeURIComponent(p.t) + '">' +
      '<div class="cartel-poster"><span class="cartel-clasif">' + p.c + '</span>' +
      '<img src="../../public/posters/' + p.a + '.webp" alt="" width="600" height="900" loading="lazy" />' + '</div>' +
      '<p class="cartel-titulo">' + p.t + '</p><p class="cartel-meta">' + p.m + '</p></a>'
    carrusel.appendChild(li)
    if (!quieto && finoPuntero) {
      const poster = li.querySelector('.cartel-poster')
      li.addEventListener('pointermove', (e) => {
        const r = poster.getBoundingClientRect()
        const x = (e.clientX - r.left) / r.width
        const y = (e.clientY - r.top) / r.height
        poster.style.setProperty('--ty', ((x - 0.5) * 16).toFixed(1) + 'deg')
        poster.style.setProperty('--tx', ((0.5 - y) * 12).toFixed(1) + 'deg')
        poster.style.setProperty('--bx', (x * 100).toFixed(0) + '%')
        poster.style.setProperty('--by', (y * 100).toFixed(0) + '%')
      })
      li.addEventListener('pointerleave', () => {
        poster.style.setProperty('--ty', '0deg')
        poster.style.setProperty('--tx', '0deg')
      })
    }
  }

  // ---------- Carril con flechas y arrastre (mismo comportamiento que componentes/Desplazable.tsx) ----------
  function desplazable(raiz) {
    const carril = raiz.querySelector(':scope > :not(.desplazable-flecha)')
    const atras = raiz.querySelector('.atras')
    const adelante = raiz.querySelector('.adelante')
    function medir() {
      const a = carril.scrollLeft > 2
      const d = carril.scrollLeft + carril.clientWidth < carril.scrollWidth - 2
      atras.hidden = !a; adelante.hidden = !d
      raiz.classList.toggle('hay-atras', a); raiz.classList.toggle('hay-adelante', d)
    }
    carril.addEventListener('scroll', medir, { passive: true })
    new ResizeObserver(medir).observe(carril)
    medir()
    const mover = (s) => carril.scrollBy({ left: s * carril.clientWidth * 0.8, behavior: quieto ? 'auto' : 'smooth' })
    atras.addEventListener('click', () => mover(-1))
    adelante.addEventListener('click', () => mover(1))
    let a = null
    carril.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'mouse' && e.button === 0) a = { x: e.clientX, inicio: carril.scrollLeft, activo: false, id: e.pointerId }
    })
    carril.addEventListener('pointermove', (e) => {
      if (!a) return
      const dx = e.clientX - a.x
      if (!a.activo && Math.abs(dx) < 6) return
      if (!a.activo) { a.activo = true; carril.setPointerCapture(a.id); carril.classList.add('arrastrando') }
      carril.scrollLeft = a.inicio - dx
    })
    const soltar = () => {
      const fue = a && a.activo
      a = null
      if (!fue) return
      carril.classList.remove('arrastrando')
      const anular = (ev) => { ev.preventDefault(); ev.stopPropagation() }
      carril.addEventListener('click', anular, { capture: true, once: true })
      setTimeout(() => carril.removeEventListener('click', anular, { capture: true }), 0)
    }
    carril.addEventListener('pointerup', soltar)
    carril.addEventListener('pointercancel', soltar)
    // Los enlaces y las imágenes se arrastran como archivo por defecto; eso rompería el arrastre.
    carril.addEventListener('dragstart', (e) => e.preventDefault())
  }
  desplazable(document.getElementById('desplazable-cartelera'))

  // ---------- Prueba de butacas ----------
  const mapa = document.getElementById('prueba-butacas')
  const eleccion = document.getElementById('prueba-eleccion')
  const caja = eleccion.parentElement
  const LETRAS = 'ABCDEF'
  let elegida = null
  for (let f = 0; f < 6; f++) {
    for (let c = 1; c <= 10; c++) {
      const b = document.createElement('button')
      b.type = 'button'
      const prime = f >= 4 && c >= 3 && c <= 8
      const vendida = pseudoAzar(f * 17 + c * 3 + 1) < 0.3
      if (prime) b.classList.add('prime')
      b.setAttribute('aria-label', 'Fila ' + LETRAS[f] + ', asiento ' + c + (prime ? ', prime' : '') + (vendida ? ', vendida' : ''))
      if (vendida) b.disabled = true
      else b.setAttribute('aria-pressed', 'false')
      b.addEventListener('click', () => {
        if (elegida) elegida.setAttribute('aria-pressed', 'false')
        if (elegida === b) {
          elegida = null
          eleccion.textContent = 'Aún no eliges'
          caja.classList.remove('lleno')
          return
        }
        elegida = b
        b.setAttribute('aria-pressed', 'true')
        eleccion.textContent = 'Fila ' + LETRAS[f] + ' · Asiento ' + c + (prime ? ' · Prime' : '') + ' — es tuyo'
        caja.classList.add('lleno')
      })
      mapa.appendChild(b)
    }
  }

  // ---------- Aparición al bajar ----------
  const revelables = document.querySelectorAll('.revelar, .final-condor')
  if (quieto || !('IntersectionObserver' in window)) {
    revelables.forEach((el) => el.classList.add('visible'))
  } else {
    const io = new IntersectionObserver((entradas) => {
      for (const e of entradas) if (e.isIntersecting) { e.target.classList.add('visible'); io.unobserve(e.target) }
    }, { threshold: 0.18 })
    revelables.forEach((el) => io.observe(el))
  }

  // ---------- Utilidades ----------
  // Azar determinista: la sala se ve igual en cada carga (y en las capturas).
  function pseudoAzar(n) {
    const x = Math.sin(n * 12.9898) * 43758.5453
    return x - Math.floor(x)
  }

  // ---------- Arte de los pósters (solo tokens, vía clases) ----------
  function arteTiticaca() {
    return '<circle cx="100" cy="110" r="46" class="p-oro"/>' +
      '<rect x="0" y="150" width="200" height="150" class="p-hundido"/>' +
      '<path d="M0 150 60 110 90 130 130 95 200 140V150Z" class="p-sala"/>' +
      '<path d="M20 180h160M40 200h120M60 220h80M80 240h40" class="p-linea-oro" opacity=".7"/>' +
      '<path d="M86 170h28l-4 14H90z" class="p-claro"/>'
  }
  function arteKuntur() {
    return '<circle cx="150" cy="70" r="26" class="p-oro-t"/>' +
      '<path d="M0 230 50 170 90 200 140 140 200 200V300H0Z" class="p-sala"/>' +
      '<path d="M0 260 70 210 120 240 200 220V300H0Z" class="p-hundido"/>' +
      '<g transform="translate(40 90) scale(.3)">' +
      '<path d="M329 15 412 0V24L318 38Z" class="p-oro"/><path d="M314 46 392 36V60L304 68Z" class="p-oro"/><path d="M300 76 372 70V93L290 97Z" class="p-oro"/>' +
      '<path d="M82 15 0 0V24L93 38Z" class="p-oro"/><path d="M97 46 20 36V60L108 68Z" class="p-oro"/><path d="M111 76 40 70V93L122 97Z" class="p-oro"/>' +
      '<path d="M180 33A26 26 0 0 0 232 33L320 17 282 96 230 99 206 137 182 99 130 96 92 17Z" class="p-claro"/></g>'
  }
  function arteAndes() {
    return '<path d="M0 300V190L50 120 80 160 120 80 160 150 200 110V300Z" class="p-sala"/>' +
      '<path d="M0 300V230L40 200 80 230 130 180 200 230V300Z" class="p-hundido"/>' +
      '<path d="M60 230c10-30 30-30 20-60 20 20 30 40 20 60M110 225c8-24 24-24 16-50 16 16 24 32 16 50" class="p-linea-oro"/>' +
      '<circle cx="40" cy="60" r="3" class="p-oro"/><circle cx="160" cy="40" r="2" class="p-oro"/><circle cx="110" cy="55" r="2.5" class="p-oro-t"/>'
  }
  function arteRobotito() {
    return '<circle cx="140" cy="80" r="40" class="p-claro"/><circle cx="128" cy="70" r="7" class="p-sala"/><circle cx="152" cy="94" r="5" class="p-sala"/>' +
      '<rect x="0" y="240" width="200" height="60" class="p-hundido"/>' +
      '<rect x="60" y="180" width="44" height="40" rx="8" class="p-sala"/><rect x="66" y="150" width="32" height="26" rx="8" class="p-claro"/>' +
      '<circle cx="76" cy="163" r="4" class="p-oro"/><circle cx="88" cy="163" r="4" class="p-oro"/>' +
      '<path d="M82 150v-10" class="p-linea-oro"/><circle cx="82" cy="138" r="4" class="p-oro"/>' +
      '<rect x="64" y="220" width="12" height="20" rx="3" class="p-claro"/><rect x="88" y="220" width="12" height="20" rx="3" class="p-claro"/>'
  }
  function arteQuipu() {
    let s = '<path d="M20 60h160" class="p-linea-oro" stroke-width="6"/>'
    for (let i = 0; i < 9; i++) {
      const x = 30 + i * 17.5
      const largo = 150 + pseudoAzar(i + 3) * 80
      s += '<path d="M' + x + ' 60v' + largo.toFixed(0) + '" class="p-linea"/>'
      for (let k = 0; k < 3; k++) {
        const y = 90 + pseudoAzar(i * 5 + k) * (largo - 50)
        s += '<circle cx="' + x + '" cy="' + y.toFixed(0) + '" r="4.5" class="' + (k === 0 ? 'p-oro' : 'p-claro') + '"/>'
      }
    }
    return s
  }
  function arteBarranco() {
    return '<circle cx="150" cy="60" r="22" class="p-claro"/>' +
      '<path d="M0 300V170h40v-30h50v40h40v-60h70v180Z" class="p-hundido"/>' +
      '<rect x="52" y="155" width="10" height="14" class="p-oro"/><rect x="150" y="140" width="10" height="14" class="p-oro"/><rect x="170" y="165" width="10" height="14" class="p-oro-t"/>' +
      '<path d="M20 250q40-20 80 0t80 0" class="p-linea"/><path d="M90 300V230h20v70" class="p-sala"/>'
  }
  function arteSelva() {
    return '<path d="M120 300C60 250 160 200 90 150S120 70 100 0" class="p-linea-oro" stroke-width="16" opacity=".55"/>' +
      '<path d="M0 120c40-10 60 20 50 60-30-10-50-30-50-60Z" class="p-sala"/><path d="M200 80c-40 0-60 30-40 70 30-10 40-40 40-70Z" class="p-sala"/>' +
      '<path d="M0 220c50 0 70 30 50 80H0Z" class="p-hundido"/><path d="M200 210c-50 10-60 50-30 90h30Z" class="p-hundido"/>' +
      '<circle cx="160" cy="40" r="14" class="p-oro"/>'
  }
  function arteCasona() {
    return '<circle cx="40" cy="50" r="16" class="p-claro" opacity=".8"/>' +
      '<path d="M30 300V160l70-50 70 50v140Z" class="p-hundido"/><path d="M20 165l80-60 80 60" class="p-linea"/>' +
      '<rect x="55" y="180" width="18" height="24" class="p-sala"/><rect x="127" y="180" width="18" height="24" class="p-oro"/>' +
      '<rect x="55" y="225" width="18" height="24" class="p-sala"/><rect x="127" y="225" width="18" height="24" class="p-sala"/>' +
      '<path d="M88 300v-46h24v46" class="p-sala"/>'
  }
})()
