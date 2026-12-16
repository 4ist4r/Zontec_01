"""Operaciones con datos gráficos incompletos, como los que dan los exámenes: una sola traza y un ángulo, una traza
abatida, un punto del que se ve una proyección...

Lo que está dibujado pero no define todavía un elemento del espacio es un `Dibujado`. Las posiciones vienen medidas
de la lámina (décimas de mm), así que los planos y puntos que se calculan aquí se guardan con números racionales
(error < 1e-9 mm) para que el resto de la cadena, exacta, vaya rápida; los puntos quedan exactamente en su plano."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import sympy as sp

from ..geometria import primitivas as g
from ..geometria.entidades import PH, PV, Plano, Punto, Recta, Segmento
from ..geometria.errores import CasoDegenerado, DatosInvalidos
from . import verificacion as v
from .registro import TIPOS, Operacion, registrar


@dataclass(eq=False)
class Dibujado:
    """Un trazo de la lámina que aún no determina su elemento: la traza o la proyección de algo."""

    de: str  # nombre del elemento (P, O, R)
    que: str  # "traza" | "punto" | "recta"
    en: str  # "h" (planta), "v" (alzado) o "a" (abatido sobre el PH)
    p: tuple  # uno o dos puntos (x, alejamiento) o (x, cota)
    nombre: str | None = None

    @property
    def rotulo(self) -> str:
        if self.en == "a":
            return f"({self.de}')" if self.que == "traza" else f"({self.de})"
        base = self.de if self.que == "traza" else self.de.lower()
        return base + ("'" if self.en == "v" else "")

    def en_el_espacio(self) -> list[np.ndarray]:
        return [np.array([x, 0.0, c]) if self.en == "v" else np.array([x, c, 0.0]) for x, c in self.p]


TIPOS["dibujado"] = Dibujado
TIPOS["solido"] = (g.Poliedro, g.SolidoRevolucion, g.Esfera)


def crear_dibujado(nombre: str, spec: dict) -> Dibujado:
    try:
        p = tuple((float(x), float(y)) for x, y in spec["p"])
        d = Dibujado(spec["de"], spec["que"], spec["en"], p, nombre)
    except (KeyError, TypeError, ValueError) as exc:
        raise DatosInvalidos(f"Dato '{nombre}': un trazo dibujado necesita 'de', 'que', 'en' y 'p'") from exc
    if len(p) != (1 if d.que == "punto" else 2) or d.en not in "hva":
        raise DatosInvalidos(f"Dato '{nombre}': número de puntos o proyección no válidos")
    return d


# ---------------------------------------------------------------- utilidades
def _q(x: float) -> sp.Rational:
    return sp.Rational(round(float(x) * 10**9), 10**9)


def _cruz(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _f(p) -> np.ndarray:
    return np.array(p.como_float(), dtype=float)


def _n(plano: Plano) -> np.ndarray:
    n = np.array([float(c) for c in plano.normal])
    return n / np.linalg.norm(n)


def _en_plano(q, plano: Plano, nombre: str | None = None) -> Punto:
    """Punto racional, a menos de 1e-9 mm de q y exactamente en el plano."""
    n = [sp.Rational(c) for c in plano.normal]
    k = max(range(3), key=lambda i: abs(float(n[i])))
    c = [_q(x) for x in q]
    c[k] = (plano.d - sum(n[i] * c[i] for i in range(3) if i != k)) / n[k]
    return Punto.de(c, nombre)


def _racional(plano: Plano) -> Plano:
    """El mismo plano (a 1e-9) con coeficientes racionales, si no los tenía."""
    if all(sp.sympify(c).is_Rational for c in (*plano.normal, plano.d)):
        return plano
    n = _n(plano)
    d = float(plano.d) / np.linalg.norm([float(c) for c in plano.normal])
    return Plano(tuple(_q(c) for c in n), _q(d), plano.nombre, plano.referencias)


def _plano(p, q, r) -> Plano:
    return g.plano_por_tres_puntos(*(Punto.de([_q(x) for x in s]) for s in (p, q, r)))


def _exigir(d: Dibujado, que: str, en: str):
    if d.que != que or d.en not in en:
        raise DatosInvalidos(f"{d.rotulo} no es la {que} que hace falta")


def _seg(a, b, nombre: str = "") -> Segmento:
    return Segmento(Punto.de([_q(x) for x in a]), Punto.de([_q(x) for x in b]), nombre, "abatido")


def _angulo_dibujado(plano: Plano) -> float | None:
    """Ángulo (grados) que forman en el papel las dos trazas vistas, desde su corte con la LT."""
    n = _n(plano)
    if abs(n[0]) < 1e-9:
        return None
    h = np.array([-n[1], n[0]]) * np.sign(n[0])  # hacia delante (alejamiento > 0)
    w = np.array([-n[2], n[0]]) * np.sign(n[0])  # hacia arriba (cota > 0)
    cos = (h[0] * w[0] - h[1] * w[1]) / np.linalg.norm(h) / np.linalg.norm(w)
    return float(np.degrees(np.arccos(np.clip(cos, -1, 1))))


# ---------------------------------------------------------------- plano por una traza y un ángulo
def plano_por_traza_y_angulo(traza: Dibujado, grados, con: str = "", trazas: str = "") -> Plano:
    _exigir(traza, "traza", "hv")
    a, b = traza.en_el_espacio()
    u = (b - a) / np.linalg.norm(b - a)
    ref = con or ("PH" if traza.en == "h" else "PV")
    m = np.array([0, 0, 1.0]) if ref == "PH" else np.array([0, 1.0, 0])
    e1 = m - (m @ u) * u
    if np.linalg.norm(e1) < 1e-9:
        raise CasoDegenerado("La traza es perpendicular al plano con el que se da el ángulo.")
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    c = np.cos(np.radians(float(grados))) / (m @ e1)
    if c > 1 + 1e-9:
        raise CasoDegenerado(f"Ningún plano con esa traza puede formar {float(grados):g}° con el {ref}.")
    s = np.sqrt(max(0.0, 1 - c * c))
    sol = []
    for signo in (1, -1):
        n = c * e1 + signo * s * e2
        w = np.cross(n, u)  # dirección del plano perpendicular a la traza
        sol.append(_plano(a, b, a + 50 * w / np.linalg.norm(w)))
    x = [_angulo_dibujado(p) for p in sol]
    if x[0] is None:  # paralelo a la LT: la otra traza, en la parte vista
        otro = 2 if traza.en == "h" else 1
        return next((p for p in sol if float(p.d) * float(p.normal[otro]) > 0), sol[0])
    return sol[int(np.argmax(x) if trazas == "obtuso" else np.argmin(x))]


def _verif_angulo(a, p: Plano):
    traza, grados = a[0], float(a[1])
    real = min((abs(np.degrees(np.arccos(min(1, abs(_n(p) @ m)))) - grados) for m in ([0, 0, 1], [0, 1, 0])))
    n, d = _n(p), float(p.d) / np.linalg.norm([float(c) for c in p.normal])
    return [v.comprobar("el plano forma el ángulo pedido (grados)", float(real)),
            v.comprobar("el plano contiene a la traza dada", max(abs(n @ q - d) for q in traza.en_el_espacio()))]


def _aux_angulo(a, p: Plano):
    """El triángulo rectángulo con el ángulo dado: en la dirección de máxima pendiente (o inclinación), con un
    vértice en la LT. Su altura es la cota (o el alejamiento) del punto de la otra traza."""
    traza = a[0]
    q0, q1 = traza.en_el_espacio()
    u = (q1 - q0) / np.linalg.norm(q1 - q0)
    n, d = [float(c) for c in p.normal], float(p.d)
    eje = 2 if traza.en == "h" else 1
    if abs(n[0]) < 1e-9 or abs(n[eje]) < 1e-9:
        x = (q0[0] + q1[0]) / 2
    else:
        x0 = d / n[0]
        otro = np.array([-n[eje], n[0]]) * np.sign(n[0])
        x = x0 + (30 if otro[0] > 0 else -30)
    w = np.array([x, 0.0, 0.0])
    pie = q0 + ((w - q0) @ u) * u
    alto = (d - n[0] * x) / n[eje]
    base = pie - w
    if np.linalg.norm(base) < 1e-6:
        return []
    normal = np.array([0, 0, 1.0]) if traza.en == "h" else np.array([0, 1.0, 0])
    punta = w + np.cross(normal, base) / np.linalg.norm(base) * abs(alto)
    v2 = w.copy()
    v2[eje] = alto
    return [_seg(w, pie), _seg(w, punta, f"{abs(alto):.0f}"), _seg(pie, punta), Punto.de([_q(c) for c in v2], "N")]


registrar(Operacion(
    "plano_por_traza_y_angulo", ("dibujado", "numero"), plano_por_traza_y_angulo,
    "Plano dado por una traza y el ángulo que forma con el PH o el PV (opciones con y trazas: agudo/obtuso).",
    _verif_angulo, auxiliares=_aux_angulo, opciones={"con": ("PH", "PV"), "trazas": ("agudo", "obtuso")}))


# ---------------------------------------------------------------- plano por su traza y la otra abatida
def _abatida(traza: Dibujado, ab: Dibujado):
    """Vértice en la LT, y un punto (V) de la traza abatida con su pie en la charnela, v en la LT y la cota."""
    (a, b), (c, e) = traza.en_el_espacio(), ab.en_el_espacio()
    x0 = min((a, b), key=lambda q: abs(q[1]))
    fin = max((c, e), key=lambda q: abs(q[1]))
    u = (b - a) / np.linalg.norm(b - a)
    k = fin - x0
    pie = x0 + (k @ u) * u
    if abs(k @ u) < 1e-6 or abs(u[0]) < 1e-9:
        raise CasoDegenerado("Con esa traza abatida no se puede levantar el plano.")
    # v está en la LT, en la perpendicular a la charnela por el pie
    t = (k @ u) / u[0]
    w = np.array([x0[0] + t, 0.0, 0.0])
    z2 = k @ k - t * t
    if z2 <= 0:
        raise CasoDegenerado("La traza abatida no corresponde a ningún plano: (V) queda más cerca que v del vértice.")
    return x0, fin, pie, w, float(np.sqrt(z2))


def plano_por_traza_abatida(traza: Dibujado, abatida: Dibujado) -> Plano:
    _exigir(traza, "traza", "h")
    _exigir(abatida, "traza", "a")
    x0, _, _, w, z = _abatida(traza, abatida)
    a, b = traza.en_el_espacio()
    return _plano(a, b, [w[0], 0, z])


def _verif_abatida(a, p: Plano):
    x0, fin, pie, w, z = _abatida(*a)
    v1 = np.array([w[0], 0, z])
    return [v.valor_igual("la traza vertical conserva su longitud al abatirla", float(np.linalg.norm(v1 - x0)),
                          float(np.linalg.norm(fin - x0))),
            v.valor_igual("V y (V) están a la misma distancia de la charnela", float(np.linalg.norm(v1 - pie)),
                          float(np.linalg.norm(fin - pie)))]


def _aux_abatida(a, p: Plano):
    _, fin, _, w, z = _abatida(*a)
    return [_seg(fin, w), Punto.de([_q(w[0]), 0, _q(z)], "N")]


registrar(Operacion(
    "plano_por_traza_abatida", ("dibujado", "dibujado"), plano_por_traza_abatida,
    "Plano dado por su traza horizontal y la vertical abatida sobre el PH.", _verif_abatida, auxiliares=_aux_abatida))


# ---------------------------------------------------------------- plano en que AB (en planta) es lado de un cuadrado apoyado
def plano_por_cuadrado(traza: Dibujado, a: Dibujado, b: Dibujado) -> Plano:
    """Plano de traza horizontal dada que contiene un cuadrado ABCD con CD en el PH, si se conocen a y b en planta.
    AB es paralelo a la traza, así que se ve en su tamaño: BC mide lo mismo y su proyección es la distancia de ab a P."""
    _exigir(traza, "traza", "h")
    p, q = traza.en_el_espacio()
    (pa,), (pb,) = a.en_el_espacio(), b.en_el_espacio()
    u = (q - p) / np.linalg.norm(q - p)
    lado = np.linalg.norm(pb - pa)
    if abs((pb - pa) @ u) < 0.999 * lado:
        raise CasoDegenerado("ab no es paralelo a la traza del plano: CD no puede estar en el PH.")
    m = (pa + pb) / 2
    pie = p + ((m - p) @ u) * u
    planta = np.linalg.norm(m - pie)
    if not 1e-6 < planta < lado:
        raise CasoDegenerado("La proyección del lado BC es mayor que el propio lado: no hay cuadrado.")
    return _plano(p, q, m + [0, 0, np.sqrt(lado**2 - planta**2)])


registrar(Operacion(
    "plano_por_cuadrado", ("dibujado", "dibujado", "dibujado"), plano_por_cuadrado,
    "Plano de traza horizontal dada con un cuadrado ABCD apoyado en el PH por CD, conocidas las plantas de A y B.",
    lambda a, p: [v.comprobar("el plano contiene a la traza dada", max(abs(_n(p) @ q - float(p.d) / np.linalg.norm(
        [float(c) for c in p.normal])) for q in a[0].en_el_espacio()))]))


def cuadrado_apoyado(plano: Plano, a: Dibujado, b: Dibujado) -> g.Poligono:
    """El cuadrado ABCD de `plano_por_cuadrado`, con AB exactamente paralelo a la traza y CD en ella."""
    n, u, w, _ = _giro(plano, a)
    (pa,), (pb,) = a.en_el_espacio(), b.en_el_espacio()
    u = u if (pb - pa) @ u > 0 else -u
    p0 = _f(g.trazas_plano(plano).horizontal.punto)
    m = (pa + pb) / 2
    pie = p0 + ((m - p0) @ u) * u
    s = np.linalg.norm(pb - pa)
    return g.poligono([_en_plano(pie + x * u * s / 2 + z * w * s, plano) for x, z in ((-1, 1), (1, 1), (1, 0), (-1, 0))])


def _verif_cuadrado(a, pol: g.Poligono):
    pts = [_f(p) for p in pol.vertices]
    lados = [np.linalg.norm(pts[i] - pts[i - 1]) for i in range(4)]
    medido = max(np.linalg.norm(pts[i][:2] - d.en_el_espacio()[0][:2]) for i, d in enumerate(a[1:]))
    return [v.comprobar("los cuatro lados y las dos diagonales son iguales", float(max(lados) - min(lados) + abs(
                np.linalg.norm(pts[0] - pts[2]) - np.linalg.norm(pts[1] - pts[3])))),
            v.comprobar("CD está en el PH", float(abs(pts[2][2]) + abs(pts[3][2]))),
            v.comprobar("las plantas de A y B son las dadas (0,5 mm)", float(medido), 0.5)]


registrar(Operacion(
    "cuadrado_apoyado", ("plano", "dibujado", "dibujado"), cuadrado_apoyado,
    "Cuadrado de un plano con un lado en el PH, conocidas las plantas de los extremos del otro.", _verif_cuadrado))


# ---------------------------------------------------------------- base de una pirámide por su planta
def poligono_por_planta(centro: Dibujado, vertice: Dibujado, n_lados) -> g.Poligono:
    (c,), (p,) = centro.en_el_espacio(), vertice.en_el_espacio()
    z = complex(*(p - c)[:2])
    n = int(n_lados)
    vs = [z * np.exp(2j * np.pi * k / n) for k in range(n)]
    return g.poligono([Punto.de((_q(c[0] + q.real), _q(c[1] + q.imag), 0)) for q in vs])


registrar(Operacion(
    "poligono_por_planta", ("dibujado", "dibujado", "numero"), poligono_por_planta,
    "Polígono regular en el PH por la planta de su centro y de un vértice.",
    lambda a, pol: [v.comprobar("es regular", 0.0 if g.es_regular(pol) else 1.0)]))

registrar(Operacion(
    "punto_medio_de_la_altura", ("poliedro",),
    lambda s: Punto.desde_vector((s.vertices[-1].v + g.centroide([s.vertices[i] for i in s.base]).v) / 2),
    "Punto medio de la altura de una pirámide.",
    lambda a, p: [v.valor_igual("está a media altura", 2 * float(p.z), float(a[0].vertices[-1].z + a[0].vertices[0].z))]))


# ---------------------------------------------------------------- punto de un plano por la proyección que se ve
def punto_por_proyeccion(plano: Plano, d: Dibujado) -> Punto:
    if d.que != "punto":
        raise DatosInvalidos(f"{d.rotulo} no es un punto")
    n = [sp.sympify(c) for c in plano.normal]
    x, c = (_q(k) for k in d.p[0])
    if d.en == "a":
        n_, u_, w_, f = _giro(plano, d)
        return _en_plano(f[0] + f[1] * w_, plano, d.de)
    if n[2 if d.en == "h" else 1] == 0:
        raise CasoDegenerado("El plano es proyectante: con esa proyección no se puede saber la otra.")
    if d.en == "h":
        return Punto.de((x, c, (plano.d - n[0] * x - n[1] * c) / n[2]), d.de)
    return Punto.de((x, (plano.d - n[0] * x - n[2] * c) / n[1], c), d.de)


def _giro(plano: Plano, d: Dibujado):
    """Pie en la charnela (la traza horizontal), distancia a ella y dirección de máxima pendiente hacia arriba."""
    n = _n(plano)
    u = np.cross(n, [0, 0, 1.0])
    if np.linalg.norm(u) < 1e-9:
        raise CasoDegenerado("El plano es horizontal: no hay nada que abatir.")
    u /= np.linalg.norm(u)
    w = np.cross(u, n)
    w = w if w[2] > 0 else -w
    t = g.trazas_plano(plano).horizontal
    p0 = _f(t.punto)
    (q,) = d.en_el_espacio()
    pie = p0 + ((q - p0) @ u) * u
    return n, u, w, (pie, float(np.linalg.norm(q - pie)))


def _verif_proyeccion(a, p: Punto):
    plano, d = a
    out = [v.punto_en_plano(p, plano)]
    if d.en == "a":
        _, _, _, (pie, dist) = _giro(plano, d)
        return out + [v.valor_igual(f"{d.de} y ({d.de}) están a la misma distancia de la charnela",
                                    float(np.linalg.norm(_f(p) - pie)), dist)]
    x, c = d.p[0]
    q = _f(p)
    return out + [v.comprobar("la proyección dada es la del punto", float(np.hypot(q[0] - x, q[1 if d.en == "h" else 2] - c)))]


def _aux_proyeccion(a, p: Punto):
    try:
        return _recta_auxiliar(a, p)
    except CasoDegenerado:  # el punto está en la propia traza: no hace falta construir nada
        return []


def _recta_auxiliar(a, p: Punto):
    from .registro_examen import _aux_punto_de_plano

    plano, d = a
    if d.en == "a":
        _, _, _, (pie, _) = _giro(plano, d)
        planta = _f(p) * [1, 1, 0]
        return [_seg(d.en_el_espacio()[0], planta if (planta - pie) @ (d.en_el_espacio()[0] - pie) < 0 else pie), _seg(pie, planta)]
    if d.en == "v":  # con la cota, la horizontal del plano
        t = g.trazas_plano(plano).horizontal
        if t is not None:
            r = Recta(p, t.direccion, "")
            tr = g.trazas_recta(r)
            if tr.v is not None:
                return [r, g.TrazasRecta(r, None, tr.v)]
    return _aux_punto_de_plano(a, p)


registrar(Operacion(
    "punto_por_proyeccion", ("plano", "dibujado"), punto_por_proyeccion,
    "Punto de un plano del que se ve una sola proyección o su abatimiento.", _verif_proyeccion, auxiliares=_aux_proyeccion))


# ---------------------------------------------------------------- recta de máxima pendiente por un punto
def recta_de_maxima_pendiente(plano: Plano, p: Punto) -> Recta:
    n = sp.Matrix(plano.normal)
    d = sp.Matrix([n[0] * n[2], n[1] * n[2], -(n[0] ** 2 + n[1] ** 2)])
    if all(c == 0 for c in d):
        raise CasoDegenerado("En un plano horizontal no hay recta de máxima pendiente.")
    return Recta(p, tuple(d))


registrar(Operacion(
    "recta_de_maxima_pendiente", ("plano", "punto"), recta_de_maxima_pendiente,
    "Recta de máxima pendiente de un plano por un punto suyo: su planta es perpendicular a la traza horizontal.",
    lambda a, r: [v.punto_en_plano(a[1], a[0]), v.comprobar("la recta está en el plano", float(abs(_n(a[0]) @ _d(r)))),
                  v.comprobar("su planta es perpendicular a la traza horizontal",
                              float(abs(_cruz(_n(a[0]), _d(r)))))]))


def _d(r: Recta) -> np.ndarray:
    d = np.array([float(c) for c in r.direccion])
    return d / np.linalg.norm(d)


# ---------------------------------------------------------------- polígono regular por su centro y una condición
def poligono_por_centro(centro: Punto, plano: Plano, n_lados, apoyo: str = "vertice") -> g.Poligono:
    """Polígono regular del plano con el centro dado, apoyado en el PH por un vértice (el lado opuesto o el vértice
    opuesto queda en la misma recta de máxima pendiente) o por un lado."""
    n = int(n_lados)
    nn = _n(plano)
    h = np.cross(nn, [0, 0, 1.0])
    if np.linalg.norm(h) < 1e-9:
        raise CasoDegenerado("El plano es horizontal.")
    h /= np.linalg.norm(h)
    h = h if h[0] < 0 else -h  # el recorrido empieza por la izquierda
    w = np.cross(h, nn)
    w = w if w[2] > 0 else -w
    o = _f(centro)
    if o[2] <= 1e-6:
        raise CasoDegenerado("El centro tiene que estar por encima del PH.")
    r = o[2] / w[2]  # distancia del centro a la charnela, en el plano
    fase = -np.pi / 2
    if apoyo == "lado":
        r /= np.cos(np.pi / n)
        fase += np.pi / n
        h = -h
    angulos = [fase + 2 * np.pi * k / n for k in range(n)]
    if apoyo == "lado":  # A y B en el PH
        angulos = [-np.pi / 2 - np.pi / n + 2 * np.pi * k / n for k in range(n)]
    return g.poligono([_en_plano(o + r * (np.cos(t) * h + np.sin(t) * w), plano) for t in angulos])


def _verif_por_centro(a, pol: g.Poligono):
    o, plano = a[0], a[1]
    pts = [_f(p) for p in pol.vertices]
    radios = [np.linalg.norm(p - _f(o)) for p in pts]
    lados = [np.linalg.norm(pts[i] - pts[i - 1]) for i in range(len(pts))]
    return [v.punto_en_plano(p, plano, "un vértice") for p in pol.vertices] + [
        v.comprobar("es regular", float(max(radios) - min(radios) + max(lados) - min(lados))),
        v.comprobar("el polígono se apoya en el PH", float(abs(min(p[2] for p in pts))))]


registrar(Operacion(
    "poligono_por_centro", ("punto", "plano", "numero"), poligono_por_centro,
    "Polígono regular de un plano por su centro, con un vértice o un lado en el PH (opción apoyo).",
    _verif_por_centro, opciones={"apoyo": ("vertice", "lado")}))


# ---------------------------------------------------------------- cono tangente a una traza
def _radio_a(traza: Dibujado, o: Punto) -> float:
    a, b = traza.en_el_espacio()
    return float(np.linalg.norm(np.cross(b - a, _f(o) - a)) / np.linalg.norm(b - a))


registrar(Operacion(
    "cono_tangente_a_traza", ("punto", "dibujado", "numero"),
    lambda o, traza, h: g.solido_revolucion("cono", o, (0, 0, 1), _q(_radio_a(traza, o)), 0, h),
    "Cono recto apoyado en el PH cuya base, de centro dado, es tangente a una traza horizontal.",
    lambda a, s: [v.valor_igual("la base es tangente a la traza", float(s.radio_base), _radio_a(a[1], a[0])),
                  v.punto_en_plano(a[0], PH, "el centro de la base")]))


# ---------------------------------------------------------------- plano paralelo a una distancia
def plano_paralelo_a_distancia(plano: Plano, distancia, hacia: Punto) -> Plano:
    n = _n(plano)
    norma = np.linalg.norm([float(c) for c in plano.normal])
    lado = np.sign(n @ _f(hacia) - float(plano.d) / norma) or 1.0
    return Plano(plano.normal, _q(float(plano.d) + lado * float(distancia) * norma))


def _aux_paralelo(a, q: Plano):
    plano, dist, hacia = a
    n = _n(plano)
    p0 = _f(hacia) - (n @ _f(hacia) - float(plano.d) / np.linalg.norm([float(c) for c in plano.normal])) * n
    s = np.sign(n @ (_f(hacia) - p0)) or 1.0
    if abs(n[1]) < 1e-9 or abs(n[2]) < 1e-9:  # plano proyectante: la distancia se ve en su tamaño
        eje = 1 if abs(n[1]) < 1e-9 else 2
        p0 = p0.copy()
        p0[eje] = 0
        return [_seg(p0, p0 + s * float(dist) * n, f"{float(dist):g}")]
    return []


registrar(Operacion(
    "plano_paralelo_a_distancia", ("plano", "numero", "punto"), plano_paralelo_a_distancia,
    "Plano paralelo a otro a una distancia dada, hacia el lado de un punto.",
    lambda a, q: [v.valor_igual("la distancia entre los planos", abs(float(q.d) - float(a[0].d)) / float(np.linalg.norm(
        [float(c) for c in a[0].normal])), float(a[1]), )],
    auxiliares=_aux_paralelo))


# ---------------------------------------------------------------- recta por su planta, su traza y un ángulo
def recta_por_planta_y_angulo(planta: Dibujado, grados, traza: Dibujado) -> Recta:
    _exigir(planta, "recta", "h")
    a, b = planta.en_el_espacio()
    (h,) = traza.en_el_espacio()
    lejos = max((a, b), key=lambda q: np.linalg.norm(q - h))
    sube = np.linalg.norm(lejos - h) * np.tan(np.radians(float(grados)))
    return Recta(Punto.de([_q(c) for c in h]), tuple(_q(c) for c in lejos + [0, 0, sube] - h))


registrar(Operacion(
    "recta_por_planta_y_angulo", ("dibujado", "numero", "dibujado"), recta_por_planta_y_angulo,
    "Recta dada por su proyección horizontal, su traza horizontal y el ángulo que forma con el PH.",
    lambda a, r: [v.comprobar("la recta forma el ángulo pedido (grados)",
                              float(abs(np.degrees(np.arcsin(abs(_d(r)[2]))) - float(a[1]))))]))


# ---------------------------------------------------------------- octaedro de eje vertical por la planta de su cuadrado
def octaedro_de_eje_vertical(*planta: Dibujado) -> g.Poliedro:
    pts = np.array([d.en_el_espacio()[0][:2] for d in planta])
    c = pts.mean(axis=0)
    w = pts - c
    giro = 1 if _cruz(w[0], w[1]) > 0 else -1
    # el cuadrado que mejor se ajusta a lo medido
    z = sum(complex(*q) * np.exp(-1j * giro * np.pi / 2 * k) for k, q in enumerate(w)) / 4
    if max(abs(complex(*q) - z * np.exp(1j * giro * np.pi / 2 * k)) for k, q in enumerate(w)) > 2:
        raise DatosInvalidos("Los cuatro puntos no forman un cuadrado: revisa cuál es cada uno.")
    r = abs(z)
    vs = [z * np.exp(1j * giro * np.pi / 2 * k) for k in range(4)]
    base = [Punto.de((_q(c[0] + q.real), _q(c[1] + q.imag), _q(r)), d.de) for q, d in zip(vs, planta)]
    e, f = (Punto.de((_q(c[0]), _q(c[1]), _q(h))) for h in (0, 2 * r))
    caras = [(i, (i + 1) % 4, k) for k in (4, 5) for i in range(4)]
    return g.Poliedro([*base, e, f], caras, tipo="octaedro")


def _verif_octaedro(a, o: g.Poliedro):
    pts = [_f(p) for p in o.vertices]
    ar = [np.linalg.norm(pts[i] - pts[j]) for i, j in o.aristas()]
    return [v.comprobar("las 12 aristas son iguales", float(max(ar) - min(ar)) if len(ar) == 12 else 1.0),
            v.comprobar("E está en el PH", float(abs(pts[4][2])))]


registrar(Operacion(
    "octaedro_de_eje_vertical", ("dibujado",) * 4, octaedro_de_eje_vertical,
    "Octaedro regular apoyado en el PH por un vértice, con una diagonal vertical, por la planta de los otros cuatro.",
    _verif_octaedro))


# ---------------------------------------------------------------- recta y sólido
@dataclass(eq=False)
class CorteRectaSolido:
    recta: Recta
    solido: object
    x: Punto
    y: Punto
    nombre: str | None = None

    def vista(self, eje: int, n: int = 400):
        """Trozos (p, q, se_ve) de la recta en la planta (eje 2) o el alzado (eje 1), con el sólido opaco."""
        a, b = _f(self.x), _f(self.y)
        u = b - a
        largo = np.linalg.norm(u)
        k = 45 / max(largo, 1e-9)
        ts = np.linspace(-k, 1 + k, n)
        mira = np.zeros(3)
        mira[eje] = 1.0

        def visto(t):
            q = a + t * u
            c = _intervalo(self.solido, q, mira)
            return c is None or c[1] <= 1e-6
        marcas = [visto(t) for t in ts]
        out, i0 = [], 0
        for i in range(1, n + 1):
            if i == n or marcas[i] != marcas[i0]:
                out.append((a + ts[i0] * u, a + ts[min(i, n - 1)] * u, marcas[i0]))
                i0 = i
        return out


def _intervalo(s, p: np.ndarray, d: np.ndarray) -> tuple[float, float] | None:
    """Parámetros (t0, t1) en que la recta p + t·d está dentro del sólido (convexo)."""
    def cuadratica(a, b, c):
        if abs(a) < 1e-12:
            return None if abs(b) < 1e-12 else (-c / b, -c / b)
        disc = b * b - 4 * a * c
        if disc <= 0:
            return None
        r = np.sqrt(disc)
        return tuple(sorted(((-b - r) / (2 * a), (-b + r) / (2 * a))))

    if isinstance(s, g.Esfera):
        w = p - _f(s.centro)
        return cuadratica(d @ d, 2 * w @ d, w @ w - float(s.radio) ** 2)
    t0, t1 = -np.inf, np.inf
    if isinstance(s, g.Poliedro):
        pts = np.array([_f(q) for q in s.vertices])
        c = pts.mean(axis=0)
        planos = []
        for cara in s.caras:
            q = pts[list(cara)]
            m = np.cross(q[1] - q[0], q[2] - q[0])
            planos.append((m if m @ (c - q[0]) < 0 else -m, q[0]))
    else:
        k, c = s.k, _f(s.centro_base)
        h = float(s.altura)
        planos = [(-k, c), (k, c + h * k)]
        # superficie lateral: |q⊥| = r0 + m·z
        r0, m = float(s.radio_base), (float(s.radio_superior) - float(s.radio_base)) / h
        w = p - c
        z, dz = w @ k, d @ k
        wp, dp = w - z * k, d - dz * k
        raices = cuadratica(dp @ dp - (m * dz) ** 2, 2 * (wp @ dp - (r0 + m * z) * m * dz), wp @ wp - (r0 + m * z) ** 2)
        cortes = sorted({-1e6, 1e6, *(raices or ())})
        dentro = []
        for a, b in zip(cortes, cortes[1:]):
            t = (a + b) / 2
            radio = r0 + m * (z + t * dz)
            if radio > 0 and np.linalg.norm(wp + t * dp) < radio:
                dentro.append((a, b))
        if not dentro:
            return None
        # con un cono, de los dos trozos posibles vale el que queda entre las bases
        mejor = None
        for a, b in dentro:
            i = _recortar(planos, p, d, a, b)
            if i and (mejor is None or i[1] - i[0] > mejor[1] - mejor[0]):
                mejor = i
        return mejor
    return _recortar(planos, p, d, t0, t1)


def _recortar(planos, p, d, t0, t1):
    for m, q in planos:
        num, den = m @ (q - p), m @ d
        if abs(den) < 1e-12:
            if num < 0:
                return None
        elif den > 0:
            t1 = min(t1, num / den)
        else:
            t0 = max(t0, num / den)
    return (float(t0), float(t1)) if t1 - t0 > 1e-9 else None


def interseccion_recta_solido(r: Recta, solido) -> CorteRectaSolido:
    p, d = _f(r.punto), np.array([float(c) for c in r.direccion])
    c = _intervalo(solido, p, d)
    if c is None:
        raise CasoDegenerado("La recta no corta al sólido.")
    pts = sorted((p + t * d for t in c), key=lambda q: q[0])
    return CorteRectaSolido(r, solido, *(Punto.de([_q(x) for x in q], n) for q, n in zip(pts, "XY")))


def _verif_corte(a, c: CorteRectaSolido):
    r, s = a
    p, d = _f(r.punto), _d(r)
    out = []
    for q in (c.x, c.y):
        out.append(v.comprobar(f"{q.nombre} está en la recta", float(np.linalg.norm(np.cross(_f(q) - p, d)))))
        out.append(v.comprobar(f"{q.nombre} está en la superficie del sólido", _a_superficie(s, _f(q))))
    return out


def _a_superficie(s, q: np.ndarray) -> float:
    if isinstance(s, g.Esfera):
        return float(abs(np.linalg.norm(q - _f(s.centro)) - float(s.radio)))
    if isinstance(s, g.Poliedro):
        dist = []
        for cara in s.caras:
            a, b, c = (_f(s.vertices[i]) for i in cara[:3])
            m = np.cross(b - a, c - a)
            dist.append(abs(m @ (q - a)) / np.linalg.norm(m))
        return float(min(dist))
    w = q - _f(s.centro_base)
    z = w @ s.k
    radio = float(s.radio_base) + (float(s.radio_superior) - float(s.radio_base)) * z / float(s.altura)
    return float(min(abs(z), abs(z - float(s.altura)), abs(np.linalg.norm(w - z * s.k) - radio)))


registrar(Operacion(
    "interseccion_recta_solido", ("recta", "solido"), interseccion_recta_solido,
    "Puntos de entrada y salida (X, Y) de una recta en un sólido, con las partes vistas y ocultas de la recta.",
    _verif_corte))
