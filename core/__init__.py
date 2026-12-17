"""
Núcleo 2.5D puro de ESTUDIO 3D — FÁBRICA DE PRODUCCIÓN.
Cero dependencias pesadas (sin build123d/OCP, sin matplotlib, multiplataforma Windows/Linux).
"""

from core.constants import (
    ALTURA_CAPA_MM,
    ANCHO_MIN_DETALLE_MM,
    AREA_MIN_ISLA_MM2,
    BOQUILLA_MM,
    COSTOS_DEFAULT,
    ESPESOR_COLOR_INCRUSTADO_MM,
    ESPESOR_NUCLEO_DOBLE_CARA_MIN_MM,
    IMANES_NEODIMIO_DISCO,
    IMPRESORA_DEFAULT,
    MAX_COLORES_SIMULTANEOS,
)
from core.mesh_builder import producir_lote_personalizado, producir_pedido
from core.schema import ARBOL_DECISIONES_UI, EspecificacionPedido

__all__ = [
    "ALTURA_CAPA_MM",
    "ANCHO_MIN_DETALLE_MM",
    "AREA_MIN_ISLA_MM2",
    "ARBOL_DECISIONES_UI",
    "BOQUILLA_MM",
    "COSTOS_DEFAULT",
    "ESPESOR_COLOR_INCRUSTADO_MM",
    "ESPESOR_NUCLEO_DOBLE_CARA_MIN_MM",
    "EspecificacionPedido",
    "IMANES_NEODIMIO_DISCO",
    "IMPRESORA_DEFAULT",
    "MAX_COLORES_SIMULTANEOS",
    "producir_lote_personalizado",
    "producir_pedido",
]
