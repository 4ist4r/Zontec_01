"""Perpendicularidad entre rectas y planos.

Recuerda (propiedad que se ve en la lámina): una recta perpendicular a un plano
tiene sus proyecciones perpendiculares a las trazas homónimas del plano.
"""

from __future__ import annotations

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado
from ..numeros import es_cero, es_vector_nulo
from .pertenencia import pertenece_punto_recta


def rectas_perpendiculares(r: Recta, s: Recta) -> bool:
    """Perpendiculares u ortogonales (se corten o se crucen)."""
    return es_cero(r.d.dot(s.d))


def recta_perpendicular_a_plano(r: Recta, plano: Plano) -> bool:
    return es_vector_nulo(r.d.cross(plano.n))


def planos_perpendiculares(p: Plano, q: Plano) -> bool:
    return es_cero(p.n.dot(q.n))


def recta_perpendicular_a_plano_por_punto(a: Punto, plano: Plano) -> Recta:
    return Recta(a, plano.normal, referencias=(a,))


def plano_perpendicular_a_recta_por_punto(a: Punto, r: Recta) -> Plano:
    return Plano(r.direccion, r.d.dot(a.v), referencias=(a,))


def plano_por_recta_perpendicular_a_plano(r: Recta, plano: Plano) -> Plano:
    """Plano que contiene a r y es perpendicular al plano dado."""
    n = r.d.cross(plano.n)
    if es_vector_nulo(n):
        raise CasoDegenerado(
            "La recta es perpendicular al plano: hay infinitos planos que la contienen y son perpendiculares a él."
        )
    return Plano(tuple(n), n.dot(r.punto.v), referencias=tuple(r.referencias) or (r.punto,))


def pie_perpendicular_a_recta(a: Punto, r: Recta) -> Punto:
    """Proyección ortogonal de A sobre r."""
    t = (a.v - r.punto.v).dot(r.d) / r.d.dot(r.d)
    return Punto.desde_vector(r.punto.v + t * r.d)


def recta_perpendicular_a_recta_por_punto(a: Punto, r: Recta) -> Recta:
    """Recta que pasa por A y corta perpendicularmente a r."""
    if pertenece_punto_recta(a, r):
        raise CasoDegenerado(
            "El punto está en la recta: hay infinitas perpendiculares por él (todo un plano)."
        )
    pie = pie_perpendicular_a_recta(a, r)
    return Recta(a, tuple(pie.v - a.v), referencias=(a, pie))
