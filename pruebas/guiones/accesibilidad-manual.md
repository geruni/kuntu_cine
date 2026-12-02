# Accesibilidad manual (T-057): parte manual de E12 §5 y V01 §9

Lo automático está en `e2e/pruebas/fase8-accesibilidad.spec.ts` (`axe-core`) y en
`fase3-compra.spec.ts` (compra solo con teclado). Falta, a mano:

1. **Teclado**: hacer la compra completa sin ratón en un navegador de escritorio (Tab, flechas en
   el mapa, Espacio/Enter, Inicio/Fin). Anotar dónde se pierde el foco o no se ve (2 px).
2. **Lector de pantalla**: TalkBack (Android) o VoiceOver (iPhone), y NVDA u Orca en escritorio.
   Recorrer los 5 pasos y la fila; comprobar que cada asiento dice "Fila F, asiento 12, libre,
   S/ 22.00", que se anuncia el aviso de los 60 s y los errores (`role=alert`).
3. **Zoom al 200 %** y ancho de 320 px: sin desplazamiento horizontal fuera del mapa.

Evidencia: `docs/evidencias/accesibilidad/recorrido.md` con dispositivo, lector, fecha, cada
pantalla y lo encontrado (la prueba busca "teclado" y el nombre del lector).
