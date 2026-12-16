"""Figuras planas, poliedros y secciones planas."""

from __future__ import annotations

import math
from dataclasses import dataclass

import sympy as sp

from ..entidades import Plano, Punto, Recta, Segmento
from ..errores import CasoDegenerado, DatosInvalidos
from ..numeros import a_exacto, es_cero, es_vector_nulo
from .abatimiento import Abatimiento, PuntoAbatido
from .distancias import distancia_punto_punto
from .pertenencia import pertenece_punto_plano


# ====================================================================== polígonos
@dataclass(eq=False)
class Poligono:
    vertices: tuple  # Puntos, en orden
    nombre: str | None = None
    curva: bool = False  # polígono que aproxima una curva (sección de un sólido de revolución)

    def lados(self) -> list[tuple[Punto, Punto]]:
        v = self.vertices
        return [(v[i], v[(i + 1) % len(v)]) for i in range(len(v))]


def poligono(vertices) -> Poligono:
    vertices = tuple(vertices)
    if len(vertices) < 3:
        raise DatosInvalidos("Un polígono necesita al menos 3 vértices.")
    plano_del_poligono(Poligono(vertices))  # comprueba que son coplanarios
    return Poligono(vertices)


def plano_del_poligono(pol: Poligono) -> Plano:
    v = pol.vertices
    base = None
    for i in range(1, len(v)):
        for j in range(i + 1, len(v)):
            n = (v[i].v - v[0].v).cross(v[j].v - v[0].v)
            if not es_vector_nulo(n):
                base = Plano(tuple(n), n.dot(v[0].v), referencias=tuple(v))
                break
        if base:
            break
    if base is None:
        raise CasoDegenerado("Todos los vértices están alineados: no forman un polígono.")
    for p in v:
        if not pertenece_punto_plano(p, base):
            raise CasoDegenerado(f"El vértice {p.nombre or ''} no está en el plano de los demás: el polígono no es plano.")
    return base


def centroide(puntos) -> Punto:
    puntos = list(puntos)
    s = sp.zeros(3, 1)
    for p in puntos:
        s += p.v
    return Punto.desde_vector(s / len(puntos))


def area(pol: Poligono) -> sp.Expr:
    """Área exacta (fórmula vectorial del polígono plano)."""
    v = pol.vertices
    acum = sp.zeros(3, 1)
    for i in range(len(v)):
        acum += v[i].v.cross(v[(i + 1) % len(v)].v)
    return sp.radsimp(sp.sqrt(sp.simplify(acum.dot(acum))) / 2)


_REFS = {
    "arriba": [0, 0, 1], "abajo": [0, 0, -1],
    "delante": [0, 1, 0], "detras": [0, -1, 0],
    "derecha": [1, 0, 0], "izquierda": [-1, 0, 0],
}
_SUPLENTES = {"arriba": "delante", "abajo": "detras", "delante": "arriba", "detras": "abajo",
              "derecha": "delante", "izquierda": "detras"}
LADOS = tuple(_REFS) + ("primer_diedro",)


def orientar(v: sp.Matrix, lado: str) -> sp.Matrix:
    """v o −v, el que apunte hacia el lado pedido (arriba = mayor cota,
    delante = mayor alejamiento, derecha = mayor abscisa). Si v es
    perpendicular a esa referencia se usa una suplente."""
    if lado not in _REFS:
        raise DatosInvalidos(f"Lado no válido: {lado!r}. Usa {', '.join(_REFS)}.")
    for l in (lado, _SUPLENTES[lado]):
        s = float(v.dot(sp.Matrix(_REFS[l])))
        if abs(s) > 1e-9:
            return v if s > 0 else -v
    raise CasoDegenerado(f"No se puede decidir el lado «{lado}»: la dirección es perpendicular a esa referencia.")


PRIMER_DIEDRO = "primer_diedro"


def _en_primer_diedro(puntos) -> bool:
    return all(float(p.y) >= -1e-6 and float(p.z) >= -1e-6 for p in puntos)


def _con_sentido(construir, sentido: str, que: str):
    """Construye con el sentido dado o, con «primer_diedro», prueba los dos
    lados y se queda con el que deja la figura entera en el primer diedro."""
    if sentido != PRIMER_DIEDRO:
        return construir(sentido)
    validas = []
    for s in ("arriba", "abajo"):
        try:
            fig = construir(s)
        except CasoDegenerado:
            continue
        if _en_primer_diedro(fig.vertices):
            validas.append(fig)
    if not validas:
        raise CasoDegenerado(f"Ninguna de las dos posiciones posibles del {que} queda en el primer diedro.")
    return validas[0]


def poligono_regular(a: Punto, b: Punto, plano: Plano, n_lados, lado: str = "arriba") -> Poligono:
    """Polígono regular de n lados contenido en el plano y con el lado AB.
    `lado` indica hacia dónde queda el polígono respecto de AB (arriba, abajo,
    delante, detras, derecha, izquierda o primer_diedro)."""
    n = int(a_exacto(n_lados))
    if n < 3:
        raise DatosInvalidos("Un polígono regular necesita al menos 3 lados.")
    for p in (a, b):
        if not pertenece_punto_plano(p, plano):
            raise CasoDegenerado(f"El punto {p.nombre or '?'} no está en el plano.")
    e1 = b.v - a.v
    if es_vector_nulo(e1):
        raise CasoDegenerado("A y B coinciden.")

    def construir(l):
        e2 = orientar(plano.n.cross(e1), l)
        e2 = e2 * sp.sqrt(e1.dot(e1)) / sp.sqrt(e2.dot(e2))  # ⟂ AB, en el plano, misma longitud
        theta = 2 * sp.pi / n
        vertices = [a, b]
        for k in range(1, n - 1):
            lado_k = sp.cos(k * theta) * e1 + sp.sin(k * theta) * e2
            vertices.append(Punto.desde_vector((vertices[-1].v + lado_k).applyfunc(sp.radsimp)))
        return Poligono(tuple(vertices))

    return _con_sentido(construir, lado, "polígono")


def poligono_regular_por_centro(centro: Punto, vertice: Punto, plano: Plano, n_lados) -> Poligono:
    """Polígono regular de n lados en el plano, dado su centro y un vértice
    (un cuadrado por su diagonal: centro = punto medio de la diagonal)."""
    n = int(a_exacto(n_lados))
    if n < 3:
        raise DatosInvalidos("Un polígono regular necesita al menos 3 lados.")
    for p in (centro, vertice):
        if not pertenece_punto_plano(p, plano):
            raise CasoDegenerado(f"El punto {p.nombre or '?'} no está en el plano.")
    r1 = vertice.v - centro.v
    if es_vector_nulo(r1):
        raise CasoDegenerado("El centro y el vértice coinciden.")
    nn = plano.n / sp.sqrt(plano.n.dot(plano.n))
    r2 = nn.cross(r1)  # en el plano, ⟂ r1 y de la misma longitud
    theta = 2 * sp.pi / n
    vertices = [vertice]
    for k in range(1, n):
        v = centro.v + sp.cos(k * theta) * r1 + sp.sin(k * theta) * r2
        vertices.append(Punto.desde_vector(v.applyfunc(sp.radsimp)))
    return Poligono(tuple(vertices))


def poligono_regular_por_diagonal(a: Punto, b: Punto, plano: Plano, n_lados) -> Poligono:
    """Polígono regular de n lados (par) en el plano cuya diagonal mayor es AB
    (A y B son vértices opuestos; el centro es el punto medio de AB)."""
    n = int(a_exacto(n_lados))
    if n % 2:
        raise DatosInvalidos("Solo los polígonos de número par de lados tienen una diagonal que pasa por el centro.")
    centro = Punto.desde_vector((a.v + b.v) / 2)
    pol = poligono_regular_por_centro(centro, a, plano, n)
    vertices = list(pol.vertices)
    vertices[n // 2] = b  # el opuesto a A es exactamente B
    return Poligono(tuple(vertices))


def es_regular(pol: Poligono) -> bool:
    import numpy as np

    pts = [np.array(p.como_float()) for p in pol.vertices]
    c = np.mean(pts, axis=0)
    lados = [np.linalg.norm(pts[(i + 1) % len(pts)] - pts[i]) for i in range(len(pts))]
    radios = [np.linalg.norm(p - c) for p in pts]
    return max(lados) - min(lados) < 1e-6 and max(radios) - min(radios) < 1e-6


# ====================================================================== poliedros
@dataclass(eq=False)
class Poliedro:
    """Poliedro convexo: vértices y caras (índices, en orden alrededor de la cara)."""

    vertices: list
    caras: list  # tuplas de índices
    nombre: str | None = None
    tipo: str = "poliedro"
    base: tuple = ()  # índices de la base (prismas y pirámides)
    laterales: tuple = ()  # aristas laterales (pares de índices)

    def aristas(self) -> list[tuple[int, int]]:
        vistas: list[tuple[int, int]] = []
        for cara in self.caras:
            for i in range(len(cara)):
                a, b = cara[i], cara[(i + 1) % len(cara)]
                if (a, b) not in vistas and (b, a) not in vistas:
                    vistas.append((a, b))
        # primero las laterales, en su orden (A-E, B-F, ...): así la sección se rotula 1, 2, 3...
        lat = list(self.laterales)
        resto = [e for e in vistas if e not in lat and e[::-1] not in lat]
        return lat + resto

    def caras_de_arista(self, a: int, b: int) -> list[int]:
        out = []
        for k, cara in enumerate(self.caras):
            n = len(cara)
            for i in range(n):
                if {cara[i], cara[(i + 1) % n]} == {a, b}:
                    out.append(k)
        return out

    def centro(self) -> Punto:
        return centroide(self.vertices)

    def normal_exterior(self, k: int) -> sp.Matrix:
        cara = self.caras[k]
        p0, p1, p2 = (self.vertices[i].v for i in cara[:3])
        n = (p1 - p0).cross(p2 - p0)
        if float(n.dot(p0 - self.centro().v)) < 0:
            n = -n
        return n


def _comprobar_altura(altura) -> sp.Expr:
    h = a_exacto(altura) if not isinstance(altura, sp.Basic) else altura
    if float(h) <= 0:
        raise DatosInvalidos("La altura debe ser positiva.")
    return h


def _normal_unitaria_hacia(plano: Plano, sentido: str) -> sp.Matrix:
    n = orientar(plano.n, sentido)
    return n / sp.sqrt(n.dot(n))


def _prisma_por_traslacion(base: Poligono, d: sp.Matrix, tipo: str) -> Poliedro:
    n = len(base.vertices)
    sup = [Punto.desde_vector((p.v + d).applyfunc(sp.radsimp)) for p in base.vertices]
    caras = [tuple(range(n)), tuple(range(n, 2 * n))]
    caras += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return Poliedro(list(base.vertices) + sup, caras, tipo=tipo,
                    base=tuple(range(n)), laterales=tuple((i, n + i) for i in range(n)))


def _piramide_con_vertice(base: Poligono, v: Punto, tipo: str) -> Poliedro:
    n = len(base.vertices)
    caras = [tuple(range(n))] + [(i, (i + 1) % n, n) for i in range(n)]
    return Poliedro(list(base.vertices) + [v], caras, tipo=tipo,
                    base=tuple(range(n)), laterales=tuple((i, n) for i in range(n)))


def prisma_recto(base: Poligono, altura, sentido: str = "arriba") -> Poliedro:
    """Prisma recto: aristas laterales perpendiculares a la base, de la altura
    dada, hacia el lado indicado del plano de la base (o primer_diedro)."""
    h = _comprobar_altura(altura)
    plano = plano_del_poligono(base)
    return _con_sentido(lambda s: _prisma_por_traslacion(base, _normal_unitaria_hacia(plano, s) * h, "prisma"),
                        sentido, "prisma")


def piramide_recta(base: Poligono, altura, sentido: str = "arriba") -> Poliedro:
    """Pirámide recta: vértice en la perpendicular a la base por su centro."""
    h = _comprobar_altura(altura)
    plano = plano_del_poligono(base)
    o = centroide(base.vertices)

    def construir(s):
        v = Punto.desde_vector((o.v + _normal_unitaria_hacia(plano, s) * h).applyfunc(sp.radsimp))
        return _piramide_con_vertice(base, v, "piramide")

    return _con_sentido(construir, sentido, "pirámide")


def prisma_oblicuo(base: Poligono, extremo: Punto) -> Poliedro:
    """Prisma oblicuo: las aristas laterales son paralelas e iguales a la que
    une el primer vértice de la base con el punto dado."""
    plano = plano_del_poligono(base)
    d = extremo.v - base.vertices[0].v
    if es_cero(plano.n.dot(d)):
        raise CasoDegenerado("La arista lateral es paralela al plano de la base: no forma un prisma.")
    return _prisma_por_traslacion(base, d, "prisma")


def piramide_oblicua(base: Poligono, vertice: Punto) -> Poliedro:
    plano = plano_del_poligono(base)
    if pertenece_punto_plano(vertice, plano):
        raise CasoDegenerado("El vértice está en el plano de la base: no forma una pirámide.")
    return _piramide_con_vertice(base, vertice, "piramide")


def _lado(pol: Poligono) -> sp.Expr:
    a, b = pol.vertices[0], pol.vertices[1]
    return distancia_punto_punto(a, b)


def _exigir_regular(pol: Poligono, n: int, nombre: str):
    if len(pol.vertices) != n or not es_regular(pol):
        raise DatosInvalidos(f"La base de un {nombre} debe ser un polígono regular de {n} lados.")


def hexaedro_regular(base: Poligono, sentido: str = "arriba") -> Poliedro:
    """Cubo apoyado en un cuadrado (su altura es igual al lado)."""
    _exigir_regular(base, 4, "hexaedro")
    cubo = prisma_recto(base, _lado(base), sentido)
    cubo.tipo = "hexaedro"
    return cubo


def tetraedro_regular(base: Poligono, sentido: str = "arriba") -> Poliedro:
    """Tetraedro apoyado en un triángulo equilátero: altura = a·√6/3."""
    _exigir_regular(base, 3, "tetraedro")
    t = piramide_recta(base, sp.radsimp(_lado(base) * sp.sqrt(6) / 3), sentido)
    t.tipo = "tetraedro"
    return t


def octaedro_regular(base: Poligono, sentido: str = "arriba") -> Poliedro:
    """Octaedro regular.
    - Base triangular: apoyado por una cara. La cara opuesta está a a·√6/3 y
      es la simétrica de la base respecto del eje perpendicular por su centro.
    - Base cuadrada: el cuadrado es su sección principal (contiene 4 vértices)
      y los otros dos están en la perpendicular por el centro a a·√2/2."""
    n = len(base.vertices)
    if n not in (3, 4):
        raise DatosInvalidos("El octaedro se apoya en una cara (triángulo) o se da por su cuadrado central.")
    _exigir_regular(base, n, "octaedro")
    a = _lado(base)
    plano = plano_del_poligono(base)
    c = centroide(base.vertices).v
    if n == 4:
        def construir(s):
            u = _normal_unitaria_hacia(plano, s) * a / sp.sqrt(2)
            norte = Punto.desde_vector((c + u).applyfunc(sp.radsimp))
            sur = Punto.desde_vector((c - u).applyfunc(sp.radsimp))
            caras = [(i, (i + 1) % 4, 4) for i in range(4)] + [(i, (i + 1) % 4, 5) for i in range(4)]
            return Poliedro(list(base.vertices) + [norte, sur], caras, tipo="octaedro",
                            base=(0, 1, 2, 3), laterales=tuple((i, 4) for i in range(4)))
        return _con_sentido(construir, sentido, "octaedro")

    def construir(s):
        h = _normal_unitaria_hacia(plano, s) * sp.radsimp(a * sp.sqrt(6) / 3)
        sup = [Punto.desde_vector((2 * c - p.v + h).applyfunc(sp.radsimp)) for p in base.vertices]
        # T_i es el opuesto de V_i: V_i es adyacente a T_j (j ≠ i)
        caras = [(0, 1, 2), (3, 4, 5)]
        caras += [(i, (i + 1) % 3, 3 + (i + 2) % 3) for i in range(3)]
        caras += [(3 + i, 3 + (i + 1) % 3, (i + 2) % 3) for i in range(3)]
        laterales = tuple((i, 3 + j) for i in range(3) for j in range(3) if i != j)
        return Poliedro(list(base.vertices) + sup, caras, tipo="octaedro", base=(0, 1, 2), laterales=laterales)

    return _con_sentido(construir, sentido, "octaedro")


# ====================================================================== secciones
@dataclass(eq=False)
class Seccion:
    """Sección plana de un poliedro."""

    poliedro: Poliedro
    plano: Plano
    poligono: Poligono
    aristas: list  # arista (i, j) del poliedro en la que está cada vértice de la sección
    caras: list  # cara del poliedro que contiene cada lado k (vértice k → k+1)


def seccion_plana(poliedro: Poliedro, plano: Plano) -> Seccion:
    vals = [sp.simplify(plano.evaluar(p)) for p in poliedro.vertices]
    fl = [float(x) for x in vals]
    puntos: list[Punto] = []
    sobre: list[set] = []  # para cada punto, las aristas (o vértice) en que está
    for (i, j) in poliedro.aristas():
        si, sj = fl[i], fl[j]
        if abs(si) < 1e-9 or abs(sj) < 1e-9:
            for k in (i, j):
                if abs(fl[k]) < 1e-9:
                    _anadir(puntos, sobre, poliedro.vertices[k], (i, j))
            continue
        if si * sj < 0:
            t = vals[i] / (vals[i] - vals[j])
            p = poliedro.vertices[i].v + t * (poliedro.vertices[j].v - poliedro.vertices[i].v)
            _anadir(puntos, sobre, Punto.desde_vector(p.applyfunc(sp.radsimp)), (i, j))
    if len(puntos) < 3:
        raise CasoDegenerado("El plano no corta al poliedro (o solo lo toca en un vértice o una arista).")
    orden = _orden_ciclico(puntos, plano)
    puntos = [puntos[k] for k in orden]
    sobre = [sobre[k] for k in orden]
    caras = []
    for k in range(len(puntos)):
        caras.append(_cara_comun(poliedro, sobre[k], sobre[(k + 1) % len(puntos)]))
    aristas = [sorted(s)[0] for s in sobre]
    return Seccion(poliedro, plano, Poligono(tuple(puntos)), aristas, caras)


def _anadir(puntos, sobre, p: Punto, arista):
    for k, q in enumerate(puntos):
        if q.coincide(p):
            sobre[k].add(arista)
            return
    puntos.append(p)
    sobre.append({arista})


def _orden_ciclico(puntos: list[Punto], plano: Plano) -> list[int]:
    """Orden alrededor del centro, empezando por el primer punto encontrado
    (el de la primera arista lateral) y siguiendo hacia la arista siguiente."""
    import numpy as np

    pts = np.array([p.como_float() for p in puntos])
    c = pts.mean(axis=0)
    n = np.array([float(x) for x in plano.normal])
    e1 = pts[0] - c
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n / np.linalg.norm(n), e1)
    ang = [math.atan2((p - c) @ e2, (p - c) @ e1) % (2 * math.pi) for p in pts]
    orden = sorted(range(len(pts)), key=lambda k: ang[k])
    # sentido: que el segundo sea el de menor índice de aparición entre los dos vecinos del primero
    if len(orden) > 2 and orden[-1] < orden[1]:
        orden = [orden[0]] + orden[1:][::-1]
    return orden


def _cara_comun(poliedro: Poliedro, s1: set, s2: set) -> int | None:
    def caras_de(s):
        out = set()
        for (i, j) in s:
            out |= set(poliedro.caras_de_arista(i, j))
        return out

    comunes = caras_de(s1) & caras_de(s2)
    return min(comunes) if comunes else None


# ====================================================================== verdadera magnitud
@dataclass(eq=False)
class PoligonoAbatido:
    """Verdadera magnitud de un polígono: sus vértices abatidos."""

    original: Poligono
    vertices: list  # PuntoAbatido
    abatimiento: Abatimiento
    notacion: str = "parentesis"

    def lados_vm(self) -> list[sp.Expr]:
        v = self.vertices
        return [distancia_punto_punto(v[i].punto, v[(i + 1) % len(v)].punto) for i in range(len(v))]


def abatir_poligono(pol: Poligono, ab: Abatimiento, notacion: str = "parentesis") -> PoligonoAbatido:
    if notacion not in ("parentesis", "cero"):
        raise DatosInvalidos("La notación debe ser 'parentesis' o 'cero'.")
    vertices = [PuntoAbatido(ab.abatir(p), p, ab, notacion) for p in pol.vertices]
    # el primer vértice que no esté en la charnela lleva la construcción completa (triángulo y arco)
    for x in vertices:
        if not x.punto.coincide(x.original):
            x.construccion = True
            break
    return PoligonoAbatido(pol, vertices, ab, notacion)


def segmento(a: Punto, b: Punto) -> Segmento:
    return Segmento(a, b)
