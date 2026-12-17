"""
Fuente única de verdad para reglas físicas del taller, hardware, impresora y costos base.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict

# Rutas del proyecto (multiplataforma)
RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
DIR_ASSETS_FONTS = RAIZ_PROYECTO / "assets" / "fonts"
DIR_ASSETS_DEMOS = RAIZ_PROYECTO / "assets" / "demos"
DIR_CONFIG = RAIZ_PROYECTO / "config"
DIR_PEDIDOS = RAIZ_PROYECTO / "pedidos"

# Reglas físicas bloqueadas del taller (AMS 4 colores + boquilla 0.40 mm)
MAX_COLORES_SIMULTANEOS: int = 4
BOQUILLA_MM: float = 0.40
ALTURA_CAPA_MM: float = 0.20
ESPESOR_COLOR_INCRUSTADO_MM: float = 0.60        # 3 capas sólidas a 0.20 mm (opacidad total)
ESPESOR_NUCLEO_DOBLE_CARA_MIN_MM: float = 1.20   # 6 capas opacas entre Cara 1 y Cara 2
ANCHO_MIN_DETALLE_MM: float = 0.45               # Seguro para boquilla 0.40 mm
AREA_MIN_ISLA_MM2: float = 0.35                  # Evita motas sueltas en primera capa

# Medidas comerciales de imanes de neodimio disco (diámetro nominal mm, espesor nominal mm)
IMANES_NEODIMIO_DISCO: Dict[str, tuple[float, float]] = {
    "6x2": (6.0, 2.0),
    "8x2": (8.0, 2.0),
    "8x3": (8.0, 3.0),
    "10x2": (10.0, 2.0),
    "10x3": (10.0, 3.0),
    "12x2": (12.0, 2.0),
}


@dataclass(frozen=True)
class PerfilImpresora:
    id_impresora: str
    nombre: str
    cama_x_mm: float = 220.0
    cama_y_mm: float = 220.0
    altura_z_mm: float = 250.0
    margen_cama_mm: float = 5.0
    diametro_boquilla_mm: float = 0.40
    tasa_deposicion_media_cm3_h: float = 12.5


@dataclass(frozen=True)
class PerfilMaterial:
    codigo: str
    nombre: str
    densidad_g_cm3: float
    factor_merma: float = 1.12


IMPRESORA_DEFAULT = PerfilImpresora("estandar_220", "FDM Estándar (220×220×250 mm)")

MATERIALES: Dict[str, PerfilMaterial] = {
    "PLA": PerfilMaterial("PLA", "PLA Estándar", 1.24, 1.12),
    "PETG": PerfilMaterial("PETG", "PETG Exterior", 1.27, 1.15),
    "TPU": PerfilMaterial("TPU", "TPU Flexible 95A", 1.21, 1.15),
}

COSTOS_DEFAULT: Dict[str, float | str] = {
    "moneda": "MXN",
    "filamento_kg": 380.0,
    "electricidad_hora": 1.50,
    "desgaste_hora": 3.50,
    "argolla_unidad": 1.80,
    "iman_unidad": 3.00,
    "nfc_unidad": 7.50,
    "mult_menudeo": 4.2,
    "mult_docena": 3.0,
    "mult_mayoreo": 2.2,
    "minimo_menudeo": 55.0,
    "minimo_docena": 38.0,
    "minimo_mayoreo": 28.0,
}
