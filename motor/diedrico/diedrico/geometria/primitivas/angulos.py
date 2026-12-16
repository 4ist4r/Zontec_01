"""Ángulos y construcciones con un ángulo dado.

Los ángulos se devuelven entre 0° y 90° (ángulo agudo entre elementos).
Para el ángulo con los planos de proyección se usan PH y PV como planos.
"""

from __future__ import annotations

from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_cero, es_vector_nulo
from .pertenencia import pertenece_punto_plano


@dataclass(eq=False)
class Angulo:
    valor: sp.Expr  # radianes, exacto
    descripcion: str

    @property
    def grados(self) -> float:
        return float(self.valor * 180 / sp.pi)

    @property
    def grados_exactos(self) -> sp.Expr:
        return sp.nsimplify(sp.simplify(self.valor * 180 / sp.pi))


def _nombre(e, defecto):
    return getattr(e, "nombre", None) or defecto


def _cos_entre(u: sp.Matrix, v: sp.Matrix) -> sp.Expr:
    return sp.radsimp(sp.Abs(u.dot(v)) / sp.sqrt(u.dot(u) * v.dot(v)))


def angulo_rectas(r: Recta, s: Recta) -> Angulo:
    c = sp.simplify(_cos_entre(r.d, s.d))
    return Angulo(sp.simplify(sp.acos(c)), f"∠({_nombre(r, 'r')}, {_nombre(s, 's')})")


def angulo_recta_plano(r: Recta, plano: Plano) -> Angulo:
    s = sp.simplify(_cos_entre(r.d, plano.n))  # seno del ángulo recta-plano
    return Angulo(sp.simplify(sp.asin(s)), f"∠({_nombre(r, 'r')}, {_nombre(plano, 'P')})")


def angulo_planos(p: Plano, q: Plano) -> Angulo:
    c = sp.simplify(_cos_entre(p.n, q.n))
    return Angulo(sp.simplify(sp.acos(c)), f"∠({_nombre(p, 'P')}, {_nombre(q, 'Q')})")


# ---------------------------------------------------------------- construcciones con ángulo
def _radianes(grados) -> sp.Expr:
    g = a_exacto(grados)
    if not (0 <= float(g) <= 90):
        raise DatosInvalidos("El ángulo debe estar entre 0° y 90°.")
    return g * sp.pi / 180


def _raices_combinacion(a: sp.Matrix, b: sp.Matrix, m: sp.Matrix, k: sp.Expr) -> list[sp.Matrix]:
    """Vectores v = a + t·b (y v = b) que cumplen (v·m)² = k·|v|²·|m|²."""
    mm = m.dot(m)
    A = sp.simplify(b.dot(m) ** 2 - k * mm * b.dot(b))
    B = sp.simplify(2 * (a.dot(m) * b.dot(m) - k * mm * a.dot(b)))
    C = sp.simplify(a.dot(m) ** 2 - k * mm * a.dot(a))
    out = []
    if es_cero(A):
        out.append(b)  # t → ∞
        if not es_cero(B):
            out.append(a + (-C / B) * b)
        elif es_cero(C):
            raise CasoDegenerado("Todas las soluciones son válidas: el problema está indeterminado.")
        return out
    disc = sp.simplify(B**2 - 4 * A * C)
    if float(disc) < -1e-9:
        return []
    if abs(float(disc)) <= 1e-12:
        disc = sp.Integer(0)
    raiz = sp.sqrt(disc)
    for signo in (1, -1):
        t = (-B + signo * raiz) / (2 * A)
        out.append(a + sp.simplify(t) * b)
    if es_cero(disc):
        out = out[:1]
    return out


def plano_por_recta_con_angulo(r: Recta, referencia: Plano, grados, solucion: int = 1) -> Plano:
    """Plano que contiene a r y forma el ángulo dado con el plano de referencia
    (normalmente PH o PV). Suele haber dos soluciones, simétricas: la 1 es la
    que «sube» hacia el lado positivo de la referencia al alejarse de r en el
    sentido de r × n_ref; la 2 la otra."""
    theta = _radianes(grados)
    m = referencia.n
    u1 = r.d.cross(m)
    if es_vector_nulo(u1):
        raise CasoDegenerado("La recta es perpendicular al plano de referencia: todos los planos que la contienen forman 90°.")
    # normales de planos que contienen r: combinaciones de dos vectores ⟂ r
    a = r.d.cross(u1)  # normal del plano que contiene r y es perpendicular a la referencia... (⟂ r)
    b = u1  # ⟂ r
    k = sp.cos(theta) ** 2
    normales = _raices_combinacion(a, b, m, k)
    if not normales:
        alfa = angulo_recta_plano(r, referencia).grados
        raise CasoDegenerado(
            f"No existe: la recta ya forma {alfa:.2f}° con {_nombre(referencia, 'la referencia')} "
            f"y ningún plano que la contenga puede formar menos ({float(a_exacto(grados)):g}°)."
        )
    planos = [Plano(tuple(n.applyfunc(sp.simplify)), sp.simplify(n.dot(r.punto.v)),
                    referencias=tuple(r.referencias) or (r.punto,)) for n in normales]
    planos = _ordenar_planos(planos, r, m)
    return _elegir(planos, solucion)


def _ordenar_planos(planos: list[Plano], r: Recta, m: sp.Matrix) -> list[Plano]:
    w = r.d.cross(m)

    def pendiente(p: Plano) -> float:
        nm = float(p.n.dot(m))
        if abs(nm) < 1e-12:
            return float("inf")
        return -float(p.n.dot(w)) / nm

    return sorted(planos, key=pendiente, reverse=True)


def _elegir(soluciones: list, solucion: int):
    if solucion not in (1, 2):
        raise DatosInvalidos("La solución debe ser 1 o 2.")
    if solucion > len(soluciones):
        raise CasoDegenerado(f"Solo hay {len(soluciones)} solución: elige la 1.")
    return soluciones[solucion - 1]


def recta_en_plano_con_angulo(a: Punto, plano: Plano, referencia: Plano, grados, solucion: int = 1) -> Recta:
    """Recta que pasa por A, está contenida en el plano y forma el ángulo dado
    con el plano de referencia (PH o PV). Dos soluciones simétricas: la 1 es la
    que avanza en el sentido de n × n_ref al subir hacia la referencia."""
    if not pertenece_punto_plano(a, plano):
        raise CasoDegenerado("El punto no está en el plano.")
    theta = _radianes(grados)
    m = referencia.n
    n = plano.n
    e1 = n.cross(m)
    if es_vector_nulo(e1):
        raise CasoDegenerado("El plano es paralelo al de referencia: todas sus rectas forman 0° con él.")
    e2 = n.cross(e1)  # recta de máxima pendiente
    k = sp.sin(theta) ** 2
    dirs = _raices_combinacion(e1, e2, m, k)
    if not dirs:
        alfa = angulo_planos(plano, referencia).grados
        raise CasoDegenerado(
            f"No existe: el plano forma {alfa:.2f}° con {_nombre(referencia, 'la referencia')} "
            f"y ninguna de sus rectas puede formar más de ese ángulo."
        )
    orientadas = []
    for d in dirs:
        if float(d.dot(m)) < 0:
            d = -d
        orientadas.append(d)
    orientadas.sort(key=lambda d: float(d.dot(e1)) / float(sp.sqrt(d.dot(d))), reverse=True)
    d = _elegir(orientadas, solucion)
    return Recta(a, tuple(d.applyfunc(sp.simplify)), referencias=(a,))
