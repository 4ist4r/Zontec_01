"""Errores del núcleo. Ninguna primitiva devuelve un resultado inventado:
si el caso no tiene solución única, se lanza una de estas excepciones."""


class DiedricoError(Exception):
    """Base de todos los errores del programa."""


class DatosInvalidos(DiedricoError):
    """Los datos de entrada están mal formados o son incoherentes."""


class CasoDegenerado(DiedricoError):
    """La operación no tiene solución única (paralelos, coincidentes, alineados...)."""


class OperacionNoSoportada(DiedricoError):
    """El ejercicio pide algo que no se puede expresar con las primitivas actuales."""
