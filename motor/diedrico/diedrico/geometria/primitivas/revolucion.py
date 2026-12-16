"""Sólidos de revolución (cono, tronco de cono, cilindro) y sus secciones planas.

Las curvas (circunferencias, cónicas de sección) no tienen una expresión
exacta cómoda con los datos medidos, así que se calculan muestreando las
generatrices en coma flotante, con suficiente densidad para dibujar (cada 2°)
e incluyendo siempre los puntos notables (generatrices de contorno y cortes
con las bases).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import sympy as sp

from ..entidades import Plano, Punto
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_vector_nulo, vector
from .figuras import Poligono

MUESTRAS = 180  # generatrices (múltiplo de 4: incluye las de contorno en ejes paralelos a x e y)


def _f(p) -> np.ndarray:
    return np.array([float(c) for c in p], dtype=float)


def _punto(v: np.ndarray, nombre: str | None = None) -> Punto:
    """Punto a partir de coma flotante (redondeado a la micra)."""
    return Punto.de([round(float(c), 6) for c in v], nombre)


@dataclass(eq=False)
class SolidoRevolucion:
    tipo: str  # "cono" | "tronco_cono" | "cilindro"
    centro_base: Punto
    eje: tuple  # dirección del eje, de la base a la tapa (exacta)
    radio_base: sp.Expr
    radio_superior: sp.Expr  # 0 en el cono
    altura: sp.Expr
    nombre: str | None = None

    # ---------------------------------------------------------------- geometría en coma flotante
    @property
    def k(self) -> np.ndarray:
        k = _f(self.eje)
        return k / np.linalg.norm(k)

    def base_local(self) -> tuple[np.ndarray, np.ndarray]:
        """Dos direcciones unitarias perpendiculares al eje. e1 se elige lo más
        paralela posible a la LT (x), para que las generatrices de contorno de
        un eje vertical caigan en φ = 0 y π."""
        k = self.k
        ref = np.array([1.0, 0, 0]) if abs(k[0]) < 0.9 else np.array([0, 1.0, 0])
        e1 = ref - (ref @ k) * k
        e1 /= np.linalg.norm(e1)
        return e1, np.cross(k, e1)

    @property
    def c0(self) -> np.ndarray:
        return _f(self.centro_base.v)

    @property
    def c1(self) -> np.ndarray:
        return self.c0 + float(self.altura) * self.k

    def punto_base(self, phi: float) -> np.ndarray:
        e1, e2 = self.base_local()
        return self.c0 + float(self.radio_base) * (math.cos(phi) * e1 + math.sin(phi) * e2)

    def punto_tapa(self, phi: float) -> np.ndarray:
        e1, e2 = self.base_local()
        return self.c1 + float(self.radio_superior) * (math.cos(phi) * e1 + math.sin(phi) * e2)

    def normal_lateral(self, phi: float) -> np.ndarray:
        """Normal exterior de la superficie lateral en la generatriz φ."""
        e1, e2 = self.base_local()
        radial = math.cos(phi) * e1 + math.sin(phi) * e2
        return float(self.altura) * radial + (float(self.radio_base) - float(self.radio_superior)) * self.k

    def radio_en(self, p: np.ndarray) -> tuple[float, float]:
        """(distancia de p al eje, radio del sólido a la altura de p)."""
        w = p - self.c0
        t = float(w @ self.k)
        r = float(self.radio_base) + (float(self.radio_superior) - float(self.radio_base)) * t / float(self.altura)
        return float(np.linalg.norm(w - t * self.k)), r

    def generatrices_contorno(self, mirada: np.ndarray) -> list[float]:
        """Ángulos φ de las generatrices de contorno vistas desde la dirección
        `mirada` (la normal lateral es perpendicular a ella)."""
        e1, e2 = self.base_local()
        h = float(self.altura)
        a, b = h * (e1 @ mirada), h * (e2 @ mirada)
        c = (float(self.radio_base) - float(self.radio_superior)) * (self.k @ mirada)
        rho = math.hypot(a, b)
        if rho < 1e-12 or abs(c) > rho:
            return []  # la vista va en la dirección del eje: el contorno es la circunferencia mayor
        base = math.atan2(b, a)
        delta = math.acos(-c / rho)
        return [(base + delta) % (2 * math.pi), (base - delta) % (2 * math.pi)]


def solido_revolucion(tipo: str, centro_base: Punto, eje, radio_base, radio_superior, altura) -> SolidoRevolucion:
    if tipo not in ("cono", "tronco_cono", "cilindro"):
        raise DatosInvalidos("Tipo de sólido no válido (cono, tronco_cono o cilindro).")
    k = vector(eje)
    if es_vector_nulo(k):
        raise DatosInvalidos("El eje del sólido no puede ser nulo.")
    rb, h = a_exacto(radio_base), a_exacto(altura)
    rs = sp.Integer(0) if tipo == "cono" else rb if tipo == "cilindro" else a_exacto(radio_superior)
    if float(rb) <= 0 or float(h) <= 0 or float(rs) < 0:
        raise DatosInvalidos("Radios y altura deben ser positivos.")
    if tipo == "tronco_cono" and abs(float(rs) - float(rb)) < 1e-9:
        raise DatosInvalidos("Un tronco de cono con los dos radios iguales es un cilindro.")
    return SolidoRevolucion(tipo, centro_base, tuple(k), rb, rs, h)


# ---------------------------------------------------------------- sección
@dataclass(eq=False)
class SeccionCurva:
    """Sección plana de un sólido de revolución: un polígono de muchos lados
    (la curva muestreada más los tramos rectos en las bases)."""

    solido: SolidoRevolucion
    plano: Plano
    poligono: Poligono  # vértices ordenados (con curva=True)
    superficie: list  # para cada lado k→k+1: ("lateral", φ_medio) | ("base", None) | ("tapa", None)


def seccion_revolucion(s: SolidoRevolucion, plano: Plano) -> SeccionCurva:
    n = _f(plano.normal)
    d = float(plano.d)
    f = lambda p: float(n @ p - d)  # noqa: E731
    puntos: list[tuple[np.ndarray, str, float | None]] = []
    angulos = [2 * math.pi * i / MUESTRAS for i in range(MUESTRAS)]
    # añadir las generatrices de contorno de las dos vistas, para no perder los puntos notables
    for mirada in (np.array([0, 0, 1.0]), np.array([0, 1.0, 0])):
        angulos += s.generatrices_contorno(mirada)
    for phi in sorted(set(round(a, 12) for a in angulos)):
        b, t = s.punto_base(phi), s.punto_tapa(phi)
        fb, ft = f(b), f(t)
        if fb * ft < 0:
            u = fb / (fb - ft)
            puntos.append((b + u * (t - b), "lateral", phi))
    # cortes con las bases (cuerdas)
    for centro, radio, cara in ((s.c0, float(s.radio_base), "base"), (s.c1, float(s.radio_superior), "tapa")):
        if radio <= 0:
            continue
        dir_cuerda = np.cross(n, s.k)
        if np.linalg.norm(dir_cuerda) < 1e-12:
            continue  # plano paralelo a las bases
        dir_cuerda /= np.linalg.norm(dir_cuerda)
        # punto de la recta (plano ∩ plano de la base) más cercano al centro
        m = np.array([n, s.k, dir_cuerda])
        p0 = np.linalg.solve(m, np.array([d, s.k @ centro, dir_cuerda @ centro]))
        dist = np.linalg.norm(p0 - centro)
        if dist < radio:
            mitad = math.sqrt(radio**2 - dist**2)
            for signo in (1, -1):
                puntos.append((p0 + signo * mitad * dir_cuerda, cara, None))
    if len(puntos) < 3:
        raise CasoDegenerado("El plano no corta al sólido (o solo lo toca).")
    # orden alrededor del centro de la sección, en el plano
    pts = np.array([p for p, _, _ in puntos])
    c = pts.mean(axis=0)
    e1 = pts[0] - c
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n / np.linalg.norm(n), e1)
    orden = sorted(range(len(pts)), key=lambda i: math.atan2((pts[i] - c) @ e2, (pts[i] - c) @ e1))
    ordenados = [puntos[i] for i in orden]
    # quitar duplicados (puntos de contorno que ya estaban muestreados)
    limpios = []
    for p in ordenados:
        if not limpios or np.linalg.norm(p[0] - limpios[-1][0]) > 1e-6:
            limpios.append(p)
    if np.linalg.norm(limpios[0][0] - limpios[-1][0]) < 1e-6:
        limpios.pop()
    superficie = []
    for i in range(len(limpios)):
        a, b = limpios[i], limpios[(i + 1) % len(limpios)]
        if a[1] == b[1] == "lateral":
            superficie.append(("lateral", (a[2] + b[2]) / 2 if abs(a[2] - b[2]) < math.pi else (a[2] + b[2]) / 2 + math.pi))
        elif {a[1], b[1]} <= {"base", "lateral"} and abs(f_altura(s, a[0])) < 1e-6 and abs(f_altura(s, b[0])) < 1e-6:
            superficie.append(("base", None))
        elif a[1] in ("tapa", "lateral") and b[1] in ("tapa", "lateral") and \
                abs(f_altura(s, a[0]) - float(s.altura)) < 1e-6 and abs(f_altura(s, b[0]) - float(s.altura)) < 1e-6:
            superficie.append(("tapa", None))
        else:
            phis = [x[2] for x in (a, b) if x[2] is not None]
            superficie.append(("lateral", phis[0]) if phis else ("base", None))
    pol = Poligono(tuple(_en_plano(_punto(p), plano) for p, _, _ in limpios), curva=True)
    return SeccionCurva(s, plano, pol, superficie)


def _en_plano(p: Punto, plano: Plano) -> Punto:
    """Proyección exacta sobre el plano: el punto muestreado (en coma flotante)
    pasa a estar exactamente en él, como exige el resto del cálculo."""
    nn = plano.n.dot(plano.n)
    return Punto.desde_vector(p.v - ((plano.n.dot(p.v) - plano.d) / nn) * plano.n)


def f_altura(s: SolidoRevolucion, p: np.ndarray) -> float:
    return float((p - s.c0) @ s.k)


# ---------------------------------------------------------------- construcción gráfica
@dataclass(eq=False)
class NivelAuxiliar:
    """Plano auxiliar perpendicular al eje (horizontal si el eje es vertical):
    corta al sólido en una circunferencia y al plano secante en una recta; sus
    cortes son puntos de la sección. Es la construcción que se hace a mano."""

    solido: SolidoRevolucion
    altura: float  # desde la base, a lo largo del eje
    radio: float
    puntos: list  # Puntos de la sección en este nivel (0, 1 o 2)
    numero: int  # número del primer punto (se rotulan 1, 2, 3...)


def niveles_auxiliares(s: SolidoRevolucion, plano: Plano, n: int = 4) -> list[NivelAuxiliar]:
    """n planos auxiliares repartidos entre la cota mínima y máxima de la sección."""
    seccion = seccion_revolucion(s, plano)
    alturas = [f_altura(s, _f(p.v)) for p in seccion.poligono.vertices]
    h0, h1 = min(alturas), max(alturas)
    if h1 - h0 < 1e-6:
        return []
    nn = _f(plano.normal)
    d = float(plano.d)
    e1, e2 = s.base_local()
    out, numero = [], 1
    for i in range(1, n + 1):
        t = h0 + (h1 - h0) * i / (n + 1)
        centro = s.c0 + t * s.k
        r = float(s.radio_base) + (float(s.radio_superior) - float(s.radio_base)) * t / float(s.altura)
        # recta del plano secante en este nivel, en coordenadas (e1, e2) con origen en el centro
        a, b = nn @ e1, nn @ e2
        c = d - nn @ centro
        norma = math.hypot(a, b)
        if norma < 1e-12:
            continue  # plano perpendicular al eje: no corta al nivel en una recta
        dist = c / norma
        if abs(dist) > r:
            continue
        base = dist * np.array([a, b]) / norma
        dir_ = np.array([-b, a]) / norma
        mitad = math.sqrt(max(r * r - dist * dist, 0.0))
        puntos = []
        for signo in (1, -1) if mitad > 1e-9 else (1,):
            q = base + signo * mitad * dir_
            puntos.append(_en_plano(_punto(centro + q[0] * e1 + q[1] * e2), plano))
        out.append(NivelAuxiliar(s, t, r, puntos, numero))
        numero += len(puntos)
    return out
