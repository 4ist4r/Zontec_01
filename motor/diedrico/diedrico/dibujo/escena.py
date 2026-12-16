"""Escena 2D en coordenadas de la lámina (mm, origen abajo a la izquierda).

Es la capa intermedia común: la geometría de la lámina se calcula una sola
vez y se exporta igual a PDF y a DXF.
"""

from __future__ import annotations

from dataclasses import dataclass, field

Punto2 = tuple[float, float]


@dataclass
class Linea:
    p1: Punto2
    p2: Punto2
    cat: str


@dataclass
class Marca:
    """Punto señalado (pequeño círculo relleno)."""

    p: Punto2
    cat: str
    radio: float = 0.55


@dataclass
class Arco:
    """Arco de circunferencia en sentido antihorario de ang0 a ang1 (grados)."""

    centro: Punto2
    radio: float
    ang0: float
    ang1: float
    cat: str


@dataclass
class Relleno:
    """Polígono relleno con el color de relleno de su categoría."""

    puntos: list
    cat: str


@dataclass
class Rotulo:
    """Nomenclatura diédrica: base + primas + subíndice (a, a', a'', h_r...)."""

    p: Punto2
    base: str
    primas: int = 0
    sub: str | None = None
    cat: str = "texto"
    altura: float = 3.0  # mm
    es_proyeccion: bool = False  # rótulo de una proyección (a, a'): admite la notación con subíndices

    @property
    def texto_principal(self) -> str:
        """Base con primas cuando no hay subíndice (a, a')."""
        return self.base + ("" if self.sub else "'" * self.primas)

    @property
    def texto_plano(self) -> str:
        return self.base + (self.sub or "") + "'" * self.primas

    def desplazamientos(self) -> tuple[float, float]:
        """Posición horizontal (mm) del subíndice y de las primas que lo siguen."""
        dx_sub = len(self.base) * 0.6 * self.altura + 0.1
        dx_primas = dx_sub + len(self.sub or "") * 0.6 * 0.65 * self.altura + 0.1
        return dx_sub, dx_primas


@dataclass
class Texto:
    p: Punto2
    texto: str
    cat: str = "texto"
    altura: float = 2.5
    alinear: str = "izquierda"  # izquierda | derecha | centro
    negrita: bool = False


@dataclass
class Escena:
    ancho: float
    alto: float
    elementos: list = field(default_factory=list)
    escala: tuple[int, int] = (1, 1)

    def add(self, e):
        self.elementos.append(e)
        return e

    def de_tipo(self, tipo):
        return [e for e in self.elementos if isinstance(e, tipo)]

    def rotulos(self) -> list[str]:
        return [r.texto_plano for r in self.de_tipo(Rotulo)]
