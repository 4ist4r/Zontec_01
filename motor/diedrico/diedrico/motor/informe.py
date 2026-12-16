"""Textos de resultados (para el informe y para el cajetín de la lámina)."""

from __future__ import annotations

import re
from typing import Any

import sympy as sp

from ..geometria import primitivas as g
from ..geometria.primitivas.abatimiento import PuntoAbatido
from ..geometria.entidades import Plano, Punto, Recta
from ..geometria.numeros import formatear, formatear_corto
from .ejecutor import Resolucion


def _lado(p, q) -> str:
    a, b = p.nombre or "?", q.nombre or "?"
    return f"{a}{b}" if len(a) == 1 and len(b) == 1 and a.isalpha() and b.isalpha() else f"{a}-{b}"


def _igual(texto: str) -> str:
    return f" {texto}" if texto.startswith("≈") else f" = {texto}"


def texto_grados(a: g.Angulo) -> str:
    exacto = a.grados_exactos
    if exacto.is_Rational:
        return f"{formatear_corto(exacto)}°"
    return f"{a.grados:.2f}°".replace(".", ",")


def _rotulo(p: Punto) -> str:
    base, _, sub = (p.nombre or "").partition("_")
    return base.lower() + sub + "'"


def texto_punto(p: Punto) -> str:
    return f"{p.nombre or ''}({formatear_corto(p.x)}; {formatear_corto(p.y)}; {formatear_corto(p.z)})"


def _cortes(p: Plano) -> list[str]:
    """Dónde corta a la LT y a los ejes, con la misma notación con que se escribe un plano: P(x, alejamiento, cota)."""
    if p.d == 0:
        return []
    c = ["∞" if k == 0 else formatear_corto(p.d / k) for k in p.normal]
    return [f"  Cortes con los ejes: {p.nombre or 'P'}({'; '.join(c)})"]


def texto_plano(p: Plano) -> str:
    if not all(getattr(k, "is_Rational", False) and abs(k.p) < 10**6 and k.q < 10**4 for k in (*p.normal, p.d)):
        # con raíces, la ecuación exacta no se puede leer: coeficientes aproximados, el mayor igual a 1
        m = max(p.normal, key=lambda k: abs(float(k)))
        f = [float(k) / float(m) for k in (*p.normal, p.d)]
        izq = " ".join(f"{'−' if k < 0 else '+'} {abs(k):.3f}{v}" for k, v in zip(f, "xyz") if abs(k) > 5e-4)
        izq = izq[2:] if izq.startswith("+ ") else izq.replace("− ", "−", 1)
        return f"{p.nombre}: {izq} ≈ {f[3]:.2f}".replace(".", ",")
    a, b, c = p.normal
    terminos = []
    for coef, var in ((a, "x"), (b, "y"), (c, "z")):
        if coef == 0:
            continue
        signo = "−" if coef < 0 else "+"
        mag = abs(coef)
        t = f"{'' if mag == 1 else mag}{var}"
        terminos.append((signo, t))
    if not terminos:
        return "plano degenerado"
    primero = ("−" if terminos[0][0] == "−" else "") + terminos[0][1]
    resto = "".join(f" {s} {t}" for s, t in terminos[1:])
    return f"{p.nombre}: {primero}{resto} = {p.d}"


def texto_recta(r: Recta) -> str:
    return f"{r.nombre}: pasa por {texto_punto(r.punto.con_nombre(''))}, dirección {tuple(int(c) if c.is_Integer else c for c in r.direccion)}"


def texto_recta_por_trazas(r: Recta) -> str:
    try:
        t = g.trazas_recta(r)
    except Exception:
        return texto_recta(r)
    partes = []
    if t.h is not None:
        partes.append(f"traza horizontal {texto_punto(t.h.con_nombre('H'))}")
    if t.v is not None:
        partes.append(f"traza vertical {texto_punto(t.v.con_nombre('V'))}")
    if not partes:
        return texto_recta(r)
    return f"{r.nombre}: " + ", ".join(partes)


def texto_trazas_plano(t: g.TrazasPlano) -> str:
    p = t.plano.nombre
    if t.punto_lt is not None:
        return f"Trazas de {p}: se cortan en la LT en x = {formatear_corto(t.punto_lt.x)}"
    partes = []
    if t.horizontal is not None:
        partes.append(f"{p} con alejamiento {formatear_corto(t.horizontal.punto.y)}")
    if t.vertical is not None:
        partes.append(f"{p}' con cota {formatear_corto(t.vertical.punto.z)}")
    return f"Trazas de {p} (paralelas a la LT): " + ", ".join(partes)


def lineas_resultado(nombre: str, valor: Any) -> list[str]:
    if isinstance(valor, Punto):
        return [texto_punto(valor)]
    if isinstance(valor, Recta):
        return [texto_recta_por_trazas(valor)]
    if isinstance(valor, Plano):
        return [texto_plano(valor), *_cortes(valor)]
    if type(valor).__name__ == "Dibujado":
        return [f"{valor.rotulo}: dado en la lámina"]
    if type(valor).__name__ == "CorteRectaSolido":
        return [f"{valor.recta.nombre or 'La recta'} entra y sale por {texto_punto(valor.x)} y {texto_punto(valor.y)}"]
    if isinstance(valor, g.TrazasRecta):
        r = valor.recta.nombre or "r"
        h = texto_punto(valor.h) if valor.h else "no tiene (paralela al PH)"
        vv = texto_punto(valor.v) if valor.v else "no tiene (paralela al PV)"
        return [f"Trazas de {r}: {h}  ·  {vv}"]
    if isinstance(valor, g.TrazasPlano):
        return [texto_trazas_plano(valor)]
    if isinstance(valor, g.Distancia):
        texto = formatear(valor.valor)
        signo = " " if texto.startswith("≈") else " = "
        out = [f"{valor.descripcion}{signo}{texto} mm (verdadera magnitud, calculada)"]
        if float(valor.valor) > 0:
            out.append(f"Segmento que la mide: {texto_punto(valor.extremo1)} – {texto_punto(valor.extremo2)}")
        return out
    if isinstance(valor, g.Angulo):
        return [f"{valor.descripcion} = {texto_grados(valor)}"]
    if isinstance(valor, g.VerdaderaMagnitud):
        texto = formatear(valor.valor)
        signo = " " if texto.startswith("≈") else " = "
        ref, proy = ("PH", "vertical") if valor.metodo == "giro_vertical" else ("PV", "horizontal")
        eje = "vertical" if valor.metodo == "giro_vertical" else "de punta"
        ang = float(valor.angulo_con_referencia * 180 / sp.pi)
        return [
            f"VM({valor.a.nombre}{valor.b.nombre}){signo}{texto} mm, por giro de eje {eje} por {valor.a.nombre} "
            f"(se ve en la proyección {proy}: {valor.a.nombre.lower()}–{_rotulo(valor.b_girado)})",
            f"Ángulo de {valor.a.nombre}{valor.b.nombre} con el {ref}: {f'{ang:.2f}'.replace('.', ',')}°",
        ]
    if isinstance(valor, g.Abatimiento):
        ref = valor.sobre.nombre or ("plano horizontal" if valor.tipo == "horizontal" else "plano frontal")
        return [f"Abatimiento de {valor.plano.nombre} sobre {ref}; charnela: {texto_recta_por_trazas(valor.charnela.con_nombre('charnela'))}"]
    if isinstance(valor, PuntoAbatido):
        return [f"({valor.original.nombre or nombre}) abatido: {texto_punto(valor.punto.con_nombre(''))}"]
    if isinstance(valor, g.Esfera):
        txt = f"Esfera de centro {valor.centro.nombre or ''} y radio {formatear_corto(valor.radio)} mm"
        if valor.tangencia is not None:
            txt += f"; punto de tangencia {texto_punto(valor.tangencia)}"
        return [txt]
    if isinstance(valor, g.SeccionEsfera):
        return [f"Sección de la esfera: circunferencia de centro {texto_punto(valor.centro)} y radio "
                f"{formatear_corto(valor.radio)} mm (en las proyecciones, elipses)"]
    if isinstance(valor, g.SolidoRevolucion):
        nombres = {"cono": "Cono", "tronco_cono": "Tronco de cono", "cilindro": "Cilindro"}
        r = f", radio superior {formatear_corto(valor.radio_superior)}" if valor.tipo == "tronco_cono" else ""
        return [f"{' '.join(filter(None, (nombres[valor.tipo], valor.nombre)))}: centro de la base "
                f"{texto_punto(valor.centro_base.con_nombre(''))}, radio {formatear_corto(valor.radio_base)}{r}, "
                f"altura {formatear_corto(valor.altura)}"]
    if isinstance(valor, g.SeccionCurva):
        import numpy as np

        pts = np.array([p.como_float() for p in valor.poligono.vertices])
        caras = {c for c, _ in valor.superficie}
        tipo = "curva cerrada" if caras == {"lateral"} else "curva y tramo recto en " + " y ".join(
            sorted({"base": "la base", "tapa": "la cara superior"}[c] for c in caras if c != "lateral"))
        return [f"Sección de {valor.solido.nombre or valor.solido.tipo.replace('_', ' de ')} por {valor.plano.nombre or 'el plano'}: {tipo}; "
                f"cotas de {abs(round(pts[:, 2].min(), 1)) if abs(pts[:, 2].min()) < 0.05 else pts[:, 2].min():.1f} a {pts[:, 2].max():.1f} mm".replace(".", ",")]
    if isinstance(valor, g.Poliedro):
        nombre = "".join(p.nombre or "?" for p in valor.vertices)
        out = [f"{valor.tipo.capitalize()} {nombre}:"]
        out += ["  " + texto_punto(p) for p in valor.vertices]
        return out
    if isinstance(valor, g.Seccion):
        vs = valor.poligono.vertices
        out = [f"Sección por {valor.plano.nombre}: " + ", ".join(texto_punto(p) for p in vs)]
        return out
    if isinstance(valor, g.Poligono):
        return [f"Polígono {valor.nombre or ''}: " + "".join(p.nombre or "?" for p in valor.vertices)]
    if isinstance(valor, g.PoligonoAbatido) and valor.original.curva:
        import numpy as np

        pts = np.array([x.punto.como_float() for x in valor.vertices])
        ext = pts.max(axis=0) - pts.min(axis=0)
        area = 0.5 * abs(sum(np.cross(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))[2]
                         if valor.abatimiento.tipo == "horizontal" else
                         sum(np.cross(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts)))[1])
        return [f"Verdadera magnitud de la sección (abatida): {ext.max():.1f} × {sorted(ext)[-2]:.1f} mm, "
                f"área ≈ {abs(area):.0f} mm²".replace(".", ",")]
    if isinstance(valor, g.PoligonoAbatido):
        vs = valor.original.vertices
        lados = ", ".join(
            f"{_lado(vs[i], vs[(i + 1) % len(vs)])}{_igual(formatear(l))}"
            for i, l in enumerate(valor.lados_vm()))
        nombre = valor.original.nombre or "".join(p.nombre or "?" for p in vs)
        return [f"Verdadera magnitud de {nombre} (abatido): lados {lados} mm",
                f"Área de {nombre}{_igual(formatear(g.area(valor.original)))} mm²"]
    if isinstance(valor, g.SistemaCambio):
        nuevo = "PV1 (cambio de plano vertical)" if valor.tipo == "vertical" else "PH1 (cambio de plano horizontal)"
        return [f"Nuevo {nuevo}, LT1 por {texto_punto(valor.origen.con_nombre(''))}"]
    if isinstance(valor, g.ProyeccionCambio):
        e = valor.elemento
        if valor.coordenadas is not None:
            s, y, z = valor.coordenadas
            return [f"{e.nombre} en el sistema nuevo: alejamiento {formatear_corto(y)}, cota {formatear_corto(z)}"]
        if valor.nueva_traza is not None:
            return [f"Nueva traza de {e.nombre} con el plano de cambio"]
        return [f"Nueva proyección de {e.nombre}"]
    if isinstance(valor, g.DistanciaPuntoPlano):
        texto = formatear(valor.valor)
        signo = " " if texto.startswith("≈") else " = "
        return [
            f"d({valor.punto.nombre}, {valor.plano.nombre}){signo}{texto} mm (verdadera magnitud, calculada)",
            f"Pie de la perpendicular: {texto_punto(valor.pie)}",
        ]
    return [f"{nombre}: {valor}"]


def tipo_de_plano(p: Plano) -> str:
    """Cómo se llama un plano por su posición respecto de los de proyección."""
    nx, ny, nz = (c != 0 for c in p.normal)
    if not ny and not nz:
        return "plano de perfil (perpendicular a la LT)"
    if not nx and not ny:
        return "plano horizontal (paralelo al PH)"
    if not nx and not nz:
        return "plano frontal (paralelo al PV)"
    if not nx:
        return "plano que contiene a la LT" if p.d == 0 else "plano paralelo a la LT"
    if not ny:
        return "plano proyectante vertical, o de canto (perpendicular al PV)"
    if not nz:
        return "plano proyectante horizontal, o vertical (perpendicular al PH)"
    return "plano oblicuo"


def _respuestas_de_texto(res: Resolucion) -> list[str]:
    """Preguntas del enunciado que se contestan con palabras: «¿Qué tipo de plano es P?»."""
    m = re.search(r"tipo de plano (?:es )?([A-Z])\b", res.ejercicio.enunciado or "")
    p = res.entorno.get(m.group(1)) if m else None
    out = [f"{m.group(1)}: {tipo_de_plano(p)}"] if isinstance(p, Plano) else []
    if re.search(r"tipo de c[oó]nica", res.ejercicio.enunciado or ""):
        out += [f"Cónica: {_conica(s)}" for s in res.entorno.values() if isinstance(s, g.SeccionCurva) and s.solido.tipo == "cono"]
    if re.search(r"qu[eé] forma tiene", res.ejercicio.enunciado or "") and any(isinstance(s, g.SeccionEsfera) for s in res.entorno.values()):
        out.append("La sección de una esfera es siempre una circunferencia")
    return out


def _conica(s) -> str:
    """Según el ángulo del plano con la base, comparado con el de las generatrices."""
    import math

    n = [float(c) for c in s.plano.normal]
    k = [float(c) for c in s.solido.eje]
    cos = abs(sum(a * b for a, b in zip(n, k))) / math.hypot(*n) / math.hypot(*k)
    plano, gen = math.degrees(math.acos(min(1, cos))), math.degrees(math.atan2(float(s.solido.altura), float(s.solido.radio_base)))
    if plano < 0.05:
        return "circunferencia"
    if abs(plano - gen) < 0.3:
        return "parábola"
    return "elipse" if plano < gen else "hipérbola"


def resumen_resultados(res: Resolucion) -> list[str]:
    env = res.entorno
    out = []
    for nombre in res.ejercicio.resultados:
        out += lineas_resultado(nombre, env[nombre])
    return out + _respuestas_de_texto(res)


def _texto_aux(a) -> str:
    if isinstance(a, Plano):
        return texto_plano(a)
    if isinstance(a, Recta):
        return texto_recta(a) if a.nombre else "recta de construcción"
    if isinstance(a, g.PoligonoAbatido):
        return "polígono abatido (" + ", ".join(texto_punto(x.punto.con_nombre(f"{x.original.nombre}₀")) for x in a.vertices) + ")"
    if isinstance(a, PuntoAbatido):
        return f"{a.original.nombre}₀ abatido en {texto_punto(a.punto.con_nombre(''))}"
    return type(a).__name__.lower()


def informe_markdown(res: Resolucion) -> str:
    ej = res.ejercicio
    l = [f"# {ej.titulo or 'Ejercicio'}", "", ej.enunciado, "",
         "Convenio: A(x, y, z) = (abscisa, alejamiento, cota), en mm.", "", "## Datos", ""]
    for nombre, valor in res.datos.items():
        l += [f"- {x}" for x in lineas_resultado(nombre, valor)]
    l += ["", "## Pasos", ""]
    for i, p in enumerate(res.pasos, 1):
        args = ", ".join(a if isinstance(a, str) else str(a) for a in p.paso.args)
        l.append(f"{i}. **{p.paso.id}** = `{p.paso.op}({args})` — {p.paso.descripcion or p.operacion.descripcion}")
        for x in lineas_resultado(p.paso.id, p.valor):
            l.append(f"   - {x}")
        if p.auxiliares:
            l.append("   - Construcción auxiliar: " + "; ".join(_texto_aux(a) for a in p.auxiliares))
    l += ["", "## Resultados", ""] + [f"- {x}" for x in resumen_resultados(res)]
    l += ["", "## Verificación numérica", ""]
    l += [f"- {c}" for c in res.comprobaciones]
    estado = "TODAS LAS COMPROBACIONES CORRECTAS" if res.ok else f"ATENCIÓN: {len(res.fallos)} comprobaciones fallidas"
    l += ["", f"**{estado}**", ""]
    return "\n".join(l)
