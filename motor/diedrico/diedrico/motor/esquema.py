"""Esquema del JSON de un ejercicio.

Ejemplo mínimo:

{
  "titulo": "Intersección recta-plano",
  "enunciado": "Hallar el punto I en que la recta r corta al plano P.",
  "datos": {
    "A": {"tipo": "punto", "coords": [40, 30, 10]},
    "B": {"tipo": "punto", "coords": [100, 15, 40]},
    "r": {"tipo": "recta", "puntos": ["A", "B"]},
    "P": {"tipo": "plano", "trazas": {"lt": 30, "h": [130, 60], "v": [90, 70]}}
  },
  "pasos": [
    {"id": "I", "op": "interseccion_recta_plano", "args": ["r", "P"]}
  ],
  "resultados": ["I"]
}

Formas de definir datos:
  punto: {"coords": [x, y, z]}                  (abscisa, alejamiento, cota)
  recta: {"puntos": [A, B]}                     (nombres o coordenadas)
         {"punto": A, "direccion": [dx, dy, dz]}
  plano: {"puntos": [A, B, C]}
         {"trazas": {"lt": x0, "h": [x, alejamiento], "v": [x, cota]}}
         {"paralelo_lt": {"alejamiento": a, "cota": c}}
         {"horizontal": cota}   {"frontal": alejamiento}
         {"punto": A, "normal": [a, b, c]}
"""

from __future__ import annotations

from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

Numero = Union[int, float, str]
Argumento = Union[int, float, str, list[Numero]]


class Paso(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Nombre del resultado (se usa como rótulo en la lámina)")
    op: str = Field(description="Nombre de la primitiva del catálogo")
    args: list[Argumento] = Field(default_factory=list)
    opciones: dict[str, Any] = Field(default_factory=dict)
    descripcion: str | None = None


class OpcionesDibujo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ocultar: list[str] = Field(default_factory=list, description="Nombres que no se dibujan")


class OpcionesLamina(BaseModel):
    """Formato de la hoja. Por defecto, A4 apaisado con el dibujo centrado y
    escalado automáticamente. Con «A4_vertical» se reproduce una lámina de
    examen: escala 1:1, LT en una posición fija y abscisas medidas desde el
    borde izquierdo del papel."""

    model_config = ConfigDict(extra="forbid")

    formato: Literal["A4_apaisado", "A4_vertical"] = "A4_apaisado"
    lt_desde_arriba: float = 132.5  # mm, solo A4_vertical
    lt_x: tuple[float, float] = (6.0, 200.0)  # extremos de la LT, solo A4_vertical
    encabezado: bool = True  # NOMBRE / FECHA / Nº (A4_vertical)
    rotulos: Literal["minusculas", "mayusculas"] = "minusculas"  # a, a'  ó  A, A'
    proyecciones: Literal["primas", "subindices"] = "primas"  # a, a'  ó  a1, a2 (trazas P, P'  ó  α1, α2)
    estilo: Literal["color", "examen", "lamina"] | None = None  # por defecto lo decide la línea de órdenes


class Ejercicio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    titulo: str = ""
    enunciado: str = ""
    convenio: Literal["x,y,z = abscisa,alejamiento,cota"] = "x,y,z = abscisa,alejamiento,cota"
    unidades: Literal["mm"] = "mm"
    datos: dict[str, dict[str, Any]]
    pasos: list[Paso] = Field(default_factory=list)
    resultados: list[str] = Field(default_factory=list)
    dibujo: OpcionesDibujo = Field(default_factory=OpcionesDibujo)
    lamina: OpcionesLamina = Field(default_factory=OpcionesLamina)

    @field_validator("pasos")
    @classmethod
    def _ids_unicos(cls, pasos: list[Paso]) -> list[Paso]:
        vistos = set()
        for p in pasos:
            if p.id in vistos:
                raise ValueError(f"El id de paso '{p.id}' está repetido")
            vistos.add(p.id)
        return pasos
