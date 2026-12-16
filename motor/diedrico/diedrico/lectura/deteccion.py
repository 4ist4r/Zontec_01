"""Detección automática con OpenCV de los elementos de una lámina, para no
depender de las posiciones que dé el modelo de visión.

Los modelos locales pequeños entienden qué hay en la lámina («un tronco de
cono y un plano vertical α») pero no saben medir dónde está. Aquí se buscan en
la imagen las formas que corresponden a cada tipo de elemento.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .modelo import LineaTierra, P2, Segmento2
from .preprocesado import Segmento, segmentos


@dataclass
class SolidoDetectado:
    centro: P2
    radio_base: float
    radio_superior: float  # 0: cono
    y_base: float
    y_superior: float
    tipo: str  # cono | tronco_cono | cilindro


def circunferencias(img_rect: np.ndarray, px_mm: float, y_min: float, r_min: float = 5, r_max: float = 70):
    """Circunferencias dibujadas por debajo de y_min (planta): (cx, cy, r) en mm."""
    gris = cv2.GaussianBlur(cv2.cvtColor(img_rect, cv2.COLOR_BGR2GRAY), (5, 5), 1.2)
    y0 = int(y_min * px_mm)
    zona = gris[y0:]
    # dos umbrales: según la versión de OpenCV, con uno solo se pierde la circunferencia interior de un tronco.
    # Las falsas se descartan después, porque no están dibujadas
    cs = [np.asarray(c).reshape(-1, 3) for p2 in (28, 18) if (c := cv2.HoughCircles(
        zona, cv2.HOUGH_GRADIENT, dp=1, minDist=2, param1=80, param2=p2, minRadius=int(r_min * px_mm),
        maxRadius=int(r_max * px_mm))) is not None]
    if not cs:
        return []
    cs = np.vstack(cs)[:400]
    from .preprocesado import binarizar

    trazo = cv2.dilate(binarizar(img_rect), np.ones((3, 3), np.uint8))
    alto, ancho = trazo.shape

    def apoyo(x, y, r) -> float:
        """Fracción de la circunferencia que cae sobre trazo dibujado."""
        a = np.linspace(0, 2 * np.pi, 180, endpoint=False)
        xs = np.clip(np.round(x + r * np.cos(a)).astype(int), 0, ancho - 1)
        ys = np.clip(np.round(y + r * np.sin(a)).astype(int), 0, alto - 1)
        return float(np.mean(trazo[ys, xs] > 0))

    out = []
    for x, y, r in np.asarray(cs).reshape(-1, 3):
        # se afina el radio buscando el de más apoyo cerca del propuesto
        mejor = max(np.arange(r - 3, r + 3.5, 0.5), key=lambda rr: apoyo(x, y + y0, rr))
        if apoyo(x, y + y0, mejor) >= 0.75:
            out.append((float(x) / px_mm, (float(y) + y0) / px_mm, float(mejor) / px_mm))
    # las concéntricas que se hayan escapado: en un tronco o un cono, todas comparten centro
    if out:
        cx, cy, _ = max(out, key=lambda c: c[2])
        radios = np.arange(r_min, r_max, 0.2)
        mejores = [max((apoyo((cx + dx) * px_mm, (cy + dy) * px_mm, r * px_mm), dx, dy) for dx in (-0.6, -0.3, 0, 0.3, 0.6)
                       for dy in (-0.6, -0.3, 0, 0.3, 0.6)) for r in radios]
        for i, (ap, dx, dy) in enumerate(mejores):
            if ap >= 0.75 and ap == max(m[0] for m in mejores[max(0, i - 8):i + 9]):
                out.append((cx + dx, cy + dy, float(radios[i])))
    # quitar duplicados (mismo centro y radio)
    unicos = []
    for c in sorted(out, key=lambda c: -c[2]):
        if all(np.hypot(c[0] - u[0], c[1] - u[1]) > 1.5 or abs(c[2] - u[2]) > 1.5 for u in unicos):
            unicos.append(c)
    return unicos


def detectar_solido(img_rect: np.ndarray, px_mm: float, lt: LineaTierra) -> SolidoDetectado | None:
    """Cono, tronco o cilindro de eje vertical apoyado en el PH: circunferencias
    concéntricas en planta y su alzado (base en la LT, cara superior o vértice)."""
    cs = circunferencias(img_rect, px_mm, lt.y + 2)
    if not cs:
        return None
    # el grupo concéntrico con la circunferencia mayor
    mayor = max(cs, key=lambda c: c[2])
    grupo = sorted([c for c in cs if np.hypot(c[0] - mayor[0], c[1] - mayor[1]) < 3.0], key=lambda c: -c[2])
    cx = float(np.mean([c[0] for c in grupo]))
    cy = float(np.mean([c[1] for c in grupo]))
    R = grupo[0][2]
    r = grupo[1][2] if len(grupo) > 1 and grupo[1][2] < R - 2 else None
    segs = segmentos(img_rect, px_mm)
    horizontales = [s for s in segs if min(s.angulo, 180 - s.angulo) < 2 and max(s.y1, s.y2) < lt.y - 2
                    and min(s.x1, s.x2) - 2 <= cx <= max(s.x1, s.x2) + 2]
    if r is not None:
        # tronco: la cara superior es la horizontal del alzado centrada en el eje con semiancho ≈ r
        tapa = [s for s in horizontales if abs(abs(s.x2 - s.x1) / 2 - r) < max(2.5, 0.25 * r)]
        if not tapa:
            return None
        y_sup = float(np.mean([(s.y1 + s.y2) / 2 for s in tapa]))
        return SolidoDetectado(P2(x=round(cx, 2), y=round(cy, 2)), round(R, 2), round(r, 2), lt.y, round(y_sup, 2), "tronco_cono")
    tapa = [s for s in horizontales if abs(abs(s.x2 - s.x1) / 2 - R) < max(2.5, 0.1 * R)]
    if tapa:  # cilindro
        y_sup = float(np.mean([(s.y1 + s.y2) / 2 for s in tapa]))
        return SolidoDetectado(P2(x=round(cx, 2), y=round(cy, 2)), round(R, 2), round(R, 2), lt.y, round(y_sup, 2), "cilindro")
    # cono: vértice = corte de las dos generatrices de contorno que salen de (cx ± R, LT)
    gens = []
    for xb in (cx - R, cx + R):
        cand = [s for s in segs if 20 < s.angulo < 160 and abs(s.angulo - 90) > 3
                and min(np.hypot(s.x1 - xb, s.y1 - lt.y), np.hypot(s.x2 - xb, s.y2 - lt.y)) < 3]
        if cand:
            gens.append(max(cand, key=lambda s: s.longitud))
    if len(gens) == 2:
        y_v = min(min(g.y1, g.y2) for g in gens)
        return SolidoDetectado(P2(x=round(cx, 2), y=round(cy, 2)), round(R, 2), 0.0, lt.y, round(y_v, 2), "cono")
    return None


def trazas_candidatas(img_rect: np.ndarray, px_mm: float, lt: LineaTierra) -> dict[str, list[Segmento2]]:
    """Rectas inclinadas largas que salen de la LT: posibles trazas de planos.
    {"horizontal": [...] (por debajo de la LT), "vertical": [...] (por encima)}."""
    segs = [s for s in segmentos(img_rect, px_mm, longitud_min_mm=12) if 5 < min(s.angulo, 180 - s.angulo)]
    # unir los trozos alineados de una misma recta
    grupos: list[list[Segmento]] = []
    for s in sorted(segs, key=lambda s: -s.longitud):
        for g in grupos:
            g0 = g[0]
            dif = abs(g0.angulo - s.angulo)
            if min(dif, 180 - dif) < 1.5 and _dist_recta(g0, (s.x1 + s.x2) / 2, (s.y1 + s.y2) / 2) < 1.2:
                g.append(s)
                break
        else:
            grupos.append([s])
    out = {"horizontal": [], "vertical": []}
    for g in grupos:
        pts = np.array([[t.x1, t.y1] for t in g] + [[t.x2, t.y2] for t in g])
        c = pts.mean(axis=0)
        d = np.linalg.svd(pts - c)[2][0]
        t = (pts - c) @ d
        a, b = c + t.min() * d, c + t.max() * d
        if np.linalg.norm(b - a) < 30:
            continue
        cerca_lt = min(abs(a[1] - lt.y), abs(b[1] - lt.y))
        if cerca_lt > 3 or not (lt.x_inicio - 5 <= (a[0] if abs(a[1] - lt.y) < abs(b[1] - lt.y) else b[0]) <= lt.x_fin + 5):
            continue
        lejos = a if abs(a[1] - lt.y) > abs(b[1] - lt.y) else b
        en_lt = b if lejos is a else a
        seg = Segmento2(p1=P2(x=round(float(en_lt[0]), 2), y=round(float(en_lt[1]), 2)),
                        p2=P2(x=round(float(lejos[0]), 2), y=round(float(lejos[1]), 2)))
        out["horizontal" if lejos[1] > lt.y else "vertical"].append(seg)
    return out


def _dist_recta(s: Segmento, x: float, y: float) -> float:
    a, b = np.array([s.x1, s.y1]), np.array([s.x2, s.y2])
    u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    w = np.array([x, y]) - a
    return float(abs(w[0] * u[1] - w[1] * u[0]))


def marcas_de_puntos(img_rect: np.ndarray, px_mm: float, umbral: float = 0.45) -> list[P2]:
    """Puntos dados con la marca de los enunciados (⊕: circulito atravesado por
    una cruz). Se buscan por correlación con plantillas de varios tamaños; una
    letra «o» o un cruce de rectas no se parecen lo bastante."""
    from .preprocesado import binarizar

    b = binarizar(img_rect).astype(np.float32) / 255
    encontrados: list[tuple[float, float, float]] = []
    for radio in (0.9, 1.1, 1.3):
        n = int(round((radio + 1.2) * px_mm))
        t = np.zeros((2 * n + 1, 2 * n + 1), np.float32)
        cv2.circle(t, (n, n), int(round(radio * px_mm)), 1, 1)
        cv2.line(t, (0, n), (2 * n, n), 1, 1)
        cv2.line(t, (n, 0), (n, 2 * n), 1, 1)
        m = cv2.matchTemplate(b, t, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(m > umbral)
        encontrados += [((x + n) / px_mm, (y + n) / px_mm, float(m[y, x])) for x, y in zip(xs, ys)]
    unicas: list[tuple[float, float, float]] = []
    for c in sorted(encontrados, key=lambda c: -c[2]):
        if all(np.hypot(c[0] - u[0], c[1] - u[1]) > 2.0 for u in unicas):
            unicas.append(c)
    return [P2(x=round(x, 2), y=round(y, 2)) for x, y, _ in unicas]


def recorte_rotulo(img_rect: np.ndarray, p: P2, px_mm: float, ancho_mm: float = 16, alto_mm: float = 12) -> np.ndarray:
    """Recorte alrededor de un punto marcado, ampliado, para preguntar al modelo qué rótulo tiene."""
    x0 = int(max((p.x - ancho_mm / 2) * px_mm, 0))
    y0 = int(max((p.y - alto_mm / 2) * px_mm, 0))
    rec = img_rect[y0:int((p.y + alto_mm / 2) * px_mm), x0:int((p.x + ancho_mm / 2) * px_mm)].copy()
    c = (int(p.x * px_mm) - x0, int(p.y * px_mm) - y0)
    cv2.circle(rec, c, int(2.6 * px_mm), (0, 0, 255), 1)  # señala de qué punto se pregunta
    return cv2.resize(rec, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)


def altura_rotulo(img_rect: np.ndarray, marca: P2, px_mm: float) -> float | None:
    """Altura (mm) de la letra que rotula un punto marcado: la mancha de tinta
    más grande junto a la marca, a su izquierda o, si no hay, a su derecha. Sirve
    para distinguir letras altas (b, d, f, h, k, l, t; o con trazo hacia abajo:
    g, j, p, q, y) de letras bajas (a, c, e, m, n...)."""
    from .preprocesado import binarizar

    tinta = binarizar(img_rect)
    alto, ancho = tinta.shape
    y0, y1 = max(int((marca.y - 4.5) * px_mm), 0), min(int((marca.y + 3) * px_mm), alto)
    for xa, xb in ((marca.x - 7, marca.x - 2.2), (marca.x + 2.2, marca.x + 7)):
        x0, x1 = max(int(xa * px_mm), 0), min(int(xb * px_mm), ancho)
        if x1 - x0 < 3 or y1 - y0 < 3:
            continue
        n, _, stats, _ = cv2.connectedComponentsWithStats(tinta[y0:y1, x0:x1], 8)
        manchas = [s for s in stats[1:] if s[4] > 6 and s[3] < 7 * px_mm]  # sin líneas largas
        if manchas:
            return float(max(manchas, key=lambda s: s[4])[3]) / px_mm
    return None


def trazas_paralelas(img_rect: np.ndarray, px_mm: float, lt: LineaTierra, largo_min: float = 30) -> dict[str, list[Segmento2]]:
    """Rectas largas paralelas a la LT (posibles trazas de un plano paralelo a la LT):
    {"vertical": [...] (por encima de la LT), "horizontal": [...] (por debajo)}, de la más
    cercana a la LT a la más lejana. Se descartan la propia LT y lo que queda fuera de su largo."""
    segs = [s for s in segmentos(img_rect, px_mm, longitud_min_mm=12) if min(s.angulo, 180 - s.angulo) < 1.5]
    # unir los trozos de una misma horizontal
    filas: list[list[Segmento]] = []
    for s in sorted(segs, key=lambda s: (s.y1 + s.y2) / 2):
        y = (s.y1 + s.y2) / 2
        for f in filas:
            if abs(y - np.mean([(t.y1 + t.y2) / 2 for t in f])) < 1.0:
                f.append(s)
                break
        else:
            filas.append([s])
    out = {"horizontal": [], "vertical": []}
    for f in filas:
        y = float(np.mean([(t.y1 + t.y2) / 2 for t in f]))
        x0 = min(min(t.x1, t.x2) for t in f)
        x1 = max(max(t.x1, t.x2) for t in f)
        if x1 - x0 < largo_min or abs(y - lt.y) < 3:
            continue
        if x1 < lt.x_inicio - 5 or x0 > lt.x_fin + 5:
            continue
        seg = Segmento2(p1=P2(x=round(x0, 2), y=round(y, 2)), p2=P2(x=round(x1, 2), y=round(y, 2)))
        out["vertical" if y < lt.y else "horizontal"].append(seg)
    out["vertical"].sort(key=lambda s: lt.y - s.p1.y)
    out["horizontal"].sort(key=lambda s: s.p1.y - lt.y)
    return out


def marcas_en_cruz(img_rect: np.ndarray, px_mm: float, umbral: float = 0.5) -> list[P2]:
    """Puntos marcados con una cruz pequeña (+ o ✦): dos trazos cortos que se cortan y
    que acaban enseguida (así no se confunden con el cruce de dos rectas largas)."""
    from .preprocesado import binarizar

    tinta = binarizar(img_rect)
    b = tinta.astype(np.float32) / 255
    alto, ancho = tinta.shape
    encontrados = []
    for brazo in (1.0, 1.4):
        n = int(round(brazo * px_mm))
        t = np.zeros((2 * n + 1, 2 * n + 1), np.float32)
        cv2.line(t, (0, n), (2 * n, n), 1, 1)
        cv2.line(t, (n, 0), (n, 2 * n), 1, 1)
        m = cv2.matchTemplate(b, t, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(m > umbral)
        encontrados += [((x + n) / px_mm, (y + n) / px_mm, float(m[y, x])) for x, y in zip(xs, ys)]

    def hay(xm, ym):
        x, y = int(round(xm * px_mm)), int(round(ym * px_mm))
        if not (0 <= x < ancho and 0 <= y < alto):
            return False
        return bool(tinta[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2].any())

    out: list[tuple[float, float, float]] = []
    for x, y, sc in sorted(encontrados, key=lambda c: -c[2]):
        if any(np.hypot(x - u[0], y - u[1]) < 2.0 for u in out):
            continue
        brazos = all(hay(x + dx, y + dy) for dx, dy in ((0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6)))
        # brazos cortos: a 3 mm del centro, en la dirección de los brazos, ya no hay tinta
        aislada = not any(hay(x + dx, y + dy) for dx, dy in ((3, 0), (-3, 0), (0, 3), (0, -3)))
        if brazos and aislada:
            out.append((x, y, sc))
    return [P2(x=round(x, 2), y=round(y, 2)) for x, y, _ in out]
