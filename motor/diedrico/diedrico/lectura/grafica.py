"""Datos gráficos: de la foto de una lámina y de lo que el alumno señala en ella a los datos del ejercicio.

No interviene ningún modelo de IA:
1. `analizar` endereza la hoja y encuentra la LT, las marcas de los puntos y las rectas dibujadas.
2. `elementos` lee en el enunciado qué hay dibujado («las proyecciones del punto O y la traza horizontal del plano
   P») y devuelve la lista de lo que hay que señalar: o, o′ y la traza P.
3. `ejercicio_de_marcas` junta las posiciones señaladas (en mm sobre la hoja) y construye los datos.
"""

from __future__ import annotations

import re

from .conversion import a_ejercicio
from .modelo import LecturaLamina

FINO = 10.0  # px por mm para leer letras
_GRUPO = r"[A-Zα-ω]['′]?(?![a-z])"


# ---------------------------------------------------------------- 1. la foto
def analizar(datos: bytes, rotacion: int = 0, esquinas: list | None = None) -> dict:
    """Hoja enderezada (JPEG) y lo que se detecta en ella, en mm desde su esquina superior izquierda.
    esquinas: las cuatro de la hoja en la foto, si se han corregido a mano (px de la foto ya girada)."""
    import cv2
    import numpy as np

    from . import PX_POR_MM
    from .deteccion import marcas_de_puntos, marcas_en_cruz
    from .preprocesado import (HojaDetectada, _mejor_lt, cargar_imagen, detectar_hoja, detectar_lt, enderezar_por_lt,
                               rectificar)

    img = cargar_imagen(datos)
    if rotacion:
        img = cv2.rotate(img, {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}[rotacion])
    k = 2400 / max(img.shape[:2])
    if k < 1:  # las fotos de móvil llegan con 12 Mpx o más: sobra
        img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    hoja = HojaDetectada(np.array(esquinas, np.float32)) if esquinas else detectar_hoja(img)
    recta = rectificar(img, hoja, PX_POR_MM)
    inclinada = _mejor_lt(recta, PX_POR_MM, tol_ang=6.0)
    rect, giro = enderezar_por_lt(recta, PX_POR_MM)
    # la misma hoja a más resolución, para leer las letras
    gris = cv2.cvtColor(rectificar(img, hoja, FINO), cv2.COLOR_BGR2GRAY)
    if giro:
        y, x0, x1, _ = inclinada  # el mismo giro, alrededor del centro de la LT
        h, w = gris.shape
        gris = cv2.warpAffine(gris, cv2.getRotationMatrix2D(((x0 + x1) / 2 * FINO, y * FINO), giro, 1.0), (w, h), borderValue=255)
    lt = detectar_lt(rect)
    hasta = int((lt.y if lt else rect.shape[0] / PX_POR_MM / 2) * FINO)
    alto, ancho = rect.shape[:2]
    e = hoja.esquinas if hoja is not None else [[0, 0], [img.shape[1], 0], [img.shape[1], img.shape[0]], [0, img.shape[0]]]
    marcas = marcas_de_puntos(rect, PX_POR_MM)
    for p in marcas_en_cruz(rect, PX_POR_MM) if len(marcas) < 2 else []:
        if all((p.x - q.x) ** 2 + (p.y - q.y) ** 2 > 4 for q in marcas):
            marcas.append(p)
    marcas = [p for p in marcas if 8 < p.x < ancho / PX_POR_MM - 8 and 8 < p.y < alto / PX_POR_MM - 8]  # el borde del papel
    return {
        "gris": gris,
        "texto": cv2.imencode(".png", gris[:max(hasta, 400)])[1].tobytes(),  # la zona del enunciado, para leerlo
        "jpeg": cv2.imencode(".jpg", rect, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes(),
        "foto": cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes(),
        "foto_px": [img.shape[1], img.shape[0]],
        "esquinas": [[float(x), float(y)] for x, y in e],
        "hoja": hoja is not None, "completa": hoja is None or hoja.completa, "giro": round(float(giro), 2),
        "ancho": ancho / PX_POR_MM, "alto": alto / PX_POR_MM,
        "lt": None if lt is None else {"y": lt.y, "x_inicio": lt.x_inicio, "x_fin": lt.x_fin},
        "marcas": [{"x": p.x, "y": p.y} for p in marcas],
        "lineas": rectas_dibujadas(rect, PX_POR_MM, lt),
        "solido": _solido(rect, PX_POR_MM, lt),
    }


def _solido(rect, px_mm: float, lt) -> dict | None:
    """Cono, tronco de cono o cilindro dibujado en planta y alzado."""
    from .deteccion import detectar_solido

    s = detectar_solido(rect, px_mm, lt) if lt is not None else None
    return None if s is None else {"tipo": s.tipo, "centro_planta": {"x": s.centro.x, "y": s.centro.y}, "radio_base": s.radio_base,
                                   "radio_superior": s.radio_superior, "y_base_alzado": s.y_base, "y_superior_alzado": s.y_superior}


def pide_solido(enunciado: str) -> bool:
    """¿El enunciado habla de un cono o cilindro ya dibujado?"""
    from ..traduccion.reglas import normalizar

    t = normalizar(enunciado)
    return bool(re.search(r"\b(?:cono|cilindro)\b[^.]{0,40}\bdad[oa]\b|\bdad[oa]s?\b[^.:]{0,80}\b(?:cono|cilindro)\b", t, re.I))


def limpiar_texto(leido: str) -> str:
    """Del texto leído en la hoja, el enunciado: sin la cabecera y sin lo que el lector «ve» en el dibujo."""
    out: list[str] = []
    malas = 0
    for linea in (x.strip(" |_—-=~.·") + ("." if x.strip().endswith(".") else "") for x in leido.splitlines()):
        if not linea:
            continue
        if re.match(r"puntuaci[oó]n|apartado \d", linea, re.I):
            break
        palabras = re.findall(r"[^\W\d_]{4,}", linea)
        buena = sum(map(len, palabras)) >= 0.5 * len(re.sub(r"\s", "", linea)) and (len(palabras) >= 3 or bool(out) and len(
            linea) < 45 and bool(palabras) and malas == 0)
        if not out and not re.search(r"\b(?:dad[oa]s?|hall|determin|dibuj|represent|traz|obten|calcul|constru|sea)", linea, re.I):
            continue
        if not buena and out and not out[-1].endswith((".", ":")):  # el final de una frase, seguido de ruido
            fin = re.match(r"\W*(?:\w{1,2}\s+)?([a-záéíóúñ]{3,}(?: [a-záéíóúñ]+){0,4}\.)", linea)
            if fin:
                out.append(fin.group(1))
                continue
        linea = re.sub(r"^\W+(?=[A-ZÁÉÍÓÚ])", "", linea)
        linea = re.sub(r"(?<=[.:])(?:\s+\S{1,3}\.?)+$", "", linea)
        # una letra suelta al final es ruido, salvo que sea un nombre: «el plano P», «la recta r»
        linea = re.sub(r"(?<! rectas| puntos| planos| centro)(?<! recta| punto| plano| entre)(?<! por| con)(?<! de| en| al)(?<! y| a| o)"
                       r"\s+[b-df-hj-xz|/\\]$", "", linea)
        if buena:
            out.append(re.sub(r"^4\. (?=Determinar|Dibujar|Representar|Hallar|Obtener|Trazar)", "1. " if len(out) == 1 else "4. ", linea))
            malas = 0
        elif out:
            malas += 1
            if malas == 2:
                break
    t = re.sub(r"\s+", " ", " ".join(out)).strip()
    # errores habituales del lector: «60*», «60”» por 60º; «Hallarlas trazas» por «Hallar las trazas»
    t = re.sub(r"(\d)\s?[*”\"“°](?= con\b)", r"\1º", t)
    t = re.sub(r"\b((?:Hall|Determin|Dibuj|Represent|Traz)ar|Obtener)(las|los|la|el)(?= [a-záéíóú])", r"\1 \2", t)
    t = re.sub(r"(?<=\b[A-Z])\)(?= )|(?<=[:?])[.:]+$", "", t)
    return re.sub(r" (?=\d\. [A-ZÁÉÍÓÚ¿])", "\n", t)


def rectas_dibujadas(rect, px_mm: float, lt=None) -> list[dict]:
    """Rectas de la lámina: los trozos alineados de una misma recta (aunque falte el centro) van juntos."""
    import numpy as np

    from .preprocesado import segmentos

    alto, ancho = rect.shape[0] / px_mm, rect.shape[1] / px_mm
    grupos: list[dict] = []
    for s in sorted(segmentos(rect, px_mm, longitud_min_mm=8), key=lambda s: -s.longitud):
        a, b = np.array([s.x1, s.y1]), np.array([s.x2, s.y2])
        if lt is not None and max(abs(a[1] - lt.y), abs(b[1] - lt.y)) < 2.5:
            continue  # la LT y sus dos trazos
        if any(max(a[i], b[i]) < 4 or min(a[i], b[i]) > lim - 4 for i, lim in ((0, ancho), (1, alto))):
            continue  # el borde del papel
        for g in grupos:
            u = (g["b"] - g["a"]) / np.linalg.norm(g["b"] - g["a"])
            w = (b - a) / np.linalg.norm(b - a)
            # ¿están los cuatro extremos en una misma recta? (los trozos cortos no dan bien la dirección)
            cuatro = np.array([g["a"], g["b"], a, b])
            c = cuatro - cuatro.mean(axis=0)
            eje = np.linalg.svd(c)[2][0]
            lejos = float(np.abs(c @ np.array([-eje[1], eje[0]])).max())
            # a un lado y otro de la LT son proyecciones distintas
            lado = lt is None or ((a[1] + b[1]) / 2 < lt.y) == ((g["a"][1] + g["b"][1]) / 2 < lt.y)
            if abs(u @ w) > 0.996 and lejos < 0.7 and lado:
                pts = sorted((g["a"], g["b"], a, b), key=lambda p: float(u @ p))
                g["a"], g["b"] = pts[0], pts[-1]
                break
        else:
            grupos.append({"a": a, "b": b})
    return [{"x1": round(float(g["a"][0]), 2), "y1": round(float(g["a"][1]), 2),
             "x2": round(float(g["b"][0]), 2), "y2": round(float(g["b"][1]), 2)} for g in grupos]


# ---------------------------------------------------------------- 2. qué hay que señalar
def elementos(enunciado: str) -> list[dict]:
    """Lo que el enunciado dice que está dibujado, en el orden en que se nombra:
    [{"clave": "A.h", "rotulo": "a", "tipo": "punto" | "recta", "de": "punto" | "recta" | "plano", "texto": ...}]"""
    from ..traduccion.reglas import normalizar

    t = normalizar(enunciado.replace("′", "'"))
    dado = re.split(r"\bse pide\b", t, maxsplit=1, flags=re.I)[0]
    if dado == t:  # sin «se pide»: hasta el primer apartado
        dado = re.split(r"\n\s*(?:1|a)[.)]|:\s*\n", t, maxsplit=1, flags=re.I)[0]
    out: dict[str, dict] = {}
    proy, de_punta, nombrado, ultimo_par = "hv", False, True, ""

    def poner(nombre: str, de: str, proyecciones: str):
        nombre = nombre.rstrip("'′")
        for p in proyecciones:
            clave = f"{nombre}.{p}"
            if clave in out:
                continue
            prima = "′" if p == "v" else ""
            if de == "plano":
                rotulo, que = nombre + prima, f"la traza {'vertical' if p == 'v' else 'horizontal'} del plano {nombre}"
                tipo = "recta"
            else:
                rotulo = nombre.lower() + prima
                que = f"la proyección {'vertical' if p == 'v' else 'horizontal'} {'del punto' if de == 'punto' else 'de la recta'} {nombre}"
                tipo = "punto" if de == "punto" or (de == "recta" and de_punta and p == "v") else "recta"
            if p == "a":
                rotulo = f"({nombre}′)" if de == "plano" else f"({nombre})"
                que = (f"la traza vertical abatida del plano {nombre}" if de == "plano" else f"el punto {nombre} abatido")
                tipo = "recta" if de == "plano" else "punto"
            out[clave] = {"clave": clave, "rotulo": rotulo, "tipo": tipo, "de": de, "texto": que}

    lista = rf"{_GRUPO}(?:(?:, | y | e | y (?:el |la )){_GRUPO})*"
    patron = re.compile(
        r"(?P<inc>\bincompletas?\b)|(?P<aba>\babatid\w*|\babatimiento\b)"
        r"|(?P<pro>\bproyeccion(?:es)?(?: (?:horizontal|vertical)(?:es)?)?(?= |,|$)(?! de proyeccion))"
        r"|(?P<tra>\btrazas?(?: (?:horizontal|vertical)(?:es)?)?(?= |,|$))"
        r"|(?P<punta>\brecta de punta\b)"
        rf"|(?P<puntos>\bpuntos? (?:de coordenadas )?(?P<np>{lista}))"
        rf"|(?P<seg>\b(?:segmentos?|lados?|diagonal(?:es)?|aristas?)(?: de perfil| dado)? (?P<ns>[A-Z]{{2}})\b)"
        rf"|(?P<pol>\b(?:cuadrado|triangulo(?: equilatero)?|hexagono|pentagono|rectangulo|cuadrilatero|poligono)(?: regular)? "
        rf"(?P<npo>[A-Z]{{3,8}})\b)"
        rf"|(?P<recta>\b(?:rectas?|recta de punta) (?P<nr>[A-Za-z](?![a-z])(?:(?:, | y )[A-Za-z](?![a-z]))*))"
        rf"|(?P<plano>\bplanos? (?:vertical |horizontal |de canto |oblicuo )?(?P<npl>{lista}))", re.I)
    for m in patron.finditer(dado):
        if m["aba"]:
            # «el abatimiento de un punto O» · «la traza vertical abatida» (la que se acaba de nombrar)
            proy = "a" if re.match(r"abatimiento", m["aba"], re.I) else proy.replace("v", "") + "a"
        elif m["punta"]:
            de_punta = True
            n = re.match(r"\s*([A-Z])\b", dado[m.end():])
            if n:
                poner(n.group(1), "recta", "vh")
        elif m["pro"] or m["tra"]:
            if re.search(r"planos? (?:horizontal |vertical )?de $", dado[:m.start()], re.I):
                continue  # «sobre el plano horizontal de proyección»
            x = (m["pro"] or m["tra"]).lower()
            nueva = "h" if "horizontal" in x else "v" if "vertical" in x else "hv"
            # «la traza horizontal y la traza vertical del plano P»: se juntan
            h = re.match(r" ([A-Z])\b", dado[m.end():])
            if h and nueva != "hv":  # «la recta R y su traza horizontal H»: H es un punto
                poner(h.group(1), "punto", nueva)
                continue
            proy = proy + nueva if not nombrado and proy in ("h", "v") and nueva != proy else nueva
            nombrado = False
            continue
        elif m["puntos"]:
            for n in re.findall(_GRUPO, m["np"]):
                poner(n, "punto", proy)
            nombrado = True
        elif m["seg"]:
            for n in m["ns"]:
                poner(n, "punto", proy)
            nombrado, ultimo_par = True, m["ns"]
            fin_par = m.end()
        elif m["pol"]:
            if ultimo_par and set(ultimo_par) <= set(m["npo"]) and re.fullmatch(r"\s*(?:de un|del|de el)\s*", dado[fin_par:m.start()]):
                continue  # «la diagonal AC de un cuadrado ABCD»: solo se ven A y C
            for n in m["npo"]:
                poner(n, "punto", proy)
            nombrado = True
        elif m["recta"]:
            if m["nr"].lower() in ("d", "y", "a", "q"):
                continue
            for n in re.findall(r"[A-Za-z](?![a-z])", re.sub(r" y ", ",", m["nr"])):
                poner(n, "recta", proy)
                nombrado = True
        elif m["plano"]:
            if re.match(r"\s*(?:horizontal|vertical) de proyeccion", dado[m.start() + 5:], re.I):
                continue
            for n in re.findall(_GRUPO, m["npl"]):
                if not (n.isupper() or n in "αβγδεζηθικλμνξοπρστυφχψω"):
                    continue
                clase = re.match(r"planos? (vertical|de canto) ", m["plano"], re.I)
                poner(n, "plano", {"vertical": "h", "de canto": "v"}[clase.group(1).lower()] if clase and proy == "hv" else proy)
                nombrado = True
    if re.search(r"proyeccion horizontal de una piramide regular de base", dado, re.I):
        poner("V", "punto", "h")
        poner("A", "punto", "h")
        out["A.h"].update(rotulo="1", texto="un vértice cualquiera de la base")
        out["V.h"].update(texto="el centro de la base (el vértice de la pirámide)")
    return list(out.values())


# ---------------------------------------------------------------- 3. de lo señalado a los datos
def ejercicio_de_marcas(enunciado: str, lt: dict, marcas: dict[str, dict], tipos: dict[str, str],
                        solido: dict | None = None) -> tuple[dict, list[str]]:
    """marcas: {"A.h": {"x", "y"} | {"x1", "y1", "x2", "y2"}} en mm; tipos: {"A": "punto", "P": "plano", "R": "recta"}."""
    def seg(m):
        return {"p1": {"x": m["x1"], "y": m["y1"]}, "p2": {"x": m["x2"], "y": m["y2"]}}

    puntos, rectas, planos, de_punta = [], [], [], {}
    y_lt = lt["y"]
    # lo que se ha señalado a menos de 0,7 mm de la LT está en la LT
    marcas = {k: {c: float(m[c]) for c in ("x", "y", "x1", "y1", "x2", "y2") if c in m} for k, m in marcas.items()}
    marcas = {k: {**m, "y": y_lt} if "y" in m and abs(m["y"] - y_lt) < 0.7 else m for k, m in marcas.items()}
    for nombre, de in tipos.items():
        h, v = marcas.get(f"{nombre}.h"), marcas.get(f"{nombre}.v")
        if h is None and v is None:
            continue
        if de == "punto":
            puntos.append({"nombre": nombre, "horizontal": h, "vertical": v})
        elif de == "recta":
            if v is not None and "x" in v:  # recta de punta: su proyección vertical es un punto
                de_punta[nombre] = v
                continue
            rectas.append({"nombre": nombre, "horizontal": seg(h) if h else None, "vertical": seg(v) if v else None})
        else:
            h, v = (seg(x) if x else None for x in (h, v))
            planos.append({"nombre": nombre, "tipo": _tipo_dicho(enunciado, nombre) or _tipo_de_plano(h, v, y_lt), "traza_horizontal": h, "traza_vertical": v})
    lectura = LecturaLamina.model_validate({"enunciado": enunciado, "lt": lt, "rotulos": "minusculas", "puntos": puntos,
                                            "rectas": rectas, "planos": planos,
                                            "solidos": [{"nombre": "T", **solido}] if solido else []})
    ejercicio, avisos = a_ejercicio(lectura, apaisada=False)
    for nombre, v in de_punta.items():
        ejercicio["datos"][nombre] = {"tipo": "recta", "punto": [round(v["x"], 1), 0, round(y_lt - v["y"], 1)],
                                      "direccion": [0, 1, 0]}
    # lo señalado que no define todavía su elemento: se guarda tal como está dibujado
    que = {"punto": "punto", "plano": "traza", "recta": "recta"}
    for clave, m in marcas.items():
        nombre, en = clave.split(".")
        abatido = en == "a"
        if nombre in ejercicio["datos"] and not abatido:
            continue
        pts = [[m["x"], m["y"]]] if "x" in m else [[m["x1"], m["y1"]], [m["x2"], m["y2"]]]
        signo = -1 if en == "v" else 1
        pts = [[round(x, 2), round(signo * (y - y_lt), 2)] for x, y in pts]
        if len(pts) == 2 and tipos[nombre] == "plano":  # desde su corte con la LT, si la corta
            pts.sort(key=lambda p: abs(p[1]))
            (xa, ya), (xb, yb) = pts
            if abs(yb - ya) > 0.05 * abs(xb - xa):
                pts[0] = [round(xa - ya * (xb - xa) / (yb - ya), 2), 0.0]
            else:
                pts[0][1] = pts[1][1] = round((ya + yb) / 2, 2)
        ejercicio["datos"][f"{nombre}_{en}"] = {"tipo": "dibujado", "de": nombre, "que": que[tipos[nombre]], "en": en, "p": pts}
    return ejercicio, [a for a in avisos if not re.search(r"no se usa|no se ha convertido|falta un dato|aún no se convierte", a)]


def _tipo_dicho(enunciado: str, nombre: str) -> str | None:
    """«el plano vertical α», «el plano de canto P»: con una traza basta."""
    m = re.search(rf"\bplano (vertical|proyectante horizontal|de canto|proyectante vertical) {nombre}\b", enunciado, re.I)
    return None if not m else "vertical" if m.group(1).lower() in ("vertical", "proyectante horizontal") else "de_canto"


def _tipo_de_plano(h: dict | None, v: dict | None, y_lt: float) -> str:
    """Un plano con una traza perpendicular a la LT es proyectante: basta la otra."""
    def perpendicular(s):
        return s is not None and abs(s["p1"]["x"] - s["p2"]["x"]) < 0.03 * abs(s["p1"]["y"] - s["p2"]["y"])

    if perpendicular(h) and v is not None and not perpendicular(v):
        return "de_canto"
    if perpendicular(v) and h is not None and not perpendicular(h):
        return "vertical"
    return "general"
