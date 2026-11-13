-- INV-02: asiento vendido <=> entrada viva de ese mismo asiento y funcion (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('asiento_funcion') IS NOT NULL AND to_regclass('entrada') IS NOT NULL AND to_regclass('funcion') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
LEFT JOIN entrada e ON e.id = af.entrada_id
WHERE af.estado = 'vendido'
  AND (e.id IS NULL OR e.estado NOT IN ('vigente','en_reventa','usada')
       OR e.funcion_id <> af.funcion_id OR e.asiento_id <> af.asiento_id)
UNION ALL
SELECT e.funcion_id, e.asiento_id FROM entrada e
JOIN funcion f ON f.id = e.funcion_id
JOIN asiento_funcion af ON af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id
WHERE e.estado IN ('vigente','en_reventa') AND f.estado <> 'cancelada'
  AND (af.estado <> 'vendido' OR af.entrada_id <> e.id);
\else
\warn 'INV-02 omitido: faltan tablas (asiento_funcion, entrada, funcion)'
\endif
