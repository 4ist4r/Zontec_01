"""Operaciones de la fase 5: paralelismo, perpendicularidad, distancias,
ángulos, abatimiento, giro y cambio de plano."""

from __future__ import annotations

import numpy as np

from ..geometria import primitivas as g
from ..geometria.primitivas.abatimiento import PuntoAbatido, abatir_punto_marcado
from . import verificacion as v
from .registro import Operacion, registrar


# ---------------------------------------------------------------- utilidades numéricas
def _vec(x) -> np.ndarray:
    return np.array([float(c) for c in x], dtype=float)


def _dir(r) -> np.ndarray:
    return _vec(r.direccion)


def _nor(p) -> np.ndarray:
    return _vec(p.normal)


def _pt(p) -> np.ndarray:
    return np.array(p.como_float())


def _paralelos(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(np.cross(a, b)) / (np.linalg.norm(a) * np.linalg.norm(b)))


def _ortogonales(a: np.ndarray, b: np.ndarray) -> float:
    return float(abs(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b)))


def _ang(a: np.ndarray, b: np.ndarray) -> float:
    """Ángulo agudo (grados) entre dos direcciones."""
    c = abs(a @ b) / (np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.degrees(np.arccos(min(1.0, c))))


def _c(desc: str, err: float) -> v.Comprobacion:
    return v.comprobar(desc, err, 1e-9)


# ---------------------------------------------------------------- paralelismo
registrar(Operacion(
    "recta_paralela_por_punto", ("punto", "recta"), g.recta_paralela_por_punto,
    "Recta que pasa por un punto y es paralela a otra.",
    lambda a, r: [v.punto_en_recta(a[0], r), _c("es paralela a la recta dada", _paralelos(_dir(r), _dir(a[1])))],
))
registrar(Operacion(
    "plano_paralelo_por_punto", ("punto", "plano"), g.plano_paralelo_por_punto,
    "Plano que pasa por un punto y es paralelo a otro (PH o PV dan los planos horizontal y frontal).",
    lambda a, p: [v.punto_en_plano(a[0], p), _c("es paralelo al plano dado", _paralelos(_nor(p), _nor(a[1])))],
))
registrar(Operacion(
    "plano_por_punto_paralelo_a_rectas", ("punto", "recta", "recta"), g.plano_por_punto_paralelo_a_rectas,
    "Plano que pasa por un punto y es paralelo a dos rectas.",
    lambda a, p: [v.punto_en_plano(a[0], p),
                  _c("es paralelo a la primera recta", _ortogonales(_nor(p), _dir(a[1]))),
                  _c("es paralelo a la segunda recta", _ortogonales(_nor(p), _dir(a[2])))],
))
registrar(Operacion(
    "plano_por_recta_paralelo_a_recta", ("recta", "recta"), g.plano_por_recta_paralelo_a_recta,
    "Plano que contiene a una recta y es paralelo a otra.",
    lambda a, p: [v.recta_en_plano(a[0], p), _c("es paralelo a la segunda recta", _ortogonales(_nor(p), _dir(a[1])))],
))

# ---------------------------------------------------------------- perpendicularidad
registrar(Operacion(
    "recta_perpendicular_a_plano_por_punto", ("punto", "plano"), g.recta_perpendicular_a_plano_por_punto,
    "Recta que pasa por un punto y es perpendicular a un plano (sus proyecciones son perpendiculares a las trazas).",
    lambda a, r: [v.punto_en_recta(a[0], r), _c("es perpendicular al plano", _paralelos(_dir(r), _nor(a[1])))],
))
registrar(Operacion(
    "plano_perpendicular_a_recta_por_punto", ("punto", "recta"), g.plano_perpendicular_a_recta_por_punto,
    "Plano que pasa por un punto y es perpendicular a una recta.",
    lambda a, p: [v.punto_en_plano(a[0], p), _c("es perpendicular a la recta", _paralelos(_nor(p), _dir(a[1])))],
))
registrar(Operacion(
    "plano_por_recta_perpendicular_a_plano", ("recta", "plano"), g.plano_por_recta_perpendicular_a_plano,
    "Plano que contiene a una recta y es perpendicular a un plano.",
    lambda a, p: [v.recta_en_plano(a[0], p), _c("es perpendicular al plano dado", _ortogonales(_nor(p), _nor(a[1])))],
))
registrar(Operacion(
    "recta_perpendicular_a_recta_por_punto", ("punto", "recta"), g.recta_perpendicular_a_recta_por_punto,
    "Recta que pasa por un punto y corta perpendicularmente a otra.",
    lambda a, r: [v.punto_en_recta(a[0], r),
                  _c("es perpendicular a la recta dada", _ortogonales(_dir(r), _dir(a[1]))),
                  v.comprobar("corta a la recta dada", v.dist_punto_recta(r.referencias[1], a[1]))],
))
registrar(Operacion(
    "perpendicular_comun", ("recta", "recta"), g.perpendicular_comun,
    "Perpendicular común a dos rectas que se cruzan.",
    lambda a, r: [_c("es perpendicular a la primera", _ortogonales(_dir(r), _dir(a[0]))),
                  _c("es perpendicular a la segunda", _ortogonales(_dir(r), _dir(a[1]))),
                  v.comprobar("corta a la primera", v.dist_punto_recta(r.referencias[0], a[0])),
                  v.comprobar("corta a la segunda", v.dist_punto_recta(r.referencias[1], a[1]))],
))


# ---------------------------------------------------------------- distancias
def _verif_dist(d: g.Distancia) -> list[v.Comprobacion]:
    return [v.valor_igual("la longitud del segmento coincide con la distancia",
                          float(np.linalg.norm(_pt(d.extremo2) - _pt(d.extremo1))), float(d.valor))]


registrar(Operacion(
    "distancia_punto_punto", ("punto", "punto"), g.distancia_entre_puntos,
    "Distancia entre dos puntos (verdadera magnitud del segmento).",
    lambda a, d: _verif_dist(d),
))
registrar(Operacion(
    "distancia_punto_recta", ("punto", "recta"), g.distancia_punto_recta,
    "Distancia de un punto a una recta (con el pie de la perpendicular).",
    lambda a, d: _verif_dist(d) + [
        v.punto_en_recta(d.extremo2, a[1], "el pie"),
        _c("el segmento es perpendicular a la recta", _ortogonales(_pt(d.extremo2) - _pt(d.extremo1), _dir(a[1])))
        if float(d.valor) > 0 else _c("el punto está en la recta", 0.0),
    ],
))


def _verif_dist_rectas(a, d):
    out = _verif_dist(d) + [v.punto_en_recta(d.extremo1, a[0], "el primer extremo"),
                            v.punto_en_recta(d.extremo2, a[1], "el segundo extremo")]
    if float(d.valor) > 0:
        w = _pt(d.extremo2) - _pt(d.extremo1)
        out.append(_c("el segmento es perpendicular a la primera recta", _ortogonales(w, _dir(a[0]))))
        out.append(_c("el segmento es perpendicular a la segunda recta", _ortogonales(w, _dir(a[1]))))
    return out


registrar(Operacion(
    "distancia_rectas", ("recta", "recta"), g.distancia_rectas,
    "Distancia entre dos rectas paralelas o que se cruzan.",
    _verif_dist_rectas,
))
registrar(Operacion(
    "distancia_planos_paralelos", ("plano", "plano"), g.distancia_planos_paralelos,
    "Distancia entre dos planos paralelos.",
    lambda a, d: _verif_dist(d) + [v.punto_en_plano(d.extremo1, a[0], "el primer extremo"),
                                   v.punto_en_plano(d.extremo2, a[1], "el segundo extremo"),
                                   v.valor_igual("coincide con la distancia de un punto de uno al otro",
                                                 v.dist_punto_plano(d.extremo1, a[1]), float(d.valor))],
))
registrar(Operacion(
    "distancia_recta_plano", ("recta", "plano"), g.distancia_recta_plano_paralelos,
    "Distancia entre una recta y un plano paralelos.",
    lambda a, d: _verif_dist(d) + [v.punto_en_recta(d.extremo1, a[0], "el primer extremo"),
                                   v.punto_en_plano(d.extremo2, a[1], "el segundo extremo")],
))

# ---------------------------------------------------------------- ángulos
registrar(Operacion(
    "angulo_rectas", ("recta", "recta"), g.angulo_rectas,
    "Ángulo entre dos rectas (se corten o se crucen).",
    lambda a, ang: [v.valor_igual("el ángulo coincide con el calculado por arccos", ang.grados, _ang(_dir(a[0]), _dir(a[1])))],
))
registrar(Operacion(
    "angulo_recta_plano", ("recta", "plano"), g.angulo_recta_plano,
    "Ángulo de una recta con un plano (con PH o PV: ángulo con los planos de proyección).",
    lambda a, ang: [v.valor_igual("el ángulo coincide con 90° − ∠(recta, normal)", ang.grados, 90 - _ang(_dir(a[0]), _nor(a[1])))],
))
registrar(Operacion(
    "angulo_planos", ("plano", "plano"), g.angulo_planos,
    "Ángulo entre dos planos (con PH o PV: ángulo con los planos de proyección).",
    lambda a, ang: [v.valor_igual("el ángulo coincide con el de las normales", ang.grados, _ang(_nor(a[0]), _nor(a[1])))],
))
registrar(Operacion(
    "plano_por_recta_con_angulo", ("recta", "plano", "numero"), g.plano_por_recta_con_angulo,
    "Plano que contiene a una recta y forma un ángulo dado con otro plano (p. ej. PH). Dos soluciones.",
    lambda a, p: [v.recta_en_plano(a[0], p),
                  v.valor_igual(f"forma {float(a[2]):g}° con el plano de referencia", _ang(_nor(p), _nor(a[1])), float(a[2]))],
    opciones={"solucion": (1, 2)},
))
registrar(Operacion(
    "recta_en_plano_con_angulo", ("punto", "plano", "plano", "numero"), g.recta_en_plano_con_angulo,
    "Recta de un plano, por un punto suyo, que forma un ángulo dado con otro plano (p. ej. PH). Dos soluciones.",
    lambda a, r: [v.punto_en_recta(a[0], r), v.recta_en_plano(r, a[1]),
                  v.valor_igual(f"forma {float(a[3]):g}° con el plano de referencia",
                                90 - _ang(_dir(r), _nor(a[2])), float(a[3]))],
    opciones={"solucion": (1, 2)},
))


# ---------------------------------------------------------------- abatimiento
def _verif_abatir(a, pa: PuntoAbatido):
    ab = pa.abatimiento
    f = g.pie_perpendicular_a_recta(pa.original, ab.charnela)
    w = _pt(pa.punto) - _pt(f)
    return [
        v.punto_en_plano(pa.punto, ab.sobre, "el punto abatido", ab.sobre.nombre or "el plano de referencia"),
        v.valor_igual("conserva la distancia a la charnela",
                      v.dist_punto_recta(pa.punto, ab.charnela), v.dist_punto_recta(pa.original, ab.charnela)),
        _c("el giro es perpendicular a la charnela", _ortogonales(w, _dir(ab.charnela)) if np.linalg.norm(w) > 1e-9 else 0.0),
    ]


registrar(Operacion(
    "abatir_plano", ("plano", "plano"), g.abatir_plano,
    "Abatimiento de un plano sobre el PH, el PV o un plano paralelo a ellos (charnela = su intersección).",
    lambda a, ab: [v.recta_en_plano(ab.charnela, a[0], "la charnela"), v.recta_en_plano(ab.charnela, a[1], "la charnela")],
    opciones={"sentido": ("habitual", "contrario")},
))
registrar(Operacion(
    "abatir_punto", ("punto", "abatimiento"), abatir_punto_marcado,
    "Posición abatida (a) de un punto del plano.",
    _verif_abatir,
))


def _verif_desabatir(a, p):
    ab = a[1]
    return [v.punto_en_plano(p, ab.plano, "el punto desabatido"),
            v.valor_igual("conserva la distancia a la charnela",
                          v.dist_punto_recta(p, ab.charnela), v.dist_punto_recta(a[0], ab.charnela))]


registrar(Operacion(
    "desabatir_punto", ("punto", "abatimiento"), g.desabatir_punto,
    "Devuelve al plano un punto dado en su posición abatida (construcción en verdadera magnitud).",
    _verif_desabatir,
))


def _verif_abatir_poligono(a, pa: g.PoligonoAbatido):
    out = []
    if a[0].curva:  # curva muestreada: una comprobación conjunta en vez de una por lado
        errores = [abs(float(vm) - float(np.linalg.norm(_pt(q) - _pt(p)))) for (p, q), vm in zip(a[0].lados(), pa.lados_vm())]
        planos = [v.dist_punto_plano(x.punto, pa.abatimiento.sobre) for x in pa.vertices]
        return [v.comprobar(f"los {len(errores)} tramos de la curva abatida conservan su longitud", max(errores)),
                v.comprobar("la curva abatida está en el plano de referencia", max(planos))]
    for (p, q), vm in zip(a[0].lados(), pa.lados_vm()):
        out.append(v.valor_igual(f"el lado {p.nombre or ''}{q.nombre or ''} abatido conserva su longitud",
                                 float(vm), float(np.linalg.norm(_pt(q) - _pt(p)))))
    out += [v.punto_en_plano(x.punto, pa.abatimiento.sobre, f"({x.original.nombre or ''})",
                             pa.abatimiento.sobre.nombre or "el plano de referencia") for x in pa.vertices]
    return out


registrar(Operacion(
    "abatir_poligono", ("poligono", "abatimiento"), g.abatir_poligono,
    "Verdadera magnitud de un polígono abatiendo el plano que lo contiene (notación (a) o A₀).",
    _verif_abatir_poligono,
    opciones={"notacion": ("parentesis", "cero")},
))
registrar(Operacion(
    "plano_del_poligono", ("poligono",), g.plano_del_poligono,
    "Plano que contiene a un polígono.",
    lambda a, p: [v.punto_en_plano(x, p) for x in a[0].vertices],
))


# ---------------------------------------------------------------- giros
def _verif_giro_punto(a, p):
    eje = a[1]
    k = _dir(eje) / np.linalg.norm(_dir(eje))
    o = _pt(eje.punto)
    w0, w1 = _pt(a[0]) - o, _pt(p) - o
    return [v.valor_igual("conserva la distancia al eje", v.dist_punto_recta(p, eje), v.dist_punto_recta(a[0], eje)),
            v.valor_igual("se mueve en un plano perpendicular al eje", float(w0 @ k), float(w1 @ k))]


registrar(Operacion(
    "girar_punto", ("punto", "recta", "numero"), g.girar_punto,
    "Giro de un punto alrededor de un eje (ángulo en grados, regla de la mano derecha).",
    _verif_giro_punto,
))
registrar(Operacion(
    "girar_recta", ("recta", "recta", "numero"), g.girar_recta,
    "Giro de una recta alrededor de un eje.",
    lambda a, r: [_c("conserva el ángulo con el eje", abs(_ang(_dir(r), _dir(a[1])) - _ang(_dir(a[0]), _dir(a[1]))))],
))
registrar(Operacion(
    "girar_plano", ("plano", "recta", "numero"), g.girar_plano,
    "Giro de un plano alrededor de un eje.",
    lambda a, p: [_c("conserva el ángulo con el eje", abs(_ang(_nor(p), _dir(a[1])) - _ang(_nor(a[0]), _dir(a[1]))))],
))


def _verif_vm(a, vm: g.VerdaderaMagnitud):
    ab = float(np.linalg.norm(_pt(a[1]) - _pt(a[0])))
    w = _pt(vm.b_girado) - _pt(vm.a)
    eje_ok = abs(w[1]) if vm.metodo == "giro_vertical" else abs(w[2])
    return [v.valor_igual("la verdadera magnitud coincide con |AB|", float(vm.valor), ab),
            v.comprobar("el segmento girado es " + ("frontal" if vm.metodo == "giro_vertical" else "horizontal"), eje_ok),
            v.valor_igual("el giro conserva la distancia al eje",
                          v.dist_punto_recta(vm.b_girado, vm.eje), v.dist_punto_recta(a[1], vm.eje))]


registrar(Operacion(
    "verdadera_magnitud", ("punto", "punto"), g.verdadera_magnitud_por_giro,
    "Verdadera magnitud de un segmento por giro (eje vertical o de punta por el primer punto).",
    _verif_vm,
    opciones={"metodo": ("giro_vertical", "giro_de_punta")},
))


# ---------------------------------------------------------------- cambio de plano
def _verif_sistema(a, s: g.SistemaCambio):
    ref = 2 if s.tipo == "vertical" else 1  # LT1 debe estar en el PH (z=0) o en el PV (y=0)
    return [v.comprobar("la nueva LT está en el " + ("PH" if s.tipo == "vertical" else "PV"),
                        abs(float(s.origen.v[ref])) + abs(float(s.e[ref])))]


registrar(Operacion(
    "cambio_plano_vertical", ("punto2", "punto2"), g.cambio_plano_vertical,
    "Nuevo plano vertical PV1: LT1 por dos puntos (x, alejamiento) de la proyección horizontal.",
    _verif_sistema,
    opciones={"delante": None},
))
registrar(Operacion(
    "cambio_plano_horizontal", ("punto2", "punto2"), g.cambio_plano_horizontal,
    "Nuevo plano horizontal PH1: LT1 por dos puntos (x, cota) de la proyección vertical.",
    _verif_sistema,
    opciones={"delante": None},
))


def _verif_proyectar(a, pr: g.ProyeccionCambio):
    s = pr.sistema
    if pr.coordenadas is not None:
        nuevo = s.nuevo_plano
        idx = 1 if s.tipo == "vertical" else 2
        return [v.valor_igual("|nuevo alejamiento/cota| = distancia al nuevo plano",
                              abs(float(pr.coordenadas[idx])), v.dist_punto_plano(pr.elemento, nuevo))]
    if pr.nueva_traza is not None:
        return [v.recta_en_plano(pr.nueva_traza, pr.elemento, "la nueva traza"),
                v.recta_en_plano(pr.nueva_traza, s.nuevo_plano, "la nueva traza", "el nuevo plano")]
    return []


registrar(Operacion(
    "proyectar_en_cambio", ("elemento", "sistema"), g.proyectar_en_cambio,
    "Nueva proyección de un punto, recta o plano en el sistema con cambio de plano.",
    _verif_proyectar,
))
