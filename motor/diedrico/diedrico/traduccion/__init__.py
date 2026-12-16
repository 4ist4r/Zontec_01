"""Traducción del enunciado a una cadena de pasos.

Primero se prueban reglas para los enunciados típicos (PEvAU Andalucía y
láminas de clase). Si ninguna encaja, puede proponer los pasos un modelo de
lenguaje. Toda propuesta se valida con el motor antes de dársela al usuario,
que la confirma.
"""

from .modelo import proponer, proponer_con_modelo, validar  # noqa: F401
from .reglas import Propuesta, proponer_por_reglas  # noqa: F401
