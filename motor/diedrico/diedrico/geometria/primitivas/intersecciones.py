"""Intersecciones: plano-plano y recta-plano."""

from __future__ import annotations

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado
from ..numeros import es_cero, es_vector_nulo
from .pertenencia import pertenece_punto_plano, planos_coinciden


def interseccion_planos(p: Plano, q: Plano) -> Recta:
    u = p.n.cross(q.n)
    if es_vector_nulo(u):
        if planos_coinciden(p, q):
            raise CasoDegenerado("Los planos coinciden: su intersección no es una recta.")
        raise CasoDegenerado("Los planos son paralelos: no se cortan.")
    # Punto de la recta: resolver  p.n·X = p.d,  q.n·X = q.d,  u·X = 0
    m = sp.Matrix.vstack(p.n.T, q.n.T, u.T)
    b = sp.Matrix([p.d, q.d, 0])
    x = m.LUsolve(b)
    return Recta(Punto.desde_vector(x), tuple(u))


def interseccion_recta_plano(r: Recta, plano: Plano) -> Punto:
    den = plano.n.dot(r.d)
    if es_cero(den):
        if pertenece_punto_plano(r.punto, plano):
            raise CasoDegenerado("La recta está contenida en el plano: no hay un único punto de corte.")
        raise CasoDegenerado("La recta es paralela al plano: no se cortan.")
    t = (plano.d - plano.n.dot(r.punto.v)) / den
    return Punto.desde_vector(r.punto.v + t * r.d)
