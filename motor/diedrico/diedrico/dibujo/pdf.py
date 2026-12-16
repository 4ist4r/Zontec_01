"""Exportación de la escena a PDF (y PNG) con matplotlib."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc as MplArc  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402
from matplotlib.patches import Polygon as MplPolygon  # noqa: E402

from .escena import Arco, Escena, Linea, Marca, Relleno, Rotulo, Texto  # noqa: E402
from .estilos import estilos  # noqa: E402

PT_POR_MM = 72 / 25.4
ORDEN = {"referencia": 1, "auxiliar": 2, "abatimiento": 2.5, "oculta": 3, "marco": 3, "dato": 3, "lt": 3,
         "solucion": 4, "seccion": 4.5, "vm": 4.5}
DISCONTINUO = (0, (3.0 * PT_POR_MM, 1.5 * PT_POR_MM))


def _figura(esc: Escena, modo: str):
    est = estilos(modo)
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["lines.scale_dashes"] = False
    fig = plt.figure(figsize=(esc.ancho / 25.4, esc.alto / 25.4))
    fig.patch.set_facecolor("white")
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, esc.ancho)
    ax.set_ylim(0, esc.alto)
    ax.set_aspect("equal")
    ax.axis("off")
    for e in esc.elementos:
        if isinstance(e, Linea):
            s = est[e.cat]
            ax.plot([e.p1[0], e.p2[0]], [e.p1[1], e.p2[1]], color=s.color,
                    linewidth=s.grosor * PT_POR_MM,
                    linestyle=DISCONTINUO if s.trazo == "discontinuo" else "-",
                    solid_capstyle="round", zorder=ORDEN.get(e.cat, 3))
        elif isinstance(e, Relleno):
            s = est[e.cat]
            if s.relleno:
                ax.add_patch(MplPolygon(e.puntos, closed=True, facecolor=s.relleno, edgecolor="none",
                                        alpha=0.85, zorder=0.5))
        elif isinstance(e, Arco):
            s = est[e.cat]
            ax.add_patch(MplArc(e.centro, 2 * e.radio, 2 * e.radio, theta1=e.ang0, theta2=e.ang1,
                                color=s.color, linewidth=s.grosor * PT_POR_MM,
                                linestyle=DISCONTINUO if s.trazo == "discontinuo" else "-",
                                zorder=ORDEN.get(e.cat, 3)))
        elif isinstance(e, Marca):
            s = est[e.cat]
            ax.add_patch(Circle(e.p, e.radio, color=s.color, zorder=5))
        elif isinstance(e, Rotulo):
            s = est[e.cat] if e.cat in est else est["texto"]
            fs = e.altura * PT_POR_MM * 1.3
            ax.text(e.p[0], e.p[1], e.texto_principal, fontsize=fs, color=s.color,
                    style="italic", va="baseline", ha="left", zorder=6)
            if e.sub:
                dx_sub, dx_primas = e.desplazamientos()
                ax.text(e.p[0] + dx_sub, e.p[1] - 0.35 * e.altura, e.sub, fontsize=fs * 0.65,
                        color=s.color, style="italic", va="baseline", ha="left", zorder=6)
                if e.primas:
                    ax.text(e.p[0] + dx_primas, e.p[1], "'" * e.primas, fontsize=fs,
                            color=s.color, style="italic", va="baseline", ha="left", zorder=6)
        elif isinstance(e, Texto):
            s = est[e.cat]
            ha = {"izquierda": "left", "derecha": "right", "centro": "center"}[e.alinear]
            ax.text(e.p[0], e.p[1], e.texto, fontsize=e.altura * PT_POR_MM * 1.3, color=s.color,
                    ha=ha, va="baseline", weight="bold" if e.negrita else "normal", zorder=6)
    return fig


def exportar_pdf(esc: Escena, ruta: str | Path, modo: str = "color") -> Path:
    ruta = Path(ruta)
    fig = _figura(esc, modo)
    fig.savefig(ruta, format="pdf")
    plt.close(fig)
    return ruta


def exportar_png(esc: Escena, ruta: str | Path, modo: str = "color", dpi: int = 150) -> Path:
    ruta = Path(ruta)
    fig = _figura(esc, modo)
    fig.savefig(ruta, format="png", dpi=dpi, facecolor="white")
    plt.close(fig)
    return ruta
