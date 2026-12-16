"""Esfera: dada por centro y radio, o tangente a un plano, y su sección plana.

- Esfera tangente a un plano con centro O: el radio es la distancia de O al
  plano y el punto de tangencia T es el pie de la perpendicular por O.
- Sección por un plano: una circunferencia de centro C (pie de la
  perpendicular desde O al plano) y radio ρ = √(r² − d²), con d = OC. Sus
  proyecciones son elipses; se muestrea (como las secciones de los sólidos de
  revolución) con los puntos llevados exactamente al plano.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import sympy as sp

from ..entidades import Plano, Punto
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_cero
from .figuras import Poligono
from .revolucion import _en_plano, _punto

MUESTRAS = 120  # puntos de la circunferencia de sección (incluye los de contorno de las dos vistas)


@dataclass(eq=False)
class Esfera:
    centro: Punto
    radio: sp.Expr
    nombre: str | None = None
    tangencia: Punto | None = None  # si es tangente a un plano: el punto de contacto
    plano_tangente: Plano | None = None


@dataclass(eq=False)
class SeccionEsfera:
    esfera: Esfera
    plano: Plano
    centro: Punto  # centro de la circunferencia de sección
    radio: sp.Expr
    poligono: Poligono  # la circunferencia muestreada (curva=True), exactamente en el plano

    @property
    def tipo(self) -> str:
        return "circunferencia"


def esfera(centro: Punto, radio) -> Esfera:
    r = a_exacto(radio) if not isinstance(radio, sp.Basic) else radio
    if float(r) <= 0:
        raise DatosInvalidos("El radio de la esfera tiene que ser positivo.")
    return Esfera(centro, r)


def esfera_tangente_a_plano(centro: Punto, plano: Plano) -> Esfera:
    n = plano.n
    dist = sp.nsimplify(sp.Abs(n.dot(centro.v) - plano.d) / sp.sqrt(n.dot(n)))
    if es_cero(dist):
        raise CasoDegenerado("El centro está en el plano: no hay esfera tangente con ese centro.")
    pie = centro.v - ((n.dot(centro.v) - plano.d) / n.dot(n)) * n
    t = Punto.desde_vector(pie, "T")
    return Esfera(centro, sp.simplify(dist), tangencia=t, plano_tangente=plano)


def seccion_esfera(e: Esfera, plano: Plano) -> SeccionEsfera:
    n = plano.n
    nn = n.dot(n)
    dist2 = (n.dot(e.centro.v) - plano.d) ** 2 / nn
    rho2 = sp.simplify(e.radio**2 - dist2)
    if float(rho2) <= 1e-12:
        raise CasoDegenerado("El plano no corta a la esfera (o solo la toca en un punto).")
    c = Punto.desde_vector(e.centro.v - ((n.dot(e.centro.v) - plano.d) / nn) * n, "C")
    rho = sp.sqrt(rho2)
    # base ortonormal del plano: u horizontal del plano (si lo hay), v = n × u
    nf = np.array([float(x) for x in n])
    nf /= np.linalg.norm(nf)
    u = np.cross(nf, [0.0, 0.0, 1.0])
    if np.linalg.norm(u) < 1e-9:  # plano horizontal
        u = np.array([1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(nf, u)
    cf, rf = np.array(c.como_float()), float(rho)
    angulos = {2 * math.pi * i / MUESTRAS for i in range(MUESTRAS)}
    # puntos de contorno de cada vista (donde la elipse toca su envolvente): no se pierden
    for k in (2, 1):  # z (planta) e y (alzado)
        a, b = u[k], v[k]
        if abs(a) + abs(b) > 1e-12:
            fi = math.atan2(b, a)
            angulos |= {fi % (2 * math.pi), (fi + math.pi) % (2 * math.pi)}
    pts = [_en_plano(_punto(cf + rf * (math.cos(t) * u + math.sin(t) * v)), plano) for t in sorted(angulos)]
    return SeccionEsfera(e, plano, c, rho, Poligono(tuple(pts), curva=True))
