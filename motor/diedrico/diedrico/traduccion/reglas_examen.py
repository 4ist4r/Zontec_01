"""Reglas para la redacción de los exámenes PEvAU (Andalucía), sacadas de los exámenes
reales de 2023-2025 (batería en examenes_pevau/). El texto llega normalizado (sin tildes)."""

from __future__ import annotations

import math
import re

I = re.IGNORECASE
PH_TXT = r"(?:el )?plano horizontal de proyeccion"
PV_TXT = r"(?:el )?plano vertical de proyeccion"
GRADOS = r"(\d+(?:[.,]\d+)?)\s*(?:º|°|grados)?"
LADOS = {"triangulo equilatero": 3, "triangulo": 3, "cuadrado": 4, "pentagono": 5, "hexagono": 6}


def _con_tildes(t: str) -> str:
    """El enunciado llega sin tildes; lo que se enseña al alumno las lleva."""
    for a, b in (("triangulo", "triángulo"), ("equilatero", "equilátero"), ("pentagono", "pentágono"),
                 ("hexagono", "hexágono")):
        t = t.replace(a, b)
    return t


def _ref_plano(txt: str) -> str | None:
    if re.fullmatch(PH_TXT, txt, I):
        return "PH"
    if re.fullmatch(PV_TXT, txt, I):
        return "PV"
    return None


def _orden_desde_lado(nombre: str, x: str, y: str) -> tuple[str, str, list[str]] | None:
    """Vértices para construir el polígono «nombre» sobre el lado XY: (primero, segundo, resto)
    recorriendo el nombre en su orden (ABCD con lado AD → D, A, B, C)."""
    n = len(nombre)
    if x not in nombre or y not in nombre:
        return None
    i, j = nombre.index(x), nombre.index(y)
    if (i + 1) % n == j:
        inicio = i
    elif (j + 1) % n == i:
        inicio = j
    else:
        return None  # no son consecutivos: es una diagonal
    orden = [nombre[(inicio + k) % n] for k in range(n)]
    return orden[0], orden[1], orden[2:]


def _lado_primer_diedro(texto: str) -> str:
    return "primer_diedro" if re.search(r"primer diedro", texto, I) else "arriba"


# ---------------------------------------------------------------- planos definidos por condiciones
def plano_con_angulo(ctx, f: str):
    """«las trazas del plano P sabiendo que forma 45º con el plano horizontal de proyección y contiene a los
    puntos A y B» → plano por la recta AB con ese ángulo. Si se pide que las trazas formen un ángulo
    agudo, se elige la solución que lo cumple."""
    m = re.search(rf"plano {{n}},? sabiendo que (?:dicho plano )?forma {GRADOS} con ({PH_TXT}|{PV_TXT})"
                  r" y contiene a (?:los puntos ([A-Z]) y ([A-Z])|la recta {n})".replace("{n}", r"([A-Z])"), f, I)
    if not m or ctx.nombre(m.group(1), "plano"):
        return
    from .reglas import _recta_de_segmento

    plano, angulo, ref = m.group(1), float(m.group(2).replace(",", ".")), _ref_plano(m.group(3))
    if m.group(4):
        recta = _recta_de_segmento(ctx, m.group(4) + m.group(5))
    else:
        recta = ctx.nombre(m.group(6), "recta")
    if recta is None:
        return
    solucion = _elegir_solucion(ctx, recta, ref, angulo)
    ctx.paso(plano, "plano_por_recta_con_angulo", [recta, ref, angulo], "plano",
             f"Plano {plano} que contiene a {recta} y forma {angulo:g}º con el {ref}: cono de revolución de eje "
             f"perpendicular al {ref} y generatrices a {angulo:g}º; el plano es tangente al cono",
             opciones={"solucion": solucion})
    ctx.explicacion.append(f"{plano}: plano por {recta} a {angulo:g}º del {ref} (solución {solucion}).")


def _elegir_solucion(ctx, recta: str, ref: str, angulo: float) -> int:
    """De las dos soluciones, la que deja las trazas formando un ángulo agudo en el dibujo
    (si el enunciado lo pide); si no, la 1."""
    if not re.search(r"angulo agudo", ctx.texto, I):
        return 1
    from ..geometria import primitivas as g
    from ..motor import resolver

    mejor, menor = 1, None
    for sol in (1, 2):
        try:
            res = resolver({"datos": ctx.datos, "pasos": ctx.pasos + [
                {"id": "_prueba", "op": "plano_por_recta_con_angulo", "args": [recta, ref, angulo],
                 "opciones": {"solucion": sol}}], "resultados": []})
            t = g.trazas_plano(res.entorno["_prueba"])
        except Exception:  # noqa: BLE001
            continue
        if t.horizontal is None or t.vertical is None:
            continue
        dh = [float(c) for c in t.horizontal.direccion]
        dv = [float(c) for c in t.vertical.direccion]
        # rayos dibujados: traza horizontal hacia delante (alejamiento > 0, abajo en el dibujo),
        # traza vertical hacia arriba (cota > 0)
        hx, hy = (dh[0], dh[1]) if dh[1] > 0 else (-dh[0], -dh[1])
        vx, vz = (dv[0], dv[2]) if dv[2] > 0 else (-dv[0], -dv[2])
        a = math.degrees(math.acos((hx * vx - hy * vz) / (math.hypot(hx, hy) * math.hypot(vx, vz))))
        if menor is None or a < menor:
            mejor, menor = sol, a
    return mejor


def plano_de_perfil(ctx, f: str) -> str | None:
    """«contenido en un plano de perfil» (que pasa por los puntos dados): plano perpendicular a la LT."""
    m = re.search(r"([A-Z]{3,6}) contenid[oa] en un plano de perfil", f)
    if not m:
        return None
    for letra in m.group(1):
        a = ctx.nombre(letra, "punto")
        if a:
            return ctx.ya("plano_perpendicular_a_recta_por_punto", [a, "LT"]) or ctx.paso(
                "Pf", "plano_perpendicular_a_recta_por_punto", [a, "LT"], "plano",
                f"Plano de perfil por {a} (perpendicular a la LT)", resultado=False)
    return None


# ---------------------------------------------------------------- polígono base
def base(ctx, f: str, texto: str):
    if ctx.base:
        return
    # «la diagonal AC de un cuadrado ABCD contenido en el plano horizontal de proyección»
    m = re.search(rf"diagonal ([A-Z])([A-Z]) de un (cuadrado|hexagono)(?: regular)? ([A-Z]{{4,6}}) contenido en ({PH_TXT}|"
                  rf"{PV_TXT}|(?:el plano )?[A-Z]\b)", f, I)
    if m:
        a, c = ctx.nombre(m.group(1), "punto"), ctx.nombre(m.group(2), "punto")
        plano = _ref_plano(m.group(5)) or ctx.nombre(m.group(5)[-1], "plano")
        nombre, n = m.group(4), LADOS[m.group(3).lower()]
        if a and c and plano and len(nombre) == n:
            resto = [x for x in nombre if x not in (a, c)]
            # el polígono por diagonal sale A, (siguiente), C, (siguiente): se nombra en el orden del nombre
            i = nombre.index(a)
            orden = [nombre[(i + k) % n] for k in range(n)]
            if orden[n // 2] != c:
                return
            id_ = ctx.paso(nombre, "poligono_regular_por_diagonal", [a, c, plano, n], "poligono",
                           f"{_con_tildes(m.group(3).lower()).capitalize()} {nombre} de diagonal {a}{c} en el {plano}: centro en el punto "
                           f"medio de {a}{c} y los otros vértices a la misma distancia, girados", resultado=False,
                           opciones={"nombres": orden[1:n // 2] + orden[n // 2 + 1:]}, ocultar=True)
            ctx.base = {"id": id_, "vertices": orden, "plano": plano}
            ctx.explicacion.append(f"Base: {_con_tildes(m.group(3).lower())} {nombre} de diagonal {a}{c} en el {plano}.")
            del resto
        return
    # «el cuadrado ABCD contenido en el plano horizontal de proyección», «la cara ABC está contenida en el PH»,
    # «triángulo equilátero ABC contenido en un plano de perfil», «triángulo equilátero ABC contenido en P»
    m = re.search(rf"(triangulo equilatero|cuadrado|pentagono|hexagono)(?: regular)? ([A-Z]{{3,6}}) contenid[oa] en "
                  rf"({PH_TXT}|{PV_TXT}|un plano de perfil|(?:el plano )?[A-Z]\b)", f, I)
    mc = re.search(rf"cara ([A-Z]{{3,4}}) (?:esta )?contenida en ({PH_TXT}|{PV_TXT}|(?:el plano )?[A-Z]\b)", f, I)
    if m:
        tipo, nombre, donde = m.group(1).lower(), m.group(2), m.group(3)
    elif mc:
        nombre, donde = mc.group(1), mc.group(2)
        tipo = "triangulo equilatero" if len(nombre) == 3 else "cuadrado"
    else:
        return
    n = LADOS[tipo]
    if len(nombre) != n:
        return
    if re.search("plano de perfil", donde, I):
        plano = plano_de_perfil(ctx, f)
    else:
        plano = _ref_plano(donde) or ctx.nombre(donde[-1], "plano")
    if plano is None:
        return
    dados = [x for x in nombre if ctx.nombre(x, "punto")]
    if len(dados) < 2:
        return
    # el lado: el que nombra el enunciado («segmento AD», «lado AB») o los dos primeros vértices dados
    ml = re.search(r"(?:segmento|lado) ([A-Z])([A-Z])\b", texto)
    x, y = (ml.group(1), ml.group(2)) if ml and ml.group(1) in dados and ml.group(2) in dados else dados[:2]
    orden = _orden_desde_lado(nombre, x, y)
    if orden is None:
        return
    a, b, resto = orden
    lado = _lado_primer_diedro(texto)
    id_ = ctx.paso(nombre, "poligono_regular", [a, b, plano, n], "poligono",
                   f"{_con_tildes(tipo).capitalize()} {nombre} sobre el lado {a}{b} en {plano}: se abate el plano, se construye en "
                   "verdadera magnitud y se desabate", resultado=False, opciones={"lado": lado, "nombres": resto},
                   ocultar=True)
    ctx.base = {"id": id_, "vertices": [a, b] + resto, "plano": plano}
    ctx.explicacion.append(f"Base: {_con_tildes(tipo)} {nombre} sobre {a}{b} en {plano}"
                           + (" (en el primer diedro)." if lado == "primer_diedro" else "."))


def base_por_centro(ctx, f: str, texto: str):
    """«hexágono regular ABCDEF contenido en P e inscrito en una circunferencia de centro O y radio 35 mm,
    con dos lados horizontales»: el primer vértice en la horizontal del plano por O (a la izquierda)."""
    if ctx.base:
        return
    m = re.search(r"(cuadrado|pentagono|hexagono)(?: regular)? ([A-Z]{4,6}) contenido en (?:el plano )?([A-Z])\b"
                  r",? e inscrito en una circunferencia de centro ([A-Z]) y radio (\d+(?:[.,]\d+)?)", f, I)
    if not m:
        return
    tipo, nombre = m.group(1).lower(), m.group(2)
    plano, o = ctx.nombre(m.group(3), "plano"), ctx.nombre(m.group(4), "punto")
    r = float(m.group(5).replace(",", "."))
    n = LADOS[tipo]
    if not (plano and o) or len(nombre) != n:
        return
    if not re.search(r"(?:dos (?:de sus )?lados|lados) (?:son |sean )?horizontales", texto, I) or n % 2:
        ctx.explicacion.append(f"{_con_tildes(tipo).capitalize()} de centro {o}: falta saber cómo se orienta.")
        return
    # con dos lados horizontales (n par), hay dos vértices en la horizontal del plano por el centro
    id_ = ctx.paso(nombre, "poligono_regular_por_centro_y_radio", [o, plano, n, r], "poligono",
                   f"{_con_tildes(tipo).capitalize()} {nombre} de centro {o} y radio {r:g} mm en {plano}, con dos lados "
                   f"horizontales: se abate {plano}, se dibuja en verdadera magnitud con un vértice en la horizontal "
                   "de O y se desabate", resultado=False, opciones={"nombres": list(nombre)}, ocultar=True)
    ctx.base = {"id": id_, "vertices": list(nombre), "plano": plano}
    ctx.explicacion.append(f"Base: {_con_tildes(tipo)} {nombre} de centro {o} y radio {r:g} mm en {plano}, dos lados horizontales.")


# ---------------------------------------------------------------- sólidos
def solido(ctx, texto: str):
    """Lo que la regla general no cubre: octaedro por una diagonal, pirámide con el vértice en un plano,
    esfera de centro O y radio OA."""
    if ctx.solido:
        return
    m = re.search(r"octaedro regular ([A-Z]{6}) sabiendo que el segmento ([A-Z])([A-Z]) es una de sus diagonales"
                  rf"(?: y que su vertice ([A-Z]) se situa en ({PV_TXT}|{PH_TXT}))?", texto, I)
    if m:
        e, f_ = ctx.nombre(m.group(2), "punto"), ctx.nombre(m.group(3), "punto")
        if e and f_:
            resto = [x for x in m.group(1) if x not in (e, f_)]
            en = _ref_plano(m.group(5)) if m.group(5) else "PV"
            lado = "derecha" if re.search(r"(?:lo )?mas a la derecha", texto, I) else "izquierda"
            ctx.solido = ctx.paso("octaedro", "octaedro_por_diagonal", [e, f_], "poliedro",
                                  f"Octaedro de diagonal {e}{f_}: el cuadrado central {''.join(resto)} está en el plano "
                                  f"perpendicular a {e}{f_} por su punto medio, con {resto[0]} en el {en}",
                                  opciones={"vertice_en": en, "lado": lado, "nombres": resto})
            ctx.explicacion.append(f"Octaedro de diagonal {e}{f_} con el vértice {resto[0]} en el {en}.")
        return
    if ctx.base and re.search(r"piramide", texto, I):
        mv = re.search(rf"vertice situado en ({PH_TXT}|{PV_TXT})", texto, I)
        if mv:
            ref = _ref_plano(mv.group(1))
            ctx.solido = ctx.paso("piramide", "piramide_vertice_en_plano", [ctx.base["id"], ref], "poliedro",
                                  f"Pirámide recta de base {ctx.base['id']} con el vértice en el {ref}: la perpendicular "
                                  f"a la base por su centro corta al {ref} en el vértice V",
                                  opciones={"nombres": ["V"]})
            ctx.explicacion.append(f"Pirámide con el vértice en el {ref}.")
            return
    m = re.search(r"esfera de centro ([A-Z]) y radio ([A-Z])([A-Z])\b", texto)
    if m and m.group(1) in (m.group(2), m.group(3)):
        o = ctx.nombre(m.group(1), "punto")
        a = ctx.nombre(m.group(3) if m.group(2) == m.group(1) else m.group(2), "punto")
        if o and a:
            ctx.solido = ctx.paso("esfera", "esfera_por_punto", [o, a], "solido",
                                  f"Esfera de centro {o} y radio {o}{a}")
            ctx.explicacion.append(f"Esfera de centro {o} que pasa por {a}.")


def sentido_del_solido(texto: str) -> str | None:
    if re.search(r"(?:mas cercano|mas proximo) al borde izquierdo|lo mas a la izquierda", texto, I):
        return "izquierda"
    if re.search(r"(?:mas cercano|mas proximo) al borde derecho|lo mas a la derecha", texto, I):
        return "derecha"
    return None


# ---------------------------------------------------------------- planos auxiliares de la frase
def plano_proyectante(ctx, f: str):
    m = re.search(r"plano proyectante (vertical|horizontal) ([A-Z]) que contiene a (?:la recta )?([A-Z])\b", f, I)
    if not m or ctx.nombre(m.group(2), "plano"):
        return
    r = ctx.nombre(m.group(3), "recta")
    if r:
        # proyectante vertical: perpendicular al PV (su traza vertical es la proyección vertical de r)
        ctx.paso(m.group(2), "plano_proyectante", [r], "plano",
                 f"Plano proyectante {m.group(1)} {m.group(2)} por {r}", opciones={"sobre": m.group(1).lower()})
        ctx.explicacion.append(f"{m.group(2)}: plano proyectante {m.group(1)} que contiene a {r}.")


def plano_secante(ctx, f: str) -> str | None:
    """«la sección que origina P en el poliedro», «el plano que contiene a su centro y a la línea de tierra»."""
    m = re.search(r"seccion que (?:origina|produce|determina) (?:el plano )?([A-Z])\b", f)
    if m and ctx.nombre(m.group(1), "plano"):
        return ctx.nombre(m.group(1), "plano")
    m = re.search(r"plano,? que contiene a (?:su|el) centro y a la linea de tierra|plano que contiene a la linea de "
                  r"tierra y (?:pasa por|a) (?:su|el) centro", f, I)
    if m and ctx.solido:
        centro = _centro_del_solido(ctx)
        if centro:
            return ctx.ya("plano_por_recta_y_punto", ["LT", centro]) or ctx.paso(
                "Q", "plano_por_recta_y_punto", ["LT", centro], "plano",
                f"Plano que contiene a la LT y al centro {centro}: sus trazas coinciden con la LT")
    return None


def _centro_del_solido(ctx) -> str | None:
    paso = next((p for p in ctx.pasos if p["id"] == ctx.solido), None)
    if paso and paso["op"] == "octaedro_por_diagonal":
        e, f = paso["args"]
        return ctx.ya("punto_medio", [e, f]) or ctx.paso("O", "punto_medio", [e, f], "punto",
                                                         f"Centro del octaedro: punto medio de {e}{f}")
    return None


def centro_pedido(ctx, f: str):
    if re.search(r"proyecciones del centro del poliedro", f, I) and ctx.solido:
        _centro_del_solido(ctx)


# ---------------------------------------------------------------- medidas que se piden
def medidas(ctx, f: str):
    if not re.search(r"verdadera magnitud", f, I) or not ctx.solido:
        return
    paso = next((p for p in ctx.pasos if p["id"] == ctx.solido), None)
    if paso is None:
        return
    nombres = (ctx.base["vertices"] if ctx.base else []) + paso.get("opciones", {}).get("nombres", [])
    if re.search(r"altura del (?:tetraedro|poliedro)|altura de la piramide", f, I) and ctx.base and len(nombres) > len(
            ctx.base["vertices"]):
        cima = paso.get("opciones", {}).get("nombres", ["V"])[-1]
        plano_base = ctx.base["plano"]
        ctx.paso("h", "distancia_punto_plano", [cima, plano_base], "distancia",
                 f"Altura: distancia de {cima} al plano de la base")
        ctx.explicacion.append("Altura en verdadera magnitud.")
    elif re.search(r"aristas? (?:laterales? )?(?:de la piramide|del octaedro|del tetraedro)?", f, I) and len(nombres) >= 2:
        if paso["op"] == "octaedro_por_diagonal":
            a, b = paso["opciones"]["nombres"][0], paso["args"][0]
        elif re.search(r"laterales", f, I):
            a, b = nombres[0], paso.get("opciones", {}).get("nombres", ["V"])[-1]
        else:
            a, b = nombres[0], nombres[1]
        ctx.paso("arista", "distancia_punto_punto", [a, b], "distancia", f"Verdadera magnitud de la arista {a}{b}")
        ctx.explicacion.append(f"Arista {a}{b} en verdadera magnitud.")


def traza_que_falta(ctx, f: str):
    """«Dibujar la traza vertical de P» de un plano dado por su traza horizontal y un punto."""
    m = re.search(r"(?:dibujar|hallar|determinar|obtener) la traza (vertical|horizontal) de (?:el plano )?([A-Z])\b", f, I)
    if not m:
        return
    p = ctx.nombre(m.group(2), "plano")
    if p and not ctx.ya("trazas_plano", [p]):
        ctx.paso(f"trazas_{p}", "trazas_plano", [p], "trazas",
                 f"Trazas de {p}: la {m.group(1)} por la traza de una recta del plano")
        ctx.explicacion.append(f"Traza {m.group(1)} de {p}.")
