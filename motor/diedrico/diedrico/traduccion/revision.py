"""Revisión final de una propuesta: ¿contesta a todo lo que pide el enunciado, con todos sus datos?

Es independiente de cómo se haya obtenido (reglas o intérprete). Compara lo que se nombra en el enunciado con las
operaciones de la propuesta; lo que no cuadre se le dice al alumno en vez de dar el ejercicio por resuelto."""

from __future__ import annotations

import re

from .datos import NUM, sin_coordenadas

I = re.IGNORECASE
# (qué se pide, cómo se nombra, operaciones que lo resuelven: alguna contiene uno de estos textos)
PEDIDOS = (
    ("el ángulo", r"\bangulos?\b(?! (?:agudo|obtuso|recto))", ("angulo",)),
    ("la distancia", r"\bdistancias?\b", ("distancia", "verdadera_magnitud")),
    ("la intersección", r"\bintersec\w*", ("interseccion", "seccion_plana", "perpendicular_comun")),
    ("la perpendicular", r"\bperpendicular(?:es)?\b", ("perpendicular", "distancia", "recta_con_angulo", "cambio_plano")),
    ("la paralela", r"\bparalel[oa]s?\b", ("paralel",)),
    ("la sección", r"\bseccion(?:es)?\b", ("seccion_plana",)),
    ("la verdadera magnitud", r"verdadera magnitud|\bVM\b", ("abatir_poligono", "verdadera_magnitud", "distancia", "angulo")),
    ("el punto medio", r"\bpunto medio\b", ("punto_medio", "por_diagonal")),
    ("el prisma", r"\bprisma\b", ("prisma",)),
    ("la pirámide", r"\bpiramide\b", ("piramide",)),
    ("el cubo", r"\b(?:cubo|hexaedro)\b", ("hexaedro",)),
    ("el tetraedro", r"\btetraedro\b", ("tetraedro",)),
    ("el octaedro", r"\boctaedro\b", ("octaedro",)),
    ("el cono", r"\bcono\b", ("cono",)),
    ("el cilindro", r"\bcilindro\b", ("cilindro",)),
    ("la esfera", r"\besfera\b", ("esfera",)),
)
# condiciones que ninguna parte del programa sabe tratar: cambian el problema, así que hay que avisar
SIN_TRATAR = (r"simetric\w*|bisec\w*|bisect\w*|equidist\w*|lugar geometrico|desarroll\w*|homolog\w*|oblicu\w*|trunca\w*|"
              r"tronco|hueco|mediatriz|medianas?|baricentro|ortocentro|incentro|circuncentro|doble|triple|"
              r"rectangul\w*|rombo|trapecio|isosceles|escaleno|segundo diedro|tercer diedro|cuarto diedro|alabead\w*|"
              r"plano (?:[A-Z] )?(?:que (?:sea|es) )?perpendicular (?:al plano|a los planos|al otro)|"
              r"partes vistas|comprobar si|razona\w*|"
              r"(?:interseccion|corta|cortan)\b[^.]{0,80}\b(?:con|a) (?:el |la |al )?(?:solido|poliedro|prisma|piramide|cono|"
              r"cilindro|esfera|cubo|tetraedro|octaedro)")


def _nombres(valor, datos: dict, vistos: set[str]) -> None:
    """Todos los elementos de los que depende un argumento."""
    if isinstance(valor, (list, tuple)):
        for x in valor:
            _nombres(x, datos, vistos)
    elif isinstance(valor, str):
        n = valor.split(".")[0]
        if n in vistos:
            return
        vistos.add(n)
        for x in datos.get(n, {}).values():
            _nombres(x, datos, vistos)


def _numeros(valor) -> set[float]:
    if isinstance(valor, bool):
        return set()
    if isinstance(valor, (int, float)):
        return {float(valor)}
    if isinstance(valor, dict):
        valor = list(valor.values())
    if isinstance(valor, (list, tuple)):
        return set().union(*(_numeros(x) for x in valor)) if valor else set()
    return set()


def revisar(texto: str, datos: dict, pasos: list[dict]) -> list[str]:
    """Qué parte del enunciado (normalizado) no queda cubierta por los pasos."""
    ops = [p["op"] for p in pasos]
    t = sin_coordenadas(texto)
    ya = set()  # cosas que el enunciado da como dato o que se ven sin construir nada
    if any("paralelo_lt" in s for s in datos.values()):
        ya.add("la paralela")
    if any("trazas_angulos" in s for s in datos.values()):
        ya.add("el ángulo")
    if any(p["op"] == "seccion_plana" and {"horizontal", "frontal"} & set(datos.get(str(p["args"][1]), {})) for p in pasos):
        ya.add("la verdadera magnitud")  # la sección de un plano horizontal o frontal ya se ve en su tamaño
    faltan = [f"No he resuelto {que}." for que, patron, sirve in PEDIDOS
              if re.search(patron, t, I) and not any(s in op for s in sirve for op in ops) and que not in ya]
    faltan += [f"No he tenido en cuenta: «{m.group(0)}»." for m in re.finditer(rf"\b(?:{SIN_TRATAR})", t, I)]
    usados: set[str] = set()
    _nombres([p["args"] for p in pasos], datos, usados)
    sobran = [n for n, s in datos.items() if n not in usados and s.get("tipo") in ("punto", "plano", "recta")
              and not (s["tipo"] == "recta" and set(map(str, s.get("puntos", []))) <= usados)]
    if sobran:
        faltan.append(f"No he usado: {', '.join(sobran)}.")
    puestas = _numeros([p["args"] for p in pasos]) | _numeros(list(datos.values()))
    for m in re.finditer(rf"({NUM}) ?(?:mm|cm|º|°|grados)(?![a-z])", t):
        v = float(m.group(1).replace(",", "."))
        if v not in puestas and not ("diametro" in t.lower() and v / 2 in puestas):
            faltan.append(f"No he usado la medida «{m.group(0)}».")
    return list(dict.fromkeys(faltan))
