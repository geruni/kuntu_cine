"""Modelos de entrada de ``/admin/pronosticos`` (E07 §14)."""

from datetime import date

from kuntur.plataforma.esquemas import EsquemaEntrada


class PedidoCorrida(EsquemaEntrada):
    """``POST /admin/pronosticos/corridas {semana_inicio}``: el jueves de la semana de cine."""

    semana_inicio: date
