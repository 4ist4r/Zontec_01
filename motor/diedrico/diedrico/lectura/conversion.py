"""De lo leído en la hoja (mm sobre el papel) a los datos del ejercicio
(coordenadas diédricas: abscisa, alejamiento, cota)."""

from __future__ import annotations

import numpy as np

from .modelo import LecturaLamina, P2, Segmento2

TOL_REFERENCIA = 1.5  # mm: diferencia de abscisa admisible entre a y a'


def _r(v: float) -> float:
    return round(float(v), 1)


def _x_en_altura(s: Segmento2, y: float) -> float | None:
    """Abscisa en la que el segmento (prolongado) corta la horizontal y."""
    dy = s.p2.y - s.p1.y
    if abs(dy) < 1e-9:
        return None
    t = (y - s.p1.y) / dy
    return s.p1.x + t * (s.p2.x - s.p1.x)


def _y_en_abscisa(s: Segmento2, x: float) -> float | None:
    dx = s.p2.x - s.p1.x
    if abs(dx) < 1e-9:
        return None
    t = (x - s.p1.x) / dx
    return s.p1.y + t * (s.p2.y - s.p1.y)


def _mas_lejos_de_lt(s: Segmento2, y_lt: float) -> P2:
    return max((s.p1, s.p2), key=lambda p: abs(p.y - y_lt))


def _dist_punto_segmento(p: P2, s: Segmento2) -> float:
    a, b, q = np.array([s.p1.x, s.p1.y]), np.array([s.p2.x, s.p2.y]), np.array([p.x, p.y])
    u = b - a
    t = np.clip((q - a) @ u / max(u @ u, 1e-12), 0, 1)
    return float(np.linalg.norm(a + t * u - q))


def a_ejercicio(lectura: LecturaLamina, apaisada: bool = False) -> tuple[dict, list[str]]:
    """Construye el JSON del ejercicio (sin pasos) y una lista de avisos con
    todo lo que conviene revisar."""
    y_lt = lectura.lt.y
    avisos: list[str] = []
    datos: dict[str, dict] = {}
    sin_resolver: list[str] = []  # puntos con una sola proyección que no se pueden completar

    # ---------------------------------------------------------------- planos
    trazas_h = {}
    for pl in lectura.planos:
        h, v = pl.traza_horizontal, pl.traza_vertical
        if h is not None:
            trazas_h[pl.nombre] = h
        if h is None and v is None:
            avisos.append(f"Plano {pl.nombre}: no se ha leído ninguna traza.")
            continue
        if pl.tipo == "vertical" and h is not None:
            x_lt = _x_en_altura(h, y_lt)
            lejos = _mas_lejos_de_lt(h, y_lt)
            inicio = [_r(x_lt), 0.0] if x_lt is not None else [_r(h.p1.x), _r(h.p1.y - y_lt)]
            datos[pl.nombre] = {"tipo": "plano", "proyectante_h": [inicio, [_r(lejos.x), _r(lejos.y - y_lt)]]}
            continue
        if pl.tipo == "de_canto" and v is not None:
            x_lt = _x_en_altura(v, y_lt)
            lejos = _mas_lejos_de_lt(v, y_lt)
            inicio = [_r(x_lt), 0.0] if x_lt is not None else [_r(v.p1.x), _r(y_lt - v.p1.y)]
            datos[pl.nombre] = {"tipo": "plano", "proyectante_v": [inicio, [_r(lejos.x), _r(y_lt - lejos.y)]]}
            continue
        h_paralela = h is not None and abs(h.p2.y - h.p1.y) < 0.5
        v_paralela = v is not None and abs(v.p2.y - v.p1.y) < 0.5
        if h is not None and v is not None and h_paralela and v_paralela:
            datos[pl.nombre] = {"tipo": "plano", "paralelo_lt": {
                "alejamiento": _r((h.p1.y + h.p2.y) / 2 - y_lt), "cota": _r(y_lt - (v.p1.y + v.p2.y) / 2)}}
            continue
        if h is not None and v is not None:
            xh, xv = _x_en_altura(h, y_lt), _x_en_altura(v, y_lt)
            if xh is not None and xv is not None and abs(xh - xv) > 2.0:
                avisos.append(f"Plano {pl.nombre}: sus trazas no se cortan en el mismo punto de la LT "
                              f"(x = {xh:.1f} y {xv:.1f}); se toma la media.")
            x0 = np.mean([x for x in (xh, xv) if x is not None])
            ph, pv = _mas_lejos_de_lt(h, y_lt), _mas_lejos_de_lt(v, y_lt)
            datos[pl.nombre] = {"tipo": "plano", "trazas": {
                "lt": _r(x0), "h": [_r(ph.x), _r(ph.y - y_lt)], "v": [_r(pv.x), _r(y_lt - pv.y)]}}
            continue
        if h is not None:
            # primer punto: donde la traza corta a la LT (si la corta); segundo: el extremo más alejado
            x_lt = _x_en_altura(h, y_lt)
            lejos = _mas_lejos_de_lt(h, y_lt)
            inicio = [_r(x_lt), 0.0] if x_lt is not None else [_r(h.p1.x), _r(h.p1.y - y_lt)]
            datos[pl.nombre] = {"tipo": "plano", "traza_h": [inicio, [_r(lejos.x), _r(lejos.y - y_lt)]],
                                "punto": "?"}
            continue
        avisos.append(f"Plano {pl.nombre}: solo se ve la traza vertical; ese caso aún no se convierte solo. "
                      "Añade la horizontal o defínelo por tres puntos.")

    # ---------------------------------------------------------------- sólidos de revolución
    for so in lectura.solidos:
        altura = so.y_base_alzado - so.y_superior_alzado
        if altura <= 0:
            avisos.append(f"{so.nombre}: la cara superior no queda por encima de la base en el alzado; no se convierte.")
            continue
        cota_base = y_lt - so.y_base_alzado
        if abs(cota_base) < 1.0:
            cota_base = 0.0  # apoyado en el PH
        spec = {"tipo": so.tipo, "centro_base": [_r(so.centro_planta.x), _r(so.centro_planta.y - y_lt), _r(cota_base)],
                "radio_base": _r(so.radio_base), "altura": _r(altura)}
        if so.tipo == "tronco_cono":
            spec["radio_superior"] = _r(so.radio_superior)
        datos[so.nombre] = spec

    # ---------------------------------------------------------------- puntos
    en_ph, en_plano = condiciones_de_puntos(lectura.enunciado)
    for pt in lectura.puntos:
        h, v = pt.horizontal, pt.vertical
        nombre = _mayuscula(pt.nombre)
        if h is None and v is None:
            avisos.append(f"Punto {nombre}: no se ha leído ninguna proyección.")
            continue
        xs = [p.x for p in (h, v) if p is not None]
        if len(xs) == 2 and abs(xs[0] - xs[1]) > TOL_REFERENCIA:
            avisos.append(f"Punto {nombre}: sus proyecciones no están en la misma línea de referencia "
                          f"(Δx = {abs(xs[0] - xs[1]):.1f} mm).")
        x = float(np.mean(xs))
        if h is not None and v is not None:
            datos[nombre] = {"tipo": "punto", "coords": [_r(x), _r(h.y - y_lt), _r(y_lt - v.y)]}
            continue
        # una sola proyección: la otra solo si el enunciado permite deducirla (nunca se inventa)
        falta = "vertical" if v is None else "horizontal"
        plano = en_plano.get(nombre)
        if plano is not None and v is None and plano in trazas_h and _dist_punto_segmento(h, trazas_h[plano]) < 1.5:
            # en el plano y su proyección horizontal sobre la traza horizontal: es un punto de esa traza
            datos[nombre] = {"tipo": "punto", "coords": [_r(x), _r(h.y - y_lt), 0.0]}
            avisos.append(f"Punto {nombre}: está en {plano} y sobre su traza horizontal: cota 0.")
        elif plano is not None and plano in datos:
            spec = {"tipo": "punto", "en_plano": plano, "x": _r(x)}
            if v is not None:
                spec["cota"] = _r(y_lt - v.y)
            else:
                spec["alejamiento"] = _r(h.y - y_lt)
            datos[nombre] = spec
            avisos.append(f"Punto {nombre}: su proyección {falta} se deduce del plano {plano}, que lo contiene.")
        elif nombre in en_ph and v is None:
            datos[nombre] = {"tipo": "punto", "coords": [_r(x), _r(h.y - y_lt), 0.0]}
            avisos.append(f"Punto {nombre}: está en el plano horizontal de proyección (lo dice el enunciado): cota 0.")
        else:
            sin_resolver.append(nombre)
            avisos.append(f"Punto {nombre}: solo se da su proyección {'horizontal' if v is None else 'vertical'} "
                          f"y no se puede deducir la {falta} con lo que se sabe; no se usa.")
    _misma_referencia(datos, avisos)

    # ---------------------------------------------------------------- rectas
    for rc in lectura.rectas:
        h, v = rc.horizontal, rc.vertical
        if h is None or v is None:
            avisos.append(f"Recta {rc.nombre}: hacen falta sus dos proyecciones; no se ha convertido.")
            continue
        h0, h1 = sorted((h.p1.x, h.p2.x))
        v0, v1 = sorted((v.p1.x, v.p2.x))
        ini, fin = max(h0, v0), min(h1, v1)
        if fin - ini < 10:  # poco solape: se toman dos abscisas alrededor del centro
            c = (h0 + h1 + v0 + v1) / 4
            ini, fin = c - 20, c + 20
        puntos = []
        for x in (ini, fin):
            yh, yv = _y_en_abscisa(h, x), _y_en_abscisa(v, x)
            if yh is None or yv is None:
                puntos = []
                break
            puntos.append([_r(x), _r(yh - y_lt), _r(y_lt - yv)])
        if not puntos:
            avisos.append(f"Recta {rc.nombre}: es de perfil (proyecciones perpendiculares a la LT); "
                          "dala por dos puntos.")
            continue
        datos[rc.nombre] = {"tipo": "recta", "puntos": puntos}

    # Incidencias: un punto de cota 0 que está sobre una traza horizontal se toma
    # como punto de esa traza. Así la traza pasa exactamente por él (las medidas
    # tienen décimas de error y el cálculo exacto no admitiría «casi» incidencias).
    for nombre, spec in datos.items():
        if spec["tipo"] != "plano" or not ({"traza_h", "trazas"} & set(spec)):
            continue
        traza = trazas_h.get(nombre)
        if traza is None:
            continue
        for pn, ps in datos.items():
            if ps["tipo"] != "punto" or "coords" not in ps or ps["coords"][2] != 0:
                continue
            x, alej, _ = ps["coords"]
            if _dist_punto_segmento(P2(x=x, y=alej + y_lt), traza) < 1.5 and alej > 0.5:
                if "traza_h" in spec:
                    spec["traza_h"][1] = [x, alej]
                else:
                    spec["trazas"]["h"] = [x, alej]
                avisos.append(f"Plano {nombre}: su traza horizontal se hace pasar exactamente por {pn}.")
                break

    # punto de los planos dados por traza horizontal: si el enunciado nombra un único punto, ese
    for nombre, spec in datos.items():
        if spec.get("punto") == "?":
            # solo un punto que el enunciado dice que está en el plano (si no, se inventaría el plano)
            candidatos = [n for n, s in datos.items() if s["tipo"] == "punto" and "coords" in s
                          and en_plano.get(n) == nombre and n not in _puntos_en_traza(datos, nombre, lectura)]
            if len(candidatos) == 1:
                spec["punto"] = candidatos[0]
                avisos.append(f"Plano {nombre}: solo se ve su traza horizontal; lo define {candidatos[0]}, "
                              "que según el enunciado está en el plano.")
            else:
                avisos.append(f"Plano {nombre}: solo se ve su traza horizontal y no hay un punto del plano con sus "
                              "dos proyecciones; falta un dato para definirlo (su traza vertical, un punto o "
                              "el ángulo que forma).")
    # lo que queda sin definir no pasa al ejercicio (y tampoco lo que depende de ello)
    quitar = {n for n, s in datos.items() if s.get("punto") == "?"}
    while True:
        dependen = {n for n, s in datos.items() if n not in quitar and s.get("en_plano") in quitar}
        if not dependen:
            break
        for n in dependen:
            avisos.append(f"Punto {n}: depende del plano {datos[n]['en_plano']}, que no se ha podido definir; "
                          "no se usa.")
        quitar |= dependen
    for n in quitar:
        del datos[n]

    for obs in lectura.observaciones:
        avisos.append(f"Observación del modelo: {obs}")

    enunciado = lectura.enunciado.strip()
    titulo = enunciado.splitlines()[0][:80] if enunciado else "Lámina leída de una foto"
    ejercicio = {
        "titulo": titulo,
        "enunciado": enunciado,
        "lamina": ({"formato": "A4_apaisado", "rotulos": lectura.rotulos, "proyecciones": _notacion(lectura),
                    "estilo": "lamina"} if apaisada else
                   {"formato": "A4_vertical", "lt_desde_arriba": _r(y_lt),
                    "lt_x": [_r(lectura.lt.x_inicio), _r(lectura.lt.x_fin)],
                    "rotulos": lectura.rotulos, "proyecciones": _notacion(lectura), "estilo": "lamina"}),
        "datos": datos,
        "pasos": [],
        "resultados": [],
    }
    return ejercicio, avisos


def _notacion(lectura: LecturaLamina) -> str:
    """Subíndices (α1, α2) si algún plano tiene nombre griego, como es costumbre."""
    griegas = "αβγδεζηθικλμνξοπρστυφχψω"
    return "subindices" if any(p.nombre[:1] in griegas for p in lectura.planos) else "primas"


def _puntos_en_traza(datos: dict, plano: str, lectura: LecturaLamina) -> set[str]:
    """Puntos que están sobre la traza horizontal del plano (cota 0): no son el
    punto exterior que define el plano."""
    traza = next((p.traza_horizontal for p in lectura.planos if p.nombre == plano), None)
    if traza is None:
        return set()
    out = set()
    for pt in lectura.puntos:
        if pt.horizontal is not None and _dist_punto_segmento(pt.horizontal, traza) < 1.5 and pt.vertical is None:
            out.add(pt.nombre)
    return out


def _mayuscula(nombre: str) -> str:
    """El punto del espacio se nombra en mayúscula aunque se haya leído su proyección («a» → A)."""
    return nombre[:1].upper() + nombre[1:] if nombre[:1].isalpha() else nombre


def _misma_referencia(datos: dict, avisos: list[str], tol: float = 1.5) -> None:
    """Puntos cuyas abscisas difieren menos de tol mm están, en una lámina a
    mano, en la misma línea de referencia (p. ej. los extremos de un segmento
    de perfil): se les da la misma abscisa."""
    puntos = sorted(((n, d) for n, d in datos.items() if d.get("tipo") == "punto" and "coords" in d), key=lambda nd: nd[1]["coords"][0])
    grupo: list = []
    for nd in puntos + [None]:
        if nd is not None and (not grupo or nd[1]["coords"][0] - grupo[0][1]["coords"][0] <= tol):
            grupo.append(nd)
            continue
        if len(grupo) > 1:
            xs = [d["coords"][0] for _, d in grupo]
            if max(xs) > min(xs):
                x = _r(float(np.mean(xs)))
                for _, d in grupo:
                    d["coords"][0] = x
                avisos.append("Puntos " + ", ".join(n for n, _ in grupo) + f": en la misma línea de referencia (x = {x}).")
        grupo = [nd] if nd is not None else []


_GRUPO = r"\b([A-Z]{1,8})\b"


def condiciones_de_puntos(enunciado: str) -> tuple[set[str], dict[str, str]]:
    """Lo que dice el enunciado de los puntos dados: cuáles están en el plano horizontal de
    proyección (cota 0) y cuáles pertenecen a un plano (para deducir la proyección que falta).

    «el segmento AD contenido en el plano horizontal de proyección» → A, D en el PH;
    «la proyección vertical del punto O contenido en P» → O en P."""
    import re
    import unicodedata

    t = "".join(c for c in unicodedata.normalize("NFD", enunciado or "") if unicodedata.category(c) != "Mn")
    t = re.sub(r"[“”\"«»'’‘]", "", t)
    t = re.sub(r"\b([A-Z])-([A-Z])\b", r"\1\2", t)
    en_ph: set[str] = set()
    en_plano: dict[str, str] = {}
    sustantivo = r"\b(?:segmentos?|cuadrados?|caras?|triangulos?|diagonal(?:es)?|puntos?|lados?|rectangulos?|bases?|poligonos?)\b"
    for m in re.finditer(r"(?:contenid|apoyad|situad|sitad)[oa]s?\s+en\s+el\s+plano\s+horizontal\s+de\s+proyeccion", t):
        antes = t[:m.start()]
        corte = max((x.start() for x in re.finditer(sustantivo, antes)), default=None)
        if corte is None or m.start() - corte > 120:
            continue
        for grupo in re.findall(_GRUPO, antes[corte:]):
            en_ph.update(grupo)
    for m in re.finditer(r"\b([A-Z])\s+tiene\s+cota\s+(?:cero|nula)", t):
        en_ph.add(m.group(1))
    patron_plano = (r"(?:contenid[oa]s?\s+en|perteneciente?s?\s+a|situad[oa]s?\s+en)\s+(?:el\s+)?(?:plano\s+)?"
                    r"([A-Z])\b(?!\w)")
    for m in re.finditer(patron_plano, t):
        plano = m.group(1)
        antes = t[:m.start()]
        corte = max((x.start() for x in re.finditer(r"\b(?:puntos?|aristas?|segmentos?|lados?)\b", antes)),
                    default=None)
        if corte is None or m.start() - corte > 60:
            continue
        for grupo in re.findall(_GRUPO, antes[corte:]):
            for letra in grupo:
                if letra != plano:
                    en_plano.setdefault(letra, plano)
    return en_ph, en_plano
