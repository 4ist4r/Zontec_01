"""Puente entre la web y el motor: se ejecuta dentro del navegador con Pyodide."""
import io
import json
import os
import re
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from diedrico.dibujo import construir_escena
from diedrico.dibujo.pdf import _figura
from diedrico.motor import resolver
from diedrico.motor.informe import resumen_resultados
from diedrico.traduccion import proponer
from diedrico.traduccion.datos import nombres_en_mayuscula
from diedrico.traduccion.reglas import normalizar
from diedrico.traduccion.revision import revisar

_ultimo = {}
SOLO_DIBUJAR = re.compile(r"\s*(?:dibuj|represent|situ|trazar las proyecciones|hallar las proyecciones)\w*[^.:]*"
                          r"\b(?:puntos?|proyecciones|recta|plano|segmento)\b[^.:]*\.?\s*$", re.I)


def _modo(ej):
    return (ej.get("lamina") or {}).get("estilo") or "color"


def _svg(ej):
    fig = _figura(construir_escena(resolver(ej)), _modo(ej))
    f = io.StringIO()
    fig.savefig(f, format="svg", facecolor="white")
    plt.close(fig)
    return f.getvalue()


def _salida(ej, p):
    """Lo que necesita la web de una propuesta: si se ha resuelto, el dibujo, los pasos y lo que no se ha entendido."""
    sal = {"resuelto": False, "sin_reconocer": list(p.sin_reconocer), "explicacion": list(p.explicacion), "error": p.error,
           "entendido": [f"{n} ({s['tipo']})" for n, s in {**(p.datos or {}), **ej["datos"]}.items()
                         if s["tipo"] not in ("poligono", "dibujado")]}
    if p.error or not (p.pasos or ej.get("solo_dibujar")):
        return json.dumps(sal, ensure_ascii=False)
    completo = p.aplicar(ej)
    completo.pop("solo_dibujar", None)
    res = resolver(completo)
    _ultimo["ej"] = completo
    sal.update(resuelto=bool(res.ok), comprobaciones=[sum(c.ok for c in res.comprobaciones), len(res.comprobaciones)],
               resultados=list(resumen_resultados(res)), svg=_svg(completo),
               pasos=[s.get("descripcion") or s["op"] for s in completo["pasos"]])
    return json.dumps(sal, ensure_ascii=False)


# ---------------------------------------------------------------- con una foto
_foto = {}


def foto_analizar(datos, rotacion=0, esquinas=None):
    """Endereza la hoja y busca en ella. Las imágenes se piden aparte, con foto_imagen."""
    from diedrico.lectura import grafica

    _foto.clear()
    _foto.update(grafica.analizar(bytes(datos), int(rotacion), json.loads(esquinas) if esquinas else None))
    return json.dumps({k: v for k, v in _foto.items() if k not in ("gris", "jpeg", "foto", "texto")})


def foto_imagen(cual):
    return _foto[cual]


def foto_texto(leido):
    from diedrico.lectura.grafica import limpiar_texto

    return limpiar_texto(leido)


def foto_elementos(texto, proponer_sitio=True):
    """Qué hay que señalar, según el enunciado, y dónde parece que está cada cosa."""
    from diedrico.lectura import grafica, rotulos

    el = grafica.elementos(texto)
    sitio = {}
    if proponer_sitio and _foto.get("lt"):
        sitio = rotulos.proponer_marcas(_foto["gris"], grafica.FINO, _foto["lt"], _foto["marcas"], _foto["lineas"], el)
    return json.dumps({"elementos": el, "propuesta": sitio, "pide_solido": grafica.pide_solido(texto)}, ensure_ascii=False)


def foto_resolver(texto, lt, marcas, tipos, con_solido=False):
    from diedrico.lectura.grafica import ejercicio_de_marcas

    _ultimo.clear()
    ej, avisos = ejercicio_de_marcas(texto, json.loads(lt), json.loads(marcas), json.loads(tipos),
                                     _foto.get("solido") if con_solido else None)
    sal = json.loads(_salida(ej, proponer(ej)))
    sal["avisos"] = avisos
    return json.dumps(sal, ensure_ascii=False)


def resolver_enunciado(texto):
    """Enunciado escrito con sus coordenadas → solución (o qué es lo que no se ha entendido)."""
    _ultimo.clear()
    texto = nombres_en_mayuscula(texto)
    ej = {"titulo": "Lámina", "enunciado": texto, "datos": {}}
    p = proponer(ej)
    if not p.pasos and p.datos and SOLO_DIBUJAR.match(normalizar(texto)) and not revisar(normalizar(texto), {}, []):
        # «dibuja las proyecciones del punto A(…)»: no hay nada que resolver, solo representar los datos
        p.error, p.sin_reconocer = None, []
        ej["solo_dibujar"] = True
    return _salida(ej, p)


def paso(k):
    """Dibujo con los datos y los k primeros pasos."""
    ej = _ultimo["ej"]
    pasos = ej["pasos"][:k]
    ids = {s["id"] for s in pasos}
    return _svg({**ej, "pasos": pasos, "resultados": [r for r in ej.get("resultados", []) if r in ids]})


def archivo(formato):
    """La última lámina en PDF o DXF (bytes)."""
    ej = _ultimo["ej"]
    esc = construir_escena(resolver(ej))
    ruta = os.path.join(tempfile.gettempdir(), "lamina." + formato)
    if formato == "pdf":
        from diedrico.dibujo import exportar_pdf as exportar
    else:
        from diedrico.dibujo import exportar_dxf as exportar
    exportar(esc, ruta, _modo(ej))
    with open(ruta, "rb") as f:
        return f.read()
