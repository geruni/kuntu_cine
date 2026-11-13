-- INV-11: un apartado activo por funcion y cuenta (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('apartado') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT funcion_id, cuenta_id FROM apartado
WHERE estado = 'activo' AND canal = 'web' GROUP BY 1, 2 HAVING count(*) > 1;
\else
\warn 'INV-11 omitido: faltan tablas (apartado)'
\endif
