-- INV-14: cortesias dentro del cupo de cada funcion (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('cortesia_asiento') IS NOT NULL AND to_regclass('cortesia') IS NOT NULL AND to_regclass('funcion') IS NOT NULL AND to_regclass('parametro') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT ca.funcion_id FROM cortesia_asiento ca
JOIN cortesia c ON c.id = ca.cortesia_id JOIN funcion f ON f.id = ca.funcion_id
WHERE c.estado IN ('emitida','pendiente_aprobacion')
GROUP BY ca.funcion_id, f.capacidad
HAVING count(*) > floor(f.capacidad *
       (SELECT (valor #>> '{}')::numeric FROM parametro WHERE clave = 'cortesia_cupo_pct') / 100);
\else
\warn 'INV-14 omitido: faltan tablas (cortesia_asiento, cortesia, funcion, parametro)'
\endif
