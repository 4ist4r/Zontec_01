"""Conversión a números exactos y utilidades de comparación exacta."""

from __future__ import annotations

from functools import reduce
from math import gcd
from typing import Iterable

import sympy as sp

from .errores import DatosInvalidos


def a_exacto(valor) -> sp.Expr:
    """Convierte un dato de entrada en un número exacto de sympy.

    Los decimales se interpretan tal y como se escriben: 12.5 -> 25/2.
    """
    if isinstance(valor, bool):
        raise DatosInvalidos(f"Valor numérico no válido: {valor!r}")
    if isinstance(valor, sp.Basic):
        return valor
    if isinstance(valor, int):
        return sp.Integer(valor)
    if isinstance(valor, float):
        return sp.Rational(repr(float(valor)))  # float() también para np.float64 (su repr no es un número)
    if isinstance(valor, str):
        try:
            return sp.Rational(valor.replace(",", "."))
        except (TypeError, ValueError, sp.SympifyError) as exc:
            raise DatosInvalidos(f"Valor numérico no válido: {valor!r}") from exc
    raise DatosInvalidos(f"Valor numérico no válido: {valor!r}")


def vector(componentes: Iterable) -> sp.Matrix:
    comps = [a_exacto(c) for c in componentes]
    if len(comps) != 3:
        raise DatosInvalidos(f"Se esperaban 3 componentes y hay {len(comps)}: {comps}")
    return sp.Matrix(comps)


def es_cero(expr) -> bool:
    return sp.simplify(expr) == 0


def es_vector_nulo(v: sp.Matrix) -> bool:
    return all(es_cero(c) for c in v)


def simplificar_direccion(v: sp.Matrix) -> sp.Matrix:
    """Reduce un vector de componentes racionales a enteros primos entre sí
    (conserva el sentido). Si no son racionales, lo devuelve simplificado."""
    v = v.applyfunc(sp.simplify)
    if not all(c.is_Rational for c in v):
        return v
    den = reduce(lambda a, b: a * b // gcd(a, b), [int(c.q) for c in v], 1)
    enteros = [int(c * den) for c in v]
    g = reduce(gcd, [abs(e) for e in enteros if e != 0], 0)
    if g == 0:
        return v
    return sp.Matrix([sp.Integer(e // g) for e in enteros])


def formatear(expr, decimales: int = 2) -> str:
    """Texto legible de un valor exacto: '10√3 ≈ 17,32'."""
    expr = sp.simplify(expr)
    corta = sp.nsimplify(expr)
    # nsimplify puede devolver 0 con raíces muy largas (pasó con el área de una sección): se comprueba
    if abs(float(corta) - float(expr)) <= 1e-9 * max(1.0, abs(float(expr))):
        expr = corta
    if expr.is_Integer:
        return str(expr)
    exacto = str(expr).replace("sqrt", "√").replace("*", "")
    exacto = _quitar_parentesis_raiz(exacto)
    aprox = f"{float(expr):.{decimales}f}".replace(".", ",")
    if len(exacto) > 10 or ("/" in exacto and "√" in exacto):
        # expresión exacta poco legible: solo el valor aproximado
        return f"≈ {aprox}"
    return f"{exacto} ≈ {aprox}"


def _quitar_parentesis_raiz(texto: str) -> str:
    import re

    return re.sub(r"√\((\d+)\)", r"√\1", texto)


def formatear_corto(expr, decimales: int = 2) -> str:
    """Solo el valor aproximado si no es entero: '17,32'."""
    expr = sp.simplify(expr)
    if expr.is_Integer:
        return str(expr)
    if expr.is_Rational and int(expr.q) in (2, 4, 5, 10, 20, 25, 50, 100):
        return f"{float(expr):g}".replace(".", ",")
    return f"{float(expr):.{decimales}f}".replace(".", ",")
