"""Abatimiento de un plano sobre un plano horizontal (PH o paralelo) o frontal
(PV o paralelo), alrededor de su recta de intersección (charnela).

Sentido (convención por defecto, la habitual en los libros):
  - sobre un plano horizontal, la parte del plano que queda por encima de la
    referencia se abate hacia delante (hacia el observador);
  - sobre un plano frontal, la parte situada delante se abate hacia arriba.
Con sentido="contrario" se abate al revés.

Los puntos abatidos se rotulan entre paréntesis: (a).
"""

from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import es_cero, es_vector_nulo
from .intersecciones import interseccion_planos
from .perpendicularidad import pie_perpendicular_a_recta
from .pertenencia import pertenece_punto_plano


@dataclass(eq=False)
class Abatimiento:
    plano: Plano
    sobre: Plano  # plano de referencia (horizontal o frontal)
    charnela: Recta
    w: sp.Matrix  # dirección en el plano, ⟂ charnela (lado que «sube»)
    u: sp.Matrix  # dirección en la referencia, ⟂ charnela (adonde va ese lado)
    tipo: str  # "horizontal" | "frontal"

    def abatir(self, p: Punto) -> Punto:
        if not pertenece_punto_plano(p, self.plano):
            raise CasoDegenerado(f"El punto {p.nombre or ''} no está en el plano que se abate.".replace("  ", " "))
        f = pie_perpendicular_a_recta(p, self.charnela)
        alfa = (p.v - f.v).dot(self.w) / sp.sqrt(self.w.dot(self.w))
        return Punto.desde_vector(f.v + alfa * self.u / sp.sqrt(self.u.dot(self.u)))

    def desabatir(self, q: Punto) -> Punto:
        if not pertenece_punto_plano(q, self.sobre):
            raise CasoDegenerado("El punto abatido debe estar en el plano sobre el que se abate.")
        f = pie_perpendicular_a_recta(q, self.charnela)
        alfa = (q.v - f.v).dot(self.u) / sp.sqrt(self.u.dot(self.u))
        return Punto.desde_vector(f.v + alfa * self.w / sp.sqrt(self.w.dot(self.w)))


def _tipo_referencia(q: Plano) -> str:
    a, b, c = q.normal
    if es_cero(a) and es_cero(b):
        return "horizontal"
    if es_cero(a) and es_cero(c):
        return "frontal"
    raise DatosInvalidos("Solo se abate sobre un plano horizontal (PH o paralelo) o frontal (PV o paralelo).")


def abatir_plano(plano: Plano, sobre: Plano, sentido: str = "habitual") -> Abatimiento:
    tipo = _tipo_referencia(sobre)
    try:
        charnela = interseccion_planos(plano, sobre)
    except CasoDegenerado as exc:
        raise CasoDegenerado(
            "El plano es paralelo a aquel sobre el que se abate: ya está en verdadera magnitud."
        ) from exc
    m = sobre.n
    if float(m.dot(sp.Matrix([0, 0, 1] if tipo == "horizontal" else [0, 1, 0]))) < 0:
        m = -m
    c = charnela.d
    w = c.cross(plano.n)
    if float(w.dot(m)) < 0:
        w = -w  # w apunta hacia la parte del plano situada en el lado positivo de la referencia
    u = c.cross(m)
    ref = sp.Matrix([0, 1, 0] if tipo == "horizontal" else [0, 0, 1])  # delante / arriba
    if es_cero(u.dot(ref)):
        ref = sp.Matrix([1, 0, 0])
    if float(u.dot(ref)) < 0:
        u = -u
    if sentido == "contrario":
        u = -u
    elif sentido != "habitual":
        raise DatosInvalidos("El sentido del abatimiento debe ser 'habitual' o 'contrario'.")
    return Abatimiento(plano, sobre, charnela, w, u, tipo)


@dataclass(eq=False)
class PuntoAbatido:
    """Posición abatida (en el plano de referencia) de un punto de un plano."""

    punto: Punto  # posición abatida, contenida en ab.sobre
    original: Punto
    abatimiento: Abatimiento
    notacion: str = "parentesis"  # "parentesis": (a)   ·   "cero": A₀
    construccion: bool = False  # dibujar el triángulo y el arco del abatimiento


def abatir_punto(p: Punto, ab: Abatimiento) -> Punto:
    return ab.abatir(p)


def abatir_punto_marcado(p: Punto, ab: Abatimiento) -> PuntoAbatido:
    return PuntoAbatido(ab.abatir(p), p, ab)


def desabatir_punto(q: Punto, ab: Abatimiento) -> Punto:
    return ab.desabatir(q)
