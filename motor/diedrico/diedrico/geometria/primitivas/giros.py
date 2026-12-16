"""Giros alrededor de un eje y verdadera magnitud de un segmento por giro.

Sentido del ángulo: regla de la mano derecha respecto del vector director
del eje (positivo = antihorario mirando desde la punta del vector).
En diédrico los ejes habituales son verticales (⟂ PH) o de punta (⟂ PV).
"""

from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import DatosInvalidos
from ..numeros import a_exacto, es_cero
from .distancias import distancia_punto_punto


def _rotar(v: sp.Matrix, eje: Recta, theta: sp.Expr) -> sp.Matrix:
    k = eje.d / sp.sqrt(eje.d.dot(eje.d))
    w = v - eje.punto.v
    c, s = sp.cos(theta), sp.sin(theta)
    rot = w * c + k.cross(w) * s + k * k.dot(w) * (1 - c)
    return (eje.punto.v + rot).applyfunc(sp.simplify)


def _theta(grados) -> sp.Expr:
    return a_exacto(grados) * sp.pi / 180


def girar_punto(p: Punto, eje: Recta, grados) -> Punto:
    return Punto.desde_vector(_rotar(p.v, eje, _theta(grados)))


def girar_recta(r: Recta, eje: Recta, grados) -> Recta:
    theta = _theta(grados)
    a = _rotar(r.punto.v, eje, theta)
    b = _rotar(r.punto.v + r.d, eje, theta)
    return Recta(Punto.desde_vector(a), tuple(b - a))


def girar_plano(plano: Plano, eje: Recta, grados) -> Plano:
    theta = _theta(grados)
    origen = Recta(Punto.de((0, 0, 0)), eje.direccion)
    n = _rotar(plano.n, origen, theta)  # los vectores giran sin trasladarse
    from .pertenencia import punto_de_plano

    p = _rotar(punto_de_plano(plano).v, eje, theta)
    return Plano(tuple(n), n.dot(p))


@dataclass(eq=False)
class VerdaderaMagnitud:
    valor: sp.Expr
    a: Punto
    b: Punto
    b_girado: Punto
    eje: Recta
    metodo: str  # "giro_vertical" | "giro_de_punta"

    @property
    def angulo_con_referencia(self) -> sp.Expr:
        """Ángulo del segmento con el PH (giro vertical) o con el PV (giro de punta)."""
        w = self.b_girado.v - self.a.v
        if self.metodo == "giro_vertical":
            return sp.asin(sp.Abs(w[2]) / self.valor)
        return sp.asin(sp.Abs(w[1]) / self.valor)


def verdadera_magnitud_por_giro(a: Punto, b: Punto, metodo: str = "giro_vertical") -> VerdaderaMagnitud:
    """Gira B alrededor de un eje que pasa por A hasta dejar AB frontal
    (eje vertical: la VM se ve en la proyección vertical) u horizontal
    (eje de punta: la VM se ve en la proyección horizontal)."""
    w = b.v - a.v
    if metodo == "giro_vertical":
        eje = Recta(a, (0, 0, 1), referencias=(a,))
        rho = sp.sqrt(w[0] ** 2 + w[1] ** 2)
        signo = -1 if float(w[0]) < 0 else 1
        b1 = Punto.desde_vector(sp.Matrix([a.x + signo * rho, a.y, b.z]))
    elif metodo == "giro_de_punta":
        eje = Recta(a, (0, 1, 0), referencias=(a,))
        rho = sp.sqrt(w[0] ** 2 + w[2] ** 2)
        signo = -1 if float(w[0]) < 0 else 1
        b1 = Punto.desde_vector(sp.Matrix([a.x + signo * rho, b.y, a.z]))
    else:
        raise DatosInvalidos("El método debe ser 'giro_vertical' o 'giro_de_punta'.")
    if es_cero(w.dot(w)):
        raise DatosInvalidos("Los dos puntos coinciden.")
    return VerdaderaMagnitud(distancia_punto_punto(a, b1), a, b, b1, eje, metodo)
