from .abatimiento import Abatimiento, abatir_plano, abatir_punto, desabatir_punto
from .angulos import (
    Angulo,
    angulo_planos,
    angulo_recta_plano,
    angulo_rectas,
    plano_por_recta_con_angulo,
    recta_en_plano_con_angulo,
)
from .cambio_plano import (
    ProyeccionCambio,
    SistemaCambio,
    cambio_plano_horizontal,
    cambio_plano_vertical,
    proyectar_en_cambio,
)
from .construccion import (
    plano_frontal,
    plano_horizontal,
    plano_paralelo_lt,
    plano_paralelo_lt_por_recta,
    plano_por_punto_y_normal,
    plano_por_recta_de_maxima_inclinacion,
    plano_por_recta_de_maxima_pendiente,
    punto_medio,
    plano_por_recta_y_direccion,
    plano_por_recta_y_punto,
    plano_por_trazas,
    plano_por_tres_puntos,
    plano_proyectante,
    recta_por_dos_puntos,
    recta_por_punto_y_direccion,
)
from .distancias import (
    Distancia,
    DistanciaPuntoPlano,
    distancia_entre_puntos,
    distancia_planos_paralelos,
    distancia_punto_plano,
    distancia_punto_punto,
    distancia_punto_recta,
    distancia_recta_plano_paralelos,
    distancia_rectas,
    perpendicular_comun,
)
from .figuras import (
    LADOS,
    Poliedro,
    Poligono,
    PoligonoAbatido,
    Seccion,
    abatir_poligono,
    area,
    centroide,
    piramide_recta,
    plano_del_poligono,
    poligono,
    es_regular,
    hexaedro_regular,
    octaedro_regular,
    piramide_oblicua,
    poligono_regular,
    poligono_regular_por_centro,
    poligono_regular_por_diagonal,
    prisma_oblicuo,
    tetraedro_regular,
    prisma_recto,
    seccion_plana,
)
from .giros import VerdaderaMagnitud, girar_plano, girar_punto, girar_recta, verdadera_magnitud_por_giro
from .intersecciones import interseccion_planos, interseccion_recta_plano
from .paralelismo import (
    plano_paralelo_por_punto,
    plano_por_punto_paralelo_a_rectas,
    plano_por_recta_paralelo_a_recta,
    planos_paralelos,
    recta_paralela_a_plano,
    recta_paralela_por_punto,
    rectas_paralelas,
)
from .perpendicularidad import (
    pie_perpendicular_a_recta,
    plano_perpendicular_a_recta_por_punto,
    plano_por_recta_perpendicular_a_plano,
    planos_perpendiculares,
    recta_perpendicular_a_plano,
    recta_perpendicular_a_plano_por_punto,
    recta_perpendicular_a_recta_por_punto,
    rectas_perpendiculares,
)
from .pertenencia import (
    pertenece_punto_plano,
    pertenece_punto_recta,
    planos_coinciden,
    recta_contenida_en_plano,
    rectas_coinciden,
)
from .trazas import TrazasPlano, TrazasRecta, trazas_plano, trazas_recta
from .revolucion import (NivelAuxiliar, SeccionCurva, SolidoRevolucion, niveles_auxiliares,
                         seccion_revolucion, solido_revolucion)
from .esfera import Esfera, SeccionEsfera, esfera, esfera_tangente_a_plano, seccion_esfera
