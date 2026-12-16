"""Propone qué es cada marca y cada recta de la lámina comparando las letras escritas al lado con las que el
enunciado dice que tiene que haber. Sin modelos: cada letra se compara con su dibujo en varias tipografías.

Es una propuesta para que el alumno la confirme: lleva una confianza, y lo dudoso se deja sin proponer."""

from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np

N = 28  # lado de la rejilla en que se comparan las letras


# ---------------------------------------------------------------- letras
def _normal(m: np.ndarray) -> np.ndarray:
    """Mancha → rejilla N×N centrada, conservando la proporción."""
    h, w = m.shape
    k = (N - 4) / max(h, w)
    p = cv2.resize(m.astype(np.float32), (max(1, round(w * k)), max(1, round(h * k))), interpolation=cv2.INTER_AREA)
    out = np.zeros((N, N), np.float32)
    y, x = (N - p.shape[0]) // 2, (N - p.shape[1]) // 2
    out[y:y + p.shape[0], x:x + p.shape[1]] = p
    out = cv2.GaussianBlur(out, (5, 5), 1.1)
    return out / (np.linalg.norm(out) or 1)


@lru_cache(maxsize=None)
def _patrones(letra: str) -> tuple:
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath

    out = []
    for familia, estilo, peso in (("DejaVu Sans", "normal", "normal"), ("DejaVu Sans", "oblique", "normal"),
                                  ("DejaVu Serif", "italic", "normal"), ("DejaVu Sans", "normal", "bold")):
        pol = TextPath((0, 0), letra, size=60, prop=FontProperties(family=familia, style=estilo, weight=peso)).to_polygons()
        if not pol:
            continue
        pts = np.vstack(pol)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        lienzo = np.zeros((int(hi[1] - lo[1]) + 3, int(hi[0] - lo[0]) + 3), np.uint8)
        cv2.fillPoly(lienzo, [np.round(np.c_[p[:, 0] - lo[0] + 1, hi[1] - p[:, 1] + 1]).astype(np.int32) for p in pol], 1)
        out.append(_normal(lienzo))
        # las letras de palo seco de los exámenes son más estrechas que DejaVu
        out.append(_normal(cv2.resize(lienzo, None, fx=0.8, fy=1, interpolation=cv2.INTER_NEAREST)))
    return tuple(out)


def parecido(mancha: np.ndarray, letra: str) -> float:
    m = _normal(mancha)
    return max((float((m * p).sum()) for p in _patrones(letra)), default=0.0)


def manchas(gris: np.ndarray, px_mm: float) -> list[dict]:
    """Manchas del tamaño de una letra: posición (mm) y su dibujo."""
    b = cv2.adaptiveThreshold(gris, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, int(8 * px_mm) | 1, 14)
    n, lab, st, _ = cv2.connectedComponentsWithStats(b, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if 1.2 * px_mm < h < 5.5 * px_mm and 0.4 * px_mm < w < 5 * px_mm and a > 0.12 * px_mm**2:
            out.append({"x0": x / px_mm, "y0": y / px_mm, "x1": (x + w) / px_mm, "y1": (y + h) / px_mm,
                        "m": (lab[y:y + h, x:x + w] == i).astype(np.uint8)})
    return out


def _zona_de_texto(letras: list[dict]) -> list[bool]:
    """Letras que forman parte de un renglón (el enunciado, la puntuación), no rótulos sueltos."""
    c = np.array([[(m["x0"] + m["x1"]) / 2, m["y1"]] for m in letras]).reshape(-1, 2)
    return [int(((abs(c[:, 1] - y) < 1.3) & (abs(c[:, 0] - x) < 14)).sum()) >= 6 for x, y in c]


# ---------------------------------------------------------------- propuesta
def proponer_marcas(gris: np.ndarray, px_mm: float, lt: dict | None, marcas: list[dict], lineas: list[dict],
                    elementos: list[dict]) -> dict[str, dict]:
    """{"A.h": {"x", "y", "confianza"}, "P.v": {"x1", ..., "confianza"}} con lo que se ha reconocido."""
    if lt is None:
        return {}
    letras = manchas(gris, px_mm)
    es_texto = _zona_de_texto(letras) if letras else []
    renglones = [m for m, t in zip(letras, es_texto) if t]
    letras = [m for m, t in zip(letras, es_texto) if not t]
    # el dibujo empieza por debajo del enunciado
    hasta = max((m["y1"] for m in renglones if m["y1"] < lt["y"] - 10), default=0)
    y_lt = lt["y"]
    out: dict[str, dict] = {}
    puntos = [e for e in elementos if e["tipo"] == "punto"]
    rectas = [e for e in elementos if e["tipo"] == "recta"]

    def lado(y: float, en: str) -> float:
        """0 si está donde le toca (alzado por encima de la LT, planta y abatidos por debajo)."""
        if abs(y - y_lt) < 1.2:
            return 0.0 if en == "v" else 0.3  # en la LT: casi siempre es una proyección vertical (cota 0)
        return 0.0 if (y < y_lt) == (en == "v") else 1.0

    def cerca(m: dict, x: float, y: float) -> float:
        return float(np.hypot(max(m["x0"] - x, x - m["x1"], 0), max(m["y0"] - y, y - m["y1"], 0)))

    # ---- puntos: cada marca, con las letras que tiene a menos de 5 mm
    vecinas = []
    en_texto = []
    for p in marcas:
        en_texto.append(any(cerca(m, p["x"], p["y"]) < 2 for m in renglones) or p["y"] < hasta)
        propias = [m for m in letras if cerca(m, p["x"], p["y"]) < 5 and not (m["x0"] < p["x"] < m["x1"] and m["y0"] < p["y"] < m["y1"])]
        vecinas.append(sorted(propias, key=lambda m: cerca(m, p["x"], p["y"]))[:5])
    coste = np.full((len(puntos), len(marcas)), 9.0)
    for i, e in enumerate(puntos):
        letra = e["rotulo"].strip("()′'")[:1]
        for j, p in enumerate(marcas):
            if not vecinas[j]:  # una marca sin letra reconocible: solo si no hay nada mejor y cuadra con la otra proyección
                if not en_texto[j]:
                    coste[i, j] = 0.47 + lado(p["y"], e["clave"].split(".")[1])
                continue
            s = max(parecido(m["m"], letra) - 0.02 * cerca(m, p["x"], p["y"]) for m in vecinas[j])
            coste[i, j] = 1 - s + lado(p["y"], e["clave"].split(".")[1])
    for i, j in _asignar(coste, puntos, marcas):
        out[puntos[i]["clave"]] = {"x": marcas[j]["x"], "y": marcas[j]["y"], "confianza": round(float(1 - coste[i, j]), 2)}

    # ---- rectas y trazas: la letra está junto a uno de sus extremos (o a lo largo de ella)
    coste = np.full((len(rectas), len(lineas)), 9.0)
    for j, s in enumerate(lineas):
        a, b = np.array([s["x1"], s["y1"]]), np.array([s["x2"], s["y2"]])
        largo = float(np.linalg.norm(b - a))
        if largo < 10:
            continue
        u = (b - a) / largo
        cercanas = []
        for m in letras:
            c = np.array([(m["x0"] + m["x1"]) / 2, (m["y0"] + m["y1"]) / 2])
            t = float(np.clip((c - a) @ u, 0, largo))
            d = float(np.linalg.norm(c - a - t * u))
            if d < 7:
                cercanas.append((m, d, min(t, largo - t)))
        fin = a if abs(a[1] - y_lt) > abs(b[1] - y_lt) else b
        toca = min(abs(a[1] - y_lt), abs(b[1] - y_lt)) < 2.5
        paralela = abs(u[1]) < 0.02
        for i, e in enumerate(rectas):
            en, letra = e["clave"].split(".")[1], e["rotulo"].strip("()′'")[:1]
            if not cercanas:
                continue
            q = max(parecido(m["m"], letra) - 0.015 * d - 0.004 * min(f, 25) for m, d, f in cercanas)
            c = 1 - q + lado(fin[1], en)
            if e["de"] == "plano" and not toca:
                c += 0.05 if paralela else 0.5
            coste[i, j] = c - 0.0006 * min(largo, 120)
    for i, j in _asignar(coste, rectas, lineas):
        out[rectas[i]["clave"]] = {**{k: lineas[j][k] for k in ("x1", "y1", "x2", "y2")}, "confianza": round(float(1 - coste[i, j]), 2)}
    return {k: v for k, v in out.items() if v["confianza"] > 0.42}


def _asignar(coste: np.ndarray, elementos: list[dict], sitios: list[dict]):
    """Reparto de menor coste. Dos puntos pueden compartir marca (e≡f), con una penalización; las dos proyecciones
    de un mismo punto tienen que estar en la misma línea de referencia."""
    n = len(elementos)
    opciones = [[j for j in np.argsort(coste[i])[:7] if coste[i, j] < 0.6] for i in range(n)]
    mejor = {"c": float("inf"), "r": []}

    def seguir(i: int, total: float, hecho: list):
        if total >= mejor["c"]:
            return
        if i == n:
            mejor.update(c=total, r=list(hecho))
            return
        nombre = elementos[i]["clave"].split(".")[0]
        for j in opciones[i]:
            extra = sum(0.2 if coste[i, j] < 0.2 else 0.35 for _, k in hecho if k == j)
            if "x" in sitios[j]:
                for h, k in hecho:
                    if elementos[h]["clave"].split(".")[0] == nombre and not elementos[i]["clave"].endswith(".a"):
                        extra += min(1.0, max(0.0, abs(sitios[k]["x"] - sitios[j]["x"]) - 1) * 0.3)
            seguir(i + 1, total + coste[i, j] + extra, hecho + [(i, j)])
        seguir(i + 1, total + 0.6, hecho)

    seguir(0, 0.0, [])
    return mejor["r"]
