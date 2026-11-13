-- INV-07: los reembolsos de un intento no superan su monto (V03 §5.1, E05 §4). Debe devolver cero filas.
-- Si aun no existen sus tablas (la tarea que las crea no llego), se omite con un aviso.
SELECT (to_regclass('intento_pago') IS NOT NULL AND to_regclass('reembolso') IS NOT NULL) AS hay_tablas \gset
\if :hay_tablas
SELECT i.id FROM intento_pago i JOIN reembolso r ON r.intento_pago_id = i.id
GROUP BY i.id, i.monto_centimos HAVING sum(r.monto_centimos) > i.monto_centimos;
\else
\warn 'INV-07 omitido: faltan tablas (intento_pago, reembolso)'
\endif
