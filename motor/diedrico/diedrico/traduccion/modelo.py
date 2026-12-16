"""Propuesta de pasos con un modelo de lenguaje, para enunciados que ninguna
regla reconoce. El modelo solo puede usar operaciones del catálogo y su
propuesta se valida con el motor: si no se puede resolver, se dice."""

from __future__ import annotations

import json

from ..geometria.errores import DiedricoError
from ..motor import CATALOGO, describir_catalogo, resolver
from .reglas import Propuesta

PROMPT_PASOS = """\
Eres profesor de Dibujo Técnico (sistema diédrico, Bachillerato). Tienes que convertir el enunciado
de un ejercicio en una cadena de operaciones de un programa que lo resuelve.

Enunciado:
{enunciado}

Datos ya definidos (nombre: tipo):
{datos}

Operaciones disponibles (nombre(tipos de los argumentos) — descripción):
{catalogo}

Reglas:
- Usa SOLO estas operaciones. Si el ejercicio pide algo que no se puede hacer con ellas, no lo inventes:
  explícalo en "no_se_puede".
- Cada paso tiene un "id" nuevo (será su rótulo en la lámina), la operación "op" y sus "args": nombres de
  datos o de pasos anteriores, "PH", "PV" o "LT", campos como "d.pie" o "R.punto", números (alturas,
  grados, nº de lados) o coordenadas [x, y, z].
- Las opciones (p. ej. {{"lado": "primer_diedro"}}, {{"sentido": "arriba"}}, {{"metodo": "giro_vertical"}})
  van en "opciones" como texto JSON, o "{{}}" si no hay.
- "resultados": los ids que se dibujan como solución (lo que pide el enunciado).
- "ocultar": ids intermedios que no conviene dibujar (polígono base de un poliedro, abatimientos).
"""


def _esquema() -> dict:
    arg = {"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "array", "items": {"type": "number"}}]}
    # topes de tamaño, como en la lectura: que el modelo local no pueda alargarse sin fin
    texto = lambda n: {"type": "string", "maxLength": n}  # noqa: E731
    paso = {"type": "object", "additionalProperties": False, "required": ["id", "op", "args", "opciones"],
            "properties": {"id": texto(12), "op": {"type": "string", "enum": sorted(CATALOGO)},
                           "args": {"type": "array", "maxItems": 6, "items": arg}, "opciones": texto(120)}}
    return {"type": "object", "additionalProperties": False,
            "required": ["pasos", "resultados", "ocultar", "explicacion", "no_se_puede"],
            "properties": {"pasos": {"type": "array", "maxItems": 20, "items": paso},
                           "resultados": {"type": "array", "maxItems": 20, "items": texto(12)},
                           "ocultar": {"type": "array", "maxItems": 20, "items": texto(12)},
                           "explicacion": texto(400),
                           "no_se_puede": texto(300)}}


def proponer_con_modelo(ejercicio: dict, backend, progreso=None) -> Propuesta:
    datos = "\n".join(f"- {n}: {s.get('tipo')}" for n, s in ejercicio.get("datos", {}).items())
    prompt = PROMPT_PASOS.format(enunciado=ejercicio.get("enunciado", ""), datos=datos or "(ninguno)",
                                 catalogo=describir_catalogo())
    import inspect

    if progreso is not None and "progreso" in inspect.signature(backend.leer).parameters:
        respuesta = backend.leer(None, prompt, _esquema(), progreso=progreso, clave="pasos")
    else:
        respuesta = backend.leer(None, prompt, _esquema())
    pasos = []
    for p in respuesta.get("pasos", []):
        paso = {"id": p["id"], "op": p["op"], "args": p["args"], "descripcion": "Propuesto por el modelo"}
        try:
            opciones = json.loads(p.get("opciones") or "{}")
        except json.JSONDecodeError:
            opciones = {}
        if opciones:
            paso["opciones"] = opciones
        pasos.append(paso)
    propuesta = Propuesta(pasos, list(respuesta.get("resultados", [])), list(respuesta.get("ocultar", [])),
                          [respuesta.get("explicacion", "")] if respuesta.get("explicacion") else [],
                          [respuesta["no_se_puede"]] if respuesta.get("no_se_puede") else [])
    return validar(ejercicio, propuesta)


def validar(ejercicio: dict, propuesta: Propuesta) -> Propuesta:
    """Resuelve la propuesta y anota el error si no se puede (no se corrige sola)."""
    if not propuesta.pasos:
        propuesta.error = "No se ha reconocido ningún apartado del enunciado."
        return propuesta
    try:
        res = resolver(propuesta.aplicar(ejercicio))
    except (DiedricoError, ValueError, KeyError, TypeError) as exc:
        propuesta.error = str(exc)
        return propuesta
    if not res.ok:
        propuesta.error = f"{len(res.fallos)} comprobaciones numéricas fallidas"
    return propuesta


def _mejor(ejercicio: dict, por_reglas: Propuesta) -> Propuesta:
    """Cuando las reglas no lo cubren todo: el intérprete por piezas. Si lo resuelve entero, se usa; si se queda
    a medias, solo cuando los datos van escritos en el enunciado y las reglas no han sacado nada."""
    from .interprete import interpretar

    otra = interpretar(ejercicio)
    if otra is None or validar(ejercicio, otra).error:
        return por_reglas
    if not otra.sin_reconocer or (not ejercicio.get("datos") and (por_reglas.error or not por_reglas.pasos
                                                                 or len(otra.sin_reconocer) < len(por_reglas.sin_reconocer))):
        return otra
    return por_reglas


def proponer(ejercicio: dict, backend=None, progreso=None) -> Propuesta:
    """Reglas primero; si no reconocen nada (o se quedan cortas) y hay modelo,
    se le pide la cadena completa y se elige la que se resuelve."""
    from .reglas import normalizar, proponer_por_reglas
    from .revision import revisar

    por_reglas = validar(ejercicio, proponer_por_reglas(ejercicio))
    if por_reglas.pasos and not ejercicio.get("datos"):
        # con los datos en el texto se puede comprobar que se contesta a todo y se usan todos
        texto = normalizar(ejercicio.get("enunciado", ""))
        por_reglas.sin_reconocer = list(dict.fromkeys(por_reglas.sin_reconocer + revisar(texto, por_reglas.datos, por_reglas.pasos)))
    if por_reglas.error or por_reglas.sin_reconocer or not por_reglas.pasos:
        por_reglas = _mejor(ejercicio, por_reglas)
    if backend is None or (por_reglas.pasos and not por_reglas.sin_reconocer and por_reglas.error is None):
        return por_reglas
    try:
        por_modelo = proponer_con_modelo(ejercicio, backend, progreso)
    except Exception as exc:  # el modelo no responde: nos quedamos con las reglas
        por_reglas.explicacion.append(f"No se ha podido consultar al modelo: {exc}")
        return por_reglas
    if por_modelo.error is None and por_modelo.pasos:
        por_modelo.explicacion.insert(0, "Pasos propuestos por el modelo (ninguna regla cubría todo el enunciado).")
        return por_modelo
    por_reglas.explicacion.append(f"El modelo propuso otra cadena, pero no se puede resolver: {por_modelo.error}")
    return por_reglas
