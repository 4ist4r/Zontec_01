"""Intérprete por piezas: entiende un enunciado por los elementos que da y lo que pide, no por frases literales.

1. Elementos: puntos, rectas (definidas por dos puntos, con o sin nombre), planos y sólidos.
2. Qué se pide: distancia, ángulo, intersección, trazas, verdadera magnitud, perpendicular, paralelo, sólido...
3. La operación sale de combinar las dos cosas: «distancia» con un punto y un plano es una operación; con dos
   rectas, otra. Así da igual el orden y la redacción.

Para no contestar a otra cosa, la propuesta pasa por revision.py; lo que falte va a «sin_reconocer».
"""

from __future__ import annotations

import re

from .datos import NUM, datos_del_enunciado, sin_coordenadas
from .revision import revisar

I = re.IGNORECASE
PH = r"(?:plano horizontal|\bPH\b)"
PV = r"(?:plano vertical|\bPV\b)"
LADOS = (("triang", 3), ("cuadrad", 4), ("pentag", 5), ("hexag", 6), ("heptag", 7), ("octog", 8))
SOLIDOS = (("cubo|hexaedro", "hexaedro_regular", "cubo"), ("tetraedro", "tetraedro_regular", "tetraedro"),
           ("octaedro", "octaedro_regular", "octaedro"), ("prisma", "prisma_recto", "prisma"),
           ("piramide", "piramide_recta", "piramide"), (r"\bcono", "cono_recto", "cono"),
           ("cilindro", "cilindro_recto", "cilindro"), ("esfera", "", "esfera"))


class _Enunciado:
    def __init__(self, texto: str, datos: dict):
        self.t = sin_coordenadas(texto)
        self.datos = dict(datos)
        self.puntos = [n for n, s in self.datos.items() if s.get("tipo") == "punto"]
        self.puntos.sort(key=lambda n: self._donde(n))
        self.planos = [n for n, s in self.datos.items() if s.get("tipo") == "plano"]
        self.rectas = [n for n, s in self.datos.items() if s.get("tipo") == "recta"]
        self.pasos: list[dict] = []
        self.resultados: list[str] = []
        self.ocultar: list[str] = []
        self.explicacion: list[str] = []
        self.usados: set[str] = set()

    def _donde(self, nombre: str) -> int:
        m = re.search(rf"(?<![A-Za-z]){re.escape(nombre)}(?![a-z])", self.t)
        return m.start() if m else len(self.t)

    def hay(self, patron: str) -> bool:
        return re.search(patron, self.t, I) is not None

    def libre(self, deseado: str) -> str:
        existentes = set(self.datos) | {p["id"] for p in self.pasos}
        if deseado not in existentes:
            return deseado
        return next(f"{deseado}{k}" for k in range(2, 99) if f"{deseado}{k}" not in existentes)

    def paso(self, id_: str, op: str, args: list, texto: str, ver: bool = True, opciones: dict | None = None) -> str:
        id_ = self.libre(id_)
        self.pasos.append({"id": id_, "op": op, "args": args, "descripcion": texto,
                           **({"opciones": opciones} if opciones else {})})
        (self.resultados if ver else self.ocultar).append(id_)
        for a in args:
            self._usar(a)
        return id_

    def _usar(self, a):
        if not isinstance(a, str) or a in self.usados:
            return
        self.usados.add(a)
        spec = self.datos.get(a, {})
        for k in ("puntos", "vertices"):
            for x in spec.get(k, []):
                self._usar(x)
        if "en_plano" in spec:
            self._usar(spec["en_plano"])

    def numero(self, *patrones: str) -> float | None:
        for p in patrones:
            m = re.search(p, self.t, I)
            if m:
                v = float(m.group(1).replace(",", "."))
                return v
        return None


# ---------------------------------------------------------------- elementos
def _leer_rectas(e: _Enunciado) -> None:
    """«recta r … A y B», «r, definida por A y B», «la recta que une A con B», «la recta AB»."""
    def anadir(nombre: str | None, a: str, b: str):
        if a not in e.puntos or b not in e.puntos or a == b:
            return
        for n in e.rectas:
            if set(e.datos[n].get("puntos", [])) == {a, b}:
                return
        nombre = nombre or ("r" if "r" not in e.datos else e.libre("s"))
        if nombre in e.datos:
            return
        e.datos[nombre] = {"tipo": "recta", "puntos": [a, b]}
        e.rectas.append(nombre)

    par = r"([A-Z][0-9]?)\b (?:y|con|a|hasta)(?: por| el punto| a)? ([A-Z][0-9]?)\b"
    # hasta el par de puntos no puede haber otro nombre de elemento ni otra frase
    entre = r"(?:(?!\b[A-Z][0-9]?\b|\brectas?\b|\bplanos?\b)[^.:]){0,60}?"
    define = r"(?:definid|determinad|dad|formad|que|con|contien|pasa|une)"
    for m in re.finditer(rf"\brectas? ([a-z][0-9]?)\b,?(?= {define}| contiene| pasa){entre} {par}", e.t):
        anadir(m.group(1), m.group(2), m.group(3))
    for m in re.finditer(rf"(?<![A-Za-z])([b-df-nq-xz][0-9]?),? (?=definid|determinad|dad|que pasa){entre} {par}", e.t):
        anadir(m.group(1), m.group(2), m.group(3))
    for m in re.finditer(rf"\brecta (?=que |definid|determinad|dad){entre} {par}", e.t):
        anadir(None, m.group(1), m.group(2))
    for m in re.finditer(r"\b(?:rectas?|segmentos?)(?: [A-Z]{2},?)?(?: y)? ([A-Z])([A-Z])\b", e.t):
        anadir(None, m.group(1), m.group(2))
    m = re.search(r"\b(?:rectas|segmentos) ([A-Z])([A-Z]) y ([A-Z])([A-Z])\b", e.t)
    if m:
        anadir(None, m.group(1), m.group(2))


def _libres(e: _Enunciado) -> list[str]:
    """Puntos que no están ahí para definir una recta o un plano."""
    ocupados = {x for n in e.rectas + e.planos for x in e.datos.get(n, {}).get("puntos", []) if isinstance(x, str)}
    return [p for p in e.puntos if p not in ocupados]


def _nombre_de_plano_nuevo(e: _Enunciado, defecto: str) -> str:
    for m in re.finditer(r"\bplano ([A-Zα-ω][0-9]?)\b", e.t):
        if m.group(1) not in e.datos:
            return m.group(1)
    return e.libre(defecto)


def _plano_por_tres_puntos(e: _Enunciado) -> None:
    libres = _libres(e)
    if e.planos or len(libres) != 3 or not re.search(r"\bplano\b(?! horizontal| vertical| de proyeccion)", e.t, I):
        return
    n = _nombre_de_plano_nuevo(e, "P")
    e.paso(n, "plano_por_tres_puntos", libres, f"Plano {n} por {', '.join(libres[:2])} y {libres[2]}")
    e.planos.append(n)
    e.datos[n] = {"tipo": "plano", "puntos": libres}
    e.creados = [n]


def _punto_de_un_plano(e: _Enunciado) -> bool:
    """«la cota del punto A del plano P de abscisa 20 y alejamiento 30»."""
    m = re.search(r"\bpunto ([A-Z])\b", e.t)
    if not m or m.group(1) in e.datos or len(e.planos) != 1:
        return False
    v = {c: re.search(rf"\b{c}(?: es)?(?: de)? ({NUM})", e.t, I) for c in ("abscisa", "alejamiento", "cota")}
    dado = [c for c in ("alejamiento", "cota") if v[c]]
    if not v["abscisa"] or len(dado) != 1:
        return False
    x, y = (float(v[c].group(1).replace(",", ".")) for c in ("abscisa", dado[0]))
    recta = "horizontal" if dado[0] == "cota" else "frontal"
    e.paso(m.group(1), "punto_de_plano", [e.planos[0], x, y],
           f"Punto de {e.planos[0]} de abscisa {x:g} y {dado[0]} {y:g}: con la {recta} del plano que pasa por él",
           opciones={"dado": dado[0]})
    return True


# ---------------------------------------------------------------- lo que se pide
def _construir_por_punto(e: _Enunciado, libres: list[str]) -> set[str]:
    """Perpendiculares y paralelas por un punto. Devuelve lo que ha resuelto."""
    hecho: set[str] = set()
    if len(libres) != 1:
        return hecho
    a = libres[0]
    if e.hay(r"perpendicular"):
        if e.planos and not e.rectas:
            p = e.planos[0]
            r = e.paso("p", "recta_perpendicular_a_plano_por_punto", [a, p],
                       f"Perpendicular a {p} por {a}: sus proyecciones son perpendiculares a las trazas homónimas")
            e.paso("I", "interseccion_recta_plano", [r, p], f"Pie de la perpendicular en {p}, con el plano proyectante de {r}")
            hecho |= {"perpendicular", "interseccion"}
        elif e.rectas and not e.planos and re.search(r"\bplano\b(?! horizontal| vertical| de proyeccion)", e.t, I):
            q = _nombre_de_plano_nuevo(e, "Q")
            e.paso(q, "plano_perpendicular_a_recta_por_punto", [a, e.rectas[0]],
                   f"Plano {q} por {a} perpendicular a {e.rectas[0]}: trazas perpendiculares a las proyecciones de la recta")
            e.planos.append(q)
            e.creados = [q]
            hecho |= {"perpendicular"}
        elif e.rectas and not e.planos:
            e.paso("p", "recta_perpendicular_a_recta_por_punto", [a, e.rectas[0]],
                   f"Recta por {a} que corta perpendicularmente a {e.rectas[0]}")
            hecho |= {"perpendicular"}
    elif e.hay(r"paralel"):
        if e.planos and not e.rectas and re.search(r"\bplano\b", e.t):
            p = e.planos[0]
            q = _nombre_de_plano_nuevo(e, "Q")
            e.paso(q, "plano_paralelo_por_punto", [a, p], f"Plano {q} por {a} paralelo a {p}: trazas paralelas a las de {p}")
            e.planos.append(q)
            e.creados = [q]
            hecho |= {"paralelo"}
        elif e.rectas and not e.planos:
            m = re.search(r"\brecta ([a-z])\b(?=[^.]*paralela)", e.t)
            n = m.group(1) if m and m.group(1) not in e.datos else "s"
            e.paso(n, "recta_paralela_por_punto", [a, e.rectas[0]], f"Recta por {a} paralela a {e.rectas[0]}")
            hecho |= {"paralelo"}
    return hecho


def _distancia(e: _Enunciado, libres: list[str]) -> bool:
    r, p = e.rectas, e.planos
    if len(libres) == 1 and len(p) == 1 and not r:
        e.paso("d", "distancia_punto_plano", [libres[0], p[0]],
               f"Distancia de {libres[0]} a {p[0]}: perpendicular por {libres[0]}, su pie y la verdadera magnitud")
    elif len(libres) == 1 and len(r) == 1 and not p:
        e.paso("d", "distancia_punto_recta", [libres[0], r[0]],
               f"Distancia de {libres[0]} a {r[0]}: plano perpendicular a {r[0]} por {libres[0]} y su corte con la recta")
    elif not libres and len(r) == 2 and not p:
        e.paso("d", "distancia_rectas", r, f"Mínima distancia entre {r[0]} y {r[1]}: su perpendicular común")
    elif len(p) == 2 and not r and len(libres) <= 1:
        e.paso("d", "distancia_planos_paralelos", p, f"Distancia entre los planos paralelos {p[0]} y {p[1]}")
    elif not libres and len(r) == 1 and len(p) == 1:
        e.paso("d", "distancia_recta_plano", [r[0], p[0]], f"Distancia entre {r[0]} y {p[0]}")
    elif len(libres) == 1 and not r and not p and e.hay(r"linea de tierra|\bLT\b"):
        e.paso("d", "distancia_punto_recta", [libres[0], "LT"], f"Distancia de {libres[0]} a la LT")
    elif len(libres) == 1 and not r and not p and e.hay(rf"{PH}|{PV}|planos de proyeccion"):
        for ref, pat in (("PH", PH), ("PV", PV)):
            if e.hay(r"planos de proyeccion|horizontal y (?:al |el )?(?:plano )?vertical") or e.hay(pat):
                e.paso(f"d{ref}", "distancia_punto_plano", [libres[0], ref], f"Distancia de {libres[0]} al {ref}")
    else:
        return False
    return True


def _segmento(e: _Enunciado) -> bool:
    """Distancia entre dos puntos o longitud de un segmento."""
    if len(e.puntos) != 2 or e.planos:
        return False
    a, b = e.puntos
    e.paso(f"vm{a}{b}", "verdadera_magnitud", [b, a], f"Verdadera magnitud de {a}{b} por giro de eje vertical por {a}",
           opciones={"metodo": "giro_vertical"})
    return True


def _angulo(e: _Enunciado, libres: list[str]) -> bool:
    r, p = e.rectas, e.planos
    m = re.search(r"\bforma (?:el plano |la recta )?([A-Za-z])\b(?= con)", e.t)
    if m and m.group(1) in r + p and (libres or len(r) + len(p) > 1) and e.hay(rf"{PH}|{PV}|planos de proyeccion"):
        r, p, libres = [x for x in r if x == m.group(1)], [x for x in p if x == m.group(1)], []
    if libres:
        return False
    los_dos = e.hay(r"planos de proyeccion|horizontal y (?:con )?(?:el )?(?:plano )?vertical")
    refs = [n for n, pat in (("PH", PH), ("PV", PV)) if los_dos or e.hay(pat)]
    if refs and len(r) + len(p) == 1:
        x = (r + p)[0]
        for ref in refs:
            e.paso(f"ang{ref}", "angulo_recta_plano" if r else "angulo_planos", [x, ref], f"Ángulo de {x} con el {ref}")
    elif refs:
        return False
    elif len(r) == 1 and len(p) == 1:
        e.paso("ang", "angulo_recta_plano", [r[0], p[0]],
               f"Ángulo de {r[0]} con {p[0]}: complementario del que forma {r[0]} con la perpendicular a {p[0]}")
    elif len(p) == 2 and not r:
        e.paso("ang", "angulo_planos", p, f"Ángulo entre {p[0]} y {p[1]}: el de sus perpendiculares por un punto")
    elif len(r) == 2 and not p:
        e.paso("ang", "angulo_rectas", r, f"Ángulo entre {r[0]} y {r[1]}")
    else:
        return False
    return True


def _interseccion(e: _Enunciado, libres: list[str]) -> bool:
    if libres:
        return False
    r, p = e.rectas, e.planos
    if len(p) == 2 and not r:
        m = re.search(r"\brecta ([a-z])\b", e.t)
        e.paso(m.group(1) if m else "i", "interseccion_planos", p,
               f"Recta intersección de {p[0]} y {p[1]}: une los cortes de sus trazas homónimas")
    elif len(r) == 1 and len(p) == 1:
        m = re.search(r"\bpunto ([A-Z])\b", e.t)
        e.paso(m.group(1) if m and m.group(1) not in e.datos else "I", "interseccion_recta_plano", [r[0], p[0]],
               f"Corte de {r[0]} con {p[0]}: plano proyectante por {r[0]}, su intersección con {p[0]} y el punto común")
    else:
        return False
    return True


def _triangulo(e: _Enunciado) -> bool:
    if len(e.puntos) != 3 or e.planos:
        return False
    pol = next((n for n, s in e.datos.items() if s.get("tipo") == "poligono"), None)
    if pol is None:
        pol = "".join(e.puntos)
        e.datos[pol] = {"tipo": "poligono", "vertices": list(e.puntos)}
    p = e.paso("P", "plano_del_poligono", [pol], f"Plano que contiene a {pol}: por las trazas de dos de sus lados")
    ab = e.paso(f"ab{p}", "abatir_plano", [p, "PH"], f"Abatimiento de {p} sobre el PH alrededor de su traza horizontal", ver=False)
    e.paso("VM", "abatir_poligono", [pol, ab], f"Verdadera magnitud de {pol}")
    return True


# ---------------------------------------------------------------- sólidos
def _solido(e: _Enunciado) -> bool:
    tipo = next(((op, n) for pat, op, n in SOLIDOS if e.hay(pat)), None)
    if tipo is None or sum(e.hay(pat) for pat, _, _ in SOLIDOS) != 1:
        return False
    op, nombre = tipo
    if nombre == "esfera":
        ok, secante = _esfera(e)
    else:
        ok, secante = _apoyado(e, op, nombre)
    if not ok:
        return False
    solido = e.pasos[-1]["id"]
    if e.hay(r"seccion|\bcort[ae]"):
        if secante is None:
            return False
        s = e.paso("S", "seccion_plana", [solido, secante], f"Sección de {nombre} por {secante}: corte de cada arista o generatriz")
        if e.hay(r"verdadera magnitud|\bVM\b|forma real|tamano real"):
            ab = e.paso(f"ab{secante}", "abatir_plano", [secante, "PH"], f"Abatimiento de {secante} sobre el PH", ver=False)
            e.paso("VM", "abatir_poligono", [s, ab], "Verdadera magnitud de la sección")
    return True


def _esfera(e: _Enunciado) -> tuple[bool, str | None]:
    o = next((p for p in e.puntos if re.search(rf"centro (?:en |es )?(?:el punto )?{p}\b", e.t, I)),
             e.puntos[0] if len(e.puntos) == 1 else None)
    if o is None:
        return False, None
    if e.hay("tangente") and e.planos:
        p = next((p for p in e.planos if re.search(rf"tangente (?:al plano |a )?{p}\b", e.t, I)), e.planos[0])
        e.paso("esfera", "esfera_tangente_a_plano", [o, p], f"Esfera de centro {o} tangente a {p}: el radio es la distancia de {o} a {p}")
        return True, next((q for q in e.planos if q != p), None)
    r = _radio(e)
    if r is not None:
        e.paso("esfera", "esfera", [o, r], f"Esfera de centro {o} y radio {r:g} mm")
    else:
        otros = [p for p in e.puntos if p != o]
        if len(otros) != 1 or not e.hay(r"pas[ae] por|contien|radio"):
            return False, None
        e.paso("esfera", "esfera_por_punto", [o, otros[0]], f"Esfera de centro {o} que pasa por {otros[0]}")
    return True, e.planos[0] if len(e.planos) == 1 else None


def _radio(e: _Enunciado) -> float | None:
    r = e.numero(rf"radio(?: es)?(?: de)? ({NUM})", rf"({NUM}) ?mm de radio")
    if r is None:
        d = e.numero(rf"diametro(?: es)?(?: de)? ({NUM})", rf"({NUM}) ?mm de diametro")
        r = d / 2 if d else None
    return r


def _cota(e: _Enunciado, p: str):
    c = e.datos.get(p, {}).get("coords")
    return None if c is None else c


def _plano_de_apoyo(e: _Enunciado, a: str, b: str | None) -> str | None:
    """Dónde está la base: el PH o el PV, un plano paralelo a ellos o un plano con nombre."""
    ca, cb = _cota(e, a), _cota(e, b) if b else _cota(e, a)
    if ca is None or cb is None:
        return None
    m = re.search(r"(?:contenid|apoyad|situad|bas|lad|esta)\w*[^.;]{0,40}?\b(?:en|sobre) (?:el )?plano (?:horizontal |frontal |"
                  r"vertical |de canto )?([A-Zα-ω])\b", e.t, I)
    if m and m.group(1) in e.planos:
        return m.group(1)
    if e.hay(PV) and not e.hay(PH):
        return "PV" if ca[1] == cb[1] == 0 else None
    if ca[2] == cb[2] == 0:
        if not e.hay(PH):
            e.explicacion.append(f"{a}{b or ''} está en el PH (cota 0): se toma la base en el PH.")
        return "PH"
    if ca[2] == cb[2] and e.hay(r"plano horizontal") and not e.hay(r"plano horizontal de proyeccion|\bPH\b"):
        return e.paso("H", "plano_paralelo_por_punto", [a, "PH"], f"Plano horizontal por {a}", ver=False)
    return None


def _apoyado(e: _Enunciado, op: str, nombre: str) -> tuple[bool, str | None]:
    redondo = nombre in ("cono", "cilindro")
    if len(e.puntos) not in ((1,) if redondo else (2,)):
        return False, None
    a, b = e.puntos[0], (None if redondo else e.puntos[1])
    base = _plano_de_apoyo(e, a, b)
    if base is None:
        e.explicacion.append("No queda claro en qué plano está la base.")
        return False, None
    secantes = [p for p in e.planos if p != base]
    secante = secantes[0] if len(secantes) == 1 else None
    h = None
    if nombre in ("prisma", "piramide", "cono", "cilindro"):
        h = e.numero(rf"altura(?: es)?(?: de)? ({NUM})", rf"({NUM}) ?mm de alt(?:ura|o)")
        if h is None:
            e.explicacion.append(f"Falta la altura del {nombre}.")
            return False, None
    if redondo:
        r = _radio(e)
        if r is None:
            return False, None
        e.paso(nombre, op, [a, base, r, h], f"{nombre.capitalize()} de revolución con la base en {base}, de centro {a}, radio {r:g} mm "
               f"y altura {h:g} mm")
        return True, secante
    n = {"cubo": 4, "tetraedro": 3, "octaedro": 3}.get(nombre) or next((k for pat, k in LADOS if e.hay(pat)), None)
    if n is None:
        e.explicacion.append("No se dice qué polígono es la base.")
        return False, None
    letras = next((m for m in re.findall(r"\b[A-Z]{3,}\b", e.t) if len(m) == n and {a, b} <= set(m)), None)
    modo = "lado"
    if re.search(rf"diagonal {a}{b}|diagonal {b}{a}", e.t):
        modo = "diagonal"
    elif e.hay(r"centro (?:de la base )?(?:en )?(?:el punto )?[A-Z]\b"):
        modo = "centro"
    elif letras and (letras.index(b) - letras.index(a)) % n not in (1, n - 1):
        return False, None
    if modo == "lado":
        resto = list(letras[2:]) if letras and letras[:2] == a + b else None
        pol = e.paso(letras or "base", "poligono_regular", [a, b, base, n],
                     f"Base: polígono regular de {n} lados sobre {a}{b}, en {base}", ver=False,
                     opciones={"lado": "primer_diedro", **({"nombres": resto} if resto else {})})
        e.explicacion.append("Si caben dos posiciones de la base en el primer diedro, se dibuja una de ellas.")
    elif modo == "diagonal":
        pol = e.paso("base", "poligono_regular_por_diagonal", [a, b, base, n],
                     f"Base: polígono regular de {n} lados de diagonal {a}{b}, en {base}", ver=False)
    else:
        m = re.search(r"centro (?:de la base )?(?:en )?(?:el punto )?([A-Z])\b", e.t, I)
        o = m.group(1)
        v = b if o == a else a
        if o not in (a, b) or not e.hay(r"vertice"):
            return False, None
        pol = e.paso("base", "poligono_regular_por_centro", [o, v, base, n],
                     f"Base: polígono regular de {n} lados de centro {o} y vértice {v}, en {base}", ver=False)
    e.paso(nombre, op, [pol, h] if h else [pol], f"{nombre.capitalize()} sobre la base" + (f", de altura {h:g} mm" if h else ""),
           opciones={"sentido": "primer_diedro", **({"nombres": ["V"]} if nombre == "piramide" else {})})
    return True, secante


# ---------------------------------------------------------------- todo junto
def interpretar(ejercicio: dict):
    from .reglas import Propuesta, normalizar

    texto = normalizar(ejercicio.get("enunciado", ""))
    datos, avisos = datos_del_enunciado(texto)
    e = _Enunciado(texto, {**datos, **(ejercicio.get("datos") or {})})
    e.creados = []
    faltan: list[str] = []

    def pedir(que: str, ok: bool):
        if not ok:
            faltan.append(que)

    if any(e.hay(pat) for pat, _, _ in SOLIDOS):
        pedir("el sólido, con los datos que da el enunciado", _solido(e))
    elif _punto_de_un_plano(e):
        pass
    else:
        _leer_rectas(e)
        if e.hay(r"triangulo") and e.hay(r"verdadera magnitud|\bVM\b|forma real|tamano real|abat|\barea\b"):
            pedir("la verdadera magnitud del triángulo", _triangulo(e))
        else:
            _plano_por_tres_puntos(e)
            libres = _libres(e)
            hecho = _construir_por_punto(e, libres)
            if e.hay(r"punto medio") and len(e.puntos) == 2:
                e.paso("M", "punto_medio", e.puntos, f"Punto medio de {''.join(e.puntos)}: el de cada proyección")
            distancia = e.hay(r"distancia|separacion|cuanto (?:dista|mide)|longitud|\bmide\b|"
                              r"(?:verdadera|real) magnitud|magnitud real")
            if distancia:
                pedir("la distancia", _segmento(e) or _distancia(e, libres))
            if e.hay(r"\bangulos?\b"):
                pedir("el ángulo", _angulo(e, libres))
            if e.hay(r"intersec|\bcort|comun|\bpie\b") and "interseccion" not in hecho and not (e.creados and not e.rectas):
                pedir("la intersección", _interseccion(e, libres))
            if e.hay(r"perpendicular") and "perpendicular" not in hecho and not distancia:
                faltan.append("la perpendicular")
            if e.hay(r"paralel") and "paralelo" not in hecho:
                faltan.append("el paralelismo")
            if e.creados:
                for p in e.creados:
                    e.paso(f"trazas_{p}", "trazas_plano", [p], f"Trazas del plano {p}")
            elif e.hay(r"\btrazas?\b"):
                pedir("las trazas", bool(e.rectas) and not distancia)
                for r in e.rectas:
                    e.paso(f"trazas_{r}", "trazas_recta", [r], f"Trazas de {r}: sus cortes con el PH (cota 0) y el PV (alejamiento 0)")
    if not e.pasos:
        return None

    sin = [f"No he sabido resolver {x}." for x in faltan]
    datos = {n: s for n, s in e.datos.items() if n not in {p["id"] for p in e.pasos}}
    datos = {n: s for n, s in datos.items() if n in e.usados or s.get("tipo") not in ("poligono", "recta")}
    expl = [f"Datos leídos del enunciado: {', '.join(datos)}."] + avisos + e.explicacion
    sin += revisar(texto, datos, e.pasos)
    return Propuesta(e.pasos, e.resultados, e.ocultar, expl, list(dict.fromkeys(sin)), datos=datos)
