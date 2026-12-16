"""Lectura de láminas a partir de una foto.

Reparto del trabajo:
  - OpenCV mide: endereza la hoja (A4), localiza la LT y ajusta las rectas y
    puntos a los trazos reales del papel.
  - El modelo de visión (Claude, opcional) interpreta: lee el enunciado,
    identifica cada elemento (a, a', traza P...) y da su posición aproximada
    en mm sobre una cuadrícula que se le superpone a la imagen.
  - El usuario confirma o corrige en la aplicación antes de resolver.
"""

PX_POR_MM = 5.0
A4_MM = (210.0, 297.0)  # ancho, alto (vertical)
