"""Datos escritos en el enunciado: puntos con coordenadas, rectas y planos.

Formas reconocidas (con o sin tildes, «,» o «;» entre coordenadas):

- Punto:  A(20, 30, 40)   ·   A (20; 30; 40)   ·   A(20,5; 30; 40)  (coma decimal si se separa con «;»)
- Recta:  «la recta r definida por / que pasa por / determinada por (los puntos) A y B»
- Plano por tres puntos: «el plano P definido por / que pasa por / determinado por (los puntos) A, B y C»
- Plano por sus cortes con los ejes:  «el plano P(60, 40, 30)» → corta a la LT en x = 60, al eje
  de alejamientos en 40 y al de cotas en 30 (x/60 + y/40 + z/30 = 1). Un «∞» (o «inf») deja el
  plano paralelo a ese eje: P(60, ∞, 30) es un plano de canto.
- Plano por sus trazas: «el plano P cuyas trazas cortan a la LT en el punto de abscisa 50 (y)
  forman ángulos de 30º (con la LT la horizontal) y 45º (la vertical)» → traza horizontal a 30º y
  vertical a 45º, abiertas hacia la izquierda («hacia la derecha» si se dice).
- Plano paralelo a la LT: «el plano P paralelo a la LT de alejamiento 30 y cota 40».
- Plano horizontal / frontal: «el plano horizontal H de cota 30», «el plano frontal F de alejamiento 20».
"""

from __future__ import annotations

import re

NUM = r"-?\d+(?:[.,]\d+)?"
INF = r"(?:∞|inf(?:inito)?)"
_NOMBRE_PUNTO = r"([A-Z][0-9]?'?)"
_NOMBRE_PLANO = r"([A-Za-zα-ω][0-9]?)"


def _num(texto: str) -> float | int:
    v = float(texto.replace(",", "."))
    return int(v) if v.is_integer() else v


def _coordenadas(interior: str, n: int, infinito: bool = False) -> list | None:
    """'20, 30, 40' / '20; 30; 40' / '20,5; 30; 40' → [20, 30, 40] (None si no son n números)."""
    sep = ";" if ";" in interior else ","
    partes = [p.strip() for p in interior.split(sep)]
    if len(partes) != n:
        return None
    out = []
    for p in partes:
        if infinito and re.fullmatch(INF, p, re.I):
            out.append(None)
        elif re.fullmatch(NUM, p):
            out.append(_num(p))
        else:
            return None
    return out


_CON_COORDS = re.compile(r"(?<![A-Za-zα-ω])([A-Za-zα-ω][0-9]?'?)\s*\(([^()]*\d[^()]*)\)")


def sin_coordenadas(texto: str) -> str:
    """«el plano P(120, 60, 50) y el punto A(20; 30; 40)» → «el plano P y el punto A»."""
    return _CON_COORDS.sub(lambda m: m.group(1) if _coordenadas(m.group(2), 3, True) is not None else m.group(0),
                           texto)


def _planos_con_coordenadas(texto: str) -> dict:
    """{inicio del paréntesis: (nombre, interior)} de los «X(a, b, c)» que son
    planos: los que siguen a «plano»/«planos» (también en listas «los planos
    P(…) y Q(…)») y los que se nombran con letra griega."""
    out = {}
    for m in re.finditer(r"\bplanos?\b(?: paralelo a(?= [A-Zα-ω][0-9]?\s*\())?", texto, re.I):
        resto, pos = texto[m.end():], m.end()
        varios = m.group(0).lower().startswith("planos")  # «el plano P(…) y A(…)»: A es un punto
        while True:  # la lista que sigue: «P(…)», «, Q(…)», « y el plano R(…)»
            mm = re.match(r"\s*(?:,|y)?\s*(?:el plano |plano )?([A-Za-zα-ω][0-9]?)\s*\(([^()]*)\)", resto)
            if not mm:
                break
            out[pos + mm.start(2)] = (mm.group(1), mm.group(2))
            resto, pos = resto[mm.end():], pos + mm.end()
            if not varios:
                break
    for m in re.finditer(r"(?<![A-Za-zα-ω])([α-ω][0-9]?)\s*\(([^()]*)\)", texto):
        out.setdefault(m.start(2), (m.group(1), m.group(2)))
    return out


def nombres_en_mayuscula(texto: str) -> str:
    """«el punto a(40, 50, 30)», «al plano p(120, 60, 70)» → A(…), P(…), también donde se vuelvan a nombrar."""
    for m in re.finditer(r"(?<![A-Za-zα-ω])([a-z])(?=\s*\(\s*-?\d[^()]*[,;][^()]*[,;][^()]*\))", texto):
        n = m.group(1)
        if not re.search(rf"(?<![A-Za-z]){n.upper()}(?![A-Za-z])", texto):
            texto = re.sub(rf"(?<![A-Za-zα-ω]){n}(?=\s*\()|(?<=punto ){n}\b|(?<=plano ){n}\b", n.upper(), texto)
    return texto


def datos_del_enunciado(texto: str) -> tuple[dict, list[str]]:
    """Datos que el enunciado da por escrito. Devuelve (datos, avisos)."""
    datos: dict[str, dict] = {}
    avisos: list[str] = []
    planos_por_ejes = set()

    # planos por sus cortes con los ejes:  plano P(60, 40, 30), los planos P(…) y Q(…), α(…)
    for inicio, (nombre, interior) in _planos_con_coordenadas(texto).items():
        c = _coordenadas(interior, 3, infinito=True)
        if c is None:
            continue
        planos_por_ejes.add(inicio)
        spec = _plano_por_ejes(*c)
        if spec is None:
            avisos.append(f"Plano {nombre}({interior}): sus cortes con los ejes no pueden ser 0 ni todos ∞.")
            continue
        datos[nombre] = spec

    # puntos:  A(20, 30, 40)
    for m in re.finditer(rf"(?<![A-Za-z]){_NOMBRE_PUNTO}\s*\(([^()]*)\)", texto):
        if m.start(2) in planos_por_ejes:
            continue
        c = _coordenadas(m.group(2), 3)
        if c is not None:
            datos.setdefault(m.group(1), {"tipo": "punto", "coords": c})

    # «distancia de A(…) a P(…)», sin decir qué es cada cosa: P y Q son planos, como es costumbre
    if not re.search(r"\b(?:puntos?|planos?|rectas?|segmentos?|centro|vertices?)\b", texto, re.I):
        for n in ("P", "Q"):
            if datos.get(n, {}).get("tipo") == "punto" and (spec := _plano_por_ejes(*datos[n]["coords"])):
                datos[n] = spec

    puntos = {n for n, s in datos.items() if s["tipo"] == "punto"}
    texto = sin_coordenadas(texto)  # «recta r definida por A(…) y B(…)» → «… por A y B»
    verbo = r"(?:definid[oa]|determinad[oa]|dad[oa]) por|que pasa por|que contiene a|que contiene"

    # recta r definida por A y B
    for m in re.finditer(rf"\brecta ([a-z][0-9]?'?) (?:{verbo}) (?:los puntos )?{_NOMBRE_PUNTO} y {_NOMBRE_PUNTO}",
                         texto):
        r, a, b = m.groups()
        if a in puntos and b in puntos:
            datos.setdefault(r, {"tipo": "recta", "puntos": [a, b]})

    # plano P definido por A, B y C
    for m in re.finditer(rf"\bplano {_NOMBRE_PLANO} (?:{verbo}) (?:los puntos )?{_NOMBRE_PUNTO},? {_NOMBRE_PUNTO},? y "
                         rf"{_NOMBRE_PUNTO}", texto, re.I):
        p, a, b, c = m.groups()
        if {a, b, c} <= puntos:
            datos.setdefault(p, {"tipo": "plano", "puntos": [a, b, c]})

    # plano P cuyas trazas cortan a la LT en (el punto de abscisa) 50 y forman (ángulos de) 30 y 45
    for m in re.finditer(rf"\bplano {_NOMBRE_PLANO},? cuyas trazas (?:se )?cortan a la (?:LT|linea de tierra) en "
                         rf"(?:el punto |un punto )?(?:de abscisa |x ?= ?)?({NUM})(?: ?mm)?.{{0,40}}?"
                         rf"(?:forman|formando|con) (?:angulos de |unos angulos de )?({NUM}) ?(?:º|°|grados)?"
                         rf".{{0,60}}?\by ({NUM}) ?(?:º|°|grados)?", texto, re.I):
        p, x, ah, av = m.groups()
        hacia = "derecha" if re.search(r"hacia la derecha|a la derecha", texto[m.end():m.end() + 60], re.I) else \
            "izquierda"
        datos.setdefault(p, {"tipo": "plano", "trazas_angulos": {"lt": _num(x), "h": _num(ah), "v": _num(av),
                                                                   "hacia": hacia}})

    # plano P paralelo a la LT de alejamiento 30 y cota 40
    for m in re.finditer(rf"\bplano {_NOMBRE_PLANO},? paralelo a la (?:LT|linea de tierra),? (?:de|con|cuyas trazas "
                         rf"tienen) (?:un )?alejamiento (?:de )?({NUM})(?: ?mm)? y (?:una )?cota (?:de )?({NUM})",
                         texto, re.I):
        p, al, co = m.groups()
        datos.setdefault(p, {"tipo": "plano", "paralelo_lt": {"alejamiento": _num(al), "cota": _num(co)}})

    # plano horizontal H de cota 30 / frontal F de alejamiento 20
    for m in re.finditer(rf"\bplano (horizontal|frontal) {_NOMBRE_PLANO},? de (cota|alejamiento) ({NUM})", texto, re.I):
        tipo, p, _, v = m.groups()
        datos.setdefault(p, {"tipo": "plano", tipo.lower(): _num(v)})

    # polígonos dados por sus vértices: «el triángulo ABC», «el cuadrilátero ABCD» (puntos dados)
    for m in re.finditer(r"\b(?i:triangulo|cuadrilatero|pentagono|hexagono|poligono) ([A-Z]{3,8})\b", texto):
        letras = list(m.group(1))
        if set(letras) <= puntos and len(set(letras)) == len(letras):
            datos.setdefault(m.group(1), {"tipo": "poligono", "vertices": letras})

    return datos, avisos


def _plano_por_ejes(a, b, c) -> dict | None:
    """Plano que corta al eje X (la LT) en a, al Y (alejamientos) en b y al Z
    (cotas) en c; None es ∞ (paralelo a ese eje). Se da por tres de sus puntos."""
    cortes = [(a, (1, 0, 0)), (b, (0, 1, 0)), (c, (0, 0, 1))]
    finitos = [(v, e) for v, e in cortes if v is not None]
    if not finitos or any(v == 0 for v, _ in finitos):
        return None
    pts = [tuple(v * k for k in e) for v, e in finitos]
    base = pts[0]
    for v, e in cortes:
        if v is None:  # paralelo al eje: otro punto desplazado en esa dirección
            pts.append(tuple(p + 50 * k for p, k in zip(base, e)))
    if len(pts) < 3:
        return None
    return {"tipo": "plano", "puntos": [list(p) for p in pts[:3]]}
