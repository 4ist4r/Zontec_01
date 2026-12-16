"""Trazas de rectas y planos con los planos de proyección."""

from __future__ import annotations

from dataclasses import dataclass

from ..entidades import LT, PH, PV, Plano, Punto, Recta
from ..errores import CasoDegenerado
from ..numeros import es_cero
from .intersecciones import interseccion_planos, interseccion_recta_plano


@dataclass(eq=False)
class TrazasRecta:
    recta: Recta
    h: Punto | None  # traza horizontal (cota 0); None si r es paralela al PH
    v: Punto | None  # traza vertical (alejamiento 0); None si r es paralela al PV


@dataclass(eq=False)
class TrazasPlano:
    plano: Plano
    horizontal: Recta | None  # P  (en el PH); None si el plano es paralelo al PH
    vertical: Recta | None  # P' (en el PV); None si el plano es paralelo al PV
    punto_lt: Punto | None  # corte con la LT; None si es paralelo a la LT o la contiene


def trazas_recta(r: Recta) -> TrazasRecta:
    h = v = None
    if not es_cero(r.d[2]):
        h = interseccion_recta_plano(r, PH)
    elif es_cero(r.punto.z):
        raise CasoDegenerado("La recta está contenida en el PH: todos sus puntos son traza horizontal.")
    if not es_cero(r.d[1]):
        v = interseccion_recta_plano(r, PV)
    elif es_cero(r.punto.y):
        raise CasoDegenerado("La recta está contenida en el PV: todos sus puntos son traza vertical.")
    return TrazasRecta(r, h, v)


def trazas_plano(plano: Plano) -> TrazasPlano:
    horizontal = _corte_o_nada(plano, PH)
    vertical = _corte_o_nada(plano, PV)
    try:
        punto_lt = interseccion_recta_plano(LT, plano)
    except CasoDegenerado:
        punto_lt = None
    return TrazasPlano(plano, horizontal, vertical, punto_lt)


def _corte_o_nada(plano: Plano, proyeccion: Plano) -> Recta | None:
    try:
        return interseccion_planos(plano, proyeccion)
    except CasoDegenerado as exc:
        if "coinciden" in str(exc):
            raise CasoDegenerado(
                f"El plano coincide con el {proyeccion.nombre}: su traza no está definida."
            ) from exc
        return None
