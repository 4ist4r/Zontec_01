"""Construcción de rectas y planos a partir de otros elementos."""

from __future__ import annotations

import sympy as sp

from ..entidades import DIR_LT, DIR_PERP_PH, DIR_PERP_PV, Plano, Punto, Recta
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_cero, es_vector_nulo, vector
from .pertenencia import pertenece_punto_plano, pertenece_punto_recta


def recta_por_dos_puntos(a: Punto, b: Punto) -> Recta:
    d = b.v - a.v
    if es_vector_nulo(d):
        raise CasoDegenerado(
            f"Los puntos {a.nombre or 'A'} y {b.nombre or 'B'} coinciden: no definen una recta."
        )
    return Recta(a, tuple(d), referencias=(a, b))


def recta_por_punto_y_direccion(a: Punto, direccion) -> Recta:
    return Recta(a, tuple(vector(direccion)), referencias=(a,))


def plano_por_punto_y_normal(a: Punto, normal) -> Plano:
    n = vector(normal)
    return Plano(tuple(n), n.dot(a.v), referencias=(a,))


def plano_por_tres_puntos(a: Punto, b: Punto, c: Punto) -> Plano:
    n = (b.v - a.v).cross(c.v - a.v)
    if es_vector_nulo(n):
        raise CasoDegenerado("Los tres puntos están alineados (o coinciden): no definen un plano.")
    return Plano(tuple(n), n.dot(a.v), referencias=(a, b, c))


def plano_por_recta_y_punto(r: Recta, a: Punto) -> Plano:
    if pertenece_punto_recta(a, r):
        raise CasoDegenerado("El punto está en la recta: hay infinitos planos que los contienen.")
    n = r.d.cross(a.v - r.punto.v)
    return Plano(tuple(n), n.dot(a.v), referencias=tuple(r.referencias) + (a,))


def plano_por_recta_y_direccion(r: Recta, direccion) -> Plano:
    """Plano que contiene a r y es paralelo a la dirección dada."""
    u = vector(direccion)
    n = r.d.cross(u)
    if es_vector_nulo(n):
        raise CasoDegenerado(
            "La recta es paralela a la dirección dada: hay infinitos planos que cumplen la condición."
        )
    return Plano(tuple(n), n.dot(r.punto.v), referencias=tuple(r.referencias) or (r.punto,))


def plano_paralelo_lt_por_recta(r: Recta) -> Plano:
    """Plano paralelo a la línea de tierra que contiene a r."""
    if es_vector_nulo(r.d.cross(DIR_LT)):
        raise CasoDegenerado(
            "La recta es paralela a la LT: hay infinitos planos paralelos a la LT que la contienen."
        )
    return plano_por_recta_y_direccion(r, DIR_LT)


def plano_proyectante(r: Recta, sobre: str = "vertical") -> Plano:
    """Plano proyectante que contiene a r.

    sobre="vertical":   perpendicular al PV (su traza vertical coincide con r').
    sobre="horizontal": perpendicular al PH (su traza horizontal coincide con r).
    """
    if sobre == "vertical":
        u, nombre = DIR_PERP_PV, "recta de punta (perpendicular al PV)"
    elif sobre == "horizontal":
        u, nombre = DIR_PERP_PH, "recta vertical (perpendicular al PH)"
    else:
        raise DatosInvalidos("El plano proyectante debe ser 'vertical' u 'horizontal'.")
    if es_vector_nulo(r.d.cross(u)):
        raise CasoDegenerado(
            f"La recta es una {nombre}: su plano proyectante {sobre} no es único."
        )
    return plano_por_recta_y_direccion(r, u)


def plano_horizontal(cota) -> Plano:
    return Plano((0, 0, 1), a_exacto(cota))


def plano_frontal(alejamiento) -> Plano:
    return Plano((0, 1, 0), a_exacto(alejamiento))


def plano_por_trazas(x_lt, punto_h, punto_v) -> Plano:
    """Plano dado por el punto donde sus trazas cortan a la LT (abscisa x_lt),
    un punto (x, alejamiento) de la traza horizontal y un punto (x, cota)
    de la traza vertical."""
    o = Punto.de((x_lt, 0, 0))
    hx, hy = punto_h
    vx, vz = punto_v
    h = Punto.de((hx, hy, 0))
    v = Punto.de((vx, 0, vz))
    if es_cero(a_exacto(hy)) or es_cero(a_exacto(vz)):
        raise DatosInvalidos(
            "Los puntos de las trazas no pueden estar sobre la LT: indica otro punto de cada traza."
        )
    plano = plano_por_tres_puntos(o, h, v)
    plano.referencias = (o, h, v)
    return plano


def plano_paralelo_lt(alejamiento, cota) -> Plano:
    """Plano paralelo a la LT dado por el alejamiento de su traza horizontal y
    la cota de su traza vertical:  y/alejamiento + z/cota = 1."""
    a, c = a_exacto(alejamiento), a_exacto(cota)
    if es_cero(a) or es_cero(c):
        raise DatosInvalidos(
            "Un plano paralelo a la LT con traza sobre la LT la contiene: dalo por tres puntos."
        )
    return Plano((0, c, a), a * c)


def es_plano(p) -> bool:  # pequeño ayudante para validaciones
    return isinstance(p, Plano)


__all__ = [
    "recta_por_dos_puntos",
    "recta_por_punto_y_direccion",
    "plano_por_punto_y_normal",
    "plano_por_tres_puntos",
    "plano_por_recta_y_punto",
    "plano_por_recta_y_direccion",
    "plano_paralelo_lt_por_recta",
    "plano_proyectante",
    "plano_horizontal",
    "plano_frontal",
    "plano_por_trazas",
    "plano_paralelo_lt",
    "pertenece_punto_plano",
    "sp",
]


def punto_medio(a: Punto, b: Punto) -> Punto:
    return Punto.desde_vector((a.v + b.v) / 2)


def plano_por_recta_de_maxima_pendiente(r: Recta) -> Plano:
    """Plano del que r es recta de máxima pendiente (respecto del PH): sus
    horizontales son perpendiculares a la proyección horizontal de r."""
    d = r.d
    if es_cero(d[0]) and es_cero(d[1]):
        raise CasoDegenerado("La recta es vertical: es de máxima pendiente de infinitos planos (todos verticales).")
    if es_cero(d[2]):
        raise CasoDegenerado("Una recta horizontal no puede ser de máxima pendiente de un plano (salvo uno horizontal).")
    return plano_por_recta_y_direccion(r, (-d[1], d[0], 0))


def plano_por_recta_de_maxima_inclinacion(r: Recta) -> Plano:
    """Plano del que r es recta de máxima inclinación (respecto del PV): sus
    frontales son perpendiculares a la proyección vertical de r."""
    d = r.d
    if es_cero(d[0]) and es_cero(d[2]):
        raise CasoDegenerado("La recta es de punta: es de máxima inclinación de infinitos planos.")
    if es_cero(d[1]):
        raise CasoDegenerado("Una recta frontal no puede ser de máxima inclinación de un plano (salvo uno frontal).")
    return plano_por_recta_y_direccion(r, (d[2], 0, -d[0]))
