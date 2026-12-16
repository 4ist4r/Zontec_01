from .construir import construir_escena
from .pdf import exportar_pdf, exportar_png


def exportar_dxf(*args, **kwargs):
    """Se importa al usarla: en el navegador, ezdxf solo se descarga si se pide el DXF."""
    from .dxf import exportar_dxf as exportar

    return exportar(*args, **kwargs)


__all__ = ["construir_escena", "exportar_dxf", "exportar_pdf", "exportar_png"]
