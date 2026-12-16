"""Construcciones gráficas de operaciones que solo daban el resultado.

Se añaden como «auxiliares» (lo que se dibuja en gris o en el color de los
abatimientos, además del resultado):

- trazas de un plano dado por tres puntos: dos rectas del plano (AB y AC) con
  sus trazas; las del plano pasan por ellas.
- ángulo de una recta con un plano: perpendicular n al plano por un punto A de
  la recta, su pie F y el punto I donde la recta corta al plano; el triángulo
  AIF (recto en F) abatido en verdadera magnitud: su ángulo en I es el pedido.
- ángulo entre dos planos: perpendiculares a los dos planos por un punto A y
  sus pies F₁ y F₂; el triángulo AF₁F₂ abatido en verdadera magnitud: su
  ángulo en A es el suplementario del pedido.
"""

from __future__ import annotations

import numpy as np

from ..geometria import primitivas as g
from ..geometria.entidades import PH, PV, Punto, Recta
from ..geometria.errores import DiedricoError
from .registro import CATALOGO


def _es_proyeccion(plano) -> bool:
    return plano is PH or plano is PV or plano.nombre in ("PH", "PV")


def _triangulo_en_vm(vertices) -> list:
    """Triángulo (en proyecciones) y su abatimiento sobre el PH en verdadera magnitud."""
    pol = g.poligono(vertices)
    out: list = [pol]
    try:
        ab = g.abatir_plano(g.plano_del_poligono(pol), PH)
        out.append(g.abatir_poligono(pol, ab, "parentesis"))
    except DiedricoError:
        pass  # triángulo horizontal: ya se ve en verdadera magnitud en planta
    return out


def _aux_trazas_plano(a, t) -> list:
    plano = a[0]
    refs = [p for p in (getattr(plano, "referencias", ()) or ()) if isinstance(p, Punto)]
    if len(refs) < 3 or sum(1 for p in refs if p.nombre) < 2:
        return []  # plano por su traza y un punto: su construcción ya se dibuja con los datos
    out: list = []
    for p, q in ((refs[0], refs[1]), (refs[0], refs[2]), (refs[1], refs[2])):
        # dos puntos en el mismo plano de proyección: esa recta ya es la traza
        if (p.v[2] == 0 and q.v[2] == 0) or (p.v[1] == 0 and q.v[1] == 0):
            continue
        try:
            r = g.recta_por_dos_puntos(p, q)
            tr = g.trazas_recta(r)
        except DiedricoError:
            continue
        nombre = f"{p.nombre}{q.nombre}" if p.nombre and q.nombre else ""
        out += [Recta(r.punto, r.direccion, nombre, referencias=(p, q)), g.TrazasRecta(r, tr.h, tr.v)]
        if len(out) >= 4:
            break
    return out


def _aux_angulo_recta_plano(a, ang) -> list:
    r, plano = a[0], a[1]
    if _es_proyeccion(plano):
        return []
    try:
        i = g.interseccion_recta_plano(r, plano).con_nombre("I")
    except DiedricoError:
        return []  # paralela al plano: ángulo 0
    candidatos = [p for p in (getattr(r, "referencias", ()) or ()) if isinstance(p, Punto)] + [
        Punto.desde_vector(r.punto.v + r.d)]
    lejos = [p for p in candidatos if not p.coincide(i)]
    if not lejos:
        return []
    # el punto de la recta más alejado del plano: el triángulo sale más grande y se lee mejor
    a_ = max(lejos, key=lambda p: np.linalg.norm(np.array(p.como_float()) - np.array(i.como_float())))
    try:
        n = g.recta_perpendicular_a_plano_por_punto(a_, plano)
        f = g.interseccion_recta_plano(n, plano).con_nombre("F")
    except DiedricoError:
        return []
    if f.coincide(i):
        return []  # recta perpendicular al plano: 90°
    n = Recta(n.punto, n.direccion, "n", referencias=(a_,))
    return [n, i, f] + _triangulo_en_vm([a_, i, f])


def _aux_angulo_planos(a, ang) -> list:
    p, q = a[0], a[1]
    if _es_proyeccion(p) or _es_proyeccion(q):
        return []
    try:
        i = g.interseccion_planos(p, q)
        t = g.trazas_recta(i)
    except DiedricoError:
        return []  # paralelos
    # punto A fuera de los dos planos, cerca de la zona dibujada de su intersección
    base = [np.array(x.como_float()) for x in (t.h, t.v) if x is not None]
    m = np.mean(base, axis=0) if base else np.array(i.punto.como_float())
    u = lambda pl: np.array([float(c) for c in pl.normal]) / np.linalg.norm([float(c) for c in pl.normal])  # noqa: E731
    w = u(p) + u(q)
    if np.linalg.norm(w) < 1e-6:
        w = u(p)
    w = w / np.linalg.norm(w) * 40
    if (m + w)[1] < 0 or (m + w)[2] < 0:  # que quede en el primer diedro si se puede
        w = -w
    a_ = Punto.de(tuple(round(float(c), 1) for c in m + w), "A")
    try:
        f1 = g.interseccion_recta_plano(g.recta_perpendicular_a_plano_por_punto(a_, p), p).con_nombre("F1")
        f2 = g.interseccion_recta_plano(g.recta_perpendicular_a_plano_por_punto(a_, q), q).con_nombre("F2")
    except DiedricoError:
        return []
    n1 = Recta(a_, tuple(f1.v - a_.v), "n1", referencias=(a_,))
    n2 = Recta(a_, tuple(f2.v - a_.v), "n2", referencias=(a_,))
    return [a_, n1, n2, f1, f2] + _triangulo_en_vm([a_, f1, f2])


CATALOGO["trazas_plano"].auxiliares = _aux_trazas_plano
CATALOGO["angulo_recta_plano"].auxiliares = _aux_angulo_recta_plano
CATALOGO["angulo_planos"].auxiliares = _aux_angulo_planos
