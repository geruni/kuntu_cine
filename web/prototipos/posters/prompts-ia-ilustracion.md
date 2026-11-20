# Pósters con IA: brief de dirección de arte

Pensado para Gemini. También sirve en ChatGPT, Ideogram o Midjourney. Los prompts van en inglés porque los modelos responden mejor así.

## Cómo usarlo en Gemini (importante)

1. **Abre un chat nuevo** y pega primero el **BRIEF MAESTRO**, solo. Gemini va a responder con texto: está bien.
2. Pega el prompt de **una** película. Si sale horizontal, responde: *"Regenerate as a vertical 2:3 portrait poster, do not crop the subject."*
3. Cuando una te guste, pide las demás **en el mismo chat** y agrega: *"Same visual style, palette logic, texture and layout as the previous poster."* Así salen como una serie.
4. Corrige de a una cosa por vez ("make the flame shape bigger", "remove the text in the corner"). Si pides muchas a la vez, la imagen empeora.
5. Descárgala, nómbrala `<alias>.png` y avísame. Yo hago el recorte final, la compresión y la colocación.

---

## BRIEF MAESTRO (pegar primero, una sola vez)

```
You are the senior art director of a boutique cinema chain in Peru called Kuntur. I will ask you for a series of 8 movie posters. Every poster in the series must follow ALL of these rules:

FORMAT
- Vertical portrait poster, aspect ratio exactly 2:3 (for example 1024x1536). Never landscape, never square.
- Full-bleed artwork. No border, no frame, no mockup, no wall, no hands holding it.

ART DIRECTION (the most important part)
- Style: premium limited-edition screen-printed movie poster. Bold flat silhouettes and layered shapes, with only subtle soft gradients inside each layer. Think graphic design, not concept art.
- One single strong visual idea per poster (I will give it to you). Everything else is simplified or removed.
- Limited palette of 4 to 5 inks per poster (I will give the hex colors). Do not introduce other hues.
- Texture: fine paper grain and a very subtle halftone dot pattern in the gradients, like a real silkscreen print. Slight ink misregistration on edges is welcome.
- Lighting: one dominant light source, high contrast, deep clean shadows. No muddy brown haze, no generic smoke everywhere.
- Strong scale contrast: tiny human figures against huge shapes.
- Clean, deliberate composition with lots of negative space. It must read clearly as a thumbnail 120 px wide.

LAYOUT GRID
- Top 8% of the canvas: calm and simple (sky or flat color), no important detail.
- Bottom 30% of the canvas: a calm, nearly solid dark area that fades smoothly upward into the image. It is reserved for the title, which I will add later. Do not put the main subject there.
- Main subject sits between 15% and 65% of the height.

FORBIDDEN (the image must contain none of these)
- No text, no letters, no numbers, no title, no credits, no logos, no signatures, no watermarks.
- No photorealism, no 3D render look, no glossy CGI, no generic "AI digital painting" look.
- No lens flares, no extra people unless I ask for them, no faces in close-up.

Reply only "Ready" and wait for the first poster.
```

---

## Prompts por película

Pega uno por vez, después del brief maestro.

### `andes`: Los Andes en llamas
```
Poster 1 — "Los Andes en llamas" (action / drama).
BIG IDEA: the silhouette of an Andean mountain peak IS a giant flame. The ridge line rises and curls at the summit exactly like the tip of a fire tongue, burning from inside.
COMPOSITION: low camera angle, the mountain-flame fills the center of the frame from 15% to 65% height, perfectly vertical and symmetrical-ish. At its base, on a dark foreground ridge, a single tiny mountain guide with a backpack and a walking pole, seen in pure black silhouette, only 4% of the poster height, standing slightly left of center. Small glowing embers rise in a diagonal from bottom-left to top-right.
PALETTE (only these inks): charcoal #17161C, deep crimson #5A1A14, ember orange #FF7A1F, Kuntur gold #E2A230, bone white #F6F3EC (only for the hottest core of the flame).
LIGHT: the flame-mountain is the only light source; rim light in gold on the guide's outline.
MOOD: epic, urgent, tense, beautiful.
```

### `kuntur`: El vuelo del Kuntur
```
Poster 2 — "El vuelo del Kuntur" (family animation / adventure).
BIG IDEA: a young Andean condor seen from directly below, wings fully spread, perfectly symmetrical, flying in front of a huge rising sun. Each wing's primary feathers are drawn as three long, bold horizontal stripes, like a graphic emblem.
COMPOSITION: the condor centered at 30% height, wingspan covering 85% of the poster width. The sun disc behind it creates a glowing halo. Below, the Colca Canyon terraces drawn as concentric curved bands that lead the eye up to the bird. A small river glints at the bottom of the canyon.
PALETTE: charcoal #17161C (condor body), Kuntur gold #E2A230 (wing stripes and sun), soft peach #F4C27A, terracotta #B8644A, dawn blue #2D3F6B (top of the sky).
LIGHT: warm sunrise backlight, soft and hopeful.
MOOD: joyful, uplifting, family-friendly, sense of first flight.
```

### `noche`: Noche en Barranco
```
Poster 3 — "Noche en Barranco" (mystery / thriller).
BIG IDEA: a mirror split. The upper half shows the wooden Bridge of Sighs in Barranco, Lima, at night, with two old street lamps and a crescent moon. The lower half is its reflection in a black rain puddle — but the reflection shows one extra element: a lone figure standing on the bridge that does NOT appear in the upper half.
COMPOSITION: horizon line (puddle edge) at 50% height, strict symmetry. Colonial balconies frame the left and right edges. A forgotten criollo guitar lies at the edge of the puddle, small.
PALETTE: midnight indigo #141B40, deep navy #070A1C, sodium-lamp amber #FFCF6E, cool moon white #E8ECFF, charcoal #17161C.
LIGHT: two warm lamp pools against cold blue night, light fog only at bridge level.
MOOD: elegant, quiet, something is wrong.
```

### `quipu`: El último quipu
```
Poster 4 — "El último quipu" (adventure / history).
BIG IDEA: a giant ancient Inca quipu hangs from the top of the poster like a curtain; its colored knotted cords fall down and gradually turn into mountain trails and rivers in the landscape below. Two children walk along one of those cord-trails.
COMPOSITION: the main cord runs horizontally along the top at 10% height, the hanging cords occupy 10% to 60%. The children are two tiny black silhouettes (an older sister and a younger brother holding hands) at 62% height, walking toward a glowing Inti sun on the horizon.
PALETTE: charcoal #17161C, ochre gold #E9B44C, terracotta red #C8553D, Andean turquoise #4F8A8B, bone white #F6F3EC.
LIGHT: golden backlight from the sun behind the mountains.
MOOD: wonder, memory, quiet epic journey.
```

### `selva`: Selva adentro
```
Poster 5 — "Selva adentro" (drama).
BIG IDEA: a top-down aerial view of the Ucayali river winding through dense Amazon rainforest; the river's curves form an elegant S-shaped path that leads the eye from bottom to top. A single tiny wooden canoe with one paddler travels upstream on it.
COMPOSITION: river enters at bottom center and exits at top right; the canoe at 45% height, very small (3% of the poster). The forest canopy is rendered as rhythmic layered leaf shapes, like a pattern, darker at the edges of the poster to create a natural vignette.
PALETTE: deep jungle green #0D2A1F, leaf green #3F7A52, pale mist green #CFE2A8, river gold #E2A230, charcoal #17161C.
LIGHT: early morning sun reflecting gold on the river surface; soft mist in pockets of the canopy.
MOOD: solitary, determined, lush, contemplative.
```

### `robotito`: Robotito y la luna
```
Poster 6 — "Robotito y la luna" (family animation).
BIG IDEA: a tiny, cute, boxy robot stands on top of a wobbly tower of stacked cardboard boxes on a hill, stretching one arm toward an enormous full moon that fills most of the sky.
COMPOSITION: the moon is a huge perfect circle centered at 35% height, diameter 75% of the poster width. The box tower and the robot are a dark silhouette against the moon, centered, the robot's head exactly in front of the lower part of the moon. Rolling hills of the Mantaro valley at the bottom with a few tiny warm house windows.
PALETTE: night violet #3B2F8A, deep indigo #140F3A, moon cream #FFF3CF, robot teal #8FE3E0 (only the robot's eyes and chest light), Kuntur gold #E2A230 (the antenna tip).
LIGHT: the moon backlights everything; the robot's eyes glow teal.
MOOD: tender, dreamy, funny, hopeful.
```

### `casona`: La casona
```
Poster 7 — "La casona" (horror).
BIG IDEA: the perfectly frontal facade of an old colonial mansion in downtown Lima with a carved wooden box balcony (balcón de cajón). Its wooden lattice is dark, except one single lattice window that glows orange, with a thin human silhouette standing inside, watching us.
COMPOSITION: strict frontal symmetry, the balcony centered at 40% height and covering 70% of the width. The front door below is slightly open, pure black. Fog fills the street at the bottom and blends into the title area.
PALETTE: charcoal #17161C, grave green-gray #2B3532, fog gray #56635E, bone white #C9CFC4 (pale moon), sodium orange #FF9F55 (only the lit window).
LIGHT: almost everything is dark and cold; the only warm light is that one window.
MOOD: unsettling, silent, minimal, classic horror.
```

### `titicaca`: Guardianes del Titicaca
```
Poster 8 — "Guardianes del Titicaca" (action / fantasy).
BIG IDEA: a colossal Tiwanaku-style stone monolith head rises from the still surface of Lake Titicaca at sunset, its rectangular eyes glowing turquoise. In front of it, a tiny totora reed boat with a sail.
COMPOSITION: camera at water level. The monolith centered, rising from 60% up to 15% height, with the setting sun directly behind its head forming a halo. Two smaller monoliths partially submerged on the far left and right. The boat at 62% height, small, with one figure standing. Long horizontal reflections on the water.
PALETTE: deep lake teal #1D4A5C, night blue #0B1A2E, glowing turquoise #5FD0C9 (eyes only), sunset gold #E2A230, charcoal #17161C.
LIGHT: strong golden backlight, turquoise glow from the eyes reflecting on the water.
MOOD: mythic, powerful, protective.
```

---

## Licencias

- Revisa los términos de Gemini para imágenes generadas y anota en la solicitud de integración la herramienta y la fecha.
- No pidas el estilo de un artista ni de un estudio con nombre, ni personajes de otras películas.
