"""Relaciones de pertenencia (exactas)."""

from __future__ import annotations

from ..entidades import Plano, Punto, Recta
from ..numeros import es_cero, es_vector_nulo


def pertenece_punto_recta(p: Punto, r: Recta) -> bool:
    return es_vector_nulo((p.v - r.punto.v).cross(r.d))


def pertenece_punto_plano(p: Punto, plano: Plano) -> bool:
    return es_cero(plano.evaluar(p))


def recta_contenida_en_plano(r: Recta, plano: Plano) -> bool:
    return pertenece_punto_plano(r.punto, plano) and es_cero(plano.n.dot(r.d))


def rectas_coinciden(r: Recta, s: Recta) -> bool:
    return es_vector_nulo(r.d.cross(s.d)) and pertenece_punto_recta(s.punto, r)


def planos_coinciden(p: Plano, q: Plano) -> bool:
    if not es_vector_nulo(p.n.cross(q.n)):
        return False
    # Normales paralelas: coinciden si comparten un punto.
    return es_cero(q.evaluar(_punto_de_plano(p)))


def _punto_de_plano(plano: Plano) -> Punto:
    """Un punto cualquiera del plano (sobre el eje de la mayor componente)."""
    n = plano.n
    for i in range(3):
        if not es_cero(n[i]):
            coords = [0, 0, 0]
            coords[i] = plano.d / n[i]
            return Punto.de(coords)
    raise AssertionError("normal nula")  # imposible: Plano lo impide


punto_de_plano = _punto_de_plano
