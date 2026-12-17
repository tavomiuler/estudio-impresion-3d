"""
Motor económico único del taller: gramos reales, capacidad por cama, tiempo estimado,
costo real interno y precios sugeridos (Menudeo / Docena / Mayoreo).
"""

from typing import Dict, Sequence

from core.constants import COSTOS_DEFAULT, IMPRESORA_DEFAULT, MATERIALES


def calcular_economia_pedido(
    dims_mm: Sequence[float],
    cantidad: int,
    num_colores: int,
    insumos: Dict[str, int],
    costos: Dict[str, float | str] | None = None,
    volumen_real_cm3: float | None = None,
) -> dict:
    cfg = dict(COSTOS_DEFAULT)
    if costos:
        cfg.update(costos)

    dx, dy, dz = float(dims_mm[0]), float(dims_mm[1]), float(dims_mm[2])
    max_x = IMPRESORA_DEFAULT.cama_x_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm
    max_y = IMPRESORA_DEFAULT.cama_y_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm
    sep = 4.0
    cols = max(1, int((max_x + sep) // (dx + sep)))
    filas = max(1, int((max_y + sep) // (dy + sep)))
    por_cama = cols * filas
    cant = max(1, int(cantidad))
    num_camas = max(1, (cant + por_cama - 1) // por_cama)

    mat = MATERIALES["PLA"]
    if volumen_real_cm3 is not None and volumen_real_cm3 > 0:
        vol_unit_cm3 = float(volumen_real_cm3) * 0.85  # Considera relleno ~35% + perímetros sólidos
    else:
        vol_unit_cm3 = (dx * dy * dz * 0.72) / 1000.0

    gramos_unit_puro = vol_unit_cm3 * mat.densidad_g_cm3 * mat.factor_merma
    purga_total_g = num_camas * (12.0 if int(num_colores) > 1 else 2.0)
    gramos_totales = gramos_unit_puro * cant + purga_total_g
    gramos_por_unidad = round(gramos_totales / cant, 1)

    horas_totales = max(0.35, (gramos_totales / mat.densidad_g_cm3) / IMPRESORA_DEFAULT.tasa_deposicion_media_cm3_h)
    horas_por_cama = horas_totales / num_camas
    h_ent = int(horas_por_cama)
    m_ent = int(round((horas_por_cama - h_ent) * 60))
    if m_ent == 60:
        h_ent += 1
        m_ent = 0
    tiempo_cama_txt = f"{h_ent}h {m_ent:02d}m" if h_ent > 0 else f"{max(15, m_ent)}m"

    costo_hw_unit = 0.0
    for k_ins, cant_u in insumos.items():
        kl = k_ins.lower()
        if "argolla" in kl:
            costo_hw_unit += float(cfg["argolla_unidad"]) * cant_u
        elif "imán" in kl or "iman" in kl:
            costo_hw_unit += float(cfg["iman_unidad"]) * cant_u
        elif "nfc" in kl:
            costo_hw_unit += float(cfg["nfc_unidad"]) * cant_u

    costo_plastico_unit = (gramos_por_unidad / 1000.0) * float(cfg["filamento_kg"])
    costo_maq_unit = (horas_totales / cant) * (float(cfg["electricidad_hora"]) + float(cfg["desgaste_hora"]))
    costo_real_unit = round(costo_plastico_unit + costo_maq_unit + costo_hw_unit, 2)

    menudeo = round(max(float(cfg["minimo_menudeo"]), costo_real_unit * float(cfg["mult_menudeo"])), 0)
    docena = round(max(float(cfg["minimo_docena"]), costo_real_unit * float(cfg["mult_docena"])), 0)
    mayoreo = round(max(float(cfg["minimo_mayoreo"]), costo_real_unit * float(cfg["mult_mayoreo"])), 0)

    return {
        "por_cama": por_cama,
        "num_camas": num_camas,
        "gramos_unidad": gramos_por_unidad,
        "tiempo_cama_txt": tiempo_cama_txt,
        "costo_real_unit": costo_real_unit,
        "precio_menudeo": menudeo,
        "precio_docena": docena,
        "precio_mayoreo": mayoreo,
        "moneda": str(cfg["moneda"]),
    }
