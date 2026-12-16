"""Reglas enunciado → pasos.

Cada regla reconoce una petición típica del enunciado («la recta s
intersección de P y Q», «la sección y VM que origina el plano Q», «hexaedro
regular ABCDEFGH contenido en el primer diedro»...) y añade los pasos del
catálogo que la resuelven, con el método gráfico que se dibuja en la lámina.

Las reglas trabajan sobre el texto sin tildes ni comillas, conservando las
mayúsculas (en diédrico «p» y «P» pueden ser una recta y un plano distintos).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

TIPOS_SOLIDO = ("cono", "tronco_cono", "cilindro", "esfera")
LADOS_POLIGONO = {"triangulo equilatero": 3, "triangulo": 3, "cuadrado": 4, "pentagono": 5, "hexagono": 6,
                  "triangular": 3, "cuadrada": 4, "pentagonal": 5, "hexagonal": 6}
NOMBRE = r"([A-Za-zα-ω0-9]+)"  # nombres de puntos, rectas y planos (también griegos)


@dataclass
class Propuesta:
    pasos: list[dict] = field(default_factory=list)
    resultados: list[str] = field(default_factory=list)
    ocultar: list[str] = field(default_factory=list)
    explicacion: list[str] = field(default_factory=list)  # qué se ha reconocido y cómo se resuelve
    sin_reconocer: list[str] = field(default_factory=list)  # frases del enunciado que no se han traducido
    error: str | None = None  # si la cadena propuesta no se puede resolver
    datos: dict = field(default_factory=dict)  # datos leídos del texto del enunciado (coordenadas...)

    def aplicar(self, ejercicio: dict) -> dict:
        nuevo = dict(ejercicio)
        if self.datos:  # los del enunciado completan a los que ya hay (los de la foto mandan)
            nuevo["datos"] = {**self.datos, **(ejercicio.get("datos") or {})}
        nuevo["pasos"] = self.pasos
        nuevo["resultados"] = self.resultados
        dibujo = dict(nuevo.get("dibujo") or {})
        dibujo["ocultar"] = sorted(set(dibujo.get("ocultar", [])) | set(self.ocultar))
        nuevo["dibujo"] = dibujo
        return nuevo


# ---------------------------------------------------------------- texto
def normalizar(texto: str) -> str:
    """Sin tildes ni comillas; «A-B» → «AB». Conserva mayúsculas y letras griegas."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto)
                         if unicodedata.category(c) != "Mn" or c in "́" and False)
    t = re.sub(r"[“”\"«»'’‘]", "", sin_tildes)
    t = re.sub(r"\b([A-Z])-([A-Z])\b", r"\1\2", t)
    return re.sub(r"[ \t]+", " ", t)


def frases(texto: str) -> list[str]:
    """Apartados y frases: saltos de línea, «1)», «2.», «A)», «;»."""
    # el «;» separa apartados, pero también coordenadas como A(55; 30; 35): solo se parte fuera de paréntesis
    sin_coords = re.sub(r"\([^()]*\)", lambda m: m.group(0).replace(";", "\x00").replace(" ", "\x01"), texto)
    # «Dados P y A, hallar la distancia…»: lo que se pide va en otra frase que los datos
    verbos = (r"(?:se pide|halla|hallar|dibuja|dibujar|traza|trazar|determina|determinar|calcula|calcular|obten|"
              r"obtener|representa|representar|construye|construir|mediante)\b")
    trozos = re.split(r"\n|;|(?<=\.)\s+(?=[A-Z0-9])|(?<!\x01)\s(?=\d\)\s)|\s(?=[A-Z]\)\s)|:\s+"
                      rf"|,\s*(?=(?i:(?:y\s+)?{verbos}))|\s+y\s+(?=(?i:{verbos}))", sin_coords)
    trozos = [t.replace("\x00", ";").replace("\x01", " ") for t in trozos]
    return [t.strip() for t in trozos if t and t.strip()]


# ---------------------------------------------------------------- contexto
class Contexto:
    def __init__(self, ejercicio: dict):
        self.datos: dict[str, dict] = ejercicio.get("datos", {})
        self.tipos: dict[str, str] = {}  # nombre -> punto | recta | plano | poligono | solido | poliedro ...
        for n, spec in self.datos.items():
            t = spec.get("tipo")
            self.tipos[n] = "solido" if t in TIPOS_SOLIDO else t
        self.pasos: list[dict] = []
        self.resultados: list[str] = []
        self.ocultar: list[str] = []
        self.explicacion: list[str] = []
        self.texto = ""  # enunciado entero (normalizado, sin coordenadas), para reglas que miran más de una frase
        self.base: dict | None = None  # polígono base construido: {"id", "vertices"}
        self.solido: str | None = None  # id del sólido construido o dado
        self.hechos: list[str] = []  # patrones de las frases resueltas por reglas que miran el enunciado entero

    # nombres
    def nombre(self, texto: str, tipo: str | tuple | None = None) -> str | None:
        """Nombre de un elemento existente (exacto o sin distinguir mayúsculas si no hay ambigüedad)."""
        tipos = (tipo,) if isinstance(tipo, str) else tipo
        ok = lambda n: tipos is None or self.tipos.get(n) in tipos  # noqa: E731
        if texto in self.tipos and ok(texto):
            return texto
        candidatos = [n for n in self.tipos if n.lower() == texto.lower() and ok(n)]
        return candidatos[0] if len(candidatos) == 1 else None

    def nuevo_id(self, deseado: str) -> str:
        if deseado not in self.tipos:
            return deseado
        k = 2
        while f"{deseado}{k}" in self.tipos:
            k += 1
        return f"{deseado}{k}"

    def paso(self, id_: str, op: str, args: list, tipo: str, descripcion: str, resultado: bool = True,
             opciones: dict | None = None, ocultar: bool = False) -> str:
        id_ = self.nuevo_id(id_)
        p = {"id": id_, "op": op, "args": args, "descripcion": descripcion}
        if opciones:
            p["opciones"] = opciones
        self.pasos.append(p)
        self.tipos[id_] = tipo
        if resultado and id_ not in self.resultados:
            self.resultados.append(id_)
        if ocultar:
            self.ocultar.append(id_)
        return id_

    def ya(self, op: str, args: list) -> str | None:
        """Id de un paso ya añadido con la misma operación y argumentos."""
        return next((p["id"] for p in self.pasos if p["op"] == op and p["args"] == args), None)

    def recta_por(self, a: str, b: str) -> str | None:
        """Recta dada por los puntos a y b (dato), si existe."""
        for n, spec in self.datos.items():
            if spec.get("tipo") == "recta" and spec.get("puntos") in ([a, b], [b, a]):
                return n
        return None


# ---------------------------------------------------------------- reglas
I = re.IGNORECASE
from . import reglas_examen as rx  # noqa: E402


def _plano_paralelo_lt(ctx: Contexto, f: str):
    m = re.search(rf"plano {NOMBRE},? paralelo a la linea de tierra,? que contiene (?:al segmento |a la recta |a )?{NOMBRE}", f, I)
    if not m:
        return
    plano, cosa = m.group(1), m.group(2)
    if ctx.nombre(plano, "plano"):
        return  # ya es un dato
    recta = ctx.nombre(cosa, "recta")
    if recta is None and len(cosa) == 2:
        a, b = ctx.nombre(cosa[0], "punto"), ctx.nombre(cosa[1], "punto")
        if a and b:
            recta = ctx.recta_por(a, b) or ctx.paso(f"r{a}{b}", "recta_por_dos_puntos", [a, b], "recta",
                                                     f"Recta que contiene al segmento {a}{b}", resultado=False)
    if recta:
        ctx.paso(plano, "plano_paralelo_lt_por_recta", [recta], "plano",
                 f"Plano {plano} paralelo a la LT que contiene a {recta}")
        ctx.explicacion.append(f"{plano}: plano paralelo a la LT por {recta} (sus trazas son paralelas a la LT).")


def _recta_de_segmento(ctx: Contexto, cosa: str) -> str | None:
    """Recta dada (por nombre) o la del segmento XY entre dos puntos dados."""
    recta = ctx.nombre(cosa, "recta")
    if recta is None and len(cosa) == 2:
        a, b = ctx.nombre(cosa[0], "punto"), ctx.nombre(cosa[1], "punto")
        if a and b:
            recta = ctx.recta_por(a, b) or ctx.ya("recta_por_dos_puntos", [a, b]) or ctx.paso(
                f"r{a}{b}", "recta_por_dos_puntos", [a, b], "recta", f"Recta del segmento {a}{b}", resultado=False)
    return recta


def _plano_maxima_pendiente(ctx: Contexto, f: str):
    m = re.search(rf"plano {NOMBRE},? sabiendo que (?:el segmento |la recta )?{NOMBRE} (?:pertenece a|es|esta en) una "
                  r"(?:de sus )?rectas? de maxima (pendiente|inclinacion)", f, I)
    if not m or ctx.nombre(m.group(1), "plano"):
        return
    recta = _recta_de_segmento(ctx, m.group(2))
    if recta is None:
        return
    tipo = m.group(3).lower()
    op = "plano_por_recta_de_maxima_pendiente" if tipo == "pendiente" else "plano_por_recta_de_maxima_inclinacion"
    ctx.paso(m.group(1), op, [recta], "plano",
             f"Plano del que {recta} es recta de máxima {tipo}: trazas por las de {recta}, "
             + ("la horizontal perpendicular a la planta de la recta" if tipo == "pendiente"
                else "la vertical perpendicular al alzado de la recta"))
    ctx.explicacion.append(f"{m.group(1)}: plano con {recta} como recta de máxima {tipo}.")


def _plano_horizontal_frontal(ctx: Contexto, f: str):
    m = re.search(rf"plano (horizontal|frontal) {NOMBRE} que contiene a (?:la recta |el punto )?{NOMBRE}", f, I)
    if not m or ctx.nombre(m.group(2), "plano"):
        return
    clase, plano, cosa = m.group(1).lower(), m.group(2), m.group(3)
    ref = "PH" if clase == "horizontal" else "PV"
    recta, punto = ctx.nombre(cosa, "recta"), ctx.nombre(cosa, "punto")
    arg = f"{recta}.punto" if recta else punto
    if arg:
        ctx.paso(plano, "plano_paralelo_por_punto", [arg, ref], "plano",
                 f"Plano {clase} {plano} que contiene a {cosa}")
        ctx.explicacion.append(f"{plano}: plano {clase} por {cosa}.")


def _trazas(ctx: Contexto, f: str):
    for m in re.finditer(rf"trazas (?:\w+ y \w+ )?de la recta {NOMBRE}", f, I):
        r = ctx.nombre(m.group(1), "recta")
        if r and not ctx.ya("trazas_recta", [r]):
            ctx.paso(f"trazas_{r}", "trazas_recta", [r], "trazas", f"Trazas de la recta {r}")
            ctx.explicacion.append(f"Trazas de {r}: sus puntos de corte con el PH (cota 0) y el PV (alejamiento 0).")
    for m in re.finditer(rf"trazas (?:del plano|de) {NOMBRE}", f, I):
        p = ctx.nombre(m.group(1), "plano")
        # un plano dado por sus trazas ya las tiene; dado por puntos (o por sus cortes con los ejes) hay que hallarlas
        dado_por_trazas = p in ctx.datos and not ({"puntos", "normal"} & set(ctx.datos[p]))
        if p and not dado_por_trazas and not ctx.ya("trazas_plano", [p]):
            ctx.paso(f"trazas_{p}", "trazas_plano", [p], "trazas", f"Trazas del plano {p}")
            ctx.explicacion.append(f"Trazas de {p}: por las trazas de dos rectas del plano.")


def _base(ctx: Contexto, f: str, texto: str):
    if ctx.base:
        return
    primer = "primer_diedro" if re.search(r"primer diedro", texto, I) else "arriba"
    md = re.search(rf"(cuadrado|hexagono|octogono)(?: regular)? de diagonal {NOMBRE},? contenido en (?:el plano )?{NOMBRE}", f, I)
    if md:
        n = {"cuadrado": 4, "hexagono": 6, "octogono": 8}[md.group(1).lower()]
        diag, plano = md.group(2), ctx.nombre(md.group(3), "plano")
        a, b = (ctx.nombre(diag[0], "punto"), ctx.nombre(diag[1], "punto")) if len(diag) == 2 else (None, None)
        if a and b and plano:
            id_ = ctx.paso("base", "poligono_regular_por_diagonal", [a, b, plano, n], "poligono",
                           f"{md.group(1).capitalize()} regular de diagonal {a}{b} en {plano}: se abate {plano}, "
                           "se construye en verdadera magnitud con centro en el punto medio de la diagonal y se desabate",
                           opciones=None, ocultar=False)
            ctx.base = {"id": id_, "vertices": [a, b], "plano": plano}
            ctx.explicacion.append(f"Base: {md.group(1)} regular de diagonal {a}{b} en {plano}.")
        return
    # «cuadrado ABCD contenido en P», «el cuadrado ABCD de lado AB, contenido en el plano horizontal H»,
    # «hexaedro ABCDEFGH apoyado en P por la cara ABCD»
    m = re.search(rf"(triangulo equilatero|triangulo|cuadrado|pentagono|hexagono)(?: regular)? {NOMBRE}"
                  rf"(?: de lado [A-Z]{{2}})?,? (?:contenid[oa]|situad[oa]|apoyad[oa]) en (?:el plano )?"
                  rf"(?:horizontal |frontal |de canto |vertical )?{NOMBRE}", f, I)
    mc = re.search(rf"(?:hexaedro|cubo)(?: regular)?(?: [A-Z]{{8}})? apoyado en (?:el plano )?{NOMBRE} por (?:la|su) cara "
                   rf"([A-Z]{{4}})", f, I)
    if mc and not m:
        n, nombre, plano = 4, mc.group(2), ctx.nombre(mc.group(1), "plano")
        vertices = list(nombre)
    elif m:
        n, nombre, plano = LADOS_POLIGONO[m.group(1).lower()], m.group(2), ctx.nombre(m.group(3), "plano")
        vertices = list(nombre.upper()) if len(nombre) == n else []
        ml = re.search(r"de lado ([A-Z])([A-Z])\b", f)
        if not vertices and ml:
            vertices = [ml.group(1), ml.group(2)]
    else:
        m1 = re.search(r"base (triangular|cuadrada|pentagonal|hexagonal)", texto, I)
        m2 = re.search(rf"(?:arista basica|lado)[^.\n]*?\b([A-Z]{{2}})\b contenida en (?:el plano )?{NOMBRE}", texto, I)
        if not (m1 and m2):
            return
        n, plano, vertices = LADOS_POLIGONO[m1.group(1).lower()], ctx.nombre(m2.group(2), "plano"), list(m2.group(1).upper())
        nombre = "".join(vertices)
    if plano is None or len(vertices) < 2:
        return
    a, b = ctx.nombre(vertices[0], "punto"), ctx.nombre(vertices[1], "punto")
    if not (a and b):
        return
    opciones = {"lado": primer}
    if len(vertices) == n:
        opciones["nombres"] = vertices[2:]
    id_ = ctx.paso(nombre if len(nombre) == n else "base", "poligono_regular", [a, b, plano, n], "poligono",
                   f"Polígono regular de {n} lados en {plano} sobre el lado {a}{b}: se abate {plano} sobre el PH, "
                   "se construye en verdadera magnitud y se desabate por afinidad", resultado=False, opciones=opciones,
                   ocultar=True)
    ctx.base = {"id": id_, "vertices": [a, b] + opciones.get("nombres", []), "plano": plano}
    ctx.explicacion.append(f"Base: polígono regular de {n} lados sobre {a}{b} en {plano}"
                           + (" (en el primer diedro)." if primer == "primer_diedro" else "."))


def _solido(ctx: Contexto, f: str, texto: str):
    if ctx.solido or not ctx.base:
        return
    sentido = rx.sentido_del_solido(texto) or ("primer_diedro" if re.search(r"primer diedro", texto, I) else "arriba")
    base = ctx.base["id"]
    altura = re.search(r"altura (?:es )?(?:de )?(\d+(?:[.,]\d+)?) ?mm", texto, I) or \
        re.search(r"(\d+(?:[.,]\d+)?) ?mm de altura", texto, I)
    h = float(altura.group(1).replace(",", ".")) if altura else None
    for patron, op, tipo, necesita_h in (
            (r"hexaedro|cubo", "hexaedro_regular", "hexaedro", False),
            (r"tetraedro", "tetraedro_regular", "tetraedro", False),
            (r"octaedro", "octaedro_regular", "octaedro", False),
            (r"prisma", "prisma_recto", "prisma", True),
            (r"piramide", "piramide_recta", "piramide", True)):
        if not re.search(patron, texto, I):
            continue
        if necesita_h and h is None:
            ctx.explicacion.append(f"Falta la altura del {tipo} en el enunciado.")
            return
        opciones = {"sentido": sentido}
        # nombres de los vértices solo si van en mayúsculas («hexaedro regular ABCDEFGH»), no «regular»
        m = re.search(rf"(?i:{patron})(?: (?i:regular))? ([A-Z]{{4,}})\b", texto)
        conocidos = len(ctx.base["vertices"])
        if m and len(m.group(1)) > conocidos:
            opciones["nombres"] = list(m.group(1)[conocidos:])
        elif tipo == "piramide":
            opciones["nombres"] = ["V"]  # vértice de la pirámide
        args = [base, h] if necesita_h else [base]
        ctx.solido = ctx.paso("cubo" if tipo == "hexaedro" else tipo, op, args, "poliedro",
                              f"{tipo.capitalize()} sobre la base {base}"
                              + (f" con altura {h:g} mm (aristas perpendiculares al plano de la base)" if h else ""),
                              opciones=opciones)
        ctx.explicacion.append(f"Sólido: {tipo}" + (f" de altura {h:g} mm" if h else "") + ".")
        return


def _esfera(ctx: Contexto, texto: str):
    """«la esfera tangente al plano P y centro O», «esfera de centro O tangente a P»,
    «esfera de centro O y radio 30 mm»."""
    if ctx.solido:
        return
    m = re.search(rf"esfera tangente al plano {NOMBRE},? (?:y|con|de) centro (?:en )?(?:el punto )?{NOMBRE}", texto, I)
    plano, centro = (m.group(1), m.group(2)) if m else (None, None)
    if not m:
        m = re.search(rf"esfera (?:de|con) centro (?:en )?(?:el punto )?{NOMBRE},? (?:y )?tangente (?:al plano|a) {NOMBRE}",
                      texto, I)
        centro, plano = (m.group(1), m.group(2)) if m else (None, None)
    if m:
        o, pl = ctx.nombre(centro, "punto"), ctx.nombre(plano, "plano")
        if o and pl:
            ctx.solido = ctx.paso("esfera", "esfera_tangente_a_plano", [o, pl], "solido",
                                  f"Esfera de centro {o} tangente a {pl}: el radio es la distancia de {o} a {pl} "
                                  "(perpendicular por el centro y su pie, el punto de tangencia T)")
            ctx.explicacion.append(f"Esfera de centro {o} tangente a {pl} (radio = distancia de {o} a {pl}).")
        return
    m = re.search(rf"esfera (?:de|con) centro (?:en )?(?:el punto )?{NOMBRE},? (?:y|de) radio (?:de )?(\d+(?:[.,]\d+)?)",
                  texto, I)
    if m and ctx.nombre(m.group(1), "punto"):
        o, r = ctx.nombre(m.group(1), "punto"), float(m.group(2).replace(",", "."))
        ctx.solido = ctx.paso("esfera", "esfera", [o, r], "solido", f"Esfera de centro {o} y radio {r:g} mm")
        ctx.explicacion.append(f"Esfera de centro {o} y radio {r:g} mm.")


def _plano_secante(ctx: Contexto, f: str) -> str | None:
    """El plano de la sección: con nombre («el plano Q») o definido en la frase
    («el plano definido por la línea de tierra y el punto O»)."""
    examen = rx.plano_secante(ctx, f)
    if examen:
        return examen
    planos = [ctx.nombre(m.group(1), "plano") for m in
              re.finditer(rf"plano (?:vertical |horizontal |de canto |frontal |de perfil |secante )?{NOMBRE}", f, I)]
    planos = [p for p in planos if p and (not ctx.base or p != ctx.base["plano"])]
    if planos:
        return planos[0]
    m = re.search(rf"plano (?:definido|determinado|que pasa) por la (?:linea de tierra|LT) y (?:por )?el punto {NOMBRE}", f, I) \
        or re.search(rf"plano (?:definido|determinado|que pasa) por el punto {NOMBRE} y (?:por )?la (?:linea de tierra|LT)", f, I)
    if m and ctx.nombre(m.group(1), "punto"):
        a = ctx.nombre(m.group(1), "punto")
        return ctx.ya("plano_por_recta_y_punto", ["LT", a]) or ctx.paso(
            "Q", "plano_por_recta_y_punto", ["LT", a], "plano",
            f"Plano que contiene a la LT y al punto {a}: sus dos trazas coinciden con la LT")
    return None


def _seccion(ctx: Contexto, f: str):
    if not re.search(r"seccion", f, I):
        return
    solido = ctx.solido or next((n for n, t in ctx.tipos.items() if t == "solido"), None)
    if solido is None:
        return
    plano = _plano_secante(ctx, f)
    if plano is None or ctx.ya("seccion_plana", [solido, plano]):
        return
    s = ctx.paso("S", "seccion_plana", [solido, plano], "seccion", f"Sección de {solido} por {plano}: "
                 "cada arista (o generatriz) con su plano proyectante cortado por el plano secante")
    ctx.explicacion.append(f"Sección de {solido} por {plano}.")
    # la verdadera magnitud puede pedirse en la misma frase o en otro apartado
    if re.search(r"\bVM\b|verdadera magnitud", f, I) or re.search(r"verdadera magnitud de la seccion", ctx.texto, I):
        spec = ctx.datos.get(plano, {})
        if "horizontal" in spec or "frontal" in spec:
            vista = "planta" if "horizontal" in spec else "alzado"
            ctx.explicacion.append(f"La sección está en un plano {'horizontal' if vista == 'planta' else 'frontal'}: "
                                   f"ya se ve en verdadera magnitud en el {vista}.")
            return
        ab = ctx.paso(f"ab{plano}", "abatir_plano", [plano, "PH"], "abatimiento",
                      f"Abatimiento de {plano} sobre el PH alrededor de su traza horizontal", resultado=False, ocultar=True)
        ctx.paso("VM", "abatir_poligono", [s, ab], "vm", "Verdadera magnitud de la sección")
        ctx.explicacion.append(f"Verdadera magnitud de la sección abatiendo {plano} sobre el PH.")


def _diagonal(ctx: Contexto, f: str):
    if ctx.base and re.search(r"verdadera magnitud de la diagonal", f, I) and len(ctx.base["vertices"]) >= 3:
        a, c = ctx.base["vertices"][0], ctx.base["vertices"][2]
        ctx.paso("diag", "distancia_punto_punto", [a, c], "distancia", f"Verdadera magnitud de la diagonal {a}{c}")
        ctx.explicacion.append(f"Diagonal de cara {a}{c} en verdadera magnitud.")


def _planos_dados(ctx: Contexto) -> list[str]:
    return [n for n, t in ctx.tipos.items() if t == "plano"]


def _interseccion_planos(ctx: Contexto, nombre: str | None, p: str, q: str):
    if p and q and p != q and not ctx.ya("interseccion_planos", [p, q]):
        ctx.paso(nombre or "i", "interseccion_planos", [p, q], "recta",
                 f"Recta intersección de {p} y {q}: une los puntos donde se cortan sus trazas homónimas")
        ctx.explicacion.append(f"Intersección de {p} y {q}.")


def _interseccion_recta_plano(ctx: Contexto, nombre: str | None, r: str, p: str):
    if r and p and not ctx.ya("interseccion_recta_plano", [r, p]):
        ctx.paso(nombre or "I", "interseccion_recta_plano", [r, p], "punto",
                 f"Punto de corte de {r} con {p}: plano proyectante por {r}, su intersección con {p} y el corte con {r}")
        ctx.explicacion.append(f"Intersección de {r} con {p} (método del plano proyectante).")


def _intersecciones(ctx: Contexto, f: str):
    if not re.search(r"interseccion|corta|cortan", f, I):
        return
    # recta intersección de dos planos
    m = re.search(rf"(?:recta {NOMBRE} )?(?:de )?interseccion (?:de|entre) (?:los planos |el plano )?{NOMBRE}"
                  rf" (?:y|con) (?:el plano )?{NOMBRE}", f, I)
    if m and ctx.nombre(m.group(2), "plano") and ctx.nombre(m.group(3), "plano"):
        _interseccion_planos(ctx, m.group(1), ctx.nombre(m.group(2), "plano"), ctx.nombre(m.group(3), "plano"))
        return
    m = re.search(rf"(?:recta {NOMBRE} )?(?:de )?interseccion (?:de|entre) (?:ambos planos|los dos planos)", f, I)
    if m and len(_planos_dados(ctx)) >= 2:
        p, q = _planos_dados(ctx)[:2]
        _interseccion_planos(ctx, m.group(1), p, q)
        return
    # punto intersección de una recta con un plano
    m = re.search(rf"(?:punto {NOMBRE} )?(?:de )?interseccion (?:de|entre) (?:la recta )?{NOMBRE} (?:con|y) "
                  rf"(?:el plano )?{NOMBRE}", f, I) or \
        re.search(rf"punto {NOMBRE} en (?:el )?que (?:la recta )?{NOMBRE} corta (?:al plano |a )?{NOMBRE}", f, I)
    if m:
        r = ctx.nombre(m.group(2), "recta") or _recta_de_segmento(ctx, m.group(2))
        _interseccion_recta_plano(ctx, m.group(1), r, ctx.nombre(m.group(3), "plano"))


def _nombres_en(ctx: Contexto, f: str, tipo: str) -> list[str]:
    """Elementos de un tipo nombrados en la frase, en orden de aparición."""
    out = []
    for m in re.finditer(r"(?<![A-Za-zα-ω0-9])([A-Za-zα-ω][0-9]?)(?![A-Za-zα-ω0-9])", f):
        n = ctx.nombre(m.group(1), tipo)
        if n and n not in out and (m.group(1) == n or tipo != "punto"):
            out.append(n)
    return out


def _perpendicular_paralelo(ctx: Contexto, f: str):
    # recta perpendicular a un plano por un punto:
    # «recta r perpendicular a P por A», «trazar por A la recta perpendicular al plano P»,
    # «la perpendicular al plano P trazada desde el punto A»
    if re.search(r"perpendicular (?:al plano |a )", f, I) and not re.search(r"plano \w+ perpendicular", f, I):
        planos, puntos = _nombres_en(ctx, f, "plano"), _nombres_en(ctx, f, "punto")
        mr = re.search(rf"recta {NOMBRE} perpendicular", f)
        if planos and puntos and not ctx.ya("recta_perpendicular_a_plano_por_punto", [puntos[0], planos[0]]):
            p, a = planos[0], puntos[0]
            r = ctx.paso(mr.group(1) if mr and not ctx.nombre(mr.group(1)) else "p", "recta_perpendicular_a_plano_por_punto",
                         [a, p], "recta", f"Perpendicular a {p} por {a}: proyecciones perpendiculares a las trazas homónimas")
            ctx.explicacion.append(f"{r}: perpendicular a {p} por {a}.")
            # el pie (o el punto de intersección con el plano), si se pide en el enunciado
            mi = re.search(rf"(?:pie|punto de interseccion|interseccion)(?: {NOMBRE})?", ctx.texto, I)
            if mi:
                nombre = mi.group(1) if mi.group(1) and not ctx.nombre(mi.group(1)) and len(mi.group(1)) <= 2 else "I"
                ctx.paso(nombre, "interseccion_recta_plano", [r, p], "punto",
                         f"Pie de la perpendicular {r} en {p}: plano proyectante por {r} y su intersección con {p}")
                ctx.explicacion.append(f"Pie de la perpendicular en {p}.")
    # plano paralelo a otro por un punto:
    # «plano Q paralelo a P por A», «trazar por A el plano Q paralelo a P», «plano Q paralelo a P que pasa por A»
    m = re.search(rf"plano {NOMBRE},? paralelo (?:al plano |a )?{NOMBRE}", f, I)
    if m and not ctx.nombre(m.group(1), "plano"):
        p = ctx.nombre(m.group(2), "plano")
        puntos = _nombres_en(ctx, f, "punto")
        if p and puntos:
            a = puntos[0]
            ctx.paso(m.group(1), "plano_paralelo_por_punto", [a, p], "plano",
                     f"Plano paralelo a {p} por {a}: trazas paralelas a las de {p}")
            ctx.explicacion.append(f"{m.group(1)}: paralelo a {p} por {a}.")


def _vm_segmento(ctx: Contexto, f: str):
    """«verdadera magnitud del segmento AB», «distancia entre los puntos A y B»: giro de eje vertical."""
    m = re.search(r"(?:verdadera magnitud|longitud|magnitud real) del segmento ([A-Z])([A-Z])\b", f) or \
        re.search(r"distancia entre (?:los puntos )?([A-Z]) y ([A-Z])\b", f)
    if not m:
        return
    a, b = ctx.nombre(m.group(1), "punto"), ctx.nombre(m.group(2), "punto")
    if a and b and not ctx.ya("verdadera_magnitud", [b, a]):
        metodo = "giro_de_punta" if re.search(r"de punta", f, I) else "giro_vertical"
        ctx.paso(f"vm{a}{b}", "verdadera_magnitud", [b, a], "vm",
                 f"Verdadera magnitud de {a}{b} por giro (eje {'de punta' if metodo == 'giro_de_punta' else 'vertical'} por {a})",
                 opciones={"metodo": metodo})
        ctx.explicacion.append(f"Verdadera magnitud de {a}{b} por giro.")


def _distancias(ctx: Contexto, f: str):
    for m in re.finditer(rf"distancia (?:de|del punto) {NOMBRE} a(?:l plano| la recta)? {NOMBRE}", f, I):
        a = ctx.nombre(m.group(1), "punto")
        p, r = ctx.nombre(m.group(2), "plano"), ctx.nombre(m.group(2), "recta")
        if not a or ctx.ya("distancia_punto_plano", [a, p]) or ctx.ya("distancia_punto_recta", [a, r]):
            continue
        pie = re.search(rf"pie {NOMBRE}", f, I)
        opciones = {"pie": pie.group(1)} if pie and p else ({"pies": [pie.group(1)]} if pie else None)
        if p:
            d = ctx.paso("d", "distancia_punto_plano", [a, p], "distancia",
                         f"Distancia de {a} a {p}: perpendicular por {a} y su pie con el plano proyectante", opciones=opciones)
            ctx.explicacion.append(f"Distancia de {a} a {p} con el pie de la perpendicular.")
            if re.search(r"giro", f, I):
                ctx.paso("vm", "verdadera_magnitud", [a, f"{d}.pie"], "vm",
                         "Verdadera magnitud del segmento por giro de eje vertical")
                ctx.explicacion.append("Verdadera magnitud de la distancia por giro.")
        elif r:
            ctx.paso("d", "distancia_punto_recta", [a, r], "distancia", f"Distancia de {a} a {r}", opciones=opciones)
            ctx.explicacion.append(f"Distancia de {a} a {r}.")
    m = re.search(rf"distancia entre {NOMBRE} y {NOMBRE}", f, I)
    if m:
        x, y = m.group(1), m.group(2)
        p1, p2 = ctx.nombre(x, "plano"), ctx.nombre(y, "plano")
        r1, r2 = ctx.nombre(x, "recta"), ctx.nombre(y, "recta")
        if p1 and p2:
            ctx.paso(f"d{p1}{p2}", "distancia_planos_paralelos", [p1, p2], "distancia", f"Distancia entre {p1} y {p2}")
        elif r1 and r2:
            ctx.paso(f"d{r1}{r2}", "distancia_rectas", [r1, r2], "distancia", f"Distancia entre {r1} y {r2}")
        elif r1 and p2:
            ctx.paso(f"d{r1}{p2}", "distancia_recta_plano", [r1, p2], "distancia", f"Distancia entre {r1} y {p2}")
        else:
            return
        ctx.explicacion.append(f"Distancia entre {x} y {y}.")


def _angulos(ctx: Contexto, f: str):
    if not re.search(r"angulo", f, I):
        return
    if not re.search(r"planos? de proyeccion|plano (?:horizontal|vertical) de proyeccion|con el (?:PH|PV)\b", f, I):
        rectas, planos = _nombres_en(ctx, f, "recta"), _nombres_en(ctx, f, "plano")
        if rectas and planos and not ctx.ya("angulo_recta_plano", [rectas[0], planos[0]]):
            ctx.paso("ang", "angulo_recta_plano", [rectas[0], planos[0]], "angulo",
                     f"Ángulo de {rectas[0]} con {planos[0]}: complementario del que forma {rectas[0]} con la "
                     f"perpendicular a {planos[0]}")
            ctx.explicacion.append(f"Ángulo de {rectas[0]} con {planos[0]}.")
            return
        if len(planos) >= 2 and not ctx.ya("angulo_planos", planos[:2]):
            ctx.paso("ang", "angulo_planos", planos[:2], "angulo",
                     f"Ángulo entre {planos[0]} y {planos[1]}: el de sus perpendiculares por un punto")
            ctx.explicacion.append(f"Ángulo entre {planos[0]} y {planos[1]}.")
            return
        if len(rectas) >= 2 and not ctx.ya("angulo_rectas", rectas[:2]):
            ctx.paso("ang", "angulo_rectas", rectas[:2], "angulo", f"Ángulo entre {rectas[0]} y {rectas[1]}")
            ctx.explicacion.append(f"Ángulo entre {rectas[0]} y {rectas[1]}.")
            return
    m = re.search(rf"angulos? que forma {NOMBRE} con los planos de proyeccion", f, I)
    if m:
        refs = ["PH", "PV"]
    else:
        m = re.search(rf"angulo de {NOMBRE} con el plano (horizontal|vertical)", f, I)
        refs = (["PH"] if m.group(2).lower() == "horizontal" else ["PV"]) if m else []
    if not m:
        return
    x = m.group(1)
    p, r = ctx.nombre(x, "plano"), ctx.nombre(x, "recta")
    for ref in refs:
        if p:
            ctx.paso(f"ang{ref}", "angulo_planos", [p, ref], "angulo", f"Ángulo de {p} con el {ref}")
        elif r:
            ctx.paso(f"ang{ref}", "angulo_recta_plano", [r, ref], "angulo", f"Ángulo de {r} con el {ref}")
    ctx.explicacion.append(f"Ángulos de {x} con {' y '.join(refs)}.")


def _vm_poligono(ctx: Contexto, f: str, texto: str):
    if not re.search(r"verdadera magnitud", f, I) or re.search(r"seccion|diagonal|lado", f, I):
        return
    m = re.search(rf"(?:triangulo|cuadrilatero|poligono|pentagono|hexagono) {NOMBRE}", texto, I)
    if not m:
        return
    letras = list(m.group(1).upper())
    pol = next((n for n, s in ctx.datos.items() if s.get("tipo") == "poligono"
                and [str(v) for v in s.get("vertices", [])] == letras), None) or ctx.nombre(m.group(1), "poligono")
    if not pol or ctx.ya("plano_del_poligono", [pol]):
        return
    mp = re.search(rf"plano {NOMBRE} que lo contiene", texto, I)
    plano = ctx.paso(mp.group(1) if mp else "P", "plano_del_poligono", [pol], "plano",
                     f"Plano que contiene a {pol}: trazas por las trazas de dos de sus lados")
    ab = ctx.paso(f"ab{plano}", "abatir_plano", [plano, "PH"], "abatimiento",
                  f"Abatimiento de {plano} sobre el PH (charnela: su traza horizontal)", resultado=False, ocultar=True)
    ctx.paso(f"{pol}vm", "abatir_poligono", [pol, ab], "vm", f"Verdadera magnitud de {pol}")
    ctx.explicacion.append(f"Verdadera magnitud de {pol} abatiendo {plano} sobre el PH.")


def _vm_lado_giro(ctx: Contexto, f: str):
    m = re.search(r"verdadera magnitud del lado ([A-Z])([A-Z]) mediante un giro", f, I)
    if m:
        a, b = ctx.nombre(m.group(1).upper(), "punto"), ctx.nombre(m.group(2).upper(), "punto")
        if a and b:
            metodo = "giro_de_punta" if re.search(r"de punta", f, I) else "giro_vertical"
            ctx.paso(f"vm{a}{b}", "verdadera_magnitud", [b, a], "vm",
                     f"Verdadera magnitud de {a}{b} por giro", opciones={"metodo": metodo})
            ctx.explicacion.append(f"Verdadera magnitud de {a}{b} por giro.")


def _cambio_plano(ctx: Contexto, f: str, texto: str):
    m = re.search(rf"cambio de plano vertical.*?perpendicular a la traza horizontal de {NOMBRE}", texto, I | re.S)
    if m:
        plano = ctx.nombre(m.group(1), "plano")
    elif re.search(r"cambio de plano vertical.*?(?:proyectante|de canto)|(?:proyectante|de canto).*?cambio de plano "
                   r"vertical", texto, I | re.S):
        # «mediante un cambio de plano vertical, transformarlo en proyectante»: el plano del enunciado
        mp = re.search(rf"(?:transformar|convertir)(?:lo)? (?:el plano )?{NOMBRE}? ?en", texto, I)
        planos = _planos_dados(ctx)
        plano = (ctx.nombre(mp.group(1), "plano") if mp and mp.group(1) else None) or (planos[0] if len(planos) == 1
                                                                                        else None)
    else:
        return
    if any(p["op"] == "cambio_plano_vertical" for p in ctx.pasos):
        return
    if plano is None:
        return
    import numpy as np

    from ..motor import resolver

    datos = resolver({"datos": ctx.datos}).datos
    from ..geometria import primitivas as g

    traza = g.trazas_plano(datos[plano]).horizontal
    if traza is None:
        return
    u = np.array([float(c) for c in traza.direccion[:2]])
    u /= np.linalg.norm(u)
    w = np.array([-u[1], u[0]])
    refs = [np.array(p.como_float()[:2]) for p in datos[plano].referencias]
    # LT1 perpendicular a la traza, pasando por el punto de la traza más alejado de la LT
    base = max(refs, key=lambda p: p[1]) if refs else np.array(traza.punto.como_float()[:2])
    pts = [n for n, s in ctx.datos.items() if s.get("tipo") == "punto"]
    centro = np.mean([np.array(datos[n].como_float()[:2]) for n in pts], axis=0) if pts else base - 20 * u
    p1, p2 = base - 25 * w, base + 25 * w
    s1 = ctx.paso("S1", "cambio_plano_vertical", [[round(p1[0], 1), round(p1[1], 1)], [round(p2[0], 1), round(p2[1], 1)]],
                  "sistema", f"Nueva LT1 perpendicular a la traza horizontal de {plano}: {plano} queda proyectante",
                  resultado=False, opciones={"delante": [round(centro[0], 1), round(centro[1], 1)]})
    ctx.paso(f"{plano}1", "proyectar_en_cambio", [plano, s1], "proyeccion", f"Nueva traza vertical de {plano}")
    for mp in re.finditer(rf"nueva proyeccion de {NOMBRE}", texto, I):
        a = ctx.nombre(mp.group(1), "punto")
        if a:
            ctx.paso(f"{a}1", "proyectar_en_cambio", [a, s1], "proyeccion", f"Nueva proyección de {a}")
    ctx.explicacion.append(f"Cambio de plano vertical con LT1 perpendicular a la traza horizontal de {plano}.")


REGLAS_POR_FRASE = (_plano_paralelo_lt, _plano_horizontal_frontal, _trazas, _intersecciones, _perpendicular_paralelo,
                    _distancias, _angulos, _vm_lado_giro, _vm_segmento, _diagonal)


def proponer_por_reglas(ejercicio: dict) -> Propuesta:
    from . import reglas_graficas as gr
    from . import reglas_examen as rx  # noqa: F401  (también la usan las reglas de arriba)
    from .datos import datos_del_enunciado, sin_coordenadas

    texto = normalizar(ejercicio.get("enunciado", ""))
    del_texto, avisos_datos = datos_del_enunciado(texto)
    texto = sin_coordenadas(texto)  # las reglas leen «el plano P», no «el plano P(120, 60, 50)»
    del_texto = {n: d for n, d in del_texto.items() if n not in (ejercicio.get("datos") or {})}
    if del_texto:
        ejercicio = {**ejercicio, "datos": {**del_texto, **(ejercicio.get("datos") or {})}}
    ctx = Contexto(ejercicio)
    ctx.texto = texto
    partes = frases(texto)
    reconocidas = set()
    graficos = gr.hay(ctx)
    if graficos:
        gr.planos(ctx, texto)
    # primero lo que define elementos que otras frases usan (planos derivados, base, sólido)
    for f in partes:
        n0 = len(ctx.pasos)
        _plano_paralelo_lt(ctx, f)
        _plano_horizontal_frontal(ctx, f)
        _plano_maxima_pendiente(ctx, f)
        rx.plano_con_angulo(ctx, f)
        rx.plano_proyectante(ctx, f)
        if len(ctx.pasos) > n0:
            reconocidas.add(f)
    if graficos:
        gr.puntos(ctx, texto)
        gr.base(ctx, texto)
        gr.solido(ctx, texto)
    for f in partes:
        n0 = len(ctx.pasos)
        rx.base(ctx, f, texto)
        rx.base_por_centro(ctx, f, texto)
        _base(ctx, f, texto)
        if len(ctx.pasos) > n0:
            reconocidas.add(f)
    rx.solido(ctx, texto)
    _solido(ctx, "", texto)
    _esfera(ctx, texto)
    _cambio_plano(ctx, "", texto)
    gr.plano_a_distancia(ctx, texto)
    gr.plano_por_altura(ctx, texto)
    gr.finales(ctx, texto)
    for f in partes:
        n0 = len(ctx.pasos)
        for regla in REGLAS_POR_FRASE:
            regla(ctx, f)
        rx.centro_pedido(ctx, f)
        rx.traza_que_falta(ctx, f)
        _seccion(ctx, f)
        _vm_poligono(ctx, f, texto)
        rx.medidas(ctx, f)
        if len(ctx.pasos) > n0:
            reconocidas.add(f)
    # frases que piden algo y no se han traducido (las que solo dan datos no cuentan)
    pide = re.compile(r"\b(hallar|determinar|dibujar|trazar|calcular|indicar|obtener|se pide|la|el|las|los)\b", I)
    sin = [f for f in partes if f not in reconocidas and pide.search(f) and not re.match(r"(dad[oa]s?|sea)\b", f, I)
           and len(f) > 15]
    # frases resueltas por reglas que miran el enunciado entero
    hechos = list(ctx.hechos)
    if any(p["op"] == "cambio_plano_vertical" for p in ctx.pasos):
        hechos.append(r"cambio de plano|nueva traza|nueva proyeccion")
    for res in ctx.resultados:
        hechos.append(rf"trazas del plano {re.escape(res)}\b")
    if any(p["op"] == "abatir_poligono" for p in ctx.pasos):
        hechos.append(r"verdadera magnitud de la seccion")
    if any(p["op"] in ("esfera", "esfera_tangente_a_plano", "esfera_por_punto") for p in ctx.pasos):
        hechos.append(r"proyecciones de la esfera")
    if any(p["op"] == "esfera_tangente_a_plano" for p in ctx.pasos):
        hechos.append(r"punto de tangencia")
    if any(p["op"] == "trazas_plano" for p in ctx.pasos):
        hechos.append(r"traza (?:vertical|horizontal) de")
    if any(ctx.tipos.get(p["id"]) == "poliedro" and p.get("opciones", {}).get("sentido") in ("izquierda", "derecha")
           or p["op"] == "octaedro_por_diagonal" for p in ctx.pasos):
        hechos.append(r"elegir la solucion en la que el vertice|lo mas a la (?:izquierda|derecha)")
    if any(p["op"] == "plano_por_recta_con_angulo" for p in ctx.pasos):
        hechos.append(r"elegir la solucion en la que las trazas")
    if any(ctx.tipos.get(p["id"]) == "plano" for p in ctx.pasos):
        hechos.append(r"^(?:y )?(?:dibujar|hallar|determinar|obtener|representar) sus trazas\.?$")  # las del plano hallado
    hechos += [rf"tipo de plano (?:es )?{re.escape(n)}\b" for n, t in ctx.tipos.items() if t == "plano"]
    if hechos:
        sin = [f for f in sin if not re.search("|".join(hechos), f, I)]
    # el sólido y el polígono base solo cuentan como reconocidos si se han usado
    if ctx.solido or ctx.base:
        sin = [f for f in sin if not re.search(r"proyecciones de(?:l| la) (prisma|hexaedro|cubo|tetraedro|octaedro|piramide|cuadrado|triangulo|hexagono|pentagono)", f, I)]
    explicacion = ([f"Datos leídos del enunciado: {', '.join(del_texto)}."] if del_texto else []) + avisos_datos
    return Propuesta(ctx.pasos, ctx.resultados, ctx.ocultar, explicacion + ctx.explicacion, sin, datos=del_texto)
