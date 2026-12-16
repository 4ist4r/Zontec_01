"""Entidades geométricas en 3D con coordenadas exactas.

Sistema de referencia (PEvAU Andalucía):
    x = abscisa (sobre la LT), y = alejamiento, z = cota.
    PH: z = 0      PV: y = 0      LT: y = z = 0
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import sympy as sp

from .errores import CasoDegenerado
from .numeros import a_exacto, es_vector_nulo, simplificar_direccion, vector


@dataclass(eq=False)
class Punto:
    x: sp.Expr
    y: sp.Expr
    z: sp.Expr
    nombre: str | None = None

    @classmethod
    def de(cls, coords: Iterable, nombre: str | None = None) -> "Punto":
        x, y, z = (a_exacto(c) for c in coords)
        return cls(x, y, z, nombre)

    @classmethod
    def desde_vector(cls, v: sp.Matrix, nombre: str | None = None) -> "Punto":
        x, y, z = (sp.simplify(c) for c in v)
        return cls(x, y, z, nombre)

    @property
    def v(self) -> sp.Matrix:
        return sp.Matrix([self.x, self.y, self.z])

    @property
    def abscisa(self):
        return self.x

    @property
    def alejamiento(self):
        return self.y

    @property
    def cota(self):
        return self.z

    def como_float(self) -> tuple[float, float, float]:
        return float(self.x), float(self.y), float(self.z)

    def coincide(self, otro: "Punto") -> bool:
        return es_vector_nulo(self.v - otro.v)

    def con_nombre(self, nombre: str | None) -> "Punto":
        return Punto(self.x, self.y, self.z, nombre)

    def __repr__(self) -> str:
        n = self.nombre or "Punto"
        return f"{n}({self.x}, {self.y}, {self.z})"


@dataclass(eq=False)
class Recta:
    """Recta definida por un punto y un vector director (no nulo)."""

    punto: Punto
    direccion: tuple
    nombre: str | None = None
    # Puntos de la recta que conviene mostrar al dibujarla (los que la definen).
    referencias: tuple = field(default_factory=tuple)

    def __post_init__(self):
        d = vector(self.direccion)
        if es_vector_nulo(d):
            raise CasoDegenerado("El vector director de una recta no puede ser nulo.")
        self.direccion = tuple(simplificar_direccion(d))

    @property
    def d(self) -> sp.Matrix:
        return sp.Matrix(self.direccion)

    def punto_en(self, t) -> Punto:
        return Punto.desde_vector(self.punto.v + a_exacto(t) * self.d)

    def con_nombre(self, nombre: str | None) -> "Recta":
        return Recta(self.punto, self.direccion, nombre, self.referencias)

    def __repr__(self) -> str:
        n = self.nombre or "Recta"
        return f"{n}[P={self.punto!r}, d={self.direccion}]"


@dataclass(eq=False)
class Plano:
    """Plano de ecuación  n · X = d  (n normal no nula)."""

    normal: tuple
    d: sp.Expr
    nombre: str | None = None
    referencias: tuple = field(default_factory=tuple)

    def __post_init__(self):
        n = vector(self.normal)
        if es_vector_nulo(n):
            raise CasoDegenerado("El vector normal de un plano no puede ser nulo.")
        self.d = sp.simplify(a_exacto(self.d))
        # Se reduce la normal a enteros y se escala d en la misma proporción.
        n_s = simplificar_direccion(n)
        factor = _factor(n, n_s)
        self.normal = tuple(n_s)
        self.d = sp.simplify(self.d * factor)

    @property
    def n(self) -> sp.Matrix:
        return sp.Matrix(self.normal)

    def evaluar(self, p: Punto) -> sp.Expr:
        return sp.simplify(self.n.dot(p.v) - self.d)

    def con_nombre(self, nombre: str | None) -> "Plano":
        p = Plano(self.normal, self.d, nombre, self.referencias)
        return p

    def __repr__(self) -> str:
        a, b, c = self.normal
        n = self.nombre or "Plano"
        return f"{n}[{a}x + {b}y + {c}z = {self.d}]"


@dataclass(eq=False)
class Segmento:
    a: Punto
    b: Punto
    nombre: str | None = None
    tipo: str = ""  # "abatido": segmento en posición abatida (construcción)

    def con_nombre(self, nombre: str | None) -> "Segmento":
        return Segmento(self.a, self.b, nombre, self.tipo)


def _factor(original: sp.Matrix, simplificado: sp.Matrix):
    for o, s in zip(original, simplificado):
        if sp.simplify(o) != 0:
            return sp.simplify(s / o)
    return sp.Integer(1)


# Elementos de referencia del sistema diédrico
PH = Plano((0, 0, 1), 0, "PH")
PV = Plano((0, 1, 0), 0, "PV")
LT = Recta(Punto.de((0, 0, 0)), (1, 0, 0), "LT")
DIR_LT = sp.Matrix([1, 0, 0])
DIR_PERP_PV = sp.Matrix([0, 1, 0])  # dirección de proyección sobre el PV
DIR_PERP_PH = sp.Matrix([0, 0, 1])  # dirección de proyección sobre el PH
