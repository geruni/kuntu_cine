# Pósters con IA: brief fotorrealista de cine

Pensado para Gemini; también sirve en ChatGPT o Midjourney. Los prompts van en inglés porque los modelos responden mejor así. La versión en dibujo (serigrafía) está en `prompts-ia-ilustracion.md`.

## Cómo usarlo en Gemini

1. **Abre un chat nuevo** y pega primero el **BRIEF MAESTRO**, solo. Espera a que responda "Ready".
2. Pega el prompt de **una** película. Si sale horizontal, responde: *"Regenerate as a vertical 2:3 portrait poster, do not crop the subject."*
3. Cuando una te guste, pide las demás **en el mismo chat** y agrega: *"Same photographic style, color grade, film grain and layout as the previous poster."*
4. Corrige de a una cosa por vez.
5. Descárgala, nómbrala `<alias>.png` y avísame. Yo hago el recorte final, la compresión y la colocación.

**Por qué las personas van lejos, de espaldas o en silueta:** la IA falla sobre todo en caras y manos de cerca. Además, una cara realista puede parecerse a alguien real. Los afiches de cine resuelven eso con escala y luz, y aquí se hace igual.

---

## BRIEF MAESTRO (pegar primero, una sola vez)

```
You are the senior key-art director and director of photography for a boutique cinema chain in Peru called Kuntur. I will ask you for a series of 8 theatrical movie posters. Every poster must follow ALL of these rules:

FORMAT
- Vertical portrait theatrical one-sheet, aspect ratio exactly 2:3 (for example 1024x1536). Never landscape, never square.
- Full-bleed image. No border, no frame, no mockup, no wall, no hands holding it.

PHOTOGRAPHIC LOOK (the most important part)
- Photorealistic cinematic still, as if shot on a large-format digital cinema camera with anamorphic prime lenses. Real locations, real materials, real atmosphere.
- Shallow but controlled depth of field; the main subject is tack sharp.
- Subtle 35mm film grain (like Kodak Vision3 500T), gentle halation around bright lights, natural lens falloff at the corners.
- Practical, motivated lighting: every light in the frame has a real source (sun, fire, lamp, moon). One dominant key light, high contrast, deep but clean blacks.
- It must not look like CGI, a video game, a 3D render or an over-processed HDR photo. No plastic skin, no oversharpening.

COLOR GRADING
- Professional film grade with a limited palette (I will give the hex colors for each poster). Keep colors clean and saturated where the light is; no muddy brown or gray haze over the whole image.
- Value structure: about 60% dark, 30% mid tones, 10% bright. The brightest area sits right behind or around the main subject.
- Warm-versus-cool contrast: warm key light, slightly cool shadows (or the reverse when I say so).
- The accent color appears only at the light source, as a rim light on the subject, and in a few small details.

DEPTH (4 planes, always)
1. Background: sky or distant atmosphere, low contrast.
2. Far plane: landscape or architecture softened by aerial perspective.
3. Middle plane: the main subject, the strongest contrast and the key light.
4. Foreground: dark, out-of-focus or near-silhouette elements framing the shot and merging into the dark title area.

PEOPLE
- People appear small in the frame, from behind, in profile against the light, or in silhouette. Never a face in close-up, never a recognizable celebrity or real person, never visible detailed hands.

LAYOUT GRID
- Top 8%: calm and simple, no important detail.
- Bottom 30%: calm, nearly black area fading smoothly upward into the image, reserved for the title I will add later. No subject there.
- Main subject between 15% and 65% of the height.

FORBIDDEN (the image must contain none of these)
- No text, letters, numbers, title, credits, logos, signatures or watermarks.
- No illustration, painting, cartoon or drawing look.
- No fake lens flares across the whole image, no excessive smoke hiding the subject.

Reply only "Ready" and wait for the first poster.
```

---

## Prompts por película

### `andes`: Los Andes en llamas
```
Poster 1 — "Los Andes en llamas" (action / drama).
SHOT: night, wide shot from a low angle. A huge Andean peak dominates the center of the frame; a wildfire line climbs its slope and crowns the ridge, so the summit glows like a torch against the night sky.
SUBJECT: a single mountain guide with a large backpack and a trekking pole, seen from behind, standing on a rocky ridge at about 60% of the poster height, slightly left of center. He is small (about 5% of the poster height), rim-lit in orange by the fire.
LIGHT: the fire is the only key light; cold moonlight fills the shadows. Glowing embers drift diagonally through the frame, some out of focus in the foreground.
DEPTH: night sky with stars barely visible through smoke → distant snowy peaks catching orange reflections → burning mountain and the guide → dark out-of-focus rocks in the foreground.
GRADE: charcoal #17161C blacks, deep crimson #5A1A14 smoke, ember orange #FF7A1F fire, gold #E2A230 highlights, cool blue-gray shadows.
LENS: 40mm anamorphic, f/4.
MOOD: epic, urgent, tense.
```

### `kuntur`: El vuelo del Kuntur
```
Poster 2 — "El vuelo del Kuntur" (adventure, family).
SHOT: sunrise over the Colca Canyon in Peru. Low angle from the canyon edge looking up.
SUBJECT: a young Andean condor in flight with its wings fully spread, centered at about 30% of the poster height, backlit by the rising sun so its feather tips glow gold. Its wingspan covers about 70% of the poster width.
LIGHT: golden-hour backlight, warm and soft; light mist in the canyon.
DEPTH: pale gold and peach sky → distant canyon walls with ancient agricultural terraces in soft haze → the condor, sharp → dark canyon rocks and ichu grass in the foreground, out of focus.
GRADE: warm gold #E2A230, soft peach #F4C27A, terracotta #B8644A, dawn blue #2D3F6B in the upper sky, charcoal #17161C shadows.
LENS: 85mm, f/2.8, fast shutter, the bird frozen mid-air.
MOOD: hopeful, uplifting, majestic, family-friendly.
```

### `noche`: Noche en Barranco
```
Poster 3 — "Noche en Barranco" (mystery / thriller).
SHOT: night after rain in the Barranco district of Lima. A low camera angle just above a black rain puddle. The wooden Bridge of Sighs and colonial houses with balconies are in the upper half; their reflection fills the puddle in the lower half.
SUBJECT: in the reflection only, a lone figure in a long coat stands in the middle of the bridge — the real bridge above is empty. The figure is small, in silhouette.
DETAILS: two old iron street lamps with warm light, wet cobblestones, an old acoustic criollo guitar lying at the edge of the puddle, slightly out of focus.
LIGHT: warm sodium lamps against a cold indigo night, light fog at bridge level.
DEPTH: night sky with a thin crescent moon → bridge and houses → puddle edge and reflection → dark wet stones in the foreground.
GRADE: indigo #141B40, deep navy #070A1C, amber #FFCF6E lamps, cool moon white #E8ECFF, charcoal #17161C.
LENS: 35mm anamorphic, f/2.
MOOD: elegant, silent, something is wrong.
```

### `quipu`: El último quipu
```
Poster 4 — "El último quipu" (adventure / history).
SHOT: late afternoon in the high Andes. In the foreground, out of focus and hanging from the top of the frame, the colored knotted cords of an ancient Inca quipu, made of real dyed alpaca wool, frame the scene like a curtain.
SUBJECT: through the cords, in sharp focus, two children (an older sister and a younger brother holding hands) seen from behind, walking along a narrow Inca stone trail toward a glowing sun setting between mountains. They are small, at about 60% of the poster height.
LIGHT: low golden sun as backlight, long shadows, dust in the air catching the light.
DEPTH: warm sky → layered mountain ridges in aerial perspective → the children on the trail → out-of-focus quipu cords in the foreground.
GRADE: ochre gold #E9B44C, terracotta red #C8553D, Andean turquoise #4F8A8B (only in some cords), bone white #F6F3EC, charcoal #17161C.
LENS: 50mm, f/2, focus on the children.
MOOD: wonder, memory, a quiet epic journey.
```

### `selva`: Selva adentro
```
Poster 5 — "Selva adentro" (drama).
SHOT: early morning aerial drone view straight down at the Ucayali river winding through the Peruvian Amazon rainforest. The river forms a strong S-curve from the bottom to the top of the frame.
SUBJECT: a single narrow wooden canoe with one woman paddling upstream, very small (about 3% of the poster), at about 45% of the height. A long V-shaped wake trails behind the canoe.
LIGHT: low morning sun reflecting gold on the water; pockets of mist on the canopy.
DEPTH: since it is aerial, build depth with mist layers over the canopy, sharp detail around the river, and darker canopy at the edges of the frame as a natural vignette.
GRADE: deep jungle green #0D2A1F, leaf green #3F7A52, pale mist green #CFE2A8, golden water #E2A230, charcoal #17161C.
LENS: 24mm aerial, f/5.6.
MOOD: solitary, determined, lush, contemplative.
```

### `robotito`: Robotito y la luna
```
Poster 6 — "Robotito y la luna" (family).
SHOT: night on a rooftop in Huancayo, Peru. A huge full moon rises behind, filling a large part of the sky (telephoto compression).
SUBJECT: a small handmade robot, real and tangible, built from tin, cardboard and spare parts, about 40 cm tall, standing on top of a wobbly tower of stacked cardboard boxes, reaching one arm toward the moon. It is seen in silhouette against the moon, centered, at about 40% of the poster height. Its two round eyes glow soft teal.
LIGHT: the moon as backlight; warm window lights from houses in the valley below.
DEPTH: starry violet sky → the giant moon → the box tower and the robot in silhouette → rooftop edge and TV antenna in the foreground, out of focus.
GRADE: night violet #3B2F8A, deep indigo #140F3A, moon cream #FFF3CF, teal #8FE3E0 only in the robot's eyes, a touch of gold #E2A230 in the window lights.
LENS: 300mm telephoto, f/4, to make the moon enormous.
MOOD: tender, dreamy, a little funny, hopeful.
```

### `casona`: La casona
```
Poster 7 — "La casona" (horror).
SHOT: night, perfectly frontal and symmetrical view of an old colonial mansion in the historic center of Lima, with a large carved dark-wood box balcony (balcón de cajón) on the upper floor.
SUBJECT: every lattice window of the balcony is dark except one, which glows orange from inside; behind its lattice, a thin human silhouette stands still, watching the street. The main door below is slightly open, pitch black inside.
LIGHT: almost everything is cold and dark; the only warm light is that one window. Pale moonlight on the facade. Low fog in the empty street.
DEPTH: cloudy night sky → the facade and balcony → the half-open door → fog and wet pavement in the foreground.
GRADE: charcoal #17161C, grave green-gray #2B3532, fog gray #56635E, pale moon #C9CFC4, orange #FF9F55 only in the lit window. Slightly desaturated overall.
LENS: 35mm, f/5.6, perfectly level, no distortion.
MOOD: unsettling, silent, classic horror.
```

### `titicaca`: Guardianes del Titicaca
```
Poster 8 — "Guardianes del Titicaca" (action / fantasy).
SHOT: sunset on Lake Titicaca, camera at water level on perfectly still water.
SUBJECT: a colossal ancient stone monolith head in Tiwanaku style, weathered and covered in lichen, rises from the lake in the center, from 60% up to 15% of the poster height. Its rectangular carved eyes glow turquoise from within. The setting sun sits directly behind its head, forming a halo. Two smaller monoliths partially submerged on the far left and right.
DETAILS: a small traditional totora reed boat with a sail in front of the monolith, at about 62% height, with one figure standing, in silhouette.
LIGHT: strong golden backlight from the sun; the turquoise glow of the eyes reflects on the water.
DEPTH: sunset sky → distant mountains on the shore → the monoliths → the reed boat → dark water ripples in the foreground.
GRADE: deep lake teal #1D4A5C, night blue #0B1A2E, turquoise #5FD0C9 only in the eyes and their reflection, sunset gold #E2A230, charcoal #17161C.
LENS: 35mm anamorphic, f/4.
MOOD: mythic, powerful, protective.
```

---

## Licencias

- Revisa los términos de Gemini para imágenes generadas y anota en la solicitud de integración la herramienta y la fecha.
- No pidas actores, celebridades, el estilo de un fotógrafo o estudio con nombre, ni escenas de otras películas.
