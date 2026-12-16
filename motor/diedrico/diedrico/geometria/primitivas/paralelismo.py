"""Paralelismo entre rectas y planos."""

from __future__ import annotations

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado
from ..numeros import es_cero, es_vector_nulo


def rectas_paralelas(r: Recta, s: Recta) -> bool:
    return es_vector_nulo(r.d.cross(s.d))


def recta_paralela_a_plano(r: Recta, plano: Plano) -> bool:
    """True también si la recta está contenida en el plano."""
    return es_cero(plano.n.dot(r.d))


def planos_paralelos(p: Plano, q: Plano) -> bool:
    return es_vector_nulo(p.n.cross(q.n))


def recta_paralela_por_punto(a: Punto, r: Recta) -> Recta:
    """Recta que pasa por A y es paralela a r."""
    return Recta(a, r.direccion, referencias=(a,))


def plano_paralelo_por_punto(a: Punto, plano: Plano) -> Plano:
    """Plano que pasa por A y es paralelo al plano dado."""
    return Plano(plano.normal, plano.n.dot(a.v), referencias=(a,))


def plano_por_punto_paralelo_a_rectas(a: Punto, r: Recta, s: Recta) -> Plano:
    """Plano que pasa por A y es paralelo a las rectas r y s."""
    n = r.d.cross(s.d)
    if es_vector_nulo(n):
        raise CasoDegenerado("Las rectas son paralelas: no determinan la orientación del plano.")
    return Plano(tuple(n), n.dot(a.v), referencias=(a,))


def plano_por_recta_paralelo_a_recta(r: Recta, s: Recta) -> Plano:
    """Plano que contiene a r y es paralelo a s."""
    n = r.d.cross(s.d)
    if es_vector_nulo(n):
        raise CasoDegenerado("Las rectas son paralelas: hay infinitos planos que cumplen la condición.")
    return Plano(tuple(n), n.dot(r.punto.v), referencias=tuple(r.referencias) or (r.punto,))
