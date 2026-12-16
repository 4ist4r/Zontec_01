"""Operaciones de figuras planas, poliedros y secciones (fase 5b)."""

from __future__ import annotations

import numpy as np

from ..geometria import primitivas as g
from ..geometria.entidades import PH, Punto, Recta, Segmento
from ..geometria.errores import CasoDegenerado
from ..geometria.numeros import formatear_corto
from ..geometria.primitivas.abatimiento import PuntoAbatido
from . import verificacion as v
from .registro import Operacion, registrar


def _pt(p) -> np.ndarray:
    return np.array(p.como_float())


def _lados(vs) -> list[float]:
    return [float(np.linalg.norm(_pt(vs[(i + 1) % len(vs)]) - _pt(vs[i]))) for i in range(len(vs))]


# ---------------------------------------------------------------- polígono regular
def _verif_regular(a, pol: g.Poligono):
    plano = a[2]
    lados = _lados(pol.vertices)
    c = np.mean([_pt(p) for p in pol.vertices], axis=0)
    radios = [float(np.linalg.norm(_pt(p) - c)) for p in pol.vertices]
    return ([v.punto_en_plano(p, plano, f"el vértice {p.nombre or ''}".strip()) for p in pol.vertices] + [
        v.comprobar("todos los lados miden lo mismo que AB", max(abs(l - lados[0]) for l in lados)),
        v.comprobar("todos los vértices equidistan del centro", max(abs(r - radios[0]) for r in radios)),
    ])


def _aux_regular(a, pol: g.Poligono):
    """Construcción: abatimiento del plano sobre el PH con la base en VM (A₀B₀C₀D₀)."""
    try:
        ab = g.abatir_plano(a[2], PH)
    except CasoDegenerado:
        return []  # el plano ya es horizontal: se ve en verdadera magnitud
    return [g.abatir_poligono(pol, ab, "cero")] + _horizontales_de_plano(a[2], pol.vertices[2:])


def _horizontales_de_plano(plano, puntos) -> list:
    """Construcción del alzado de puntos del plano: por cada punto, la
    horizontal del plano (en planta, paralela a la traza horizontal hasta la
    LT; se sube a la traza vertical y en alzado es una horizontal)."""
    try:
        traza = g.trazas_plano(plano).horizontal
    except CasoDegenerado:
        return []
    if traza is None or traza.direccion[1] == 0:
        return []  # plano horizontal o paralelo a la LT: sus horizontales no cortan al PV
    out = []
    for p in puntos:
        horizontal = Recta(p, traza.direccion, "")
        try:
            v = g.trazas_recta(horizontal).v
        except CasoDegenerado:
            continue
        if v is not None:
            out += [horizontal, g.TrazasRecta(horizontal, None, v)]
    return out


registrar(Operacion(
    "poligono_regular", ("punto", "punto", "plano", "numero"), g.poligono_regular,
    "Polígono regular de n lados en un plano, dado un lado AB (opción lado: hacia dónde queda).",
    _verif_regular,
    auxiliares=_aux_regular,
    opciones={"lado": g.LADOS},
))


# ---------------------------------------------------------------- prisma y pirámide
def _verif_prisma(a, pr: g.Poliedro):
    base_plano = g.plano_del_poligono(a[0])
    n = np.array([float(c) for c in base_plano.normal])
    h = float(a[1])
    out = []
    for i, j in pr.laterales:
        w = _pt(pr.vertices[j]) - _pt(pr.vertices[i])
        out.append(v.valor_igual(f"la arista {pr.vertices[i].nombre or ''}{pr.vertices[j].nombre or ''} mide la altura",
                                 float(np.linalg.norm(w)), h))
        out.append(v.comprobar("y es perpendicular a la base",
                               float(np.linalg.norm(np.cross(w, n)) / (np.linalg.norm(w) * np.linalg.norm(n)))))
    nb = len(pr.base)
    sup = [pr.vertices[j] for _, j in pr.laterales]
    out.append(v.comprobar("la base superior es igual a la inferior",
                           max(abs(x - y) for x, y in zip(_lados(sup), _lados(pr.vertices[:nb])))))
    return out


def _aux_prisma(a, pr: g.Poliedro):
    """Construcción de la altura: el plano proyectante (vertical) de la primera
    arista lateral se abate sobre el PH; en él la arista se ve en VM (A₀–E₀)."""
    i, j = pr.laterales[0]
    pa, pe = pr.vertices[i], pr.vertices[j]
    try:
        q = g.plano_proyectante(Recta(pa, tuple(pe.v - pa.v)), "horizontal")
        ab = g.abatir_plano(q, PH)
    except CasoDegenerado:
        return []
    e0 = PuntoAbatido(ab.abatir(pe), pe, ab, "cero")
    altura = formatear_corto(g.distancia_punto_punto(pa, pe))
    # la perpendicular al plano de la base por A (en planta ⟂ a la traza horizontal, en alzado a la vertical),
    # y sobre su abatimiento A–E₀ se lleva la altura en verdadera magnitud
    perpendicular = Recta(pa, tuple(pe.v - pa.v), "")
    return [perpendicular, e0, Segmento(ab.abatir(pa), e0.punto, altura, "abatido")]


registrar(Operacion(
    "prisma_recto", ("poligono", "numero"), g.prisma_recto,
    "Prisma recto de base dada y altura h (opción sentido: lado del plano de la base).",
    _verif_prisma,
    auxiliares=_aux_prisma,
    opciones={"sentido": g.LADOS},
))


def _verif_piramide(a, pi: g.Poliedro):
    base_plano = g.plano_del_poligono(a[0])
    vert = pi.vertices[-1]
    c = np.mean([_pt(p) for p in a[0].vertices], axis=0)
    w = _pt(vert) - c
    n = np.array([float(x) for x in base_plano.normal])
    return [v.valor_igual("el vértice está a la altura dada de la base", v.dist_punto_plano(vert, base_plano), float(a[1])),
            v.comprobar("y sobre la perpendicular por el centro de la base",
                        float(np.linalg.norm(np.cross(w, n)) / (np.linalg.norm(w) * np.linalg.norm(n))))]


def _altura_en_vm(pie, extremo, rotulo_pie: str | None = None) -> list:
    """Construcción de una altura: la perpendicular a la base por su pie; su
    plano proyectante se abate sobre el PH y en él se lleva la altura en
    verdadera magnitud (pie₀–extremo₀); luego se desabate el extremo."""
    w = tuple(extremo.v - pie.v)
    perpendicular = Recta(pie, w, "")
    out: list = [perpendicular]
    if rotulo_pie:
        from ..geometria.entidades import Punto

        out.insert(0, Punto.desde_vector(pie.v, rotulo_pie))
    try:
        q = g.plano_proyectante(perpendicular, "horizontal")
        ab = g.abatir_plano(q, PH)
    except CasoDegenerado:
        return out  # perpendicular vertical: la altura ya se ve en VM en el alzado
    p0, e0 = ab.abatir(pie), ab.abatir(extremo)
    altura = formatear_corto(g.distancia_punto_punto(pie, extremo))
    return out + [PuntoAbatido(p0, out[0] if rotulo_pie else pie, ab, "parentesis", True),
                  PuntoAbatido(e0, extremo, ab, "parentesis", True),
                  Segmento(p0, e0, altura, "abatido")]


def _aux_piramide(a, pi: g.Poliedro):
    """Centro O de la base, perpendicular por O y altura en VM sobre ella."""
    return _altura_en_vm(g.centroide(a[0].vertices), pi.vertices[-1], "O")


registrar(Operacion(
    "piramide_recta", ("poligono", "numero"), g.piramide_recta,
    "Pirámide recta de base dada y altura h (opción sentido).",
    _verif_piramide,
    auxiliares=_aux_piramide,
    opciones={"sentido": g.LADOS},
))


def _verif_regular_poliedro(a, pol: g.Poliedro):
    aristas = [float(np.linalg.norm(_pt(pol.vertices[j]) - _pt(pol.vertices[i]))) for i, j in pol.aristas()]
    grados = [sum(1 for e in pol.aristas() if k in e) for k in range(len(pol.vertices))]
    esperado = {"hexaedro": 3, "tetraedro": 3, "octaedro": 4}[pol.tipo]
    return [
        v.comprobar(f"las {len(aristas)} aristas del {pol.tipo} son iguales", max(aristas) - min(aristas)),
        v.comprobar(f"a cada vértice llegan {esperado} aristas", float(max(abs(gr - esperado) for gr in grados))),
    ]


for _nombre, _func, _desc in (
    ("hexaedro_regular", g.hexaedro_regular, "Cubo apoyado en un cuadrado (altura = lado)."),
    ("tetraedro_regular", g.tetraedro_regular, "Tetraedro regular apoyado en un triángulo equilátero."),
    ("octaedro_regular", g.octaedro_regular,
     "Octaedro regular apoyado en una cara (triángulo) o dado por su cuadrado central."),
):
    registrar(Operacion(
        _nombre, ("poligono",), _func, _desc + " Opción sentido (o primer_diedro).",
        _verif_regular_poliedro,
        auxiliares=_aux_prisma if _nombre == "hexaedro_regular" else (lambda a, r: []),
        opciones={"sentido": g.LADOS},
    ))


def _verif_prisma_oblicuo(a, pr: g.Poliedro):
    w0 = _pt(a[1]) - _pt(a[0].vertices[0])
    out = []
    for i, j in pr.laterales:
        w = _pt(pr.vertices[j]) - _pt(pr.vertices[i])
        out.append(v.comprobar(f"la arista {pr.vertices[i].nombre or i}{pr.vertices[j].nombre or j} es paralela e igual a la dada",
                               float(np.linalg.norm(w - w0))))
    return out


registrar(Operacion(
    "prisma_oblicuo", ("poligono", "punto"), g.prisma_oblicuo,
    "Prisma oblicuo: base y extremo de la arista lateral que sale del primer vértice.",
    _verif_prisma_oblicuo,
))
registrar(Operacion(
    "piramide_oblicua", ("poligono", "punto"), g.piramide_oblicua,
    "Pirámide oblicua: base y vértice.",
    lambda a, pi: [v.comprobar("el vértice es el punto dado", float(np.linalg.norm(_pt(pi.vertices[-1]) - _pt(a[1]))))],
))


def _verif_por_centro(a, pol: g.Poligono):
    c = _pt(a[0])
    radios = [float(np.linalg.norm(_pt(p) - c)) for p in pol.vertices]
    lados = _lados(pol.vertices)
    return ([v.punto_en_plano(p, a[2], f"el vértice {p.nombre or ''}".strip()) for p in pol.vertices] + [
        v.comprobar("todos los vértices equidistan del centro dado", max(radios) - min(radios)),
        v.comprobar("todos los lados son iguales", max(lados) - min(lados)),
    ])


registrar(Operacion(
    "poligono_regular_por_centro", ("punto", "punto", "plano", "numero"), g.poligono_regular_por_centro,
    "Polígono regular dado su centro y un vértice (un cuadrado por su diagonal).",
    _verif_por_centro,
    auxiliares=lambda a, pol: _aux_regular([None, None, a[2]], pol),
))


# ---------------------------------------------------------------- sección
def _verif_seccion(a, s):
    if isinstance(s, g.SeccionCurva):
        return _verif_seccion_curva(a, s)
    pr, plano = a
    out = [v.punto_en_plano(p, plano, f"el punto {p.nombre}") for p in s.poligono.vertices]
    for p, (i, j) in zip(s.poligono.vertices, s.aristas):
        pa, pb = _pt(pr.vertices[i]), _pt(pr.vertices[j])
        q = _pt(p)
        err = np.linalg.norm(np.cross(q - pa, pb - pa)) / np.linalg.norm(pb - pa)
        t = float((q - pa) @ (pb - pa) / ((pb - pa) @ (pb - pa)))
        out.append(v.comprobar(f"el punto {p.nombre} está en la arista {pr.vertices[i].nombre or i}{pr.vertices[j].nombre or j}",
                               float(err) + max(0.0, -t, t - 1)))
    return out


def _verif_seccion_curva(a, s: g.SeccionCurva):
    solido, plano = a
    en_plano = max(v.dist_punto_plano(p, plano) for p in s.poligono.vertices)
    sobre_superficie = []
    for p, (cara, _) in zip(s.poligono.vertices, s.superficie):
        dist, radio = solido.radio_en(_pt(p))
        sobre_superficie.append(abs(dist - radio) if cara == "lateral" else max(0.0, dist - radio))
    return [v.comprobar(f"los {len(s.poligono.vertices)} puntos de la sección están en el plano", en_plano),
            v.comprobar("y sobre la superficie del sólido (o dentro de sus bases)", max(sobre_superficie), 1e-4)]


def _aux_seccion(a, s):
    if isinstance(s, g.SeccionCurva):
        # método de los planos auxiliares perpendiculares al eje
        return g.niveles_auxiliares(a[0], a[1])
    """Construcción: por cada arista cortada, su plano proyectante y la recta
    en que corta al plano secante (sin rótulo, trazo de construcción)."""
    pr, plano = a
    out = []
    for i, j in s.aristas:
        pa, pb = pr.vertices[i], pr.vertices[j]
        try:
            q = g.plano_proyectante(Recta(pa, tuple(pb.v - pa.v)), "horizontal")
            out.append(g.interseccion_planos(q, plano).con_nombre(""))
        except CasoDegenerado:
            continue
    return out


registrar(Operacion(
    "seccion_plana", ("poliedro", "plano"), lambda s, p: (g.seccion_revolucion(s, p)
                                                          if isinstance(s, g.SolidoRevolucion) else g.seccion_plana(s, p)),
    "Sección que produce un plano en un poliedro (puntos 1, 2, 3... en las aristas).",
    _verif_seccion,
    auxiliares=_aux_seccion,
))


# ---------------------------------------------------------------- recta de máxima pendiente / inclinación
def _verif_maxima(a, p, referencia: str):
    r = a[0]
    d = np.array([float(c) for c in r.direccion])
    n = np.array([float(c) for c in p.normal])
    # dirección de las horizontales (o frontales) del plano
    eje = np.array([0, 0, 1.0]) if referencia == "PH" else np.array([0, 1.0, 0])
    linea = np.cross(n, eje)
    return [v.recta_en_plano(r, p),
            v.comprobar(f"la recta es perpendicular a las {'horizontales' if referencia == 'PH' else 'frontales'} del plano",
                        float(abs(d @ linea) / (np.linalg.norm(d) * np.linalg.norm(linea))))]


def _aux_maxima(a, p):
    """Construcción: las trazas de la recta; por ellas pasan las del plano
    (P perpendicular a r en planta por h, P' por v')."""
    try:
        t = g.trazas_recta(a[0])
    except CasoDegenerado:
        return []
    return [g.TrazasRecta(a[0], t.h, t.v)] + aux_trazas_perfil(a[0], t)


def aux_trazas_perfil(r, t) -> list:
    """Las trazas de una recta de perfil no salen de sus proyecciones: se abate
    su plano de perfil sobre el PH (charnela: la traza horizontal del plano de
    perfil), se dibuja la recta abatida por A₀ y B₀ y donde corta a la charnela
    está h; donde corta a la LT, la traza vertical abatida, que se sube con un
    arco hasta v'."""
    if r.d[0] != 0:
        return []
    puntos = [q for q in getattr(r, "referencias", ()) if q is not None][:2]
    if len(puntos) < 2:
        puntos = [r.punto, Punto.desde_vector(r.punto.v + r.d)]
    try:
        ab = g.abatir_plano(g.plano_proyectante(r, "horizontal"), PH)
    except CasoDegenerado:
        return []
    out: list = [PuntoAbatido(ab.abatir(q), q, ab, "parentesis", True) for q in puntos]
    extremos = [ab.abatir(q) for q in (t.h, t.v) if q is not None]
    if t.v is not None:
        out.append(PuntoAbatido(ab.abatir(t.v), t.v, ab, "parentesis", True))
    if len(extremos) == 2:
        out.append(Segmento(extremos[0], extremos[1], "", "abatido"))
    return out


registrar(Operacion(
    "plano_por_recta_de_maxima_pendiente", ("recta",), g.plano_por_recta_de_maxima_pendiente,
    "Plano del que la recta es de máxima pendiente (sus horizontales son ⟂ a la recta en planta).",
    lambda a, p: _verif_maxima(a, p, "PH"),
    auxiliares=_aux_maxima,
))
registrar(Operacion(
    "plano_por_recta_de_maxima_inclinacion", ("recta",), g.plano_por_recta_de_maxima_inclinacion,
    "Plano del que la recta es de máxima inclinación (sus frontales son ⟂ a la recta en alzado).",
    lambda a, p: _verif_maxima(a, p, "PV"),
    auxiliares=_aux_maxima,
))
registrar(Operacion(
    "punto_medio", ("punto", "punto"), g.punto_medio,
    "Punto medio de un segmento.",
    lambda a, m: [v.valor_igual("equidista de los extremos", float(np.linalg.norm(_pt(m) - _pt(a[0]))),
                                float(np.linalg.norm(_pt(m) - _pt(a[1]))))],
))


def _verif_diagonal(a, pol):
    pa, pb, plano = a[0], a[1], a[2]
    lados = _lados(pol.vertices)
    c = (_pt(pa) + _pt(pb)) / 2
    radios = [float(np.linalg.norm(_pt(p) - c)) for p in pol.vertices]
    return ([v.punto_en_plano(p, plano, f"el vértice {p.nombre or ''}".strip()) for p in pol.vertices] + [
        v.comprobar("todos los lados son iguales", max(lados) - min(lados)),
        v.comprobar("todos los vértices equidistan del punto medio de la diagonal", max(radios) - min(radios)),
    ])


registrar(Operacion(
    "poligono_regular_por_diagonal", ("punto", "punto", "plano", "numero"), g.poligono_regular_por_diagonal,
    "Polígono regular (nº de lados par) en un plano, dada su diagonal mayor AB.",
    _verif_diagonal,
    auxiliares=lambda a, pol: _aux_regular([None, None, a[2]], pol),
))
