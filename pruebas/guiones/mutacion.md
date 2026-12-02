# Mutación de precios (T-058): CA-RNF-MAN-03-1 (V01 §7)

La verificadora **no** ejecuta `mutmut` sobre el código. Lo corre la implementadora
(`make probar-mutacion`) y deja en `docs/evidencias/mutacion/` un informe que diga:

- que se mutó `precios/dominio.py`;
- el puntaje ("Puntaje: NN %") o los conteos ("Muertos: N", "Sobrevivientes: M");
- cada mutante sobreviviente con su justificación (o la prueba nueva que lo mata).

`aceptacion/test_fase8_documentos.py::test_CA_RNF_MAN_03_1…` lee ese informe: puntaje ≥ 80 %.
