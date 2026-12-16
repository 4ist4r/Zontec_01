"""Cambio de plano de proyección.

Cambio de plano vertical: se sustituye el PV por un PV1 perpendicular al PH.
La nueva línea de tierra LT1 se da por dos puntos (x, alejamiento) de la
proyección horizontal. Las cotas se conservan; cambian los alejamientos.

Cambio de plano horizontal: se sustituye el PH por un PH1 perpendicular al PV.
LT1 se da por dos puntos (x, cota) de la proyección vertical. Se conservan los
alejamientos; cambian las cotas.

El cambio no mueve la figura: solo calcula cómo se ve desde el nuevo plano.
"""

from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_cero, es_vector_nulo


@dataclass(eq=False)
class SistemaCambio:
    tipo: str  # "vertical" (nuevo PV1) | "horizontal" (nuevo PH1)
    origen: Punto  # punto de LT1 (en el PH o en el PV)
    e: sp.Matrix  # dirección unitaria de LT1
    delante: sp.Matrix  # normal unitaria (en el PH o el PV) hacia el lado «delante»/«arriba»
    nombre: str | None = None

    @property
    def lt1(self) -> Recta:
        return Recta(self.origen, tuple(self.e), "LT1")

    @property
    def nuevo_plano(self) -> Plano:
        """El PV1 (o PH1): contiene LT1 y es perpendicular al PH (o al PV)."""
        n = self.delante
        return Plano(tuple(n), n.dot(self.origen.v))

    def coordenadas(self, p: Punto) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
        """(abscisa sobre LT1, nuevo alejamiento, nueva cota)."""
        w = p.v - self.origen.v
        s = sp.simplify(w.dot(self.e))
        dist = sp.simplify(w.dot(self.delante))  # distancia firmada al nuevo plano
        if self.tipo == "vertical":
            return s, dist, p.z
        return s, p.y, dist


def _sistema(tipo: str, p1, p2, delante) -> SistemaCambio:
    a1, b1 = (a_exacto(c) for c in p1)
    a2, b2 = (a_exacto(c) for c in p2)
    if tipo == "vertical":
        o = Punto.de((a1, b1, 0))
        d = sp.Matrix([a2 - a1, b2 - b1, 0])
        perp = sp.Matrix([-d[1], d[0], 0])
        ref = sp.Matrix([0, 1, 0])  # por defecto, delante = mayor alejamiento
    else:
        o = Punto.de((a1, 0, b1))
        d = sp.Matrix([a2 - a1, 0, b2 - b1])
        perp = sp.Matrix([-d[2], 0, d[0]])
        ref = sp.Matrix([0, 0, 1])  # por defecto, arriba = mayor cota
    if es_vector_nulo(d):
        raise DatosInvalidos("Los dos puntos que definen la nueva LT coinciden.")
    norma = sp.sqrt(d.dot(d))
    e = d / norma
    n = perp / norma
    if delante is not None:
        c1, c2 = (a_exacto(c) for c in delante)
        q = sp.Matrix([c1, c2, 0]) if tipo == "vertical" else sp.Matrix([c1, 0, c2])
        lado = (q - o.v).dot(n)
        if es_cero(lado):
            raise DatosInvalidos("El punto que indica el lado «delante» está sobre la nueva LT.")
        if float(lado) < 0:
            n = -n
    else:
        if es_cero(n.dot(ref)):
            ref = sp.Matrix([1, 0, 0])
        if float(n.dot(ref)) < 0:
            n = -n
    return SistemaCambio(tipo, o, e.applyfunc(sp.simplify), n.applyfunc(sp.simplify))


def cambio_plano_vertical(p1, p2, delante=None) -> SistemaCambio:
    return _sistema("vertical", p1, p2, delante)


def cambio_plano_horizontal(p1, p2, delante=None) -> SistemaCambio:
    return _sistema("horizontal", p1, p2, delante)


@dataclass(eq=False)
class ProyeccionCambio:
    elemento: object  # Punto | Recta | Plano
    sistema: SistemaCambio
    coordenadas: tuple | None = None  # solo para puntos
    nueva_traza: Recta | None = None  # para planos: traza con el nuevo plano


def proyectar_en_cambio(elemento, sistema: SistemaCambio) -> ProyeccionCambio:
    if isinstance(elemento, Punto):
        return ProyeccionCambio(elemento, sistema, sistema.coordenadas(elemento))
    if isinstance(elemento, Recta):
        return ProyeccionCambio(elemento, sistema)
    if isinstance(elemento, Plano):
        from .intersecciones import interseccion_planos

        try:
            traza = interseccion_planos(elemento, sistema.nuevo_plano)
        except CasoDegenerado:
            traza = None
        return ProyeccionCambio(elemento, sistema, nueva_traza=traza)
    raise DatosInvalidos("Solo se proyectan puntos, rectas o planos.")
