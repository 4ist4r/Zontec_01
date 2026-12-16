"""Operaciones con la esfera: dada por centro y radio, tangente a un plano, y su
sección plana (la operación seccion_plana sirve también para esferas)."""

from __future__ import annotations

import numpy as np

from ..geometria import primitivas as g
from ..geometria.entidades import Recta
from ..geometria.errores import CasoDegenerado
from . import verificacion as v
from .registro import CATALOGO, TIPOS, Operacion, registrar
from .registro_figuras import _altura_en_vm


def _pt(p) -> np.ndarray:
    return np.array(p.como_float(), dtype=float)


def _verif_esfera(a, e: g.Esfera):
    return [v.comprobar("el radio es positivo", 0.0 if float(e.radio) > 0 else 1.0)]


def _verif_tangente(a, e: g.Esfera):
    o, plano = a
    n = np.array([float(c) for c in plano.normal])
    w = _pt(e.tangencia) - _pt(o)
    return [v.valor_igual("el radio es la distancia del centro al plano", float(e.radio), v.dist_punto_plano(o, plano)),
            v.punto_en_plano(e.tangencia, plano, "el punto de tangencia T"),
            v.comprobar("OT es perpendicular al plano",
                        float(np.linalg.norm(np.cross(w, n)) / (np.linalg.norm(w) * np.linalg.norm(n))))]


def _aux_tangente(a, e: g.Esfera):
    """Construcción del radio: la perpendicular al plano por O, su pie T (punto de tangencia) y
    el radio OT en verdadera magnitud sobre el abatimiento de su plano proyectante."""
    try:
        return _altura_en_vm(e.tangencia, a[0], "T")
    except CasoDegenerado:
        return [e.tangencia]


registrar(Operacion(
    "esfera", ("punto", "numero"), g.esfera,
    "Esfera de centro y radio dados.",
    _verif_esfera,
))
registrar(Operacion(
    "esfera_tangente_a_plano", ("punto", "plano"), g.esfera_tangente_a_plano,
    "Esfera de centro dado tangente a un plano: radio = distancia del centro al plano; T = punto de tangencia.",
    _verif_tangente,
    auxiliares=_aux_tangente,
))


# ---------------------------------------------------------------- sección plana de la esfera
def _verif_seccion_esfera(a, s: g.SeccionEsfera):
    e, plano = a
    o = _pt(e.centro)
    r = float(e.radio)
    en_plano = max(v.dist_punto_plano(p, plano) for p in s.poligono.vertices)
    en_esfera = max(abs(np.linalg.norm(_pt(p) - o) - r) for p in s.poligono.vertices)
    return [v.comprobar(f"los {len(s.poligono.vertices)} puntos de la sección están en el plano", en_plano),
            v.comprobar("y sobre la esfera", en_esfera, 1e-4),
            v.valor_igual("radio de la sección = √(r² − d²)", float(s.radio),
                          float(np.sqrt(max(r**2 - v.dist_punto_plano(e.centro, plano) ** 2, 0))))]


def _aux_seccion_esfera(a, s: g.SeccionEsfera):
    """El centro C de la circunferencia de sección y, si no coincide con O, la perpendicular OC."""
    e = a[0]
    out = [s.centro]
    if not s.centro.coincide(e.centro):
        out.insert(0, Recta(e.centro, tuple(s.centro.v - e.centro.v), "", referencias=(e.centro,)))
    return out


_op = CATALOGO["seccion_plana"]
_f, _verif, _aux = _op.funcion, _op.verificar, _op.auxiliares
_op.funcion = lambda s, p: g.seccion_esfera(s, p) if isinstance(s, g.Esfera) else _f(s, p)
_op.verificar = lambda a, s: _verif_seccion_esfera(a, s) if isinstance(s, g.SeccionEsfera) else _verif(a, s)
_op.auxiliares = lambda a, s: _aux_seccion_esfera(a, s) if isinstance(s, g.SeccionEsfera) else _aux(a, s)
_op.descripcion = "Sección que produce un plano en un poliedro, un sólido de revolución o una esfera."
TIPOS["poliedro"] = (*TIPOS["poliedro"], g.Esfera)
