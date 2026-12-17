"""
Perfiles de impresoras, filamentos y estructura de costos para cotizar encargos.
Puedes ajustar aquí tus precios reales de rollo de filamento, tarifa eléctrica y margen.
"""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class PerfilImpresora:
    id_impresora: str
    nombre: str
    cama_x_mm: float = 220.0
    cama_y_mm: float = 220.0
    altura_z_mm: float = 250.0
    margen_cama_mm: float = 5.0
    diametro_boquilla_mm: float = 0.4
    # Caudal volumétrico medio efectivo (incluyendo viajes/retracciones) en cm^3 / hora
    tasa_deposicion_media_cm3_h: float = 12.5
    costo_electricidad_por_hora: float = 1.50     # En tu moneda local (ej. MXN o USD ajustado)
    desgaste_maquina_por_hora: float = 3.50       # Amortización + mantenimiento boquillas/correas

    # Reglas de holgura mecánica probadas en FDM
    holgura_presion_mm: float = 0.05
    holgura_encaje_fijo_mm: float = 0.15
    holgura_deslizante_mm: float = 0.30

    def cabe_en_cama(self, dx: float, dy: float, dz: float) -> bool:
        ux = self.cama_x_mm - 2.0 * self.margen_cama_mm
        uy = self.cama_y_mm - 2.0 * self.margen_cama_mm
        uz = self.altura_z_mm - self.margen_cama_mm
        normal = dx <= ux and dy <= uy and dz <= uz
        rotado = dy <= ux and dx <= uy and dz <= uz
        return normal or rotado


@dataclass(frozen=True)
class PerfilMaterial:
    codigo: str
    nombre: str
    densidad_g_cm3: float
    costo_por_kg: float          # Costo de 1 rollo de 1 kg en tu moneda local
    factor_merma: float = 1.15   # +15% por purgas, soportes y posibles fallos


@dataclass(frozen=True)
class ReglasNegocio:
    moneda: str = "MXN"
    cargo_minimo_pedido: float = 120.0
    tarifa_preparacion_fija: float = 35.0   # Limpieza de cama, laminado y despegado
    multiplicador_ganancia: float = 2.5     # Margen comercial sobre costo directo de producción
    recargo_diseno_cad_simple: float = 150.0
    recargo_generacion_ia_limpieza: float = 120.0


IMPRESORAS: Dict[str, PerfilImpresora] = {
    "estandar_220": PerfilImpresora("estandar_220", "FDM Estándar (220×220×250 mm)"),
    "rapida_256": PerfilImpresora(
        "rapida_256",
        "FDM CoreXY Rápida (256×256×256 mm)",
        cama_x_mm=256.0,
        cama_y_mm=256.0,
        altura_z_mm=256.0,
        tasa_deposicion_media_cm3_h=24.0,
    ),
}

MATERIALES: Dict[str, PerfilMaterial] = {
    "PLA": PerfilMaterial("PLA", "PLA Estándar (Figuras / Decoración)", 1.24, 380.0),
    "PLA_PLUS": PerfilMaterial("PLA_PLUS", "PLA+ Alta Resistencia", 1.25, 430.0),
    "PETG": PerfilMaterial("PETG", "PETG Mecánico / Exterior", 1.27, 450.0),
    "TPU": PerfilMaterial("TPU", "TPU Flexible 95A", 1.21, 580.0),
    "ABS_ASA": PerfilMaterial("ABS_ASA", "ASA / ABS Técnico Alta Temp.", 1.06, 550.0),
}

IMPRESORA_DEFAULT = IMPRESORAS["estandar_220"]
NEGOCIO_DEFAULT = ReglasNegocio()
