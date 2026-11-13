-- INV-01: a lo sumo una entrada viva por asiento y funcion (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('entrada') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT funcion_id, asiento_id, count(*) FROM entrada
WHERE estado IN ('vigente','en_reventa','usada') GROUP BY 1, 2 HAVING count(*) > 1;
\else
\warn 'INV-01 omitido: faltan tablas (entrada)'
\endif
