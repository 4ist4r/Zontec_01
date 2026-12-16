"""Preprocesado con OpenCV: localizar la hoja, enderezarla y medir.

Todas las medidas que salen de aquí están en mm sobre la hoja enderezada
(x desde el borde izquierdo, y desde el borde superior).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from . import A4_MM, PX_POR_MM
from .modelo import LineaTierra


# ---------------------------------------------------------------- carga
def cargar_imagen(origen) -> np.ndarray:
    """Imagen BGR desde una ruta (también con tildes, en Windows) o bytes."""
    if isinstance(origen, (str, Path)):
        datos = np.fromfile(str(origen), dtype=np.uint8)
    else:
        datos = np.frombuffer(origen, dtype=np.uint8)
    img = cv2.imdecode(datos, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("No se ha podido leer la imagen (¿formato no soportado?).")
    return img


def codificar_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise ValueError("No se ha podido codificar la imagen.")
    return buf.tobytes()


# ---------------------------------------------------------------- hoja
def ordenar_esquinas(pts: np.ndarray) -> np.ndarray:
    """Arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda."""
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]],
                    dtype=np.float32)


@dataclass
class HojaDetectada:
    """Cuadrilátero de la hoja en la foto. Un lado no es «real» cuando lo
    corta el borde de la foto (la hoja no se ve entera por ese lado)."""

    esquinas: np.ndarray  # arriba-izq, arriba-der, abajo-der, abajo-izq (px)
    lados_reales: tuple[bool, bool, bool, bool] = (True, True, True, True)  # arriba, derecha, abajo, izquierda

    @property
    def completa(self) -> bool:
        return all(self.lados_reales)


def mascara_papel(img: np.ndarray) -> np.ndarray:
    """Papel: claro y casi sin color. Así se distingue de mesas claras pero
    con tono (beige, madera) y de fondos oscuros."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    v = hsv[..., 2].astype(np.float32)
    claro = v > 0.62 * float(np.percentile(v, 99))
    sin_color = hsv[..., 1] < 22
    m = (claro & sin_color).astype(np.uint8) * 255
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))


def detectar_hoja(img: np.ndarray) -> HojaDetectada | None:
    """La hoja. Primero por color (papel claro y sin color sobre un fondo
    distinto); si así sale cortada o no sale (p. ej. sobre una mesa blanca),
    por sus bordes: las cuatro rectas que forman un rectángulo de proporción A4."""
    por_color = _detectar_hoja_por_color(img)
    if por_color is not None and por_color.completa:
        return por_color
    por_bordes = detectar_hoja_por_bordes(img)
    if por_bordes is not None:
        return por_bordes
    return por_color


def detectar_hoja_por_bordes(img: np.ndarray) -> HojaDetectada | None:
    alto, ancho = img.shape[:2]
    escala = min(1.0, 1000.0 / max(alto, ancho))
    peq = cv2.resize(img, None, fx=escala, fy=escala) if escala < 1 else img.copy()
    h, w = peq.shape[:2]
    gris = cv2.GaussianBlur(cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    bordes = cv2.Canny(gris, 20, 60)
    lineas = cv2.HoughLinesP(bordes, 1, np.pi / 360, threshold=60, minLineLength=int(0.2 * min(h, w)), maxLineGap=20)
    if lineas is None:
        return None
    lineas = np.asarray(lineas).reshape(-1, 4).astype(float)

    def familia(vertical: bool):
        out = []
        for x1, y1, x2, y2 in lineas:
            ang = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180
            es_v = abs(ang - 90) < 25
            if es_v == vertical and (vertical or min(ang, 180 - ang) < 25):
                out.append((x1, y1, x2, y2))
        # agrupar segmentos de la misma recta (por su posición media perpendicular)
        grupos: list[list] = []
        for s in sorted(out, key=lambda s: -np.hypot(s[2] - s[0], s[3] - s[1])):
            pos = (s[0] + s[2]) / 2 if vertical else (s[1] + s[3]) / 2
            for g in grupos:
                if abs(g[0] - pos) < 0.02 * max(h, w):
                    g[1].append(s)
                    break
            else:
                grupos.append([pos, [s]])
        rectas = []
        for pos, segs in grupos[:10]:
            pts = np.array([[s[0], s[1]] for s in segs] + [[s[2], s[3]] for s in segs])
            c = pts.mean(axis=0)
            d = np.linalg.svd(pts - c)[2][0]
            rectas.append((pos, c, d))
        return sorted(rectas, key=lambda r: r[0])

    hs, vs = familia(False), familia(True)
    if len(hs) < 2 or len(vs) < 2:
        return None

    def corte(r1, r2):
        (_, c1, d1), (_, c2, d2) = r1, r2
        m = np.array([d1, -d2]).T
        if abs(np.linalg.det(m)) < 1e-9:
            return None
        t = np.linalg.solve(m, c2 - c1)[0]
        return c1 + t * d1

    def apoyo(p, q) -> float:
        n = 60
        pts = [p + (q - p) * k / (n - 1) for k in range(n)]
        dil = cv2.dilate(bordes, np.ones((5, 5), np.uint8))
        return float(np.mean([dil[int(np.clip(y, 0, h - 1)), int(np.clip(x, 0, w - 1))] > 0 for x, y in pts]))

    mejor, mejor_puntos = None, 0.0
    for i in range(len(hs)):
        for j in range(i + 1, len(hs)):
            for k in range(len(vs)):
                for m_ in range(k + 1, len(vs)):
                    esq = [corte(hs[i], vs[k]), corte(hs[i], vs[m_]), corte(hs[j], vs[m_]), corte(hs[j], vs[k])]
                    if any(e is None for e in esq):
                        continue
                    esq = np.array(esq)
                    if (esq[:, 0] < -0.05 * w).any() or (esq[:, 0] > 1.05 * w).any() or \
                            (esq[:, 1] < -0.05 * h).any() or (esq[:, 1] > 1.05 * h).any():
                        continue
                    area = cv2.contourArea(esq.astype(np.float32))
                    if area < 0.2 * h * w:
                        continue
                    lados = [np.linalg.norm(esq[(t + 1) % 4] - esq[t]) for t in range(4)]
                    prop = max(lados[0] + lados[2], lados[1] + lados[3]) / min(lados[0] + lados[2], lados[1] + lados[3])
                    if not 1.25 < prop < 1.6:
                        continue
                    soporte = np.mean([apoyo(esq[t], esq[(t + 1) % 4]) for t in range(4)])
                    # en una foto de frente las esquinas de la hoja son casi rectas
                    v = [(esq[(t + 1) % 4] - esq[t]) / max(lados[t], 1e-9) for t in range(4)]
                    torcida = max(abs(np.degrees(np.arcsin(np.clip(v[t] @ v[(t + 1) % 4], -1, 1)))) for t in range(4))
                    puntos = soporte * area * (1 - abs(prop - 1.414)) * max(0.0, 1 - torcida / 30)
                    if soporte > 0.55 and puntos > mejor_puntos:
                        mejor, mejor_puntos = esq, puntos
    if mejor is None:
        return None
    return HojaDetectada(ordenar_esquinas(mejor / escala))


def _detectar_hoja_por_color(img: np.ndarray) -> HojaDetectada | None:
    """La hoja: la región de papel más grande, aproximada por un cuadrilátero.
    None si la foto es solo la hoja (escaneo) y no hay contorno que buscar."""
    alto, ancho = img.shape[:2]
    escala = min(1.0, 1000.0 / max(alto, ancho))
    peq = cv2.resize(img, None, fx=escala, fy=escala) if escala < 1 else img.copy()
    mascara = mascara_papel(peq)
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contornos:
        return None
    c = max(contornos, key=cv2.contourArea)
    area_img = peq.shape[0] * peq.shape[1]
    if cv2.contourArea(c) < 0.15 * area_img or cv2.contourArea(c) > 0.985 * area_img:
        return None
    casco = cv2.convexHull(c)
    try:
        aprox = cv2.approxPolyN(casco, 4)
    except cv2.error:
        aprox = cv2.approxPolyDP(casco, 0.02 * cv2.arcLength(casco, True), True)
    if len(np.asarray(aprox).reshape(-1, 2)) != 4:
        aprox = cv2.boxPoints(cv2.minAreaRect(c))
    esq = ordenar_esquinas(np.asarray(aprox, dtype=np.float32).reshape(4, 2))
    h, w = peq.shape[:2]
    tol = 0.012 * max(h, w)

    def en_borde(a, b) -> bool:
        return ((a[1] < tol and b[1] < tol) or (a[0] > w - 1 - tol and b[0] > w - 1 - tol)
                or (a[1] > h - 1 - tol and b[1] > h - 1 - tol) or (a[0] < tol and b[0] < tol))

    lados = tuple(not en_borde(esq[i], esq[(i + 1) % 4]) for i in range(4))
    return HojaDetectada(esq / escala, lados)


def rectificar(img: np.ndarray, hoja: "HojaDetectada | np.ndarray | None", px_mm: float = PX_POR_MM,
               rotacion: int = 0) -> np.ndarray:
    """Endereza la hoja a A4 (vertical 210 × 297 mm o apaisada 297 × 210 mm,
    según la foto) a px_mm píxeles por mm. Si la foto corta la hoja por dos
    lados opuestos, la escala sale de la distancia entre los otros dos (los
    bordes reales del papel) y la parte cortada queda tal cual se ve.
    rotacion: 0, 90, 180 o 270 grados (si la foto está girada)."""
    if isinstance(hoja, np.ndarray):
        hoja = HojaDetectada(hoja)
    if rotacion:
        giro = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}
        if rotacion not in giro:
            raise ValueError("La rotación debe ser 0, 90, 180 o 270.")
        if hoja is not None:
            # los lados reales giran con la foto
            k = rotacion // 90
            lados = tuple(hoja.lados_reales[(i - k) % 4] for i in range(4))
            hoja = HojaDetectada(ordenar_esquinas(_girar_puntos(hoja.esquinas, img.shape, rotacion)), lados)
        img = cv2.rotate(img, giro[rotacion])
    alto, ancho = img.shape[:2]
    if hoja is None:
        hoja = HojaDetectada(np.array([[0, 0], [ancho - 1, 0], [ancho - 1, alto - 1], [0, alto - 1]], np.float32))
    e = ordenar_esquinas(hoja.esquinas)
    w_px = (np.linalg.norm(e[1] - e[0]) + np.linalg.norm(e[2] - e[3])) / 2
    h_px = (np.linalg.norm(e[3] - e[0]) + np.linalg.norm(e[2] - e[1])) / 2
    arriba, derecha, abajo, izquierda = hoja.lados_reales
    apaisada = w_px > h_px
    w_mm, h_mm = (A4_MM[1], A4_MM[0]) if apaisada else A4_MM
    if (arriba and abajo) and not (derecha and izquierda):
        w_mm = h_mm * w_px / h_px  # escala por la altura real del papel
    elif (derecha and izquierda) and not (arriba and abajo):
        h_mm = w_mm * h_px / w_px
    w, h = int(round(w_mm * px_mm)), int(round(h_mm * px_mm))
    destino = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], np.float32)
    m = cv2.getPerspectiveTransform(e, destino)
    return cv2.warpPerspective(img, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def _girar_puntos(pts: np.ndarray, forma, rotacion: int) -> np.ndarray:
    alto, ancho = forma[:2]
    out = []
    for x, y in np.asarray(pts).reshape(-1, 2):
        if rotacion == 90:
            out.append((alto - 1 - y, x))
        elif rotacion == 180:
            out.append((ancho - 1 - x, alto - 1 - y))
        else:  # 270
            out.append((y, ancho - 1 - x))
    return np.array(out, np.float32)


# ---------------------------------------------------------------- trazos
def binarizar(img: np.ndarray) -> np.ndarray:
    """Trazos en blanco sobre fondo negro (tolerante a sombras e iluminación)."""
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 12)


@dataclass
class Segmento:
    x1: float
    y1: float
    x2: float
    y2: float  # mm

    @property
    def longitud(self) -> float:
        return float(np.hypot(self.x2 - self.x1, self.y2 - self.y1))

    @property
    def angulo(self) -> float:
        """Ángulo en grados, en [0, 180)."""
        return float(np.degrees(np.arctan2(self.y2 - self.y1, self.x2 - self.x1)) % 180.0)


def segmentos(img_rect: np.ndarray, px_mm: float = PX_POR_MM, longitud_min_mm: float = 6.0,
              hueco_mm: float = 1.2) -> list[Segmento]:
    binaria = binarizar(img_rect)
    lineas = cv2.HoughLinesP(binaria, 1, np.pi / 720, threshold=int(longitud_min_mm * px_mm * 0.8),
                             minLineLength=int(longitud_min_mm * px_mm), maxLineGap=int(hueco_mm * px_mm))
    if lineas is None:
        return []
    return [Segmento(*(float(v) / px_mm for v in l)) for l in np.asarray(lineas).reshape(-1, 4)]


# ---------------------------------------------------------------- línea de tierra
def _candidatas_lt(img_rect: np.ndarray, px_mm: float, tol_ang: float):
    """Rectas casi horizontales largas (agrupando los segmentos alineados) y
    los trazos cortos que pueden ser las marcas de la LT.
    Cada candidata: (y_media, x_inicio, x_fin, angulo_grados)."""
    alto_mm = img_rect.shape[0] / px_mm
    segs = segmentos(img_rect, px_mm, longitud_min_mm=3.0, hueco_mm=1.5)

    def ang(s):  # con signo, en (-90, 90]
        a = s.angulo
        return a - 180 if a > 90 else a

    horizontales = [s for s in segs if abs(ang(s)) < tol_ang
                    and 6 < (s.y1 + s.y2) / 2 < alto_mm - 6]  # fuera de los bordes del papel
    xc = img_rect.shape[1] / px_mm / 2
    grupos: list[list[Segmento]] = []
    for s in sorted((s for s in horizontales if s.longitud >= 15), key=lambda s: -s.longitud):
        m = np.tan(np.radians(ang(s)))
        y_c = s.y1 + m * (xc - s.x1)
        for g in grupos:
            if abs(g[0][0] - y_c) <= 1.5 and abs(g[0][1] - ang(s)) <= 1.0:
                g[1].append(s)
                break
        else:
            grupos.append([(y_c, ang(s)), [s]])
    candidatas = []
    for (_, _), g in grupos:
        xs = np.array([[t.x1, t.y1] for t in g] + [[t.x2, t.y2] for t in g])
        x0, x1 = float(xs[:, 0].min()), float(xs[:, 0].max())
        # la LT es un trazo continuo: tiene que haber algún tramo largo (el texto no lo tiene)
        if x1 - x0 < 80 or sum(t.longitud for t in g) < 0.6 * (x1 - x0) or max(t.longitud for t in g) < 40:
            continue
        pend, orden = np.polyfit(xs[:, 0], xs[:, 1], 1)
        candidatas.append((float(pend * (x0 + x1) / 2 + orden), x0, x1, float(np.degrees(np.arctan(pend)))))
    cortos = [s for s in horizontales if 2.5 <= s.longitud <= 16]
    return candidatas, cortos


def _marcas(c, cortos) -> int:
    """Cuántos extremos de la candidata tienen un trazo corto paralelo justo debajo."""
    y, x0, x1, angulo = c
    m = np.tan(np.radians(angulo))
    n = 0
    for xe in (x0, x1):
        ye = y + m * (xe - (x0 + x1) / 2)
        if any(0.6 <= (min(k.y1, k.y2) - ye) <= 4.0
               and min(abs(k.x1 - xe), abs(k.x2 - xe), abs((k.x1 + k.x2) / 2 - xe)) <= 25 for k in cortos):
            n += 1
    return n


def _mejor_lt(img_rect, px_mm, tol_ang):
    candidatas, cortos = _candidatas_lt(img_rect, px_mm, tol_ang)
    tinta = binarizar(img_rect) > 0
    # una línea de texto también parece una recta larga con trazos debajo; la LT, en cambio,
    # tiene papel en blanco a los dos lados (salvo los dibujos que la cruzan)
    candidatas = [c for c in candidatas if _densidad_alrededor(c, tinta, px_mm) < 0.06]
    if not candidatas:
        return None
    return max(candidatas, key=lambda c: (_marcas(c, cortos), c[2] - c[1]))


def _densidad_alrededor(c, tinta: np.ndarray, px_mm: float) -> float:
    """Fracción de tinta en dos franjas paralelas a la recta, de 1,5 a 4 mm a cada lado."""
    y, x0, x1, angulo = c
    m = np.tan(np.radians(angulo))
    alto, ancho = tinta.shape
    xs = np.arange(int(x0 * px_mm) + int(20 * px_mm), int(x1 * px_mm) - int(20 * px_mm), 2)
    if len(xs) < 10:
        xs = np.arange(int(x0 * px_mm), int(x1 * px_mm), 2)
    total, con_tinta = 0, 0
    for d in np.arange(1.5, 4.01, 0.5):
        for signo in (-1, 1):
            ys = ((y + m * (xs / px_mm - (x0 + x1) / 2) + signo * d) * px_mm).astype(int)
            ok = (ys >= 0) & (ys < alto) & (xs < ancho)
            total += int(ok.sum())
            con_tinta += int(tinta[ys[ok], xs[ok]].sum())
    return con_tinta / max(total, 1)


def detectar_lt(img_rect: np.ndarray, px_mm: float = PX_POR_MM) -> LineaTierra | None:
    """La LT es una recta horizontal larga con dos trazos cortos paralelos
    junto a sus extremos. Entre varias horizontales largas (trazas paralelas a
    la LT, proyecciones de rectas horizontales...) se elige la que tiene esos
    trazos; si ninguna los tiene, la más larga. Se ignoran los bordes del papel."""
    mejor = _mejor_lt(img_rect, px_mm, tol_ang=1.5)
    if mejor is None:
        return None
    y, x0, x1, _ = mejor
    return LineaTierra(y=round(y, 2), x_inicio=round(x0, 2), x_fin=round(x1, 2))


def enderezar_por_lt(img_rect: np.ndarray, px_mm: float = PX_POR_MM) -> tuple[np.ndarray, float]:
    """Gira la hoja para que la LT quede exactamente horizontal (corrige lo que
    no ha podido corregir la perspectiva, p. ej. con la hoja cortada en la foto).
    Devuelve la imagen y el giro aplicado en grados."""
    mejor = _mejor_lt(img_rect, px_mm, tol_ang=6.0)
    if mejor is None or abs(mejor[3]) < 0.1:
        return img_rect, 0.0
    y, x0, x1, angulo = mejor
    centro = ((x0 + x1) / 2 * px_mm, y * px_mm)
    m = cv2.getRotationMatrix2D(centro, angulo, 1.0)
    alto, ancho = img_rect.shape[:2]
    return cv2.warpAffine(img_rect, m, (ancho, alto), flags=cv2.INTER_CUBIC,
                          borderValue=(255, 255, 255)), angulo


# ---------------------------------------------------------------- ayuda visual para el modelo
def con_cuadricula(img_rect: np.ndarray, px_mm: float = PX_POR_MM, paso_mm: int = 10) -> np.ndarray:
    """Copia de la hoja con una cuadrícula milimetrada tenue y las cotas cada
    20 mm en los bordes, para que el modelo de visión dé posiciones en mm."""
    out = img_rect.copy()
    capa = out.copy()
    alto, ancho = out.shape[:2]
    color = (230, 170, 60)  # azul claro (BGR)
    ancho_mm, alto_mm = ancho / px_mm, alto / px_mm
    for mm in range(0, int(ancho_mm) + 1, paso_mm):
        x = int(round(mm * px_mm))
        cv2.line(capa, (x, 0), (x, alto - 1), color, 1)
    for mm in range(0, int(alto_mm) + 1, paso_mm):
        y = int(round(mm * px_mm))
        cv2.line(capa, (0, y), (ancho - 1, y), color, 1)
    out = cv2.addWeighted(capa, 0.45, out, 0.55, 0)
    fuente = cv2.FONT_HERSHEY_SIMPLEX
    for mm in range(0, int(ancho_mm) + 1, 20):
        x = int(round(mm * px_mm))
        for y in (12, alto - 4):
            cv2.putText(out, str(mm), (x + 2, y), fuente, 0.35, (200, 90, 0), 1, cv2.LINE_AA)
    for mm in range(0, int(alto_mm) + 1, 20):
        y = int(round(mm * px_mm))
        for x in (2, ancho - 28):
            cv2.putText(out, str(mm), (x, y - 2), fuente, 0.35, (200, 90, 0), 1, cv2.LINE_AA)
    return out
