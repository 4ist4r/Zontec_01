"""Operaciones que aparecen en los exámenes PEvAU y no son una sola primitiva:
esfera por centro y un punto, pirámide con el vértice en un plano dado y octaedro
dado por una diagonal con un vértice en un plano de proyección."""

from __future__ import annotations

import numpy as np
import sympy as sp

from ..geometria import primitivas as g
from ..geometria.entidades import PH, PV, Plano, Punto, Recta
from ..geometria.errores import CasoDegenerado
from . import verificacion as v
from .registro import Operacion, registrar
from .registro_figuras import _verif_regular_poliedro


def _pt(p) -> np.ndarray:
    return np.array(p.como_float(), dtype=float)


# ---------------------------------------------------------------- esfera de centro O que pasa por A
def esfera_por_punto(centro: Punto, punto: Punto) -> g.Esfera:
    return g.esfera(centro, g.distancia_punto_punto(centro, punto))


registrar(Operacion(
    "esfera_por_punto", ("punto", "punto"), esfera_por_punto,
    "Esfera de centro dado que pasa por un punto (radio = la distancia OA).",
    lambda a, e: [v.valor_igual("el radio es OA", float(e.radio), float(np.linalg.norm(_pt(a[1]) - _pt(a[0]))))],
))


# ---------------------------------------------------------------- pirámide con el vértice en un plano
def piramide_vertice_en_plano(base: g.Poligono, plano: Plano) -> g.Poliedro:
    """Pirámide recta cuyo vértice es el punto en que la perpendicular a la base por su centro
    corta al plano dado (p. ej. «vértice situado en el plano horizontal de proyección»)."""
    pb = g.plano_del_poligono(base)
    o = g.centroide(base.vertices)
    eje = Recta(o, tuple(pb.normal), "")
    try:
        vert = g.interseccion_recta_plano(eje, plano)
    except Exception as exc:  # noqa: BLE001
        raise CasoDegenerado("El eje de la pirámide no corta al plano del vértice.") from exc
    if g.pertenece_punto_plano(vert, pb):
        raise CasoDegenerado("El vértice quedaría en el plano de la base.")
    return g.piramide_oblicua(base, vert.con_nombre("V"))


def _verif_piramide_plano(a, p: g.Poliedro):
    base, plano = a
    vert = p.vertices[-1]
    o = _pt(g.centroide(base.vertices))
    n = np.array([float(c) for c in g.plano_del_poligono(base).normal])
    w = _pt(vert) - o
    return [v.punto_en_plano(vert, plano, "el vértice"),
            v.comprobar("el vértice está en la perpendicular a la base por su centro",
                        float(np.linalg.norm(np.cross(w, n)) / (np.linalg.norm(w) * np.linalg.norm(n))))]


registrar(Operacion(
    "piramide_vertice_en_plano", ("poligono", "plano"), piramide_vertice_en_plano,
    "Pirámide recta de base dada con el vértice en un plano (la altura sale de cortar el eje con ese plano).",
    _verif_piramide_plano,
))


# ---------------------------------------------------------------- octaedro por una diagonal
def octaedro_por_diagonal(e: Punto, f: Punto, vertice_en: str = "PV", lado: str = "izquierda") -> g.Poliedro:
    """Octaedro regular del que EF es una diagonal. El cuadrado central está en el plano
    perpendicular a EF por su punto medio M y sus vértices a |EF|/2 de M; el primer vértice
    se sitúa en el plano de proyección pedido (PV: alejamiento 0, PH: cota 0), a la izquierda
    (menor abscisa) o a la derecha."""
    m = Punto.desde_vector((e.v + f.v) / 2)
    d = f.v - e.v
    r2 = d.dot(d) / 4
    pi = Plano(tuple(d), d.dot(m.v))
    proy = PV if vertice_en == "PV" else PH
    corte = g.interseccion_planos(pi, proy)  # recta del plano central en el plano de proyección
    # puntos de la recta a distancia r de M
    p0, u = corte.punto.v, sp.Matrix(corte.direccion)
    w = p0 - m.v
    a_, b_, c_ = u.dot(u), 2 * u.dot(w), w.dot(w) - r2
    disc = sp.radsimp(b_ ** 2 - 4 * a_ * c_)
    if float(disc) < 0:
        raise CasoDegenerado(f"El cuadrado central no llega al {vertice_en}: ningún vértice puede estar en él.")
    sols = [p0 + u * (-b_ + s * sp.sqrt(disc)) / (2 * a_) for s in (1, -1)]
    sols.sort(key=lambda q: float(q[0]))
    va = Punto.desde_vector((sols[0] if lado == "izquierda" else sols[-1]).applyfunc(sp.radsimp))
    cuadrado = g.poligono_regular_por_centro(m, va, pi, 4)
    oct_ = g.octaedro_regular(cuadrado)
    # los dos vértices fuera del cuadrado son exactamente E y F
    verts = list(oct_.vertices)
    for k in (4, 5):
        verts[k] = e if np.linalg.norm(_pt(verts[k]) - _pt(e)) < np.linalg.norm(_pt(verts[k]) - _pt(f)) else f
    oct_.vertices = verts
    return oct_


def _verif_octaedro_diagonal(a, o: g.Poliedro):
    e, f = a
    comps = _verif_regular_poliedro(a, o)
    pts = [_pt(p) for p in o.vertices]
    comps.append(v.comprobar("E y F son vértices opuestos",
                             min(np.linalg.norm(p - _pt(e)) for p in pts) + min(np.linalg.norm(p - _pt(f)) for p in pts)))
    return comps


registrar(Operacion(
    "octaedro_por_diagonal", ("punto", "punto"), octaedro_por_diagonal,
    "Octaedro regular dado por una diagonal EF, con un vértice del cuadrado central en el PV o el PH "
    "(opciones vertice_en: PV/PH y lado: izquierda/derecha).",
    _verif_octaedro_diagonal,
    opciones={"vertice_en": ("PV", "PH"), "lado": ("izquierda", "derecha")},
))


# ---------------------------------------------------------------- polígono por centro y radio con lados horizontales
def poligono_regular_por_centro_y_radio(centro: Punto, plano: Plano, n_lados, radio) -> g.Poligono:
    """Polígono regular de n lados en el plano, de centro y radio (de la circunferencia circunscrita)
    dados, girado de forma que dos de sus lados sean horizontales (paralelos a la traza horizontal)."""
    from ..geometria.numeros import a_exacto

    n = int(a_exacto(n_lados))
    r = a_exacto(radio)
    nn = sp.Matrix(plano.normal)
    u = sp.Matrix([nn[1], -nn[0], 0])  # dirección horizontal del plano (perpendicular a la normal, cota constante)
    if u.dot(u) == 0:
        raise CasoDegenerado("El plano es horizontal: todos sus lados son horizontales.")
    if float(u[0]) > 0 or (float(u[0]) == 0 and float(u[1]) > 0):
        u = -u  # hacia la izquierda: el primer vértice queda a la izquierda del centro
    u = u / sp.sqrt(u.dot(u))
    w = nn.cross(u)
    w = w / sp.sqrt(w.dot(w))
    if float(w[2]) < 0:
        w = -w
    theta0 = sp.Mod(-sp.pi / 2 - sp.pi / n, 2 * sp.pi / n)
    vertice = centro.v + r * (sp.cos(theta0) * u + sp.sin(theta0) * w)
    return g.poligono_regular_por_centro(centro, Punto.desde_vector(vertice.applyfunc(sp.radsimp)), plano, n)


def _verif_por_centro_y_radio(a, pol: g.Poligono):
    o, plano, _, radio = a
    pts = [_pt(p) for p in pol.vertices]
    c = _pt(o)
    lados_h = sum(1 for i in range(len(pts)) if abs(pts[(i + 1) % len(pts)][2] - pts[i][2]) < 1e-6)
    return ([v.punto_en_plano(p, plano, f"el vértice {p.nombre or ''}".strip()) for p in pol.vertices]
            + [v.valor_igual("los vértices están a la distancia del radio", max(np.linalg.norm(p - c) for p in pts),
                             float(radio)),
               v.comprobar("dos lados son horizontales", 0.0 if lados_h >= 2 else 1.0)])


registrar(Operacion(
    "poligono_regular_por_centro_y_radio", ("punto", "plano", "numero", "numero"), poligono_regular_por_centro_y_radio,
    "Polígono regular en un plano dado su centro y el radio de la circunferencia circunscrita, con dos lados "
    "horizontales.",
    _verif_por_centro_y_radio,
))


# ---------------------------------------------------------------- punto de un plano por una proyección
def punto_de_plano(plano: Plano, x, valor, dado: str = "alejamiento") -> Punto:
    """Punto del plano de abscisa x y alejamiento (o cota) dado: la otra coordenada sale del plano."""
    nx, ny, nz = plano.normal
    if dado == "alejamiento":
        if nz == 0:
            raise CasoDegenerado("El plano es perpendicular al PH: con el alejamiento no se sabe la cota.")
        return Punto.de((x, valor, (plano.d - nx * x - ny * valor) / nz))
    if ny == 0:
        raise CasoDegenerado("El plano es perpendicular al PV: con la cota no se sabe el alejamiento.")
    return Punto.de((x, (plano.d - nx * x - nz * valor) / ny, valor))


def _aux_punto_de_plano(a, p: Punto):
    """La recta del plano por el punto: frontal u horizontal, la que tenga traza en el otro plano."""
    t = g.trazas_plano(a[0])
    out = []
    for guia, campo in ((t.vertical, "h"), (t.horizontal, "v")):
        if guia is not None:
            r = Recta(p, guia.direccion, "")
            tr = g.trazas_recta(r)
            if getattr(tr, campo) is not None:
                return [r, g.TrazasRecta(r, tr.h if campo == "h" else None, tr.v if campo == "v" else None)]
    return out


registrar(Operacion(
    "punto_de_plano", ("plano", "numero", "numero"), punto_de_plano,
    "Punto de un plano dado por su abscisa y su alejamiento o su cota (opción dado).",
    lambda a, p: [v.punto_en_plano(p, a[0], "el punto hallado")],
    auxiliares=_aux_punto_de_plano,
    opciones={"dado": ("alejamiento", "cota")},
))


# ---------------------------------------------------------------- cono y cilindro de revolución sobre un plano
def _redondo(tipo: str):
    def construir(centro: Punto, plano: Plano, radio, altura) -> g.SolidoRevolucion:
        if not g.pertenece_punto_plano(centro, plano):
            raise CasoDegenerado("El centro de la base no está en el plano de la base.")
        n = plano.n
        # hacia arriba (o hacia delante, si la base está en un plano perpendicular al PH)
        signo = n[2] if n[2] != 0 else n[1] if n[1] != 0 else n[0]
        return g.solido_revolucion(tipo, centro, tuple(n if float(signo) > 0 else -n), radio, 0, altura)
    return construir


def _verif_redondo(a, s: g.SolidoRevolucion):
    centro, plano, radio, altura = a
    n = np.array([float(c) for c in plano.normal])
    k = np.array([float(c) for c in s.eje])
    return [v.punto_en_plano(centro, plano, "el centro de la base"),
            v.valor_igual("el radio de la base", float(s.radio_base), float(radio)),
            v.valor_igual("la altura", float(s.altura), float(altura)),
            v.comprobar("el eje es perpendicular a la base",
                        float(np.linalg.norm(np.cross(n, k)) / (np.linalg.norm(n) * np.linalg.norm(k))))]


for _nombre in ("cono", "cilindro"):
    registrar(Operacion(
        f"{_nombre}_recto", ("punto", "plano", "numero", "numero"), _redondo(_nombre),
        f"{_nombre.capitalize()} de revolución: centro de la base, plano de la base, radio y altura.",
        _verif_redondo,
    ))
