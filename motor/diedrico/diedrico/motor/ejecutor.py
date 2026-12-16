"""Ejecuta un ejercicio declarativo (datos + cadena de pasos)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from ..geometria import primitivas as g
from ..geometria.entidades import DIR_LT, LT, PH, PV, Plano, Punto, Recta
from ..geometria.errores import DatosInvalidos, DiedricoError, OperacionNoSoportada
from ..geometria.numeros import a_exacto, vector
from ..geometria.primitivas.abatimiento import PuntoAbatido
from . import verificacion as v
from .esquema import Ejercicio, Paso
from .registro import CATALOGO, TIPOS, Operacion, describir_catalogo

NOMBRES_PLANOS_AUX = ["α", "β", "γ", "δ", "ε", "ζ", "η", "θ", "κ", "λ"]
NOMBRES_RECTAS_AUX = ["i", "j", "k", "l", "m", "n", "q", "s", "t", "u"]
NOMBRES_RESERVADOS = {"PH": PH, "PV": PV, "LT": LT}


class ErrorEnPaso(DiedricoError):
    def __init__(self, paso: Paso, causa: Exception):
        self.paso = paso
        self.causa = causa
        super().__init__(f"Paso '{paso.id}' ({paso.op}): {causa}")


@dataclass
class PasoResuelto:
    paso: Paso
    operacion: Operacion
    valor: Any
    comprobaciones: list[v.Comprobacion]
    auxiliares: list = field(default_factory=list)


@dataclass
class Resolucion:
    ejercicio: Ejercicio
    datos: dict[str, Any]
    pasos: list[PasoResuelto]
    comprobaciones_datos: list[v.Comprobacion]
    auxiliares_datos: list = field(default_factory=list)  # construcciones que se derivan de los datos

    @property
    def entorno(self) -> dict[str, Any]:
        env = dict(self.datos)
        env.update({p.paso.id: p.valor for p in self.pasos})
        return env

    @property
    def comprobaciones(self) -> list[v.Comprobacion]:
        out = list(self.comprobaciones_datos)
        for p in self.pasos:
            out += p.comprobaciones
        return out

    @property
    def ok(self) -> bool:
        return all(c.ok for c in self.comprobaciones)

    @property
    def fallos(self) -> list[v.Comprobacion]:
        return [c for c in self.comprobaciones if not c.ok]


# ---------------------------------------------------------------- carga
def cargar(ruta: str | Path) -> Ejercicio:
    texto = Path(ruta).read_text(encoding="utf-8")
    try:
        return Ejercicio.model_validate(json.loads(texto))
    except json.JSONDecodeError as exc:
        raise DatosInvalidos(f"{ruta}: el JSON no es válido ({exc})") from exc
    except ValidationError as exc:
        raise DatosInvalidos(f"{ruta}: el ejercicio no sigue el esquema:\n{exc}") from exc


# ---------------------------------------------------------------- datos
def _punto(ref, env: dict, contexto: str) -> Punto:
    if isinstance(ref, str):
        valor = env.get(ref)
        if not isinstance(valor, Punto):
            raise _Pendiente(ref) if ref not in env else DatosInvalidos(
                f"{contexto}: '{ref}' no es un punto")
        return valor
    return Punto.de(ref)


class _Pendiente(Exception):
    """Un dato referencia a otro que aún no se ha definido."""


def _punto_en_plano(nombre: str, spec: dict, env: dict, ctx: str):
    """Punto de un plano dado por una sola proyección: la otra se deduce del plano
    (n·X = d). {"en_plano": "P", "x": .., "cota": ..} o {..., "alejamiento": ..}."""
    ref = spec["en_plano"]
    if ref not in env:
        raise _Pendiente(ref)
    plano = env[ref]
    if not isinstance(plano, Plano):
        raise DatosInvalidos(f"{ctx}: '{ref}' no es un plano")
    if "x" not in spec or ("cota" in spec) == ("alejamiento" in spec):
        raise DatosInvalidos(f"{ctx}: un punto de un plano necesita 'x' y su 'cota' o su 'alejamiento'")
    nx, ny, nz = plano.normal
    x = a_exacto(spec["x"])
    if "cota" in spec:
        z = a_exacto(spec["cota"])
        if ny == 0:
            raise DatosInvalidos(f"{ctx}: el plano {ref} es perpendicular al PV; con la proyección vertical "
                                 "no se puede saber el alejamiento del punto")
        y = (plano.d - nx * x - nz * z) / ny
    else:
        y = a_exacto(spec["alejamiento"])
        if nz == 0:
            raise DatosInvalidos(f"{ctx}: el plano {ref} es perpendicular al PH; con la proyección horizontal "
                                 "no se puede saber la cota del punto")
        z = (plano.d - nx * x - ny * y) / nz
    p = Punto.de((x, y, z), nombre)
    return p, [v.punto_en_plano(p, plano)]


def _construir_dato(nombre: str, spec: dict, env: dict) -> tuple[Any, list[v.Comprobacion]]:
    tipo = spec.get("tipo")
    claves = set(spec) - {"tipo"}
    ctx = f"Dato '{nombre}'"
    if tipo == "punto":
        if "en_plano" in spec:
            return _punto_en_plano(nombre, spec, env, ctx)
        if "coords" not in spec:
            raise DatosInvalidos(f"{ctx}: un punto necesita 'coords': [x, y, z]")
        return Punto.de(spec["coords"], nombre), []
    if tipo == "recta":
        if "puntos" in spec:
            a, b = (_punto(x, env, ctx) for x in spec["puntos"])
            r = g.recta_por_dos_puntos(a, b).con_nombre(nombre)
            return r, [v.punto_en_recta(a, r), v.punto_en_recta(b, r)]
        if {"punto", "direccion"} <= claves:
            a = _punto(spec["punto"], env, ctx)
            return g.recta_por_punto_y_direccion(a, spec["direccion"]).con_nombre(nombre), []
        raise DatosInvalidos(f"{ctx}: una recta se define con 'puntos' o con 'punto' + 'direccion'")
    if tipo == "plano":
        if "puntos" in spec:
            pts = [_punto(x, env, ctx) for x in spec["puntos"]]
            if len(pts) != 3:
                raise DatosInvalidos(f"{ctx}: un plano por puntos necesita exactamente 3")
            p = g.plano_por_tres_puntos(*pts)
        elif "trazas" in spec:
            t = spec["trazas"]
            try:
                p = g.plano_por_trazas(t["lt"], t["h"], t["v"])
            except KeyError as exc:
                raise DatosInvalidos(
                    f"{ctx}: 'trazas' necesita 'lt' (abscisa en la LT), 'h' [x, alejamiento] y 'v' [x, cota]"
                ) from exc
        elif "traza_h" in spec and "punto" in spec:
            (x1, y1), (x2, y2) = spec["traza_h"]
            h = g.recta_por_dos_puntos(Punto.de((x1, y1, 0)), Punto.de((x2, y2, 0)))
            p = g.plano_por_recta_y_punto(h, _punto(spec["punto"], env, ctx))
        elif "trazas_angulos" in spec:
            p = _plano_por_angulos(spec["trazas_angulos"], ctx)
        elif "proyectante_h" in spec:  # plano vertical (proyectante horizontal) dado por su traza horizontal
            (x1, y1), (x2, y2) = spec["proyectante_h"]
            h = g.recta_por_dos_puntos(Punto.de((x1, y1, 0)), Punto.de((x2, y2, 0)))
            p = g.plano_por_recta_y_direccion(h, (0, 0, 1))
        elif "proyectante_v" in spec:  # plano de canto (proyectante vertical) dado por su traza vertical
            (x1, z1), (x2, z2) = spec["proyectante_v"]
            v_ = g.recta_por_dos_puntos(Punto.de((x1, 0, z1)), Punto.de((x2, 0, z2)))
            p = g.plano_por_recta_y_direccion(v_, (0, 1, 0))
        elif "paralelo_lt" in spec:
            t = spec["paralelo_lt"]
            p = g.plano_paralelo_lt(t["alejamiento"], t["cota"])
        elif "horizontal" in spec:
            p = g.plano_horizontal(spec["horizontal"])
        elif "frontal" in spec:
            p = g.plano_frontal(spec["frontal"])
        elif {"punto", "normal"} <= claves:
            p = g.plano_por_punto_y_normal(_punto(spec["punto"], env, ctx), spec["normal"])
        else:
            raise DatosInvalidos(
                f"{ctx}: forma de plano no reconocida. Usa 'puntos', 'trazas', 'paralelo_lt', "
                "'horizontal', 'frontal', 'proyectante_h', 'proyectante_v' o 'punto' + 'normal'."
            )
        p = p.con_nombre(nombre)
        return p, [v.punto_en_plano(x, p, f"el punto de definición {x.nombre or ''}".strip())
                   for x in p.referencias]
    if tipo in ("cono", "tronco_cono", "cilindro"):
        try:
            sol = g.solido_revolucion(tipo, _punto(spec["centro_base"], env, ctx), spec.get("eje", [0, 0, 1]),
                                      spec["radio_base"], spec.get("radio_superior", 0), spec["altura"])
        except KeyError as exc:
            raise DatosInvalidos(f"{ctx}: un {tipo} necesita 'centro_base', 'radio_base'"
                                 f"{', ' + repr('radio_superior') if tipo == 'tronco_cono' else ''} y 'altura'") from exc
        sol.nombre = nombre
        return sol, []
    if tipo == "esfera":
        try:
            esf = g.esfera(_punto(spec["centro"], env, ctx), spec["radio"])
        except KeyError as exc:
            raise DatosInvalidos(f"{ctx}: una esfera necesita 'centro' y 'radio'") from exc
        esf.nombre = nombre
        return esf, []
    if tipo == "poligono":
        if "vertices" not in spec:
            raise DatosInvalidos(f"{ctx}: un polígono necesita 'vertices': [A, B, C, ...]")
        pol = g.poligono([_punto(x, env, ctx) for x in spec["vertices"]])
        pol.nombre = nombre
        return pol, [v.punto_en_plano(x, g.plano_del_poligono(pol), f"el vértice {x.nombre or ''}".strip(),
                                      "el plano del polígono") for x in pol.vertices]
    if tipo == "dibujado":
        from .registro_graficos import crear_dibujado

        return crear_dibujado(nombre, spec), []
    raise DatosInvalidos(f"{ctx}: tipo '{tipo}' desconocido (punto, recta, plano, poligono, cono, "
                         "tronco_cono o cilindro)")


def _construir_datos(datos: dict[str, dict]) -> tuple[dict, list[v.Comprobacion]]:
    env: dict[str, Any] = {}
    comprobaciones: list[v.Comprobacion] = []
    pendientes = dict(datos)
    for nombre in pendientes:
        if nombre in NOMBRES_RESERVADOS:
            raise DatosInvalidos(f"'{nombre}' es un nombre reservado (PH, PV, LT)")
    while pendientes:
        avance = False
        for nombre, spec in list(pendientes.items()):
            try:
                valor, comps = _construir_dato(nombre, spec, env)
            except _Pendiente:
                continue
            env[nombre] = valor
            comprobaciones += comps
            del pendientes[nombre]
            avance = True
        if not avance:
            faltan = ", ".join(pendientes)
            raise DatosInvalidos(f"Los datos {faltan} hacen referencia a elementos que no existen")
    return env, comprobaciones


# ---------------------------------------------------------------- pasos
def _resolver_ref(ref: str, env: dict) -> Any:
    base, *atributos = ref.split(".")
    if base in env:
        valor = env[base]
    elif base in NOMBRES_RESERVADOS:
        valor = NOMBRES_RESERVADOS[base]
    else:
        raise DatosInvalidos(f"'{base}' no está definido")
    for atr in atributos:
        if not is_dataclass(valor) or atr not in {f.name for f in fields(valor)}:
            raise DatosInvalidos(f"'{ref}': el elemento no tiene el campo '{atr}'")
        valor = getattr(valor, atr)
        if valor is None:
            raise DatosInvalidos(f"'{ref}' no existe para este elemento")
    return valor


def _argumento(arg, tipo: str, env: dict, i: int):
    if tipo == "numero":
        if isinstance(arg, list):
            raise DatosInvalidos(f"argumento {i + 1}: se esperaba un número")
        return a_exacto(arg)
    if tipo == "punto2":
        if not (isinstance(arg, list) and len(arg) == 2):
            raise DatosInvalidos(f"argumento {i + 1}: se esperaban dos coordenadas [a, b]")
        return tuple(a_exacto(c) for c in arg)
    if not isinstance(arg, (str, list)):
        raise DatosInvalidos(f"argumento {i + 1}: se esperaba un nombre de {tipo}")
    if tipo == "vector":
        if isinstance(arg, list):
            return tuple(vector(arg))
        valor = _resolver_ref(arg, env)
        if isinstance(valor, Recta):
            return valor.direccion
        raise DatosInvalidos(f"argumento {i + 1}: se esperaba una dirección [dx, dy, dz] o una recta")
    if isinstance(arg, list):
        if tipo == "punto":
            return Punto.de(arg)
        raise DatosInvalidos(f"argumento {i + 1}: se esperaba un nombre de {tipo}, no coordenadas")
    valor = _resolver_ref(arg, env)
    if isinstance(valor, PuntoAbatido) and tipo in ("punto", "elemento"):
        valor = valor.punto
    if isinstance(valor, (g.Seccion, g.SeccionCurva, g.SeccionEsfera)) and tipo == "poligono":
        valor = valor.poligono
    if not isinstance(valor, TIPOS[tipo]):
        raise DatosInvalidos(f"argumento {i + 1} ('{arg}'): se esperaba un {tipo}")
    return valor


def _nombrar(valor: Any, paso: Paso, n_trazas_recta: int) -> Any:
    if isinstance(valor, (Punto, Recta, Plano)):
        return valor.con_nombre(paso.id)
    if isinstance(valor, g.TrazasRecta):
        suf = f"_{valor.recta.nombre}" if n_trazas_recta > 1 and valor.recta.nombre else ""
        return g.TrazasRecta(
            valor.recta,
            valor.h.con_nombre("H" + suf) if valor.h else None,
            valor.v.con_nombre("V" + suf) if valor.v else None,
        )
    if isinstance(valor, g.Distancia):
        libres = list(paso.opciones.get("pies", ["M", "N"]))
        for campo in ("extremo1", "extremo2"):
            p = getattr(valor, campo)
            if not p.nombre and libres:
                setattr(valor, campo, p.con_nombre(libres.pop(0)))
        return valor
    if isinstance(valor, g.VerdaderaMagnitud):
        base = valor.b.nombre or "B"
        valor.b_girado = valor.b_girado.con_nombre(paso.opciones.get("girado", f"{base}_1"))
        return valor
    if isinstance(valor, PuntoAbatido):
        valor.punto = valor.punto.con_nombre(paso.id)
        return valor
    if isinstance(valor, g.Poligono):
        nombres = _nombres_nuevos(paso, [p.nombre for p in valor.vertices])
        valor.vertices = tuple(p if p.nombre else p.con_nombre(nombres.pop(0)) for p in valor.vertices)
        valor.nombre = paso.id
        return valor
    if isinstance(valor, g.Poliedro):
        nombres = _nombres_nuevos(paso, [p.nombre for p in valor.vertices])
        valor.vertices = [p if p.nombre else p.con_nombre(nombres.pop(0)) for p in valor.vertices]
        valor.nombre = paso.id
        return valor
    if isinstance(valor, g.Seccion):
        n = len(valor.poligono.vertices)
        nombres = list(paso.opciones.get("nombres", [str(k + 1) for k in range(n)]))
        if len(nombres) < n:
            raise DatosInvalidos(f"faltan nombres para los {n} puntos de la sección")
        valor.poligono = g.Poligono(tuple(p.con_nombre(nombres[k]) for k, p in enumerate(valor.poligono.vertices)),
                                    paso.id)
        return valor
    if isinstance(valor, g.SistemaCambio):
        valor.nombre = paso.id
        return valor
    if isinstance(valor, g.DistanciaPuntoPlano):
        valor.pie = valor.pie.con_nombre(paso.opciones.get("pie", "M"))
        valor.perpendicular = valor.perpendicular.con_nombre(paso.opciones.get("perpendicular", "p"))
        return valor
    return valor


def _nombre_libre(candidatos: list[str], usados: set[str]) -> str:
    for c in candidatos:
        if c not in usados:
            usados.add(c)
            return c
    n = len(usados)
    usados.add(f"aux{n}")
    return f"aux{n}"


def resolver(ejercicio: Ejercicio | dict) -> Resolucion:
    if isinstance(ejercicio, dict):
        try:
            ejercicio = Ejercicio.model_validate(ejercicio)
        except ValidationError as exc:
            raise DatosInvalidos(f"El ejercicio no sigue el esquema:\n{exc}") from exc

    datos, comp_datos = _construir_datos(ejercicio.datos)
    env = dict(datos)
    usados = set(env) | {p.id for p in ejercicio.pasos} | {"p", "M"}
    n_trazas_recta = sum(1 for p in ejercicio.pasos if p.op == "trazas_recta")
    resueltos: list[PasoResuelto] = []

    for paso in ejercicio.pasos:
        op = CATALOGO.get(paso.op)
        if op is None:
            raise OperacionNoSoportada(
                f"Paso '{paso.id}': la operación '{paso.op}' no existe en el catálogo.\n"
                "El ejercicio no se puede expresar con las primitivas actuales; no se genera solución.\n"
                f"Operaciones disponibles:\n{describir_catalogo()}"
            )
        try:
            if paso.id in env or paso.id in NOMBRES_RESERVADOS:
                raise DatosInvalidos(f"el nombre '{paso.id}' ya está en uso")
            if len(paso.args) != len(op.tipos):
                raise DatosInvalidos(
                    f"se esperaban {len(op.tipos)} argumentos ({', '.join(op.tipos)}) y hay {len(paso.args)}"
                )
            args = [_argumento(a, t, env, i) for i, (a, t) in enumerate(zip(paso.args, op.tipos))]
            kwargs = _opciones(paso, op)
            valor = _nombrar(op.funcion(*args, **kwargs), paso, n_trazas_recta)
            comprobaciones = op.verificar(args, valor)
            auxiliares = []
            for aux in op.auxiliares(args, valor):
                if getattr(aux, "nombre", "") is None and hasattr(aux, "con_nombre"):
                    lista = NOMBRES_PLANOS_AUX if isinstance(aux, Plano) else NOMBRES_RECTAS_AUX
                    aux = aux.con_nombre(_nombre_libre(lista, usados))
                auxiliares.append(aux)
        except DiedricoError as exc:
            raise ErrorEnPaso(paso, exc) from exc
        env[paso.id] = valor
        # los vértices con nombre de figuras y poliedros (C, D, E...) se pueden usar en pasos posteriores
        vertices = (valor.vertices if isinstance(valor, (g.Poligono, g.Poliedro))
                    else valor.poligono.vertices if isinstance(valor, g.Seccion)
                    else [valor.x, valor.y] if hasattr(valor, "solido") and hasattr(valor, "vista") else [])
        for p in vertices:
            if p.nombre and p.nombre not in env and p.nombre not in NOMBRES_RESERVADOS:
                env[p.nombre] = p
                usados.add(p.nombre)
        resueltos.append(PasoResuelto(paso, op, valor, comprobaciones, auxiliares))

    for r in ejercicio.resultados:
        if r not in env:
            raise DatosInvalidos(f"El resultado '{r}' no corresponde a ningún dato ni paso")
    return Resolucion(ejercicio, datos, resueltos, comp_datos, _construcciones_de_datos(ejercicio, datos))


def _construcciones_de_datos(ejercicio: Ejercicio, datos: dict) -> list:
    """Construcciones gráficas implícitas en los datos. Un plano dado por su
    traza horizontal y un punto B: la horizontal del plano por B corta al PV
    en v (en la LT) y v′ (a la cota de B); P′ une el corte de P con la LT y v′."""
    out = []
    for nombre, spec in ejercicio.datos.items():
        if spec.get("tipo") == "punto" and "en_plano" in spec:
            # la proyección que falta, con una recta del plano por el punto: la horizontal (dada la cota)
            # o la frontal (dado el alejamiento); su traza lleva a la otra proyección
            p, plano = datos[nombre], datos[spec["en_plano"]]
            try:
                t = g.trazas_plano(plano)
                guia = t.horizontal if "cota" in spec else t.vertical
                if guia is None:
                    continue
                r = Recta(p, guia.direccion, "")
                tr = g.trazas_recta(r)
                out += [r, g.TrazasRecta(r, tr.h if "alejamiento" in spec else None,
                                         tr.v if "cota" in spec else None)]
            except DiedricoError:
                continue
            continue
        if spec.get("tipo") == "plano" and "traza_h" in spec and "punto" in spec:
            plano = datos[nombre]
            b = _punto(spec["punto"], datos, nombre)
            try:
                t = g.trazas_plano(plano)
                if t.horizontal is None or t.horizontal.direccion[1] == 0:
                    continue  # traza paralela a la LT: la horizontal no corta al PV
                horizontal = Recta(b, t.horizontal.direccion, "")
                tv = g.trazas_recta(horizontal).v
            except DiedricoError:
                continue
            if tv is not None:
                out += [horizontal, g.TrazasRecta(horizontal, None, tv.con_nombre("v"))]
    return out


# Opciones que no van a la función del núcleo, solo a la nomenclatura
_OPCIONES_DE_NOMBRE = {"pie", "perpendicular", "pies", "girado", "nombres"}


def _nombres_nuevos(paso: Paso, existentes: list) -> list[str]:
    """Nombres para los vértices nuevos: los de la opción «nombres» o, si no
    se dan, las letras que siguen a la última letra usada."""
    faltan = sum(1 for n in existentes if not n)
    if "nombres" in paso.opciones:
        nombres = list(paso.opciones["nombres"])
        if len(nombres) < faltan:
            raise DatosInvalidos(f"se necesitan {faltan} nombres en la opción 'nombres'")
        return nombres
    letras = [n for n in existentes if n and len(n) == 1 and n.isalpha() and n.isupper()]
    siguiente = (max(letras) if letras else "@")
    out = []
    for _ in range(faltan):
        siguiente = chr(ord(siguiente) + 1)
        out.append(siguiente)
    return out


def _plano_por_angulos(t: dict, ctx: str):
    """Plano dado por el punto de corte con la LT y los ángulos que forman sus
    trazas con la LT (medidos en la lámina). Los valores medidos se pasan a
    fracciones con 6 decimales."""
    import math

    try:
        x0 = float(a_exacto(t["lt"]))
        ah, av = float(a_exacto(t["h"])), float(a_exacto(t["v"]))
    except KeyError as exc:
        raise DatosInvalidos(f"{ctx}: 'trazas_angulos' necesita 'lt', 'h' (grados) y 'v' (grados)") from exc
    hacia = t.get("hacia", "izquierda")
    if hacia not in ("izquierda", "derecha"):
        raise DatosInvalidos(f"{ctx}: 'hacia' debe ser 'izquierda' o 'derecha'")
    s = -1 if hacia == "izquierda" else 1
    r = lambda x: round(x, 6)  # noqa: E731
    h = (r(x0 + s * 100 * math.cos(math.radians(ah))), r(100 * math.sin(math.radians(ah))))
    v = (r(x0 + s * 100 * math.cos(math.radians(av))), r(100 * math.sin(math.radians(av))))
    return g.plano_por_trazas(x0, h, v)


def _opciones(paso: Paso, op: Operacion) -> dict:
    kwargs = {}
    for clave, valor in paso.opciones.items():
        if clave in _OPCIONES_DE_NOMBRE:
            continue
        if clave not in op.opciones:
            raise DatosInvalidos(f"la opción '{clave}' no existe para {op.nombre}")
        if op.opciones[clave] is not None and valor not in op.opciones[clave]:
            raise DatosInvalidos(f"opción {clave}={valor!r}: valores válidos {list(op.opciones[clave])}")
        kwargs[clave] = valor
    return kwargs


__all__ = ["cargar", "resolver", "Resolucion", "PasoResuelto", "ErrorEnPaso", "DIR_LT"]
