"""Resolución de láminas de sistema diédrico.

Convención (PEvAU Andalucía):
    A(x, y, z) = (abscisa, alejamiento, cota), en mm.
    x  se mide sobre la línea de tierra (LT), hacia la derecha.
    y  alejamiento: distancia al plano vertical (PV), positivo hacia el observador.
    z  cota: distancia al plano horizontal (PH), positiva hacia arriba.
    Proyección horizontal: a   (por debajo de la LT si y > 0).
    Proyección vertical:   a'  (por encima de la LT si z > 0).
"""

__version__ = "0.1.0"
