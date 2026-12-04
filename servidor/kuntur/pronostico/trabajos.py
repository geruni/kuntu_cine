"""``pronostico_semanal`` (E02 §9: lunes 03:00; E09 §15.3)."""

from typing import Any

import structlog

from kuntur.pronostico import dominio, servicio

_registro = structlog.get_logger("kuntur.pronostico")

# La API no entrena: espera al worker. Menos que los 60 s del cliente de las pruebas; un
# entrenamiento sin memoria tarda unos 12 s.
ESPERA_SEG = 50.0


async def pronostico_semanal(ctx: Any) -> None:
    """Pronostica la semana de cine siguiente a la de ``ahora``. Si la corrida falla o no supera la
    linea base, se guarda igual (E09 §15.3 paso 4) y el trabajo cuenta como hecho.

    Sin historial no hay nada que aprender y no se crea corrida: es el estado de los escenarios
    ``vacio`` y ``carga``, y el de la base a medio reiniciar (el reinicio vacia
    ``ejecucion_trabajo`` y el ``worker`` revisa este trabajo enseguida; el escenario ``base`` trae
    su propia corrida y marca la semana como cubierta, ver ``soporte_pruebas``)."""
    if not servicio.puede_entrenar():
        # `demo` (T-055, duda 343): la imagen ligera no lleva pandas ni scikit-learn y no se entrena
        # en la nube gratuita; el pronostico queda "no disponible en demo" (desviacion de E11 §3).
        _registro.info("pronostico_semanal_sin_extra")
        return
    if not await servicio.hay_historial(ctx.bd):
        _registro.info("pronostico_semanal_sin_historial")
        return
    semana = dominio.semana_siguiente(ctx.reloj.ahora())
    await servicio.ejecutar_corrida(ctx.bd, ctx.reloj, semana, ESPERA_SEG)


async def atender_corridas(ctx: Any) -> None:
    """Las corridas que dejo la API (duda 333). Solo donde esta el extra ``pronostico``."""
    if servicio.puede_entrenar():
        await servicio.procesar_pendientes(ctx.bd, ctx.reloj)
