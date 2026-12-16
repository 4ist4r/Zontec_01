"""Convierte una Resolucion (3D) en una Escena 2D con la convención diédrica:
LT con sus trazos de identificación, proyecciones horizontal (a) y vertical (a'),
líneas de referencia, trazas de planos (P, P') y de rectas (h, h', v, v'),
construcciones auxiliares y cajetín con enunciado, resultados y verificación.
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import sympy as sp

from ..geometria import primitivas as g
from ..geometria.entidades import Plano, Punto, Recta, Segmento
from ..geometria.errores import CasoDegenerado
from ..motor.ejecutor import Resolucion
from ..motor.informe import resumen_resultados
from ..motor.registro_graficos import CorteRectaSolido, Dibujado
from ..geometria.primitivas.abatimiento import PuntoAbatido
from .escena import Arco, Escena, Linea, Marca, Relleno, Rotulo, Texto
from .estilos import LEYENDA
from .proyeccion import Proyector, Ventana, recortar

ANCHO, ALTO = 297.0, 210.0  # A4 apaisado
MARGEN = 10.0
ZONA = (20.0, 277.0, 57.0, 187.0)  # xmin, xmax, ymin, ymax de la zona de dibujo
Y_CAJETIN = 54.0
ESCALAS = [(1, 1), (4, 5), (3, 4), (2, 3), (1, 2), (2, 5), (1, 3), (1, 4), (1, 5), (1, 10)]
PRIORIDAD = {"auxiliar": 0, "dato": 1, "solucion": 2}
HOLGURA = 15.0  # mm a izquierda y derecha de los elementos
HOLGURA_V = 8.0  # mm por encima y por debajo
EXTENSION_RECTA = 12.0  # mm que se prolonga una recta más allá de sus puntos notables


@dataclass
class Segmento3D:
    a: Punto
    b: Punto
    estilo: str | None = None  # categoría de trazo forzada (p. ej. "abatimiento")
    etiqueta: str | None = None  # cota escrita en el centro (p. ej. «63»)


@dataclass
class Item:
    valor: object
    cat: str


# ====================================================================== API
def construir_escena(res: Resolucion) -> Escena:
    lam = res.ejercicio.lamina
    items = _expandir(_recolectar(res))
    notables = _puntos_notables(items)
    if lam.formato == "A4_vertical":
        return _escena_vertical(res, items, notables)
    ventana = _ventana(items, notables)
    # Se dibuja primero en coordenadas de modelo (mm reales, LT en y = 0) y
    # después se escala y centra todo en la zona de dibujo de la lámina.
    proj = Proyector(ventana, 1.0, ventana.x0, 0.0)
    esc = Escena(ANCHO, ALTO)
    dib = _Dibujante(esc, proj, ventana, notables, mayusculas=lam.rotulos == "mayusculas")
    dib.linea_de_tierra()
    for it in items:
        dib.dibujar(it)
    dib.cerrar_cambios_de_plano()
    esc.escala = _encajar(esc)
    _notacion(esc, lam)
    _evitar_solapes(esc)
    _cajetin(esc, res, esc.escala)
    return esc


# Lámina vertical de examen: A4 a escala 1:1, LT fija y abscisas desde el borde izquierdo
ANCHO_V, ALTO_V = 210.0, 297.0
Y_TEXTO_V = ALTO_V - 27.0  # primera línea del enunciado
INTERLINEA_V = 4.3
ALTURA_TEXTO_V = 2.9
CARACTERES_LINEA_V = 98
Y_DIBUJO_MIN_V = 22.0  # por debajo, resultados y leyenda


def _escena_vertical(res: Resolucion, items: list, notables: list) -> Escena:
    lam = res.ejercicio.lamina
    y_lt = ALTO_V - lam.lt_desde_arriba
    # el dibujo empieza justo debajo del enunciado, sea cual sea su longitud
    y_max = Y_TEXTO_V - INTERLINEA_V * (len(_lineas_enunciado(res.ejercicio)) - 1) - 5.0
    if y_max - y_lt < 20:
        raise ValueError("El enunciado es demasiado largo para la posición de la LT: baja la LT (lt_desde_arriba)")
    # a la derecha se deja sitio para los rótulos de las trazas
    ventana = Ventana(4.0, ANCHO_V - 12.0, y_max - y_lt, y_lt - Y_DIBUJO_MIN_V)
    proj = Proyector(ventana, 1.0, ventana.x0, y_lt)  # x en la lámina = abscisa
    esc = Escena(ANCHO_V, ALTO_V, escala=(1, 1))
    dib = _Dibujante(esc, proj, ventana, notables, mayusculas=lam.rotulos == "mayusculas")
    dib.linea_de_tierra(*lam.lt_x)
    for it in items:
        dib.dibujar(it)
    dib.cerrar_cambios_de_plano()
    _notacion(esc, lam)
    _evitar_solapes(esc)
    _cajetin_vertical(esc, res)
    return esc


# ====================================================================== recolección
def _recolectar(res: Resolucion) -> list[Item]:
    ocultar = set(res.ejercicio.dibujo.ocultar)
    resultados = set(res.ejercicio.resultados)
    items: list[Item] = []
    for nombre, valor in res.datos.items():
        if nombre not in ocultar:
            items.append(Item(valor, "dato"))
    for aux in res.auxiliares_datos:
        items.append(Item(aux, "auxiliar"))
    for p in res.pasos:
        for aux in p.auxiliares:
            if getattr(aux, "nombre", None) not in ocultar:
                items.append(Item(aux, "auxiliar"))
        if p.paso.id not in ocultar:
            items.append(Item(p.valor, "solucion" if p.paso.id in resultados else "auxiliar"))
    return _sin_repetir(items)


def _sin_repetir(items: list[Item]) -> list[Item]:
    """Un trazo dado (la traza P, la proyección o) ya no se dibuja suelto cuando se conoce su elemento, y la recta
    que corta a un sólido la dibuja el corte, con sus partes vistas y ocultas."""
    nombres = {getattr(it.valor, "nombre", None) for it in items if not isinstance(it.valor, Dibujado)}
    nombres |= {p.nombre for it in items if isinstance(it.valor, (g.Poliedro, g.Poligono)) for p in it.valor.vertices}
    cortadas = {id(it.valor.recta) for it in items if isinstance(it.valor, CorteRectaSolido)}
    return [it for it in items if id(it.valor) not in cortadas
            and not (isinstance(it.valor, Dibujado) and it.valor.en != "a" and it.valor.de in nombres)]


def _expandir(items: list[Item]) -> list[Item]:
    """Descompone resultados compuestos en puntos, rectas, planos y segmentos,
    y elimina duplicados conservando la categoría de mayor prioridad."""
    planos: list[Item] = []
    abatidos = {id(it.valor.punto) for it in items if isinstance(it.valor, PuntoAbatido)}
    for it in items:
        v = it.valor
        if isinstance(v, Punto) and id(v) in abatidos:
            continue  # se dibuja como punto abatido, solo en su proyección
        if isinstance(v, g.Distancia):
            planos += [Item(p, it.cat) for p in (v.extremo1, v.extremo2) if id(p) not in abatidos]
            if float(v.valor) > 0:
                planos.append(Item(Segmento3D(v.extremo1, v.extremo2), it.cat))
        elif isinstance(v, (g.VerdaderaMagnitud, g.Abatimiento, PuntoAbatido,
                            g.SistemaCambio, g.ProyeccionCambio, g.Poligono, g.PoligonoAbatido,
                            g.Poliedro, g.Seccion, g.SolidoRevolucion, g.SeccionCurva, g.NivelAuxiliar,
                            g.Esfera, g.SeccionEsfera, Dibujado)):
            planos.append(it)
        elif isinstance(v, CorteRectaSolido):
            planos += [it, Item(v.x, it.cat), Item(v.y, it.cat)]
        elif isinstance(v, Segmento):
            planos.append(Item(Segmento3D(v.a, v.b, "abatimiento" if v.tipo == "abatido" else None,
                                          v.nombre or None), it.cat))
        elif isinstance(v, g.TrazasRecta):
            planos += [Item(p, it.cat) for p in (v.h, v.v) if p is not None]
        elif isinstance(v, g.TrazasPlano):
            planos.append(Item(v.plano, it.cat))
        elif isinstance(v, g.DistanciaPuntoPlano):
            planos.append(Item(v.pie, it.cat))
            if v.valor != 0:
                planos.append(Item(Segmento3D(v.punto, v.pie), it.cat))
        elif isinstance(v, (Punto, Recta, Plano, Segmento3D)):
            planos.append(it)
    # la base de un poliedro la dibuja el poliedro, con su visibilidad: dibujarla
    # aparte taparía sus aristas ocultas
    vertices_solidos = [v for it in planos if isinstance(it.valor, g.Poliedro) for v in it.valor.vertices]
    planos = [it for it in planos if not (isinstance(it.valor, g.Poligono) and not it.valor.curva and vertices_solidos
                                          and all(any(v.coincide(w) for w in vertices_solidos) for v in it.valor.vertices))]
    unicos: list[Item] = []
    for it in planos:
        dup = next((u for u in unicos if _mismo(u.valor, it.valor)), None)
        if dup is None:
            unicos.append(it)
        elif PRIORIDAD[it.cat] > PRIORIDAD[dup.cat] and not (dup.cat == "dato" and isinstance(dup.valor, Punto)):
            dup.cat = it.cat  # un punto dato se sigue dibujando como dato aunque intervenga en la solución
    return unicos


def _mismo(a, b) -> bool:
    if type(a) is not type(b) or not isinstance(a, (Punto, Recta, Plano)):
        return a is b
    if a is b:
        return True
    if a.nombre and b.nombre and a.nombre != b.nombre:
        return False
    if isinstance(a, Punto):
        return a.nombre == b.nombre and a.coincide(b)
    if isinstance(a, Recta):
        return a.nombre == b.nombre and g.rectas_coinciden(a, b)
    return a.nombre == b.nombre and g.planos_coinciden(a, b)


def _puntos_notables(items: list[Item]) -> list[np.ndarray]:
    pts: list[Punto] = []
    for it in items:
        v = it.valor
        if isinstance(v, Punto):
            pts.append(v)
        elif isinstance(v, (Recta, Plano)):
            pts += list(v.referencias)
        elif isinstance(v, Segmento3D):
            pts += [v.a, v.b]
        elif isinstance(v, g.VerdaderaMagnitud):
            pts += [v.a, v.b, v.b_girado]
        elif isinstance(v, PuntoAbatido):
            pts += [v.punto, v.original]
        elif isinstance(v, g.Poligono):
            pts += list(v.vertices)
        elif isinstance(v, g.PoligonoAbatido):
            pts += [x.punto for x in v.vertices]
        elif isinstance(v, g.Poliedro):
            pts += list(v.vertices)
        elif isinstance(v, g.Seccion):
            pts += list(v.poligono.vertices)
        elif isinstance(v, g.Esfera):
            r = float(v.radio)
            c = v.centro.como_float()
            pts += [Punto.de([round(c[0] + dx, 3), round(c[1] + dy, 3), round(c[2] + dz, 3)])
                    for dx, dy, dz in ((r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r))]
        elif isinstance(v, g.SeccionEsfera):
            pts += list(v.poligono.vertices)
        elif isinstance(v, Dibujado):
            pts += [Punto.de([round(float(c), 3) for c in q]) for q in v.en_el_espacio()]
        elif isinstance(v, g.SolidoRevolucion):
            import math as _m

            pts += [Punto.de([round(float(c), 3) for c in q]) for phi in (0, _m.pi / 2, _m.pi, 3 * _m.pi / 2)
                    for q in (v.punto_base(phi), v.punto_tapa(phi))]
    return [np.array(p.como_float()) for p in pts]


# ====================================================================== encaje
def _ventana(items: list[Item], notables: list[np.ndarray]) -> Ventana:
    base = list(notables)
    if not base:
        base = [np.array([0.0, 0.0, 0.0]), np.array([150.0, 0.0, 0.0])]
    caja = _caja(base)
    # Se añaden trazas de rectas y cortes de planos con la LT si caen razonablemente cerca.
    extra = []
    for it in items:
        if it.cat == "auxiliar":
            continue  # las construcciones auxiliares no amplían la lámina
        for p in _trazas_de(it.valor):
            if _dentro(p, caja, 60.0):
                extra.append(p)
    notables.extend(extra)
    x0, x1, arriba, abajo = _caja(base + extra)
    x0, x1 = x0 - HOLGURA, x1 + HOLGURA
    if x1 - x0 < 120:
        c = (x0 + x1) / 2
        x0, x1 = c - 60, c + 60
    return Ventana(x0, x1, max(arriba, 15) + HOLGURA_V, max(abajo, 15) + HOLGURA_V)


def _caja(pts) -> tuple[float, float, float, float]:
    xs = [p[0] for p in pts]
    arriba = max(max(p[2], -p[1], 0.0) for p in pts)
    abajo = max(max(p[1], -p[2], 0.0) for p in pts)
    return min(xs), max(xs), arriba, abajo


def _dentro(p, caja, margen) -> bool:
    x0, x1, arriba, abajo = caja
    return (x0 - margen <= p[0] <= x1 + margen
            and max(p[2], -p[1]) <= arriba + margen
            and max(p[1], -p[2]) <= abajo + margen)


def _trazas_de(v) -> list[np.ndarray]:
    out = []
    try:
        if isinstance(v, Recta):
            t = g.trazas_recta(v)
            out = [np.array(p.como_float()) for p in (t.h, t.v) if p is not None]
        elif isinstance(v, Plano):
            t = g.trazas_plano(v)
            if t.punto_lt is not None:
                out = [np.array(t.punto_lt.como_float())]
    except CasoDegenerado:
        pass
    return out


def _encajar(esc: Escena) -> tuple[int, int]:
    """Elige la mayor escala normalizada con la que el dibujo cabe en la zona
    y lo centra. Los rótulos no se escalan (mantienen su altura en mm)."""
    xs, ys = [], []
    for e in esc.elementos:
        if isinstance(e, Linea):
            xs += [e.p1[0], e.p2[0]]
            ys += [e.p1[1], e.p2[1]]
        elif isinstance(e, Marca):
            xs.append(e.p[0])
            ys.append(e.p[1])
        elif isinstance(e, Arco):
            xs += [e.centro[0] - e.radio, e.centro[0] + e.radio]
            ys += [e.centro[1] - e.radio, e.centro[1] + e.radio]
    if not xs:
        return (1, 1)
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    xmin, xmax, ymin, ymax = ZONA
    w, h = xmax - xmin, ymax - ymin
    necesaria = min(w / max(bx1 - bx0, 1e-6), h / max(by1 - by0, 1e-6))
    escala = next(((a, b) for a, b in ESCALAS if a / b <= necesaria + 1e-9), ESCALAS[-1])
    s = escala[0] / escala[1]
    ox = xmin + (w - s * (bx1 - bx0)) / 2 - s * bx0
    oy = ymin + (h - s * (by1 - by0)) / 2 - s * by0

    def f(p):
        return (ox + s * p[0], oy + s * p[1])

    for e in esc.elementos:
        if isinstance(e, Linea):
            e.p1, e.p2 = f(e.p1), f(e.p2)
        elif isinstance(e, (Marca, Rotulo)):
            e.p = f(e.p)
        elif isinstance(e, Arco):
            e.centro, e.radio = f(e.centro), e.radio * s
        elif isinstance(e, Relleno):
            e.puntos = [f(q) for q in e.puntos]
    return escala


# ====================================================================== dibujo
def _unitario(direccion) -> np.ndarray:
    """Dirección en coma flotante y de módulo 1 (las direcciones exactas pueden
    tener componentes enormes, lo que estropearía los recortes)."""
    d = np.array([float(c) for c in direccion])
    return d / np.linalg.norm(d)


def _partir_nombre(nombre: str | None) -> tuple[str | None, str | None]:
    if not nombre:
        return None, None
    base, _, sub = nombre.partition("_")
    return base, sub or None


class _Dibujante:
    def __init__(self, esc: Escena, proj: Proyector, v: Ventana, notables: list[np.ndarray],
                 mayusculas: bool = False):
        self.esc, self.proj, self.v, self.notables = esc, proj, v, notables
        self.mayusculas = mayusculas
        self.rotulados: set[str] = set()  # puntos ya rotulados (no se repiten)
        self._cambios: dict[int, dict] = {}

    def _base(self, nombre: str | None) -> tuple[str | None, str | None]:
        """Base y subíndice del rótulo de las proyecciones de un punto."""
        base, sub = _partir_nombre(nombre)
        if base and not self.mayusculas:
            base = base.lower()
        return base, sub

    # ---------------------------------------------------------------- LT
    def linea_de_tierra(self, x_ini: float | None = None, x_fin: float | None = None):
        p = self.proj
        xa = p.xh(self.v.x0) if x_ini is None else p.xh(x_ini)
        xb = p.xh(self.v.x1) if x_fin is None else p.xh(x_fin)
        y = p.y_lt
        self.esc.add(Linea((xa, y), (xb, y), "lt"))
        # Trazos cortos bajo los extremos que identifican la LT
        for x in (xa + 2, xb - 10):
            self.esc.add(Linea((x, y - 1.5), (x + 8, y - 1.5), "lt"))

    # ---------------------------------------------------------------- líneas
    def linea(self, a, b, cat: str):
        """Añade una línea. Las auxiliares que se superponen a otra auxiliar
        colineal se funden en una sola (si no, el discontinuo se ve continuo)."""
        if cat == "auxiliar":
            for e in self.esc.de_tipo(Linea):
                if e.cat == "auxiliar" and _colineales(e.p1, e.p2, a, b):
                    e.p1, e.p2 = _union(e.p1, e.p2, a, b)
                    return
        self.esc.add(Linea(a, b, cat))

    # ---------------------------------------------------------------- despacho
    def dibujar(self, it: Item):
        v = it.valor
        if isinstance(v, Punto):
            self.punto(v, it.cat)
        elif isinstance(v, Recta):
            self.recta(v, it.cat)
        elif isinstance(v, Plano):
            self.plano(v, it.cat)
        elif isinstance(v, Segmento3D):
            self.segmento(v, it.cat)
        elif isinstance(v, g.VerdaderaMagnitud):
            self.verdadera_magnitud(v, it.cat)
        elif isinstance(v, g.Abatimiento):
            self.abatimiento(v, it.cat)
        elif isinstance(v, PuntoAbatido):
            self.punto_abatido(v, it.cat)
        elif isinstance(v, g.SistemaCambio):
            self._registrar_cambio(v, it.cat)
        elif isinstance(v, g.ProyeccionCambio):
            self.proyeccion_cambio(v, it.cat)
        elif isinstance(v, g.Poligono):
            self.poligono(v, it.cat)
        elif isinstance(v, g.PoligonoAbatido):
            self.poligono_abatido(v, it.cat)
        elif isinstance(v, g.Poliedro):
            self.poliedro(v, it.cat)
        elif isinstance(v, g.SolidoRevolucion):
            self.solido_revolucion(v, it.cat)
        elif isinstance(v, g.Esfera):
            self.esfera(v, it.cat)
        elif isinstance(v, g.SeccionEsfera):
            self.seccion_esfera(v, it.cat)
        elif isinstance(v, g.SeccionCurva):
            self.seccion_curva(v, it.cat)
        elif isinstance(v, g.NivelAuxiliar):
            self.nivel_auxiliar(v)
        elif isinstance(v, g.Seccion):
            self.seccion(v, it.cat)
        elif isinstance(v, Dibujado):
            self.dibujado(v, it.cat)
        elif isinstance(v, CorteRectaSolido):
            self.corte_recta_solido(v, it.cat)

    def dibujado(self, d: Dibujado, cat: str):
        """Un trazo dado que por sí solo no define su elemento: solo en la proyección en que está."""
        proyectar = self.proj.vertical if d.en == "v" else self.proj.horizontal
        pts = [proyectar(q) for q in d.en_el_espacio()]
        if len(pts) == 1:
            self.esc.add(Marca(pts[0], cat))
        else:
            self.linea(pts[0], pts[1], cat)
        fin = max(pts, key=lambda q: abs(q[1] - self.proj.y_lt))
        dy = 1.0 if fin[1] > self.proj.y_lt else -3.8
        self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + dy), d.rotulo.rstrip("'"), 1 if d.rotulo.endswith("'") else 0, None, cat,
                            es_proyeccion=True))

    def corte_recta_solido(self, c: CorteRectaSolido, cat: str):
        base, sub = _partir_nombre(c.recta.nombre)
        for proyectar, eje, primas in ((self.proj.horizontal, 2, 0), (self.proj.vertical, 1, 1)):
            trozos = [(proyectar(p), proyectar(q), ve) for p, q, ve in c.vista(eje)]
            for p, q, ve in trozos:
                if np.hypot(q[0] - p[0], q[1] - p[1]) > 0.05:
                    self.esc.add(Linea(p, q, cat if ve else "oculta"))
            fin = max((x for p, q, _ in trozos for x in (p, q)), key=lambda q: q[0])
            if base:
                self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + 0.8), base, primas, sub, cat, es_proyeccion=True))

    # ---------------------------------------------------------------- punto
    def punto(self, p: Punto, cat: str):
        h, vv = self.proj.horizontal(p), self.proj.vertical(p)
        if abs(h[1] - vv[1]) > 1e-6:
            self.esc.add(Linea(h, vv, "referencia"))
        self.esc.add(Marca(h, cat))
        self.esc.add(Marca(vv, cat))
        base, sub = self._base(p.nombre)
        if base and p.nombre not in self.rotulados:
            self.rotulados.add(p.nombre)
            arriba_h = h[1] > self.proj.y_lt  # proyección horizontal por encima de la LT
            dy_h = 1.0 if arriba_h else -3.8
            dy_v = 1.0 if vv[1] >= self.proj.y_lt else -3.8
            self.esc.add(Rotulo((h[0] + 1.0, h[1] + dy_h), base, 0, sub, cat, es_proyeccion=True))
            self.esc.add(Rotulo((vv[0] + 1.0, vv[1] + dy_v), base, 1, sub, cat, es_proyeccion=True))

    # ---------------------------------------------------------------- recta
    def _restricciones(self):
        v = self.v
        return [
            ((1, 0, 0), v.x0, v.x1),
            ((0, 1, 0), -v.arriba, v.abajo),
            ((0, 0, 1), -v.abajo, v.arriba),
        ]

    def recta(self, r: Recta, cat: str):
        tramo = self._tramo(r)
        if tramo is None:
            return
        a, b = tramo
        base, sub = _partir_nombre(r.nombre)
        for proyectar, primas in ((self.proj.horizontal, 0), (self.proj.vertical, 1)):
            pa, pb = proyectar(a), proyectar(b)
            if np.hypot(pb[0] - pa[0], pb[1] - pa[1]) < 0.05:
                self.esc.add(Marca(pa, cat))  # recta proyectante: su proyección es un punto
                fin = pa
            else:
                self.linea(pa, pb, cat)
                fin = max(pa, pb, key=lambda q: (q[0], -q[1] if primas == 0 else q[1]))
            if base:
                self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + 0.8), base, primas, sub, cat, es_proyeccion=True))

    def _tramo(self, r: Recta):
        """Tramo 3D (dos puntos) que se dibuja de una recta: cubre sus puntos
        notables y sus trazas, prolongado un poco y recortado a la ventana."""
        p0 = np.array(r.punto.como_float())
        d = _unitario(r.direccion)
        dd = float(d @ d)
        ts = []
        for q in self.notables + _trazas_de(r):
            w = q - p0
            if np.linalg.norm(np.cross(w, d)) / np.sqrt(dd) < 1e-6:
                ts.append(float(w @ d) / dd)
        largo = np.sqrt(dd)
        if len(ts) < 2 or max(ts) - min(ts) < 1e-9:
            c = ts[0] if ts else 0.0
            ts = [c - 40 / largo, c + 40 / largo]
        t0 = min(ts) - EXTENSION_RECTA / largo
        t1 = max(ts) + EXTENSION_RECTA / largo
        tramo = recortar(p0, d, t0, t1, self._restricciones())
        if tramo is None:
            return None
        return p0 + tramo[0] * d, p0 + tramo[1] * d

    # ---------------------------------------------------------------- plano
    def plano(self, pl: Plano, cat: str):
        try:
            t = g.trazas_plano(pl)
        except CasoDegenerado:
            return
        base, sub = _partir_nombre(pl.nombre)
        v = self.v
        x_lim = ((1, 0, 0), v.x0, v.x1)
        if t.horizontal is not None:
            self._traza(t.horizontal, cat, base, sub, 0,
                        [x_lim, ((0, 1, 0), 0, v.abajo)], [x_lim, ((0, 1, 0), -v.arriba, 0)])
        if t.vertical is not None:
            self._traza(t.vertical, cat, base, sub, 1,
                        [x_lim, ((0, 0, 1), 0, v.arriba)], [x_lim, ((0, 0, 1), -v.abajo, 0)])

    def _traza(self, r: Recta, cat, base, sub, primas, visible, otro_lado):
        p0 = np.array(r.punto.como_float())
        d = _unitario(r.direccion)
        proyectar = self.proj.horizontal if primas == 0 else self.proj.vertical
        tramo = recortar(p0, d, -1e6, 1e6, visible)
        estilo = cat
        if tramo is None:
            tramo = recortar(p0, d, -1e6, 1e6, otro_lado)
            estilo = "oculta" if cat != "auxiliar" else cat
        if tramo is None:
            return
        pa, pb = proyectar(p0 + tramo[0] * d), proyectar(p0 + tramo[1] * d)
        self.linea(pa, pb, estilo)
        # Rótulo en el extremo más alejado de la LT (o el derecho si es paralela)
        y_lt = self.proj.y_lt
        fin = max(pa, pb, key=lambda q: (round(abs(q[1] - y_lt), 3), q[0]))
        if base:
            dy = 0.8 if fin[1] >= y_lt else -3.8
            self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + dy), base, primas, sub, cat, es_proyeccion=True))

    # ---------------------------------------------------------------- segmento
    def segmento(self, s: Segmento3D, cat: str):
        proyecciones = [self.proj.horizontal, self.proj.vertical]
        if s.a.z == 0 and s.b.z == 0:
            proyecciones = [self.proj.horizontal]  # segmento en el PH (p. ej. abatido)
        elif s.a.y == 0 and s.b.y == 0:
            proyecciones = [self.proj.vertical]
        for proyectar in proyecciones:
            pa, pb = proyectar(s.a), proyectar(s.b)
            if np.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 0.05:
                self.linea(pa, pb, s.estilo or cat)
                if s.etiqueta:
                    m = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                    self.esc.add(Rotulo((m[0] - 6.0, m[1] + 1.0), s.etiqueta, 0, None, s.estilo or cat, altura=2.4))


    # ---------------------------------------------------------------- arcos
    def arco(self, c, p0, p1, cat: str):
        r = float(np.hypot(p0[0] - c[0], p0[1] - c[1]))
        if r < 1e-6:
            return
        a0 = np.degrees(np.arctan2(p0[1] - c[1], p0[0] - c[0]))
        a1 = np.degrees(np.arctan2(p1[1] - c[1], p1[0] - c[0]))
        delta = (a1 - a0 + 540.0) % 360.0 - 180.0  # arco menor
        if abs(delta) < 1e-6:
            return
        if delta > 0:
            self.esc.add(Arco(c, r, a0, a0 + delta, cat))
        else:
            self.esc.add(Arco(c, r, a1, a1 - delta, cat))

    # ---------------------------------------------------------------- giro (VM)
    def verdadera_magnitud(self, vm: g.VerdaderaMagnitud, cat: str):
        if vm.metodo == "giro_vertical":
            giro, vista = self.proj.horizontal, self.proj.vertical
        else:
            giro, vista = self.proj.vertical, self.proj.horizontal
        c, p0, p1 = giro(vm.a), giro(vm.b), giro(vm.b_girado)
        self.arco(c, p0, p1, "auxiliar")  # trayectoria de B alrededor del eje
        self.linea(c, p1, "auxiliar")  # segmento girado: paralelo a la LT
        q0, q1, qa = vista(vm.b), vista(vm.b_girado), vista(vm.a)
        self.linea(q0, q1, "auxiliar")  # en la otra proyección B se mueve paralelo a la LT
        # eje (vertical o de punta): en la vista es perpendicular a la LT por a' (o a)
        extremo = qa[1] + (10.0 if qa[1] >= 0 else -10.0)
        self.linea((qa[0], 0.0), (qa[0], extremo), "auxiliar")
        base, sub = _partir_nombre(vm.a.nombre)
        if base:
            dy = 1.0 if extremo >= 0 else -3.8
            self.esc.add(Rotulo((qa[0] + 1.0, extremo + dy), "e", 1 if vista == self.proj.vertical else 0, None, "auxiliar"))
        self.punto(vm.b_girado, cat)
        self.linea(qa, q1, cat)  # verdadera magnitud
        m = ((qa[0] + q1[0]) / 2, (qa[1] + q1[1]) / 2)
        self.esc.add(Rotulo((m[0] + 1.0, m[1] + 1.2), "VM", 0, None, cat, altura=2.6))

    # ---------------------------------------------------------------- abatimiento
    def abatimiento(self, ab: g.Abatimiento, cat: str):
        horizontal = ab.tipo == "horizontal"
        proy = self.proj.horizontal if horizontal else self.proj.vertical
        base, sub = _partir_nombre(ab.plano.nombre)
        sobre_proyeccion = ab.sobre.d == 0  # PH o PV
        if not sobre_proyeccion:
            tramo = self._tramo(ab.charnela)
            if tramo is not None:
                self.linea(proy(tramo[0]), proy(tramo[1]), "auxiliar")
            return
        try:
            t = g.trazas_plano(ab.plano)
        except CasoDegenerado:
            return
        otra = t.vertical if horizontal else t.horizontal
        if otra is None:
            return
        # Dos puntos exactos de la otra traza: su corte con la LT (o un punto
        # cualquiera) y otro situado hacia el extremo visible de la traza.
        v = self.v
        visible = [((1, 0, 0), v.x0, v.x1),
                   ((0, 0, 1), 0, v.arriba) if horizontal else ((0, 1, 0), 0, v.abajo)]
        p0 = np.array(otra.punto.como_float())
        d = np.array([float(c) for c in otra.direccion])  # sin normalizar: t se usa con punto_en()
        tramo = recortar(p0, d, -1e6, 1e6, visible)
        if tramo is None:
            return
        t0, t1 = (sp.Rational(round(x, 3)).limit_denominator(1000) for x in tramo)
        a, b = ab.abatir(otra.punto_en(t0)), ab.abatir(otra.punto_en(t1))
        # la traza abatida se recorta a la ventana de dibujo, como las demás rectas
        fa, fb = np.array(a.como_float()), np.array(b.como_float())
        recorte = recortar(fa, fb - fa, 0.0, 1.0, self._restricciones())
        if recorte is None:
            return
        pa = proy(fa + recorte[0] * (fb - fa))
        pb = proy(fa + recorte[1] * (fb - fa))
        self.linea(pa, pb, cat)
        fin = max(pa, pb, key=lambda q: abs(q[1]))
        if base:
            etiqueta = f"({base}{'' if not horizontal else chr(39)})"
            dy = 0.8 if fin[1] >= 0 else -3.8
            self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + dy), etiqueta, 0, sub, cat))

    def punto_abatido(self, pa: PuntoAbatido, cat: str, marca_cat: str | None = None):
        ab = pa.abatimiento
        proy = self.proj.horizontal if ab.tipo == "horizontal" else self.proj.vertical
        q, o = proy(pa.punto), proy(pa.original)
        en_charnela = np.hypot(q[0] - o[0], q[1] - o[1]) <= 0.05
        if not en_charnela:
            self.linea(o, q, "abatimiento")  # trayectoria: perpendicular a la charnela
            if pa.construccion:
                self._triangulo_abatimiento(pa, proy, q)
        self.esc.add(Marca(q, marca_cat or "abatimiento", radio=0.45))
        if en_charnela:
            return  # el punto está en la charnela: no se mueve ni se rotula de nuevo
        base, sub = _partir_nombre(pa.original.nombre or pa.punto.nombre)
        if base:
            if not self.mayusculas:
                base = base.lower()
            dy = 1.0 if q[1] >= self.proj.y_lt else -3.8
            color = marca_cat or "abatimiento"
            if pa.notacion == "cero":
                self.esc.add(Rotulo((q[0] + 1.0, q[1] + dy), base, 0, (sub or "") + "0", color, altura=2.6))
            else:
                self.esc.add(Rotulo((q[0] + 1.0, q[1] + dy), f"({base})", 0, sub, color, altura=2.6))

    def _triangulo_abatimiento(self, pa: PuntoAbatido, proy, q):
        """Construcción clásica: triángulo rectángulo con la cota (o el
        alejamiento) del punto como cateto y arco con centro en la charnela."""
        ab = pa.abatimiento
        x = pa.original.v
        n = ab.sobre.n
        sobre = x - (ab.sobre.evaluar(pa.original) / n.dot(n)) * n  # proyección sobre la referencia
        sobre_p = Punto.desde_vector(sobre)
        f = g.pie_perpendicular_a_recta(sobre_p, ab.charnela)
        dist = float(abs(ab.sobre.evaluar(pa.original)) / sp.sqrt(n.dot(n)))
        c = np.array([float(k) for k in ab.charnela.direccion])
        c /= np.linalg.norm(c)
        xs = np.array(sobre_p.como_float())
        t = xs + dist * c
        ps, pf, pt = proy(xs), proy(f), proy(t)
        self.linea(ps, pt, "abatimiento")  # cateto: cota del punto, paralelo a la charnela
        self.linea(pf, pt, "abatimiento")  # hipotenusa: radio del abatimiento
        self.arco(pf, pt, q, "abatimiento")

    # ---------------------------------------------------------------- polígonos
    def poligono(self, pol: g.Poligono, cat: str):
        for proyectar in (self.proj.horizontal, self.proj.vertical):
            for a, b in pol.lados():
                pa, pb = proyectar(a), proyectar(b)
                if np.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 0.05:
                    self.linea(pa, pb, cat)

    def poligono_abatido(self, pa: g.PoligonoAbatido, cat: str):
        proy = self.proj.horizontal if pa.abatimiento.tipo == "horizontal" else self.proj.vertical
        trazo = "vm" if cat == "solucion" else "abatimiento"
        vs = pa.vertices
        pts = [proy(x.punto) for x in vs]
        if trazo == "vm":
            self.esc.add(Relleno(pts, "vm"))
        for i in range(len(vs)):
            self.linea(pts[i], pts[(i + 1) % len(vs)], trazo)
        if pa.original.curva:
            # curva: solo la construcción del punto más alejado de la charnela
            lejano = max(vs, key=lambda x: np.hypot(*np.subtract(proy(x.punto), proy(x.original))))
            lejano.construccion = True
            q, o = proy(lejano.punto), proy(lejano.original)
            self.linea(o, q, "abatimiento")
            self._triangulo_abatimiento(lejano, proy, q)
            return
        for x in vs:
            self.punto_abatido(x, cat, marca_cat=trazo)
        if trazo == "abatimiento":
            self._afinidad(pa, proy)

    def _afinidad(self, pa: g.PoligonoAbatido, proy):
        """Desabatimiento por afinidad (eje = charnela), como se hace a mano:
        si X₀ y un vértice ya conocido Y₀ (empezando por B, el construido con el
        arco) definen una recta que corta a la charnela en K, la recta K–y pasa
        por x. Para cada vértice se elige el conocido que da el corte más
        cercano, y los puntos K se numeran 1, 2…"""
        ref = next((x for x in pa.vertices if x.construccion), None)
        if ref is None:
            return
        c = pa.abatimiento.charnela
        c0 = np.array(proy(c.punto))
        u = np.array(proy(c.punto_en(1))) - c0
        u /= np.linalg.norm(u)
        conocidos = [ref] + [x for x in pa.vertices
                             if np.linalg.norm(np.subtract(proy(x.punto), proy(x.original))) < 0.05]
        pendientes = [x for x in pa.vertices if x not in conocidos]
        n = 0
        limite = 60.0  # mm: un corte más lejano se sale de la lámina
        while pendientes:
            mejor = None
            for x in pendientes:
                x0 = np.array(proy(x.punto))
                for y in conocidos:
                    y0 = np.array(proy(y.punto))
                    d = x0 - y0
                    m = np.array([d, -u]).T
                    if np.linalg.norm(d) < 0.05 or abs(np.linalg.det(m)) < 1e-9:
                        continue
                    t, _ = np.linalg.solve(m, c0 - y0)
                    k = y0 + t * d
                    dist = np.linalg.norm(k - x0)
                    if mejor is None or dist < mejor[0]:
                        mejor = (dist, x, y, k)
            if mejor is None or mejor[0] > limite:
                break  # el resto queda con su perpendicular a la charnela
            _, x, y, k = mejor
            x0, xo = np.array(proy(x.punto)), np.array(proy(x.original))
            y0, yo = np.array(proy(y.punto)), np.array(proy(y.original))
            # recta abatida Y₀X₀ hasta K y su homóloga K–y–x
            self.linea(tuple(min((y0, x0), key=lambda q: -np.linalg.norm(q - k))), tuple(k), "abatimiento")
            self.linea(tuple(k), tuple(max((yo, xo), key=lambda q: np.linalg.norm(q - k))), "abatimiento")
            if np.linalg.norm(k - yo) > 0.5 and np.linalg.norm(k - y0) > 0.5:  # K no es un vértice
                n += 1
                self.esc.add(Marca(tuple(k), "abatimiento", radio=0.4))
                self.esc.add(Rotulo((k[0] + 1.0, k[1] + 1.0), str(n), 0, None, "abatimiento", altura=2.4))
            conocidos.append(x)
            pendientes.remove(x)

    # ---------------------------------------------------------------- poliedros
    VISTAS = (("horizontal", (0.0, 0.0, 1.0)), ("vertical", (0.0, 1.0, 0.0)))

    def _caras_vistas(self, pol: g.Poliedro, mirada) -> list[bool]:
        """Cara vista si su normal exterior apunta hacia el observador
        (desde arriba en la proyección horizontal, desde delante en la vertical)."""
        m = np.array(mirada)
        return [float(np.array([float(c) for c in pol.normal_exterior(k)]) @ m) > -1e-9
                for k in range(len(pol.caras))]

    def poliedro(self, pol: g.Poliedro, cat: str):
        for nombre_vista, mirada in self.VISTAS:
            proyectar = self.proj.horizontal if nombre_vista == "horizontal" else self.proj.vertical
            vistas = self._caras_vistas(pol, mirada)
            for i, j in pol.aristas():
                caras = pol.caras_de_arista(i, j)
                visible = any(vistas[k] for k in caras)
                pa, pb = proyectar(pol.vertices[i]), proyectar(pol.vertices[j])
                if np.hypot(pb[0] - pa[0], pb[1] - pa[1]) > 0.05:
                    self.linea(pa, pb, cat if visible or cat != "solucion" else "oculta")
        # rótulos y líneas de referencia de los vértices
        for p in pol.vertices:
            h, vv = self.proj.horizontal(p), self.proj.vertical(p)
            if abs(h[1] - vv[1]) > 1e-6:
                self.esc.add(Linea(h, vv, "referencia"))
            if p.nombre in self.rotulados:
                continue
            base, sub = self._base(p.nombre)
            if base:
                self.rotulados.add(p.nombre)
                self.esc.add(Rotulo((h[0] + 1.0, h[1] + (1.0 if h[1] > self.proj.y_lt else -3.6)), base, 0, sub, "texto", altura=2.6, es_proyeccion=True))
                self.esc.add(Rotulo((vv[0] + 1.0, vv[1] + (1.0 if vv[1] >= self.proj.y_lt else -3.6)), base, 1, sub, "texto", altura=2.6, es_proyeccion=True))

    def seccion(self, s: g.Seccion, cat: str):
        trazo = "seccion" if cat == "solucion" else cat
        vs = s.poligono.vertices
        for nombre_vista, mirada in self.VISTAS:
            proyectar = self.proj.horizontal if nombre_vista == "horizontal" else self.proj.vertical
            vistas = self._caras_vistas(s.poliedro, mirada)
            pts = [proyectar(p) for p in vs]
            if trazo == "seccion":
                self.esc.add(Relleno(pts, "seccion"))
            for k in range(len(vs)):
                cara = s.caras[k]
                visible = cara is None or vistas[cara]
                self.esc.add(Linea(pts[k], pts[(k + 1) % len(vs)], trazo if visible else "oculta"))
                if not visible and trazo == "seccion":
                    # oculta, pero en el color de la sección: discontinua roja
                    self.esc.elementos[-1].cat = "seccion_oculta"
            primas = 0 if nombre_vista == "horizontal" else 1
            for p, q in zip(vs, pts):
                self.esc.add(Rotulo((q[0] + 0.8, q[1] + 0.8), p.nombre or "", primas, None, trazo, altura=2.2,
                                         es_proyeccion=True))

    # ---------------------------------------------------------------- sólidos de revolución
    def _polilinea(self, puntos2d, estilos):
        """Polilínea con un estilo por tramo (tramos consecutivos del mismo estilo se unen)."""
        for i in range(len(puntos2d) - 1):
            a, b = puntos2d[i], puntos2d[i + 1]
            if np.hypot(b[0] - a[0], b[1] - a[1]) > 1e-3:
                self.esc.add(Linea(a, b, estilos[i]))

    @staticmethod
    def _degenerada(pts2d) -> bool:
        """¿La figura proyectada es un segmento (se ve de canto)?"""
        p = np.array(pts2d)
        c = p - p.mean(axis=0)
        return bool(np.linalg.svd(c, compute_uv=False)[-1] < 0.05 * np.sqrt(len(p)))

    def _segmento_envolvente(self, pts2d, cat):
        p = np.array(pts2d)
        c = p.mean(axis=0)
        d = np.linalg.svd(p - c)[2][0]
        t = (p - c) @ d
        self.esc.add(Linea(tuple(c + t.min() * d), tuple(c + t.max() * d), cat))

    def solido_revolucion(self, s: g.SolidoRevolucion, cat: str):
        import math

        n = 120
        fis = [2 * math.pi * i / n for i in range(n + 1)]
        for nombre_vista, mirada in self.VISTAS:
            m = np.array(mirada)
            proyectar = self.proj.horizontal if nombre_vista == "horizontal" else self.proj.vertical
            k = s.k
            for radio, centro_fn, normal_cara in ((s.radio_base, s.punto_base, -k), (s.radio_superior, s.punto_tapa, k)):
                if float(radio) <= 0:
                    continue
                pts = [proyectar(centro_fn(f)) for f in fis]
                if self._degenerada(pts):
                    self._segmento_envolvente(pts, cat)
                    continue
                estilos = []
                for f0, f1 in zip(fis[:-1], fis[1:]):
                    fm = (f0 + f1) / 2
                    visible = s.normal_lateral(fm) @ m > 1e-9 or normal_cara @ m > 1e-9
                    estilos.append(cat if visible or cat == "auxiliar" else "oculta")
                self._polilinea(pts, estilos)
            for f in s.generatrices_contorno(m):
                self.linea(proyectar(s.punto_base(f)), proyectar(s.punto_tapa(f)), cat)
            # eje: en la vista en la que se ve de frente, una cruz de centro; en la otra, una recta
            c0, c1 = proyectar(s.c0), proyectar(s.c1)
            r = float(max(s.radio_base, s.radio_superior)) + 5
            if np.hypot(c1[0] - c0[0], c1[1] - c0[1]) < 0.05:
                self.esc.add(Linea((c0[0] - r, c0[1]), (c0[0] + r, c0[1]), "referencia"))
                self.esc.add(Linea((c0[0], c0[1] - r), (c0[0], c0[1] + r), "referencia"))
            else:
                d = np.subtract(c1, c0) / np.hypot(*np.subtract(c1, c0))
                self.esc.add(Linea(tuple(np.array(c0) - 5 * d), tuple(np.array(c1) + 5 * d), "referencia"))

    def esfera(self, e: g.Esfera, cat: str):
        """Contorno aparente: en cada proyección, la circunferencia de radio r alrededor del centro."""
        import math

        r = float(e.radio)
        for proyectar in (self.proj.horizontal, self.proj.vertical):
            c = proyectar(e.centro)
            pts = [(c[0] + r * math.cos(2 * math.pi * i / 144), c[1] + r * math.sin(2 * math.pi * i / 144))
                   for i in range(145)]
            self._polilinea(pts, [cat] * 144)
            for dx, dy in ((1, 0), (0, 1)):  # cruz de centro
                self.esc.add(Linea((c[0] - dx * (r + 4), c[1] - dy * (r + 4)), (c[0] + dx * (r + 4), c[1] + dy * (r + 4)),
                                   "referencia"))

    def seccion_esfera(self, s: g.SeccionEsfera, cat: str):
        """La circunferencia de sección: en cada proyección, una elipse (o un segmento si el plano se
        ve de canto); la mitad que queda detrás de la esfera (debajo en planta, detrás en alzado), a trazos."""
        trazo = "seccion" if cat == "solucion" else cat
        vs = s.poligono.vertices
        c3 = np.array(s.esfera.centro.como_float())
        for nombre_vista, (eje, _) in (("horizontal", (2, None)), ("vertical", (1, None))):
            proyectar = self.proj.horizontal if nombre_vista == "horizontal" else self.proj.vertical
            pts = [proyectar(p) for p in vs]
            if self._degenerada(pts):
                self._segmento_envolvente(pts, trazo)
                continue
            if trazo == "seccion":
                self.esc.add(Relleno(pts, "seccion"))
            f = [np.array(p.como_float()) for p in vs]
            estilos = []
            for i in range(len(vs)):
                medio = (f[i][eje] + f[(i + 1) % len(vs)][eje]) / 2
                visible = medio >= c3[eje] - 1e-9
                estilos.append(trazo if visible else ("seccion_oculta" if trazo == "seccion" else "oculta"))
            self._polilinea(pts + [pts[0]], estilos)

    def nivel_auxiliar(self, n: g.NivelAuxiliar):
        """Plano auxiliar perpendicular al eje: su traza en alzado, la
        circunferencia que corta al sólido en planta y los puntos obtenidos,
        numerados en las dos proyecciones."""
        import math

        s = n.solido
        centro = s.c0 + n.altura * s.k
        e1, e2 = s.base_local()
        circ = [centro + n.radio * (math.cos(f) * e1 + math.sin(f) * e2) for f in np.linspace(0, 2 * math.pi, 73)]
        for proyectar in (self.proj.horizontal, self.proj.vertical):
            pts = [proyectar(q) for q in circ]
            if self._degenerada(pts):
                # se ve de canto: traza del plano auxiliar, un poco más larga que el sólido
                p = np.array(pts)
                c = p.mean(axis=0)
                d = np.linalg.svd(p - c)[2][0]
                t = (p - c) @ d
                self.esc.add(Linea(tuple(c + (t.min() - 8) * d), tuple(c + (t.max() + 8) * d), "auxiliar"))
            else:
                self._polilinea(pts, ["auxiliar"] * (len(pts) - 1))
        for k, p in enumerate(n.puntos):
            h, v = self.proj.horizontal(p), self.proj.vertical(p)
            self.esc.add(Linea(h, v, "referencia"))
            for q in (h, v):
                self.esc.add(Marca(q, "seccion", radio=0.45))
                self.esc.add(Rotulo((q[0] + 0.8, q[1] + 0.8), str(n.numero + k), 0, None, "seccion", altura=2.2))

    def seccion_curva(self, s: g.SeccionCurva, cat: str):
        trazo = "seccion" if cat == "solucion" else cat
        vs = s.poligono.vertices
        for nombre_vista, mirada in self.VISTAS:
            m = np.array(mirada)
            proyectar = self.proj.horizontal if nombre_vista == "horizontal" else self.proj.vertical
            pts = [proyectar(p) for p in vs]
            if self._degenerada(pts):  # el plano se ve de canto: la sección es un segmento de su traza
                self._segmento_envolvente(pts, trazo)
                continue
            if trazo == "seccion":
                self.esc.add(Relleno(pts, "seccion"))
            estilos = []
            for cara, phi in s.superficie:
                if cara == "lateral":
                    visible = s.solido.normal_lateral(phi) @ m > 1e-9
                else:
                    normal = -s.solido.k if cara == "base" else s.solido.k
                    visible = normal @ m > -1e-9  # una base vista de canto es contorno: se ve
                estilos.append(trazo if visible else ("seccion_oculta" if trazo == "seccion" else "oculta"))
            self._polilinea(pts + [pts[0]], estilos)

    # ---------------------------------------------------------------- cambio de plano
    def _registrar_cambio(self, s: g.SistemaCambio, cat: str) -> dict:
        reg = self._cambios.setdefault(id(s), {"sistema": s, "params": [], "cat": cat})
        if PRIORIDAD[cat] > PRIORIDAD[reg["cat"]]:
            reg["cat"] = cat
        return reg

    def _mapa_cambio(self, s: g.SistemaCambio, x: np.ndarray):
        """Nueva proyección de un punto 3D, el pie sobre LT1 y la proyección
        antigua (todo en coordenadas de modelo) y la abscisa sobre LT1."""
        o = np.array(s.origen.como_float())
        e = np.array([float(c) for c in s.e])
        n = np.array([float(c) for c in s.delante])
        if s.tipo == "vertical":
            base = np.array([x[0], x[1], 0.0])
            t = float((base - o) @ e)
            f = o + t * e
            q = f - x[2] * n
            pr = self.proj.horizontal
        else:
            base = np.array([x[0], 0.0, x[2]])
            t = float((base - o) @ e)
            f = o + t * e
            q = f - x[1] * n
            pr = self.proj.vertical
        return pr(q), pr(f), pr(x), t

    def proyeccion_cambio(self, prc: g.ProyeccionCambio, cat: str):
        s = prc.sistema
        reg = self._registrar_cambio(s, "auxiliar")
        e = prc.elemento
        primas = 1 if s.tipo == "vertical" else 0
        base, sub = _partir_nombre(e.nombre)
        sub = (sub or "") + "1"
        if isinstance(e, Punto):
            q, f, o, t = self._mapa_cambio(s, np.array(e.como_float()))
            reg["params"].append(t)
            if np.hypot(q[0] - o[0], q[1] - o[1]) > 0.05:
                self.linea(o, q, "referencia")
            self.esc.add(Marca(q, cat))
            if base:
                self.esc.add(Rotulo((q[0] + 1.0, q[1] + 1.0), base.lower(), primas, sub, cat))
        elif isinstance(e, Recta):
            tramo = self._tramo(e)
            if tramo is None:
                return
            qa, _, _, ta = self._mapa_cambio(s, tramo[0])
            qb, _, _, tb = self._mapa_cambio(s, tramo[1])
            reg["params"] += [ta, tb]
            self.linea(qa, qb, cat)
            if base:
                fin = max(qa, qb, key=lambda q: q[0])
                self.esc.add(Rotulo((fin[0] + 1.0, fin[1] + 0.8), base, primas, sub, cat))
        elif isinstance(e, Plano) and prc.nueva_traza is not None:
            v = self.v
            lim = ((0, 0, 1), 0, v.arriba) if s.tipo == "vertical" else ((0, 1, 0), 0, v.abajo)
            r = prc.nueva_traza
            p0 = np.array(r.punto.como_float())
            d = _unitario(r.direccion)
            tramo = recortar(p0, d, -1e6, 1e6, [((1, 0, 0), v.x0 - 40, v.x1 + 40), lim])
            if tramo is None:
                return
            qa, _, _, ta = self._mapa_cambio(s, p0 + tramo[0] * d)
            qb, _, _, tb = self._mapa_cambio(s, p0 + tramo[1] * d)
            reg["params"] += [ta, tb]
            self.linea(qa, qb, cat)
            if base:  # rótulo en el extremo más alejado de LT1
                self.esc.add(Rotulo((qb[0] + 1.0, qb[1] + 0.8), base, primas, sub, cat))

    def cerrar_cambios_de_plano(self):
        """Dibuja cada nueva LT1 cubriendo todas las proyecciones hechas en ese sistema."""
        for reg in self._cambios.values():
            s = reg["sistema"]
            ts = reg["params"] or [-40.0, 40.0]
            t0, t1 = min(ts) - 15.0, max(ts) + 15.0
            o = np.array(s.origen.como_float())
            e = np.array([float(c) for c in s.e])
            n = np.array([float(c) for c in s.delante])
            pr = self.proj.horizontal if s.tipo == "vertical" else self.proj.vertical
            a, b = pr(o + t0 * e), pr(o + t1 * e)
            self.esc.add(Linea(a, b, "lt"))
            # trazos de identificación hacia el lado de las proyecciones horizontales
            lado = n if s.tipo == "vertical" else -n
            q0, q1 = pr(o), pr(o + lado)
            nd = np.subtract(q1, q0)
            nd = nd / np.hypot(*nd)
            ed = np.subtract(b, a)
            ed = ed / np.hypot(*ed)
            for ini in (np.array(a) + 2 * ed, np.array(b) - 10 * ed):
                p = ini + 1.5 * nd
                self.esc.add(Linea(tuple(p), tuple(p + 8 * ed), "lt"))
            self.esc.add(Rotulo((b[0] + 1.5, b[1] - 1.0), "LT", 0, "1", "texto"))


def _colineales(p1, p2, q1, q2, tol: float = 0.05) -> bool:
    d = np.subtract(p2, p1)
    largo = float(np.hypot(*d))
    if largo < 1e-9:
        return False
    for q in (q1, q2):
        w = np.subtract(q, p1)
        if abs(d[0] * w[1] - d[1] * w[0]) / largo > tol:
            return False
    # además deben solaparse
    t = sorted(float(np.dot(np.subtract(q, p1), d)) / largo**2 for q in (q1, q2))
    return t[1] >= -1e-6 and t[0] <= 1 + 1e-6


def _union(p1, p2, q1, q2):
    d = np.subtract(p2, p1)
    pts = [p1, p2, q1, q2]
    ts = [float(np.dot(np.subtract(q, p1), d)) for q in pts]
    return tuple(pts[int(np.argmin(ts))]), tuple(pts[int(np.argmax(ts))])


# ====================================================================== cajetín
def _cajetin(esc: Escena, res: Resolucion, escala: tuple[int, int]):
    ej = res.ejercicio
    m = MARGEN
    # Marco y separaciones
    esquinas = [(m, m), (ANCHO - m, m), (ANCHO - m, ALTO - m), (m, ALTO - m)]
    for a, b in zip(esquinas, esquinas[1:] + esquinas[:1]):
        esc.add(Linea(a, b, "marco"))
    esc.add(Linea((m, Y_CAJETIN), (ANCHO - m, Y_CAJETIN), "marco"))
    esc.add(Linea((m, ALTO - m - 9), (ANCHO - m, ALTO - m - 9), "marco"))
    x_leyenda = ANCHO - m - 72
    esc.add(Linea((x_leyenda, m), (x_leyenda, Y_CAJETIN), "marco"))

    # Cabecera
    titulo = ej.titulo or "Ejercicio"
    esc.add(Texto((m + 3, ALTO - m - 6.2), titulo, altura=min(3.6, 185 / (0.85 * max(len(titulo), 1))),
                  negrita=True))
    e = f"1:{escala[1]}" if escala[0] == 1 else f"{escala[0]}:{escala[1]}"
    esc.add(Texto((ANCHO - m - 3, ALTO - m - 6.2),
                  f"Sistema diédrico · Escala {e} · Cotas en mm", altura=2.6, alinear="derecha"))

    # Texto: enunciado, resultados y verificación
    fallos = res.fallos
    n = len(res.comprobaciones)
    lineas: list[tuple[str, str, bool]] = []
    ancho_texto = x_leyenda - m - 6
    altura = 2.5
    while True:
        cpl = int(ancho_texto / (0.68 * altura))
        lineas = []
        if ej.enunciado:
            for i, l in enumerate(textwrap.wrap("Enunciado: " + ej.enunciado, cpl)):
                lineas.append((l, "texto", False))
        lineas.append(("Resultados:", "texto", True))
        for r in resumen_resultados(res):
            for l in textwrap.wrap("• " + r, cpl, subsequent_indent="   "):
                lineas.append((l, "texto", False))
        if not res.pasos:
            lineas.append(("SIN RESOLVER: solo se han dibujado los datos.", "aviso", True))
        elif fallos:
            lineas.append((f"ATENCIÓN: {len(fallos)} de {n} comprobaciones numéricas fallidas. Revisar.", "aviso", True))
        else:
            lineas.append((f"Verificación numérica: {n}/{n} comprobaciones correctas.", "texto", False))
        interlinea = altura * 1.45
        if len(lineas) * interlinea <= Y_CAJETIN - m - 4 or altura <= 1.6:
            break
        altura -= 0.1
    y = Y_CAJETIN - 2 - altura
    for texto, cat, negrita in lineas:
        esc.add(Texto((m + 3, y), texto, cat=cat, altura=altura, negrita=negrita))
        y -= interlinea

    # Leyenda
    y = Y_CAJETIN - 7
    esc.add(Texto((x_leyenda + 3, y + 1.5), "Leyenda", altura=2.6, negrita=True))
    entradas = _entradas_leyenda(esc)
    paso = min(7.0, (Y_CAJETIN - m - 12) / max(len(entradas), 1))
    for cat, nombre in entradas:
        y -= paso
        esc.add(Linea((x_leyenda + 4, y + 1), (x_leyenda + 20, y + 1), cat))
        esc.add(Texto((x_leyenda + 24, y), nombre, altura=2.4))


def _entradas_leyenda(esc: Escena) -> list[tuple[str, str]]:
    usadas = {e.cat for e in esc.elementos if isinstance(e, (Linea, Arco))}
    if "seccion_oculta" in usadas:
        usadas.add("seccion")
    return [(c, n) for c, n in LEYENDA if c in usadas]


def _lineas_enunciado(ej) -> list[str]:
    """Enunciado partido en líneas: cada «\\n» empieza párrafo y las líneas
    que continúan un párrafo se sangran un poco."""
    out = []
    for parrafo in (ej.enunciado or ej.titulo).split("\n"):
        for k, linea in enumerate(textwrap.wrap(parrafo, CARACTERES_LINEA_V)):
            out.append(("   " if k else "") + linea)
    return out


def _cajetin_vertical(esc: Escena, res: Resolucion):
    """Encabezado de la lámina de clase (NOMBRE, FECHA, Nº), enunciado arriba,
    leyenda abajo a la derecha y resultados con la verificación abajo a la izquierda."""
    ej = res.ejercicio
    a, h = esc.ancho, esc.alto
    if ej.lamina.encabezado:
        esc.add(Texto((12, h - 18), "NOMBRE" + "." * 72 + "FECHA" + "." * 18 + "Nº", altura=2.3))
        x0, y0 = a - 34, h - 22
        for p, q in (((x0, y0), (x0 + 22, y0)), ((x0 + 22, y0), (x0 + 22, y0 + 9)),
                     ((x0 + 22, y0 + 9), (x0, y0 + 9)), ((x0, y0 + 9), (x0, y0))):
            esc.add(Linea(p, q, "marco"))
    y = Y_TEXTO_V
    for linea in _lineas_enunciado(ej):
        esc.add(Texto((12, y), linea, altura=ALTURA_TEXTO_V))
        y -= INTERLINEA_V
    # leyenda
    entradas = _entradas_leyenda(esc)
    y = 6 + 4.2 * len(entradas)
    for cat, nombre in entradas:
        esc.add(Linea((a - 52, y + 0.8), (a - 44, y + 0.8), cat))
        esc.add(Texto((a - 42, y), nombre, altura=2.1))
        y -= 4.2
    # verificación y pie (los resultados completos van en el informe)
    n = len(res.comprobaciones)
    estado = ("SIN RESOLVER: solo se han dibujado los datos (no se ha reconocido lo que pide el enunciado)"
              if not res.pasos else f"Verificación numérica: {n}/{n} comprobaciones correctas" if res.ok
              else f"ATENCIÓN: {len(res.fallos)} de {n} comprobaciones fallidas: revisar el informe")
    bien = res.ok and bool(res.pasos)
    esc.add(Texto((8, 8.5), estado, cat="texto" if bien else "aviso", altura=1.9, negrita=not bien))
    esc.add(Texto((a / 2, 3.5), "Lámina resuelta · escala 1:1 en A4 · imprimir a tamaño real (100 %), "
                  "sin «ajustar a la página»", cat="referencia", altura=1.8, alinear="centro"))


# ====================================================================== rótulos
def _notacion(esc: Escena, lam):
    """Con «subíndices», las proyecciones se rotulan a1, a2 y las trazas α1, α2
    en lugar de a, a' y P, P'."""
    if getattr(lam, "proyecciones", "primas") != "subindices":
        return
    for r in esc.de_tipo(Rotulo):
        if r.es_proyeccion:
            r.sub = (r.sub or "") + str(r.primas + 1)
            r.primas = 0


def _caja_rotulo(r: Rotulo, dx: float = 0.0, dy: float = 0.0) -> tuple[float, float, float, float]:
    ancho = (len(r.base) + 0.4 * r.primas) * 0.6 * r.altura + len(r.sub or "") * 0.4 * r.altura
    x, y = r.p[0] + dx, r.p[1] + dy
    return x - 0.2, y - 0.25 * r.altura - 0.2, x + ancho + 0.2, y + r.altura + 0.2


def _cortan(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


_LINEAS_QUE_NO_SE_TAPAN = {"solucion", "oculta", "dato", "seccion", "seccion_oculta", "vm"}


def _segmento_corta_caja(p1, p2, caja) -> bool:
    """¿El segmento p1-p2 atraviesa la caja (x0, y0, x1, y1)? (Liang-Barsky)"""
    x0, y0, x1, y1 = caja
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, p1[0] - x0), (dx, x1 - p1[0]), (-dy, p1[1] - y0), (dy, y1 - p1[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _evitar_solapes(esc: Escena):
    """Recoloca los rótulos que se pisan con otros ya colocados, con un punto
    marcado o con las líneas de la solución: prueba posiciones alrededor de su
    sitio y elige la primera libre (o, si no hay ninguna, la que menos tapa)."""
    marcas = [(m.p[0] - m.radio, m.p[1] - m.radio, m.p[0] + m.radio, m.p[1] + m.radio)
              for m in esc.de_tipo(Marca)]
    lineas = [(l.p1, l.p2) for l in esc.de_tipo(Linea) if l.cat in _LINEAS_QUE_NO_SE_TAPAN]
    colocadas: list[tuple] = []
    for r in esc.de_tipo(Rotulo):
        ancho = _caja_rotulo(r)[2] - _caja_rotulo(r)[0]
        alto = r.altura
        candidatos = [(0, 0), (0, -(alto + 1.2)), (-(ancho + 1.8), 0), (-(ancho + 1.8), -(alto + 1.2)),
                      (0, alto + 0.8), (-(ancho + 1.8), alto + 0.8), (1.5, 0), (0, -2 * (alto + 1.0)),
                      (ancho * 0.5, alto + 1.5), (ancho + 1.5, 0), (2.5, -(alto + 1.2)), (2.5, alto + 0.8)]
        mejor = None
        for dx, dy in candidatos:
            caja = _caja_rotulo(r, dx, dy)
            # un poco más estrecha: rozar una línea en el borde de la caja no tapa el texto
            interior = (caja[0] + 0.3, caja[1] + 0.3, caja[2] - 0.3, caja[3] - 0.3)
            choques = (10 * sum(_cortan(caja, c) for c in colocadas) + 10 * sum(_cortan(caja, m) for m in marcas)
                       + sum(_segmento_corta_caja(a, b, interior) for a, b in lineas))
            if mejor is None or choques < mejor[0]:
                mejor = (choques, dx, dy, caja)
            if choques == 0:
                break
        _, dx, dy, caja = mejor
        r.p = (r.p[0] + dx, r.p[1] + dy)
        colocadas.append(caja)


def _fraccion(s: float) -> Fraction:  # utilidad para tests
    return Fraction(s).limit_denominator(20)
