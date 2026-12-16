"""Catálogo de operaciones que puede usar una cadena de pasos.

Cada operación declara:
  - los tipos de sus argumentos (para validar la cadena antes de calcular),
  - la función del núcleo que la resuelve,
  - las comprobaciones numéricas que debe cumplir su resultado,
  - las construcciones auxiliares que se dibujan (método gráfico habitual).

Si un ejercicio necesita una operación que no está aquí, el ejecutor se
detiene con OperacionNoSoportada: nunca se inventa un resultado.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..geometria import primitivas as g
from ..geometria.entidades import PH, PV, Plano, Punto, Recta
from ..geometria.errores import CasoDegenerado
from . import verificacion as v

Comprobaciones = list[v.Comprobacion]


@dataclass
class Operacion:
    nombre: str
    tipos: tuple[str, ...]  # punto | recta | plano | vector | numero | punto2 | elemento | abatimiento | sistema
    funcion: Callable[..., Any]
    descripcion: str
    verificar: Callable[[list, Any], Comprobaciones]
    auxiliares: Callable[[list, Any], list] = lambda args, res: []
    opciones: dict[str, tuple | None] = field(default_factory=dict)  # nombre -> valores admitidos (None: libre)


CATALOGO: dict[str, Operacion] = {}


def registrar(op: Operacion) -> Operacion:
    CATALOGO[op.nombre] = op
    return op


# ---------------------------------------------------------------- auxiliares
def construccion_interseccion(r: Recta, plano: Plano) -> list:
    """Método gráfico: plano proyectante que contiene a r y su recta de corte
    con el plano dado. La intersección de esa recta con r es el punto buscado."""
    for sobre in ("vertical", "horizontal"):
        try:
            q = g.plano_proyectante(r, sobre)
            i = g.interseccion_planos(q, plano)
            return [q, i]
        except CasoDegenerado:
            continue
    return []


# ---------------------------------------------------------------- construcción
registrar(Operacion(
    "recta_por_dos_puntos", ("punto", "punto"), g.recta_por_dos_puntos,
    "Recta que pasa por dos puntos.",
    lambda a, r: [v.punto_en_recta(a[0], r), v.punto_en_recta(a[1], r)],
))

registrar(Operacion(
    "plano_por_tres_puntos", ("punto", "punto", "punto"), g.plano_por_tres_puntos,
    "Plano que pasa por tres puntos no alineados.",
    lambda a, p: [v.punto_en_plano(x, p) for x in a],
))

registrar(Operacion(
    "plano_por_recta_y_punto", ("recta", "punto"), g.plano_por_recta_y_punto,
    "Plano que contiene a una recta y a un punto exterior a ella.",
    lambda a, p: [v.recta_en_plano(a[0], p), v.punto_en_plano(a[1], p)],
))

registrar(Operacion(
    "plano_por_recta_y_direccion", ("recta", "vector"), g.plano_por_recta_y_direccion,
    "Plano que contiene a una recta y es paralelo a una dirección.",
    lambda a, p: [
        v.recta_en_plano(a[0], p),
        v.valor_igual("el plano es paralelo a la dirección dada",
                      sum(float(n) * float(u) for n, u in zip(p.normal, a[1])), 0),
    ],
))

registrar(Operacion(
    "plano_paralelo_lt_por_recta", ("recta",), g.plano_paralelo_lt_por_recta,
    "Plano paralelo a la línea de tierra que contiene a una recta.",
    lambda a, p: [
        v.recta_en_plano(a[0], p),
        v.valor_igual("el plano es paralelo a la LT (normal ⟂ LT)", float(p.normal[0]), 0),
    ],
))

registrar(Operacion(
    "plano_proyectante", ("recta",), g.plano_proyectante,
    "Plano proyectante (vertical u horizontal) que contiene a una recta.",
    lambda a, p: [v.recta_en_plano(a[0], p)],
    opciones={"sobre": ("vertical", "horizontal")},
))


# ---------------------------------------------------------------- trazas
def _verif_trazas_recta(a, t: g.TrazasRecta) -> Comprobaciones:
    r = a[0]
    out: Comprobaciones = []
    if t.h is not None:
        out += [v.punto_en_recta(t.h, r, "h"), v.punto_en_plano(t.h, PH, "h", "el PH (cota 0)")]
    else:
        out.append(v.valor_igual("sin traza h: la recta es paralela al PH", float(r.direccion[2]), 0))
    if t.v is not None:
        out += [v.punto_en_recta(t.v, r, "v"), v.punto_en_plano(t.v, PV, "v", "el PV (alejamiento 0)")]
    else:
        out.append(v.valor_igual("sin traza v: la recta es paralela al PV", float(r.direccion[1]), 0))
    return out


registrar(Operacion(
    "trazas_recta", ("recta",), g.trazas_recta,
    "Trazas horizontal (h) y vertical (v) de una recta.",
    _verif_trazas_recta,
    auxiliares=lambda a, t: __import__("diedrico.motor.registro_figuras", fromlist=["x"]).aux_trazas_perfil(a[0], t),
))


def _verif_trazas_plano(a, t: g.TrazasPlano) -> Comprobaciones:
    p = a[0]
    out: Comprobaciones = []
    if t.horizontal is not None:
        out += [v.recta_en_plano(t.horizontal, p, "la traza horizontal"),
                v.recta_en_plano(t.horizontal, PH, "la traza horizontal", "el PH")]
    if t.vertical is not None:
        out += [v.recta_en_plano(t.vertical, p, "la traza vertical"),
                v.recta_en_plano(t.vertical, PV, "la traza vertical", "el PV")]
    if t.punto_lt is not None:
        out.append(v.punto_en_plano(t.punto_lt, p, "el punto de la LT"))
    return out


registrar(Operacion(
    "trazas_plano", ("plano",), g.trazas_plano,
    "Trazas horizontal y vertical de un plano.",
    _verif_trazas_plano,
))


# ---------------------------------------------------------------- intersecciones
registrar(Operacion(
    "interseccion_planos", ("plano", "plano"), g.interseccion_planos,
    "Recta intersección de dos planos.",
    lambda a, i: [v.recta_en_plano(i, a[0]), v.recta_en_plano(i, a[1])],
))

registrar(Operacion(
    "interseccion_recta_plano", ("recta", "plano"), g.interseccion_recta_plano,
    "Punto de intersección de una recta con un plano.",
    lambda a, p: [v.punto_en_recta(p, a[0]), v.punto_en_plano(p, a[1])],
    auxiliares=lambda a, p: construccion_interseccion(a[0], a[1]),
))


# ---------------------------------------------------------------- distancias
def _verif_distancia(a, d: g.DistanciaPuntoPlano) -> Comprobaciones:
    import numpy as np

    pto, plano = a
    pa = np.array(pto.como_float())
    pb = np.array(d.pie.como_float())
    n = np.array([float(c) for c in plano.normal])
    w = pa - pb
    return [
        v.punto_en_plano(d.pie, plano, "el pie de la perpendicular"),
        v.comprobar("el segmento punto-pie es perpendicular al plano",
                    float(np.linalg.norm(np.cross(w, n)) / np.linalg.norm(n))),
        v.valor_igual("la longitud punto-pie coincide con la distancia",
                      float(np.linalg.norm(w)), float(d.valor)),
        v.valor_igual("la distancia coincide con |n·P − d| / |n|",
                      v.dist_punto_plano(pto, plano), float(d.valor)),
    ]


def _aux_distancia(a, d: g.DistanciaPuntoPlano) -> list:
    if d.valor == 0:
        return []
    return [d.perpendicular] + construccion_interseccion(d.perpendicular, a[1])


registrar(Operacion(
    "distancia_punto_plano", ("punto", "plano"), g.distancia_punto_plano,
    "Distancia de un punto a un plano (con el pie de la perpendicular).",
    _verif_distancia,
    auxiliares=_aux_distancia,
))


def describir_catalogo() -> str:
    lineas = []
    for op in CATALOGO.values():
        args = ", ".join(op.tipos)
        extra = ""
        if op.opciones:
            extra = "  opciones: " + "; ".join(
                f"{k} ∈ {list(vals)}" if vals else f"{k}=…" for k, vals in op.opciones.items())
        lineas.append(f"  {op.nombre}({args})  —  {op.descripcion}{extra}")
    return "\n".join(lineas)


TIPOS = {
    "punto": Punto,
    "recta": Recta,
    "plano": Plano,
    "elemento": (Punto, Recta, Plano),
    "abatimiento": g.Abatimiento,
    "sistema": g.SistemaCambio,
    "poligono": g.Poligono,
    "poliedro": (g.Poliedro, g.SolidoRevolucion),
}

from . import registro_fase5  # noqa: E402,F401  (registra las operaciones de la fase 5)
from . import registro_figuras  # noqa: E402,F401  (figuras, poliedros y secciones)

from . import registro_construcciones  # noqa: E402,F401  (construcciones de trazas y ángulos)
from . import registro_esfera  # noqa: E402,F401  (esfera)

from . import registro_examen  # noqa: E402,F401  (operaciones de los exámenes PEvAU)
from . import registro_graficos  # noqa: E402,F401  (datos gráficos incompletos: una traza, un abatimiento...)
