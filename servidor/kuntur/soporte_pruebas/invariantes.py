"""INV-01 a INV-18 (E05 §4, consultas de V03 §5.1). Cada consulta debe devolver cero filas.

Una consulta cuyas tablas aun no existen (su tarea no llego) se omite: no hay nada que violar.
INV-17 (cadena de auditoria) no es una consulta: usa ``auditoria.verificar_cadena``.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Invariante:
    id: str
    tablas: tuple[str, ...]
    sql: str


INVARIANTES: tuple[Invariante, ...] = (
    Invariante(
        "INV-01",
        ("entrada",),
        """SELECT funcion_id, asiento_id, count(*) FROM entrada
        WHERE estado IN ('vigente','en_reventa','usada') GROUP BY 1, 2 HAVING count(*) > 1""",
    ),
    Invariante(
        "INV-02",
        ("asiento_funcion", "entrada", "funcion"),
        """SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
        LEFT JOIN entrada e ON e.id = af.entrada_id
        WHERE af.estado = 'vendido'
          AND (e.id IS NULL OR e.estado NOT IN ('vigente','en_reventa','usada')
               OR e.funcion_id <> af.funcion_id OR e.asiento_id <> af.asiento_id)
        UNION ALL
        SELECT e.funcion_id, e.asiento_id FROM entrada e
        JOIN funcion f ON f.id = e.funcion_id
        JOIN asiento_funcion af ON af.funcion_id = e.funcion_id AND af.asiento_id = e.asiento_id
        WHERE e.estado IN ('vigente','en_reventa') AND f.estado <> 'cancelada'
          AND (af.estado <> 'vendido' OR af.entrada_id <> e.id)""",
    ),
    Invariante(
        "INV-03",
        ("asiento_funcion", "apartado"),
        """SELECT af.funcion_id, af.asiento_id FROM asiento_funcion af
        LEFT JOIN apartado a ON a.id = af.apartado_id
        WHERE af.estado = 'apartado'
          AND (a.id IS NULL OR a.estado <> 'activo' OR a.funcion_id <> af.funcion_id)
        UNION ALL
        SELECT a.funcion_id, NULL FROM apartado a
        WHERE a.estado = 'activo'
          AND NOT EXISTS (SELECT 1 FROM asiento_funcion af WHERE af.apartado_id = a.id)""",
    ),
    Invariante(
        "INV-04",
        ("intento_pago",),
        """SELECT compra_id FROM intento_pago WHERE estado = 'aprobado'
        GROUP BY 1 HAVING count(*) > 1""",
    ),
    Invariante(
        "INV-05",
        ("intento_pago", "compra"),
        """SELECT i.id FROM intento_pago i JOIN compra c ON c.id = i.compra_id
        WHERE i.estado = 'aprobado'
          AND i.resuelto_en < CAST(:ahora AS timestamptz) - interval '5 minutes'
          AND c.estado NOT IN ('completada','reembolsando','reembolsada')""",
    ),
    Invariante(
        "INV-06",
        ("compra", "compra_item", "entrada"),
        """SELECT c.id FROM compra c
        WHERE c.estado = 'completada' AND c.origen = 'venta'
          AND ((SELECT count(*) FROM compra_item ci WHERE ci.compra_id = c.id)
                 <> (SELECT count(*) FROM entrada e
                     WHERE e.compra_id = c.id AND e.entrada_origen_id IS NULL)
            OR c.total_centimos <> (SELECT sum(ci.precio_centimos) FROM compra_item ci
                                    WHERE ci.compra_id = c.id))""",
    ),
    Invariante(
        "INV-07",
        ("intento_pago", "reembolso"),
        """SELECT i.id FROM intento_pago i JOIN reembolso r ON r.intento_pago_id = i.id
        GROUP BY i.id, i.monto_centimos HAVING sum(r.monto_centimos) > i.monto_centimos""",
    ),
    Invariante(
        "INV-08",
        ("compra", "reembolso", "entrada"),
        """SELECT c.id FROM compra c
        WHERE c.estado = 'reembolsada'
          AND (NOT EXISTS (SELECT 1 FROM reembolso r
                           WHERE r.compra_id = c.id AND r.estado = 'completado')
            OR EXISTS (SELECT 1 FROM entrada e
                       WHERE e.compra_id = c.id AND e.estado IN ('vigente','en_reventa')))""",
    ),
    Invariante(
        "INV-09",
        ("compra", "reembolso"),
        """SELECT c.id, c.estado FROM compra c
        WHERE c.estado IN ('iniciada','cobrada','reembolsando')
          AND COALESCE(c.cobrada_en, c.creado_en)
              < CAST(:ahora AS timestamptz) - interval '15 minutes'
          AND NOT EXISTS (SELECT 1 FROM reembolso r WHERE r.compra_id = c.id
                          AND r.estado IN ('pendiente_en_taquilla','requiere_revision'))""",
    ),
    Invariante(
        "INV-10",
        ("compra_item",),
        """SELECT id FROM compra_item
        WHERE precio_centimos <= 0 OR precio_centimos % 50 <> 0""",
    ),
    Invariante(
        "INV-11",
        ("apartado",),
        """SELECT funcion_id, cuenta_id FROM apartado
        WHERE estado = 'activo' AND canal = 'web' GROUP BY 1, 2 HAVING count(*) > 1""",
    ),
    Invariante(
        "INV-12",
        ("funcion",),
        """SELECT a.id, b.id FROM funcion a JOIN funcion b
          ON a.sala_id = b.sala_id AND a.id < b.id
         AND tstzrange(a.inicia_en, a.ocupa_sala_hasta)
             && tstzrange(b.inicia_en, b.ocupa_sala_hasta)
        WHERE a.estado <> 'cancelada' AND b.estado <> 'cancelada'""",
    ),
    Invariante(
        "INV-13",
        ("oferta_reventa", "entrada"),
        """SELECT o.id FROM oferta_reventa o JOIN entrada e ON e.id = o.entrada_id
        WHERE o.estado = 'publicada' AND e.estado <> 'en_reventa'
        UNION ALL
        SELECT e.id FROM entrada e
        WHERE e.estado = 'en_reventa'
          AND NOT EXISTS (SELECT 1 FROM oferta_reventa o
                          WHERE o.entrada_id = e.id AND o.estado = 'publicada')""",
    ),
    Invariante(
        "INV-14",
        ("cortesia_asiento", "cortesia", "funcion", "parametro"),
        """SELECT ca.funcion_id FROM cortesia_asiento ca
        JOIN cortesia c ON c.id = ca.cortesia_id JOIN funcion f ON f.id = ca.funcion_id
        WHERE c.estado IN ('emitida','pendiente_aprobacion')
        GROUP BY ca.funcion_id, f.capacidad
        HAVING count(*) > floor(f.capacidad *
               (SELECT (valor #>> '{}')::numeric FROM parametro
                WHERE clave = 'cortesia_cupo_pct') / 100)""",
    ),
    Invariante(
        "INV-15",
        ("solicitud_aprobacion",),
        """SELECT id FROM solicitud_aprobacion
        WHERE estado = 'aprobada' AND (aprobador_id IS NULL OR aprobador_id = solicitante_id)""",
    ),
    Invariante(
        "INV-16",
        ("aforo_funcion",),
        """SELECT funcion_id FROM aforo_funcion
        WHERE dentro < 0 OR dentro <> GREATEST(ingresos + reingresos - salidas, 0)""",
    ),
    Invariante(
        "INV-18",
        ("entrada", "validacion"),
        """SELECT e.id FROM entrada e
        WHERE e.estado = 'usada'
          AND NOT EXISTS (SELECT 1 FROM validacion v WHERE v.entrada_id = e.id
                          AND v.tipo = 'ingreso' AND v.resultado = 'aceptada')""",
    ),
)
