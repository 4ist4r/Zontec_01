"""Paso de coordenadas 3D (x, y, z) a la lámina.

La LT es horizontal. Con escala s:
    proyección horizontal  a  = (ox + s·(x − x0),  y_lt − s·y)
    proyección vertical    a' = (ox + s·(x − x0),  y_lt + s·z)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Ventana:
    """Región del espacio que se representa (en mm reales)."""

    x0: float
    x1: float
    arriba: float  # lo que cabe por encima de la LT (cotas positivas / alejamientos negativos)
    abajo: float  # lo que cabe por debajo (alejamientos positivos / cotas negativas)


@dataclass
class Proyector:
    ventana: Ventana
    s: float  # escala (1 = 1:1)
    ox: float  # abscisa en la lámina que corresponde a x0
    y_lt: float  # ordenada de la LT en la lámina

    def xh(self, x: float) -> float:
        return self.ox + self.s * (x - self.ventana.x0)

    def horizontal(self, p) -> tuple[float, float]:
        x, y, _ = _xyz(p)
        return self.xh(x), self.y_lt - self.s * y

    def vertical(self, p) -> tuple[float, float]:
        x, _, z = _xyz(p)
        return self.xh(x), self.y_lt + self.s * z

    def en_lt(self, x: float) -> tuple[float, float]:
        return self.xh(x), self.y_lt


def _xyz(p) -> tuple[float, float, float]:
    if hasattr(p, "como_float"):
        return p.como_float()
    return float(p[0]), float(p[1]), float(p[2])


def recortar(p0: np.ndarray, d: np.ndarray, t0: float, t1: float, restricciones) -> tuple[float, float] | None:
    """Recorta el tramo p0 + t·d, t ∈ [t0, t1] a las restricciones
    lo ≤ a·X ≤ hi (Liang–Barsky generalizado). Devuelve None si queda vacío."""
    for a, lo, hi in restricciones:
        a = np.asarray(a, dtype=float)
        val = float(a @ p0)
        ritmo = float(a @ d)
        if abs(ritmo) < 1e-12:
            if val < lo - 1e-9 or val > hi + 1e-9:
                return None
            continue
        ta, tb = (lo - val) / ritmo, (hi - val) / ritmo
        t0 = max(t0, min(ta, tb))
        t1 = min(t1, max(ta, tb))
        if t0 > t1 + 1e-12:
            return None
    return (t0, t1) if t1 - t0 > 1e-9 else None
