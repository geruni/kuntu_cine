"""Generador de carga de Kuntur Cines (V01 §4.1, ADR-17).

Cada usuario simulado es una corrutina con su sesion, su turno, su pase y su
conexion SSE. Varios procesos reparten los usuarios; cada proceso escribe sus
mediciones en bruto (CSV) y `analisis.py` las resume.
"""
