"""Exportación de la escena a DXF (ezdxf), en mm, con una capa por categoría."""

from __future__ import annotations

from pathlib import Path

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment

from .escena import Arco, Escena, Linea, Marca, Relleno, Rotulo, Texto
from .estilos import estilos

LINETYPE_DISC = "DISCONTINUA"
_ALINEAR = {
    "izquierda": TextEntityAlignment.LEFT,
    "derecha": TextEntityAlignment.RIGHT,
    "centro": TextEntityAlignment.CENTER,
}
_GROSORES = [13, 18, 25, 30, 35, 40, 50, 53, 60, 70, 80, 90, 100]  # lineweights DXF válidos (1/100 mm)


def _lineweight(mm: float) -> int:
    objetivo = mm * 100
    return min(_GROSORES, key=lambda g: abs(g - objetivo))


def exportar_dxf(esc: Escena, ruta: str | Path, modo: str = "color") -> Path:
    ruta = Path(ruta)
    est = estilos(modo)
    doc = ezdxf.new("R2010", setup=True, units=units.MM)
    doc.header["$LWDISPLAY"] = 1
    doc.linetypes.add(LINETYPE_DISC, pattern=[4.5, 3.0, -1.5], description="Discontinua __ __ __")
    for cat, s in est.items():
        if s.capa not in doc.layers:
            doc.layers.add(
                s.capa,
                color=s.aci,
                linetype=LINETYPE_DISC if s.trazo == "discontinuo" else "Continuous",
                lineweight=_lineweight(s.grosor),
            )
    msp = doc.modelspace()

    def attrs(cat: str) -> dict:
        s = est[cat]
        a = {"layer": s.capa}
        # Si dos categorías comparten capa con distinto aspecto, se fija en la entidad.
        capa = doc.layers.get(s.capa)
        if capa.color != s.aci:
            a["color"] = s.aci
        if (s.trazo == "discontinuo") != (capa.dxf.linetype == LINETYPE_DISC):
            a["linetype"] = LINETYPE_DISC if s.trazo == "discontinuo" else "Continuous"
        if capa.dxf.lineweight != _lineweight(s.grosor):
            a["lineweight"] = _lineweight(s.grosor)
        return a

    for e in esc.elementos:
        if isinstance(e, Linea):
            msp.add_line(e.p1, e.p2, dxfattribs=attrs(e.cat))
        elif isinstance(e, Relleno):
            s = est[e.cat]
            if s.relleno:
                hatch = msp.add_hatch(color=s.aci, dxfattribs={"layer": s.capa})
                hatch.paths.add_polyline_path([tuple(p) for p in e.puntos], is_closed=True)
                hatch.transparency = 0.7
        elif isinstance(e, Arco):
            msp.add_arc(e.centro, e.radio, e.ang0, e.ang1, dxfattribs=attrs(e.cat))
        elif isinstance(e, Marca):
            a = attrs(e.cat)
            msp.add_circle(e.p, e.radio, dxfattribs=a)
            # relleno del punto
            hatch = msp.add_hatch(color=est[e.cat].aci, dxfattribs={"layer": a["layer"]})
            hatch.paths.add_edge_path().add_arc(e.p, e.radio, 0, 360)
        elif isinstance(e, Rotulo):
            a = attrs(e.cat if e.cat in est else "texto")
            msp.add_text(e.texto_principal, height=e.altura, dxfattribs=a).set_placement(
                e.p, align=TextEntityAlignment.LEFT)
            if e.sub:
                dx_sub, dx_primas = e.desplazamientos()
                msp.add_text(e.sub, height=e.altura * 0.65, dxfattribs=a).set_placement(
                    (e.p[0] + dx_sub, e.p[1] - 0.35 * e.altura), align=TextEntityAlignment.LEFT)
                if e.primas:
                    msp.add_text("'" * e.primas, height=e.altura, dxfattribs=a).set_placement(
                        (e.p[0] + dx_primas, e.p[1]), align=TextEntityAlignment.LEFT)
        elif isinstance(e, Texto):
            msp.add_text(e.texto, height=e.altura * 0.75, dxfattribs=attrs(e.cat)).set_placement(
                e.p, align=_ALINEAR[e.alinear])
    doc.saveas(ruta)
    return ruta
