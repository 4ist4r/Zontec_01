"""Lo que se lee de una lámina, en milímetros sobre el papel.

Coordenadas de la hoja: x desde el borde IZQUIERDO, y desde el borde SUPERIOR
(hacia abajo), en mm, con la hoja enderezada (A4 vertical: 210 × 297).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class P2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float
    y: float


class Segmento2(BaseModel):
    model_config = ConfigDict(extra="forbid")
    p1: P2
    p2: P2


class LineaTierra(BaseModel):
    model_config = ConfigDict(extra="forbid")
    y: float = Field(description="Altura de la LT, en mm desde el borde superior")
    x_inicio: float
    x_fin: float


class PuntoLeido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str = Field(description="Nombre del punto en el espacio (A, B, ...)")
    horizontal: P2 | None = Field(None, description="Proyección horizontal (a), si aparece")
    vertical: P2 | None = Field(None, description="Proyección vertical (a'), si aparece")


class RectaLeida(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str
    horizontal: Segmento2 | None = None  # dos puntos de r
    vertical: Segmento2 | None = None  # dos puntos de r'


class PlanoLeido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nombre: str
    # vertical = proyectante horizontal (perpendicular al PH; basta su traza horizontal);
    # de_canto = proyectante vertical (perpendicular al PV; basta su traza vertical)
    tipo: Literal["general", "vertical", "de_canto"] = "general"
    traza_horizontal: Segmento2 | None = None  # P
    traza_vertical: Segmento2 | None = None  # P'


class SolidoLeido(BaseModel):
    """Cono, tronco de cono o cilindro de eje vertical apoyado en un plano horizontal."""

    model_config = ConfigDict(extra="forbid")
    nombre: str = "T"
    tipo: Literal["cono", "tronco_cono", "cilindro"]
    centro_planta: P2  # centro de las circunferencias en la proyección horizontal
    radio_base: float
    radio_superior: float = 0.0  # 0 en el cono
    y_base_alzado: float  # altura (en la hoja) de la base en la proyección vertical
    y_superior_alzado: float  # altura de la cara superior (o del vértice) en la proyección vertical


class LecturaLamina(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enunciado: str = ""
    lt: LineaTierra
    rotulos: Literal["mayusculas", "minusculas"] = "minusculas"
    puntos: list[PuntoLeido] = Field(default_factory=list)
    rectas: list[RectaLeida] = Field(default_factory=list)
    planos: list[PlanoLeido] = Field(default_factory=list)
    solidos: list[SolidoLeido] = Field(default_factory=list)
    observaciones: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- esquema JSON para los modelos
def _obj(props: dict, requeridos: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": requeridos or list(props),
            "additionalProperties": False}


def _nulo(esquema: dict) -> dict:
    return {"anyOf": [esquema, {"type": "null"}]}


_P2 = _obj({"x": {"type": "number"}, "y": {"type": "number"}})
_SEG = _obj({"p1": _P2, "p2": _P2})

# Límites de tamaño: el modelo local a veces «se enrolla» (repite elementos u observaciones) y escribe
# 2.000 tokens en vez de ~550, lo que triplica el tiempo de lectura. Con estos topes la respuesta no
# puede crecer sin fin (una lámina de examen no tiene más que unos pocos elementos dados).
_NOMBRE = {"type": "string", "maxLength": 8}

ESQUEMA_LECTURA = _obj({
    "enunciado": {"type": "string", "maxLength": 1500},
    "lt": _obj({"y": {"type": "number"}, "x_inicio": {"type": "number"}, "x_fin": {"type": "number"}}),
    "rotulos": {"type": "string", "enum": ["mayusculas", "minusculas"]},
    "puntos": {"type": "array", "maxItems": 12, "items": _obj({
        "nombre": _NOMBRE, "horizontal": _nulo(_P2), "vertical": _nulo(_P2)})},
    "rectas": {"type": "array", "maxItems": 8, "items": _obj({
        "nombre": _NOMBRE, "horizontal": _nulo(_SEG), "vertical": _nulo(_SEG)})},
    "planos": {"type": "array", "maxItems": 6, "items": _obj({
        "nombre": _NOMBRE, "tipo": {"type": "string", "enum": ["general", "vertical", "de_canto"]},
        "traza_horizontal": _nulo(_SEG), "traza_vertical": _nulo(_SEG)})},
    "solidos": {"type": "array", "maxItems": 3, "items": _obj({
        "nombre": _NOMBRE, "tipo": {"type": "string", "enum": ["cono", "tronco_cono", "cilindro"]},
        "centro_planta": _P2, "radio_base": {"type": "number"}, "radio_superior": {"type": "number"},
        "y_base_alzado": {"type": "number"}, "y_superior_alzado": {"type": "number"}})},
    "observaciones": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 200}},
})
