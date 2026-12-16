"""Reglas para láminas con datos gráficos incompletos: lo que se ve dibujado (una traza, una proyección, un punto
abatido) más una condición del enunciado dan el plano, el punto, el polígono o el sólido.

Los trazos sueltos llegan como datos «dibujado» con nombre P_h (traza horizontal), P_v (vertical), P_a (abatida),
O_h, O_v, O_a... Cada función añade pasos al contexto de las reglas y apunta en ctx.hechos lo que deja resuelto."""

from __future__ import annotations

import re

I = re.IGNORECASE
NUM = r"(\d+(?:[.,]\d+)?)"
PH_TXT = r"plano horizontal"
LADOS = {"triangulo equilatero": 3, "cuadrado": 4, "pentagono": 5, "hexagono": 6, "octogono": 8}


def _n(t: str) -> float:
    return float(t.replace(",", "."))


def _dib(ctx, nombre: str, en: str) -> str | None:
    k = f"{nombre}_{en}"
    return k if ctx.datos.get(k, {}).get("tipo") == "dibujado" else None


def hay(ctx) -> bool:
    return any(s.get("tipo") == "dibujado" for s in ctx.datos.values())


# ---------------------------------------------------------------- planos
def planos(ctx, t: str):
    for nombre in {s["de"] for s in ctx.datos.values() if s.get("tipo") == "dibujado" and s["que"] == "traza"}:
        h, v, a = (_dib(ctx, nombre, en) for en in "hva")
        if ctx.nombre(nombre, "plano"):
            continue
        if h and a:
            ctx.paso(nombre, "plano_por_traza_abatida", [h, a], "plano",
                     f"Traza vertical de {nombre}: un punto (V) de ({nombre}′) se lleva a la LT con la perpendicular a {nombre} y se "
                     "levanta hasta que su distancia al vértice sea la misma")
            ctx.explicacion.append(f"{nombre}: por su traza horizontal y la vertical abatida.")
            ctx.hechos.append(rf"traza vertical de {nombre}\b")
            continue
        m = re.search(rf"(?:traza (?:vertical|horizontal) de {nombre}|trazas? (?:del plano |de )?{nombre}|plano {nombre}),? sabiendo que "
                      rf"(?:dicho plano |el plano |este )?forma (?:un angulo de )?{NUM} ?(?:º|°|grados)? con (?:el )?plano (horizontal|vertical)", t, I)
        if m and (h or v):
            traza, ref = h or v, "PH" if m.group(2).lower() == "horizontal" else "PV"
            opciones = {"con": ref}
            if re.search(r"angulo (agudo|obtuso)", t, I):
                opciones["trazas"] = re.search(r"angulo (agudo|obtuso)", t, I).group(1).lower()
            ctx.paso(nombre, "plano_por_traza_y_angulo", [traza, _n(m.group(1))], "plano",
                     f"Plano {nombre} a {_n(m.group(1)):g}º del {ref}: triángulo rectángulo con ese ángulo y el cateto perpendicular a la "
                     "traza; el otro cateto es la altura de un punto de la otra traza", opciones=opciones)
            ctx.explicacion.append(f"{nombre}: por su traza y el ángulo de {_n(m.group(1)):g}º con el {ref}.")
            ctx.hechos += [rf"traza (?:vertical|horizontal) de {nombre}\b", r"elegir la solucion en la que las trazas"]
            continue
        # cuadrado contenido en el plano, con un lado en el PH y las plantas del otro lado
        m = re.search(rf"cuadrado ([A-Z]{{4}}) contenido en (?:el plano )?{nombre}\b.{{0,40}}lado ([A-Z])([A-Z]) se (?:encuentra|halla|situa) en "
                      rf"(?:el )?{PH_TXT}", t, I)
        if h and m:
            otros = [x for x in m.group(1) if x not in (m.group(2), m.group(3))]
            d = [_dib(ctx, x, "h") for x in otros]
            if all(d):
                ctx.paso(nombre, "plano_por_cuadrado", [h, *d], "plano",
                         f"{''.join(otros)} es paralelo a {nombre}, así que se ve en su tamaño. Con esa longitud y la distancia entre "
                         "las plantas de los dos lados, un triángulo rectángulo da la pendiente del plano")
                ctx.paso(m.group(1), "cuadrado_apoyado", [nombre, *d], "poligono",
                         f"Cuadrado {m.group(1)} en {nombre}, con {m.group(2)}{m.group(3)} en la traza horizontal", resultado=False,
                         opciones={"nombres": list(m.group(1))}, ocultar=True)
                ctx.base = {"id": m.group(1), "vertices": list(m.group(1)), "plano": nombre}
                ctx.explicacion.append(f"{nombre}: por su traza y el cuadrado {m.group(1)} apoyado en el PH.")
                ctx.hechos.append(rf"traza vertical de {nombre}\b")


# ---------------------------------------------------------------- puntos con una sola proyección
def puntos(ctx, t: str):
    planos_ = [n for n, tipo in ctx.tipos.items() if tipo == "plano" and n not in ("PH", "PV")]
    if len(planos_) != 1:
        return
    p = planos_[0]
    usados = {a for s in ctx.pasos for a in s["args"] if isinstance(a, str)}
    for k, s in list(ctx.datos.items()):
        if s.get("tipo") != "dibujado" or s["que"] != "punto" or k in usados or ctx.nombre(s["de"], "punto"):
            continue
        o = s["de"]
        # tiene que pertenecer al plano: lo dice, o es el centro o un vértice de un polígono contenido en él
        if not (re.search(rf"puntos? (?:[A-Z] y )?{o}(?: y [A-Z])? (?:contenidos?|perteneciente?s?|situados?) (?:en|a) (?:el plano |al plano )?{p}\b", t)
                or re.search(rf"abatimiento de un punto {o} contenido en {p}\b", t)
                or (re.search(rf"contenid[oa] en (?:el plano )?{p}\b", t) and re.search(rf"{o} es su centro|centro (?:en )?{o}\b", t))):
            continue
        texto = {"h": f"Alzado de {o}", "v": f"Planta de {o}", "a": f"Proyecciones de {o}"}[s["en"]]
        como = (f"se desabate: perpendicular a la charnela por ({o})" if s["en"] == "a"
                else f"con la {'horizontal' if s['en'] == 'v' else 'frontal'} de {p} que pasa por él")
        ctx.paso(o, "punto_por_proyeccion", [p, k], "punto", f"{texto}: {como}")
        ctx.explicacion.append(f"{o}: punto de {p}; {como}.")
        ctx.hechos += [rf"proyeccion(?:es)? (?:horizontal|vertical)(?:es)? de (?:[A-Z] y )?{o}\b"]


# ---------------------------------------------------------------- polígono base
def base(ctx, t: str):
    if ctx.base:
        return
    figura = r"(triangulo equilatero|cuadrado|pentagono|hexagono|octogono)(?: regular)? ([A-Z]{3,8})"
    m = re.search(rf"{figura}(?: contenido en (?:el plano )?([A-Z]))?,? (?:con|de) centro (?:en )?([A-Z]),? sabiendo que uno de sus vertices "
                  rf"tiene cota (?:nula|cero)", t, I)
    if m:
        tipo, nombre, o = m.group(1).lower(), m.group(2), m.group(4)
        p = m.group(3) or next((n for n, k in ctx.tipos.items() if k == "plano" and n not in ("PH", "PV")), None)
        apoyo = "vertice"
    else:
        m = re.search(rf"{figura} contenido en (?:el plano )?([A-Z]),? sabiendo que ([A-Z]) es su centro y que el lado ([A-Z]{{2}}) se "
                      rf"(?:encuentra|halla|situa) en (?:el )?{PH_TXT}", t, I)
        if m:
            tipo, nombre, p, o, apoyo = m.group(1).lower(), m.group(2), m.group(3), m.group(4), "lado"
    if m:
        n = LADOS[tipo]
        if len(nombre) == n and ctx.nombre(p, "plano") and ctx.nombre(o, "punto"):
            ctx.paso(nombre, "poligono_por_centro", [o, p, n], "poligono",
                     f"{nombre} en {p}, de centro {o}: se abate {p}; " + ("el vértice de cota nula está donde la recta de máxima pendiente por "
                     f"{o} corta a la traza" if apoyo == "vertice" else f"la distancia de ({o}) a la traza es la apotema"),
                     resultado=False, opciones={"apoyo": apoyo, "nombres": list(nombre)}, ocultar=True)
            ctx.base = {"id": nombre, "vertices": list(nombre), "plano": p}
            ctx.explicacion.append(f"Base: {tipo} {nombre} de centro {o} en {p}.")
        return
    # centro y un vértice conocidos
    m = re.search(rf"{figura} contenido en (?:el plano )?([A-Z]),? sabiendo que ([A-Z]) es su centro", t, I)
    if m:
        n, nombre, p, o = LADOS[m.group(1).lower()], m.group(2), m.group(3), m.group(4)
        vert = next((x for x in nombre if ctx.nombre(x, "punto")), None)
        if vert and len(nombre) == n and ctx.nombre(o, "punto") and ctx.nombre(p, "plano"):
            i = nombre.index(vert)
            orden = list(nombre[i:] + nombre[:i])
            ctx.paso(nombre, "poligono_regular_por_centro", [o, vert, p, n], "poligono",
                     f"{nombre} en {p}, de centro {o} y vértice {vert}: se abate {p}, se dibuja en verdadera magnitud y se desabate",
                     opciones={"nombres": orden[1:]})
            ctx.base = {"id": nombre, "vertices": orden, "plano": p}
            ctx.hechos.append(rf"proyecciones del {m.group(1)} regular {nombre}")
        return
    # pirámide dada por su planta
    m = re.search(r"proyeccion horizontal de una piramide regular de base (triangular|cuadrada|pentagonal|hexagonal)", t, I)
    v, a = _dib(ctx, "V", "h"), _dib(ctx, "A", "h")
    if m and v and a:
        n = {"triangular": 3, "cuadrada": 4, "pentagonal": 5, "hexagonal": 6}[m.group(1).lower()]
        ctx.paso("base", "poligono_por_planta", [v, a, n], "poligono", "Base de la pirámide, en el PH: se ve en su tamaño en la planta",
                 resultado=False, ocultar=True)
        ctx.base = {"id": "base", "vertices": ["A"], "plano": "PH"}
        ctx.hechos.append(r"proyeccion vertical de la piramide")


# ---------------------------------------------------------------- sólidos
def solido(ctx, t: str):
    if ctx.solido:
        return
    m = re.search(r"octaedro regular ([A-Z]{6}).{0,120}diagonal ([A-Z])([A-Z]) es perpendicular al plano horizontal", t, I)
    if m:
        e, f = m.group(2), m.group(3)
        c = [x for x in m.group(1) if x not in (e, f)]
        d = [_dib(ctx, x, "h") for x in c]
        if len(c) == 4 and all(d):
            ctx.solido = ctx.paso("octaedro", "octaedro_de_eje_vertical", d, "poliedro",
                                  f"Octaedro con {e}{f} vertical: {''.join(c)} es horizontal y se ve en su tamaño; su diagonal mide lo mismo "
                                  f"que {e}{f}, así que está a media diagonal de altura", opciones={"nombres": [e, f]})
            ctx.explicacion.append(f"Octaedro de diagonal vertical {e}{f}, con {e} en el PH.")
            ctx.hechos.append(r"proyecciones del octaedro")
        return
    m = re.search(rf"circunferencia .{{0,80}}centro ([A-Z]) y tangente a la traza horizontal de ([A-Z])\b", t, I)
    h = re.search(rf"{NUM} ?mm de altura|altura (?:de )?{NUM} ?mm", t, I)
    if m and h and re.search(r"cono de revolucion", t, I) and ctx.nombre(m.group(1), "punto") and _dib(ctx, m.group(2), "h"):
        alto = _n(h.group(1) or h.group(2))
        ctx.solido = ctx.paso("cono", "cono_tangente_a_traza", [m.group(1), _dib(ctx, m.group(2), "h"), alto], "solido",
                              f"Cono de altura {alto:g} mm; el radio de la base es la distancia de {m.group(1).lower()} a la traza {m.group(2)}")
        ctx.explicacion.append(f"Cono con la base tangente a {m.group(2)}.")
        ctx.hechos += [r"proyecciones de la circunferencia", r"proyecciones del cono"]


# ---------------------------------------------------------------- después de los sólidos
def plano_a_distancia(ctx, t: str):
    m = re.search(rf"plano ([A-Z]) paralelo a ([A-Z])\b.{{0,120}}distancia entre (?:los planos )?[A-Z] y [A-Z] es (?:de )?{NUM} ?mm", t, I)
    if not m or ctx.nombre(m.group(1), "plano") or not ctx.nombre(m.group(2), "plano"):
        return
    paso = next((p for p in ctx.pasos if p["id"] == ctx.solido), None)
    centro = paso["args"][0] if paso and paso["op"].startswith("esfera") else None
    if centro is None:
        return
    d = _n(m.group(3))
    ctx.paso(m.group(1), "plano_paralelo_a_distancia", [m.group(2), d, centro], "plano",
             f"Plano {m.group(1)} paralelo a {m.group(2)} a {d:g} mm, hacia el lado de la esfera: la distancia se lleva sobre una "
             "perpendicular y las trazas son paralelas")
    ctx.explicacion.append(f"{m.group(1)}: paralelo a {m.group(2)} a {d:g} mm.")
    ctx.hechos.append(rf"trazas del plano {m.group(1)}\b")


def plano_por_altura(ctx, t: str):
    """«el plano P, que contiene a la línea de tierra y pasa por el punto medio de la altura del poliedro»."""
    m = re.search(r"plano ([A-Z]),? que contiene a la linea de tierra y pasa por el punto medio de la altura", t, I)
    if m and ctx.solido and not ctx.nombre(m.group(1), "plano"):
        c = ctx.paso("M", "punto_medio_de_la_altura", [ctx.solido], "punto", "Punto medio de la altura")
        ctx.paso(m.group(1), "plano_por_recta_y_punto", ["LT", c], "plano", f"Plano {m.group(1)} por la LT y {c}: sus trazas están en la LT")


def finales(ctx, t: str):
    # recta que atraviesa el sólido
    m = re.search(r"puntos de interseccion X e Y de ([A-Za-z]) con (?:la|el) \w+", t)
    if m and ctx.solido and ctx.nombre(m.group(1), "recta"):
        r = ctx.nombre(m.group(1), "recta")
        ctx.paso("XY", "interseccion_recta_solido", [r, ctx.solido], "corte",
                 f"Corte de {r} con el sólido: un plano proyectante por {r} lo corta en una sección, y donde {r} corta a la sección están X e Y")
        ctx.explicacion.append(f"{r} corta al sólido en X e Y; se marcan sus partes vistas y ocultas.")
        ctx.hechos += [r"interseccion X e Y", r"se supondra que"]
    # recta por su planta y el ángulo con el PH, y su paralela
    m = re.search(rf"proyeccion vertical de ([A-Z]) sabiendo que forma {NUM} ?(?:º|°|grados)? con (?:el )?{PH_TXT}", t)
    if m and _dib(ctx, m.group(1), "h"):
        hz = next((k for k, s in ctx.datos.items() if s.get("tipo") == "dibujado" and s["que"] == "punto" and s["en"] == "h"
                   and re.search(rf"traza horizontal {s['de']}\b", t)), None)
        if hz:
            ctx.paso(m.group(1), "recta_por_planta_y_angulo", [_dib(ctx, m.group(1), "h"), _n(m.group(2)), hz], "recta",
                     f"Alzado de {m.group(1)}: triángulo rectángulo con la planta como cateto y {_n(m.group(2)):g}º en la traza")
            ctx.explicacion.append(f"{m.group(1)}: por su planta, su traza horizontal y el ángulo de {_n(m.group(2)):g}º.")
            ctx.hechos.append(rf"proyeccion vertical de {m.group(1)}\b")
    m = re.search(r"recta ([A-Z]) paralela a ([A-Z]) y que pasa por el punto medio de la diagonal ([A-Z])([A-Z])", t)
    if m and ctx.nombre(m.group(2), "recta") and ctx.solido:
        c = ctx.paso("M", "punto_medio", [m.group(3), m.group(4)], "punto", f"Punto medio de {m.group(3)}{m.group(4)}")
        ctx.paso(m.group(1), "recta_paralela_por_punto", [c, m.group(2)], "recta", f"Recta {m.group(1)} por {c}, paralela a {m.group(2)}")
        ctx.hechos.append(rf"recta {m.group(1)} paralela")
    # recta de máxima pendiente por un punto del plano
    m = re.search(r"proyecciones de ([A-Z]),? recta de maxima pendiente de ([A-Z]) que contiene a ([A-Z])\b", t)
    if m and ctx.nombre(m.group(2), "plano") and ctx.nombre(m.group(3), "punto") and not ctx.nombre(m.group(1), "recta"):
        ctx.paso(m.group(1), "recta_de_maxima_pendiente", [m.group(2), m.group(3)], "recta",
                 f"{m.group(1)}: su planta es perpendicular a la traza horizontal de {m.group(2)} por {m.group(3).lower()}")
        ctx.hechos.append(rf"proyecciones de {m.group(1)}, recta de maxima")
    medidas(ctx, t)


def medidas(ctx, t: str):
    b = ctx.base["vertices"] if ctx.base else []
    paso = next((p for p in ctx.pasos if ctx.base and p["id"] == ctx.base["id"]), None)
    centro = paso["args"][0] if paso and "centro" in paso["op"] else None
    if re.search(r"diametro de la circunferencia circunscrita", t, I) and len(b) >= 4 and len(b) % 2 == 0:
        a, d = b[0], b[len(b) // 2]
        ctx.paso("diametro", "distancia_punto_punto", [a, d], "distancia", f"Diámetro de la circunferencia circunscrita: {a}{d}")
        ctx.hechos.append(r"diametro de la circunferencia circunscrita")
    if re.search(r"radio de la circunferencia inscrita", t, I) and len(b) >= 3 and centro:
        r = ctx.paso("lado", "recta_por_dos_puntos", b[:2], "recta", f"Recta del lado {b[0]}{b[1]}", resultado=False, ocultar=True)
        ctx.paso("radio", "distancia_punto_recta", [centro, r], "distancia", f"Radio de la circunferencia inscrita: distancia de {centro} al lado {b[0]}{b[1]}")
        ctx.hechos.append(r"radio de la circunferencia inscrita")
    m = re.search(r"distancia entre ([A-Z]) y ([A-Z])\b", t)
    s = next((p for p in ctx.pasos if p["id"] == ctx.solido), None)
    if s and s["op"] == "esfera_tangente_a_plano":
        for m in re.finditer(r"distancia entre ([A-Z]) y ([A-Z])\b", t):
            r = next((x for x in m.groups() if ctx.nombre(x, "recta")), None)
            if r and "T" in m.groups():
                ctx.paso("d", "distancia_punto_recta", [f"{ctx.solido}.tangencia", r], "distancia", f"Distancia del punto de tangencia T a {r}")
                ctx.hechos.append(r"distancia entre R y T|distancia entre T y R")
    ctx.hechos += [r"que tipo de conica", r"que forma tiene la verdadera magnitud"]
