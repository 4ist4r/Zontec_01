"""Distancias. Cada resultado incluye los extremos del segmento que mide la
distancia, para poder dibujarlo y hallar después su verdadera magnitud."""

from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado
from ..numeros import es_vector_nulo
from .pertenencia import punto_de_plano
from .perpendicularidad import pie_perpendicular_a_recta


@dataclass(eq=False)
class DistanciaPuntoPlano:
    punto: Punto
    plano: Plano
    valor: sp.Expr  # exacto, en mm
    pie: Punto  # pie de la perpendicular desde el punto al plano
    perpendicular: Recta  # recta por el punto, perpendicular al plano


@dataclass(eq=False)
class Distancia:
    """Distancia entre dos elementos, realizada por el segmento extremo1-extremo2."""

    valor: sp.Expr
    extremo1: Punto
    extremo2: Punto
    descripcion: str


def _modulo(v: sp.Matrix) -> sp.Expr:
    return sp.radsimp(sp.sqrt(sp.simplify(v.dot(v))))


def distancia_punto_punto(a: Punto, b: Punto) -> sp.Expr:
    return _modulo(b.v - a.v)


def distancia_entre_puntos(a: Punto, b: Punto) -> Distancia:
    return Distancia(distancia_punto_punto(a, b), a, b, f"d({a.nombre or 'A'}, {b.nombre or 'B'})")


def distancia_punto_plano(p: Punto, plano: Plano) -> DistanciaPuntoPlano:
    n = plano.n
    nn = n.dot(n)
    s = n.dot(p.v) - plano.d
    valor = sp.radsimp(sp.Abs(s) / sp.sqrt(nn))
    pie = Punto.desde_vector(p.v - (s / nn) * n)
    perpendicular = Recta(p, tuple(n), referencias=(p, pie))
    return DistanciaPuntoPlano(p, plano, sp.simplify(valor), pie, perpendicular)


def distancia_punto_recta(a: Punto, r: Recta) -> Distancia:
    pie = pie_perpendicular_a_recta(a, r)
    return Distancia(distancia_punto_punto(a, pie), a, pie, f"d({a.nombre or 'A'}, {r.nombre or 'r'})")


def distancia_rectas(r: Recta, s: Recta) -> Distancia:
    """Rectas paralelas o que se cruzan (si se cortan, la distancia es 0).
    Para rectas que se cruzan los extremos son los pies de la perpendicular común."""
    desc = f"d({r.nombre or 'r'}, {s.nombre or 's'})"
    n = r.d.cross(s.d)
    if es_vector_nulo(n):  # paralelas
        pie = pie_perpendicular_a_recta(r.punto, s)
        return Distancia(distancia_punto_punto(r.punto, pie), r.punto, pie, desc)
    # Pies de la perpendicular común: P = r0 + t·u, Q = s0 + k·v, con (P−Q)·u = (P−Q)·v = 0
    t, k = sp.symbols("t k")
    w = r.punto.v + t * r.d - s.punto.v - k * s.d
    sol = sp.solve([w.dot(r.d), w.dot(s.d)], [t, k], dict=True)[0]
    p = Punto.desde_vector(r.punto.v + sol[t] * r.d)
    q = Punto.desde_vector(s.punto.v + sol[k] * s.d)
    return Distancia(distancia_punto_punto(p, q), p, q, desc)


def perpendicular_comun(r: Recta, s: Recta) -> Recta:
    """Recta que corta perpendicularmente a dos rectas que se cruzan."""
    if es_vector_nulo(r.d.cross(s.d)):
        raise CasoDegenerado("Las rectas son paralelas: tienen infinitas perpendiculares comunes.")
    d = distancia_rectas(r, s)
    if d.valor == 0:
        raise CasoDegenerado(
            "Las rectas se cortan: la perpendicular común es la perpendicular a su plano por el punto de corte."
        )
    return Recta(d.extremo1, tuple(d.extremo2.v - d.extremo1.v), referencias=(d.extremo1, d.extremo2))


def distancia_planos_paralelos(p: Plano, q: Plano) -> Distancia:
    if not es_vector_nulo(p.n.cross(q.n)):
        raise CasoDegenerado("Los planos no son paralelos: se cortan y su distancia es 0.")
    # Se mide desde un punto conocido del segundo plano (el que lo define, si lo
    # hay) para que el segmento quede junto a los datos al dibujarlo.
    b = q.referencias[0] if q.referencias else punto_de_plano(q)
    d = distancia_punto_plano(b, p)
    return Distancia(d.valor, d.pie, b, f"d({p.nombre or 'P'}, {q.nombre or 'Q'})")


def distancia_recta_plano_paralelos(r: Recta, plano: Plano) -> Distancia:
    if sp.simplify(plano.n.dot(r.d)) != 0:
        raise CasoDegenerado("La recta no es paralela al plano: lo corta y su distancia es 0.")
    d = distancia_punto_plano(r.punto, plano)
    return Distancia(d.valor, r.punto, d.pie, f"d({r.nombre or 'r'}, {plano.nombre or 'P'})")
