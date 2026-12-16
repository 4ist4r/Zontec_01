"""Estilos de trazo por categoría.

Modo "color": distingue categorías por color.
Modo "examen": todo en negro (como a lápiz); se distinguen por grosor y trazo.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Estilo:
    color: str  # para PDF
    aci: int  # color AutoCAD para DXF (7 = negro/blanco)
    grosor: float  # mm
    trazo: str  # "continuo" | "discontinuo" | "fino_discontinuo"
    capa: str
    relleno: str | None = None  # color de relleno (secciones, verdaderas magnitudes)


CATEGORIAS = ("lt", "dato", "solucion", "auxiliar", "referencia", "oculta", "abatimiento",
              "seccion", "vm", "texto", "marco", "aviso")

_COLOR = {
    "lt": Estilo("#000000", 7, 0.50, "continuo", "LINEA_TIERRA"),
    "dato": Estilo("#000000", 7, 0.50, "continuo", "DATOS"),
    "solucion": Estilo("#c0392b", 1, 0.70, "continuo", "SOLUCION"),
    "auxiliar": Estilo("#1f5fbf", 5, 0.25, "discontinuo", "AUXILIARES"),
    "referencia": Estilo("#8a8a8a", 8, 0.18, "continuo", "REFERENCIA"),
    "oculta": Estilo("#000000", 7, 0.35, "discontinuo", "OCULTAS"),
    "texto": Estilo("#000000", 7, 0.25, "continuo", "TEXTO"),
    "marco": Estilo("#000000", 7, 0.50, "continuo", "MARCO"),
    "aviso": Estilo("#c0392b", 1, 0.25, "continuo", "TEXTO"),
    "abatimiento": Estilo("#1b7a8c", 4, 0.25, "continuo", "ABATIMIENTOS"),
    "seccion": Estilo("#d62020", 1, 0.50, "continuo", "SECCION", "#f5c4c4"),
    "vm": Estilo("#1f3fcf", 5, 0.60, "continuo", "VERDADERA_MAGNITUD", "#cdd6f4"),
    "seccion_oculta": Estilo("#d62020", 1, 0.35, "discontinuo", "SECCION"),
}

_EXAMEN = {
    "lt": Estilo("#000000", 7, 0.50, "continuo", "LINEA_TIERRA"),
    "dato": Estilo("#000000", 7, 0.40, "continuo", "DATOS"),
    "solucion": Estilo("#000000", 7, 0.80, "continuo", "SOLUCION"),
    "auxiliar": Estilo("#000000", 7, 0.18, "discontinuo", "AUXILIARES"),
    "referencia": Estilo("#000000", 7, 0.13, "continuo", "REFERENCIA"),
    "oculta": Estilo("#000000", 7, 0.30, "discontinuo", "OCULTAS"),
    "texto": Estilo("#000000", 7, 0.25, "continuo", "TEXTO"),
    "marco": Estilo("#000000", 7, 0.50, "continuo", "MARCO"),
    "aviso": Estilo("#000000", 7, 0.25, "continuo", "TEXTO"),
    "abatimiento": Estilo("#000000", 7, 0.18, "continuo", "ABATIMIENTOS"),
    "seccion": Estilo("#000000", 7, 0.60, "continuo", "SECCION"),
    "vm": Estilo("#000000", 7, 0.60, "continuo", "VERDADERA_MAGNITUD"),
    "seccion_oculta": Estilo("#000000", 7, 0.35, "discontinuo", "SECCION"),
}

# Estilo de las láminas resueltas de clase: solución en negro (vista continua,
# oculta discontinua), construcción en gris, abatimientos en verde azulado,
# sección en rojo y verdadera magnitud en azul.
_LAMINA = {
    "lt": Estilo("#000000", 7, 0.50, "continuo", "LINEA_TIERRA"),
    "dato": Estilo("#000000", 7, 0.35, "continuo", "DATOS"),
    "solucion": Estilo("#000000", 7, 0.60, "continuo", "SOLUCION"),
    "oculta": Estilo("#000000", 7, 0.35, "discontinuo", "OCULTAS"),
    "auxiliar": Estilo("#9a9a9a", 8, 0.18, "continuo", "CONSTRUCCION"),
    "referencia": Estilo("#b0b0b0", 9, 0.13, "discontinuo", "REFERENCIA"),
    "abatimiento": Estilo("#1b7a8c", 4, 0.25, "continuo", "ABATIMIENTOS"),
    "seccion": Estilo("#d62020", 1, 0.50, "continuo", "SECCION", "#f5c4c4"),
    "vm": Estilo("#1f3fcf", 5, 0.60, "continuo", "VERDADERA_MAGNITUD", "#cdd6f4"),
    "seccion_oculta": Estilo("#d62020", 1, 0.35, "discontinuo", "SECCION"),
    "texto": Estilo("#000000", 7, 0.25, "continuo", "TEXTO"),
    "marco": Estilo("#000000", 7, 0.35, "continuo", "MARCO"),
    "aviso": Estilo("#c0392b", 1, 0.25, "continuo", "TEXTO"),
}

MODOS = {"color": _COLOR, "examen": _EXAMEN, "lamina": _LAMINA}

LEYENDA = [
    ("dato", "Datos"),
    ("solucion", "Solución vista"),
    ("oculta", "Oculta"),
    ("auxiliar", "Construcción"),
    ("abatimiento", "Abatimientos"),
    ("seccion", "Sección"),
    ("vm", "Verdadera magnitud"),
    ("referencia", "Líneas de referencia"),
]


def estilos(modo: str) -> dict[str, Estilo]:
    if modo not in MODOS:
        raise ValueError(f"Modo de dibujo desconocido: {modo} (usa 'color', 'examen' o 'lamina')")
    return MODOS[modo]
