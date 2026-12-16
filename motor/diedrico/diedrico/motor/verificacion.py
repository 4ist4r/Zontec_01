"""Verificación numérica independiente de los resultados.

Las primitivas calculan en aritmética exacta; aquí se comprueban los
resultados en coma flotante con fórmulas distintas a las usadas para
obtenerlos, de modo que un error de programación salte a la vista.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..geometria.entidades import Plano, Punto, Recta

TOL = 1e-6  # mm


@dataclass
class Comprobacion:
    descripcion: str
    ok: bool
    detalle: str = ""

    def __str__(self) -> str:
        marca = "OK " if self.ok else "FALLO"
        extra = f" ({self.detalle})" if self.detalle else ""
        return f"[{marca}] {self.descripcion}{extra}"


def _v(p: Punto) -> np.ndarray:
    return np.array(p.como_float(), dtype=float)


def _n(plano: Plano) -> tuple[np.ndarray, float]:
    return np.array([float(c) for c in plano.normal]), float(plano.d)


def dist_punto_plano(p: Punto, plano: Plano) -> float:
    n, d = _n(plano)
    return abs(n @ _v(p) - d) / np.linalg.norm(n)


def dist_punto_recta(p: Punto, r: Recta) -> float:
    u = np.array([float(c) for c in r.direccion])
    w = _v(p) - _v(r.punto)
    return float(np.linalg.norm(np.cross(w, u)) / np.linalg.norm(u))


def comprobar(descripcion: str, error: float, tol: float = TOL) -> Comprobacion:
    return Comprobacion(descripcion, bool(error <= tol), f"error {error:.2e} mm")


def punto_en_plano(p: Punto, plano: Plano, np_="", npl="") -> Comprobacion:
    return comprobar(f"{np_ or p.nombre or 'punto'} está en {npl or plano.nombre or 'el plano'}",
                     dist_punto_plano(p, plano))


def punto_en_recta(p: Punto, r: Recta, np_="", nr="") -> Comprobacion:
    return comprobar(f"{np_ or p.nombre or 'punto'} está en {nr or r.nombre or 'la recta'}",
                     dist_punto_recta(p, r))


def recta_en_plano(r: Recta, plano: Plano, nr="", npl="") -> Comprobacion:
    # Dos puntos distintos de la recta deben estar en el plano.
    a = r.punto
    largo = sum(float(c) ** 2 for c in r.direccion) ** 0.5
    b = r.punto_en(100 / largo)  # a 100 mm: con datos medidos, la dirección puede tener componentes enormes
    err = max(dist_punto_plano(a, plano), dist_punto_plano(b, plano))
    return comprobar(f"{nr or r.nombre or 'la recta'} está contenida en {npl or plano.nombre or 'el plano'}", err)


def valor_igual(descripcion: str, a: float, b: float) -> Comprobacion:
    return comprobar(descripcion, abs(float(a) - float(b)))
