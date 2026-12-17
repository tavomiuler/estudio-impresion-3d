"""
Motor único de acomodo automático en cama (Platter / Nesting):
- Copias idénticas: usa instanciación nativa 3MF (`<item transform=.../>`) -> 0 clonación de mallas en RAM.
- Lotes CSV personalizados (piezas distintas): empaquetado compacto por filas en camas 210×210 mm útiles.
"""

from pathlib import Path
from typing import Dict, List

import trimesh

from core.constants import IMPRESORA_DEFAULT
from core.exporter_3mf import CapaColor3D, exportar_3mf_multicolor


def exportar_camas_iguales_instanciadas(
    capas_unitarias: List[CapaColor3D],
    dims_mm: List[float],
    cantidad: int,
    dir_salida: Path,
    nombre_base: str,
    separacion_mm: float = 4.0,
) -> List[dict]:
    """Genera 1 o más archivos `.3MF` de cama usando instanciación nativa (sin clonar vértices)."""
    if cantidad <= 1:
        return []

    max_x = IMPRESORA_DEFAULT.cama_x_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm
    max_y = IMPRESORA_DEFAULT.cama_y_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm
    dx, dy = float(dims_mm[0]), float(dims_mm[1])
    cols_max = max(1, int((max_x + separacion_mm) // (dx + separacion_mm)))
    filas_max = max(1, int((max_y + separacion_mm) // (dy + separacion_mm)))
    cap_cama = cols_max * filas_max

    camas_exportadas: List[dict] = []
    rest = int(cantidad)
    idx_cama = 1
    while rest > 0:
        n_c = min(rest, cap_cama)
        rest -= n_c
        cols_u = min(cols_max, n_c)
        filas_u = (n_c + cols_u - 1) // cols_u
        aw = cols_u * dx + (cols_u - 1) * separacion_mm
        ah = filas_u * dy + (filas_u - 1) * separacion_mm
        posiciones = [
            (
                -aw / 2.0 + dx / 2.0 + (i % cols_u) * (dx + separacion_mm),
                -ah / 2.0 + dy / 2.0 + (i // cols_u) * (dy + separacion_mm),
            )
            for i in range(n_c)
        ]
        ruta_cama = exportar_3mf_multicolor(
            capas_unitarias,
            dir_salida / f"{nombre_base}_cama_{idx_cama:02d}_x{n_c}_MAX4COLORES.3mf",
            nombre_ensamble=f"{nombre_base}_cama_{idx_cama:02d}",
            posiciones_xy=posiciones,
        )
        camas_exportadas.append({"cama": idx_cama, "piezas": n_c, "archivo_3mf": str(ruta_cama)})
        idx_cama += 1

    return camas_exportadas


def anidar_piezas_distintas_en_camas(
    piezas_capas: List[tuple[List[CapaColor3D], float, float]],
    dir_camas: Path,
    nombre_lote: str,
    separacion_mm: float = 4.0,
) -> List[dict]:
    """Empaqueta N piezas distintas (ej. lote CSV de nombres) en camas `.3MF` <= 4 colores."""
    dir_camas.mkdir(parents=True, exist_ok=True)
    max_x = IMPRESORA_DEFAULT.cama_x_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm
    max_y = IMPRESORA_DEFAULT.cama_y_mm - 2.0 * IMPRESORA_DEFAULT.margen_cama_mm

    camas_pos = []
    cama_act = []
    cx_cur = cy_cur = fila_h = 0.0

    for capas_i, w, h in piezas_capas:
        if cx_cur > 0 and (cx_cur + w) > max_x:
            cx_cur = 0.0
            cy_cur += fila_h + separacion_mm
            fila_h = 0.0
        if cy_cur > 0 and (cy_cur + h) > max_y:
            camas_pos.append(cama_act)
            cama_act = []
            cx_cur = cy_cur = fila_h = 0.0
        cama_act.append((capas_i, cx_cur + w / 2.0, cy_cur + h / 2.0, cx_cur + w, cy_cur + h))
        cx_cur += w + separacion_mm
        fila_h = max(fila_h, h)
    if cama_act:
        camas_pos.append(cama_act)

    camas_exportadas: List[dict] = []
    for idx_c, items in enumerate(camas_pos, start=1):
        aw = max(it[3] for it in items)
        ah = max(it[4] for it in items)
        por_slot: Dict[int, tuple[CapaColor3D, List[trimesh.Trimesh]]] = {}
        for capas_i, px, py, _, _ in items:
            dx_c, dy_c = px - aw / 2.0, py - ah / 2.0
            for c_obj in capas_i:
                m_mov = c_obj.malla.copy()
                m_mov.apply_translation([dx_c, dy_c, 0.0])
                if c_obj.extrusor_idx not in por_slot:
                    por_slot[c_obj.extrusor_idx] = (c_obj, [m_mov])
                else:
                    por_slot[c_obj.extrusor_idx][1].append(m_mov)

        capas_cama = [
            CapaColor3D(
                nombre=ref.nombre,
                rgb=ref.rgb,
                malla=trimesh.util.concatenate(lista_m),
                extrusor_idx=slot,
                z_min_mm=ref.z_min_mm,
                z_max_mm=ref.z_max_mm,
            )
            for slot, (ref, lista_m) in sorted(por_slot.items())
        ]
        r_3mf = exportar_3mf_multicolor(
            capas_cama,
            dir_camas / f"{nombre_lote}_cama_{idx_c:02d}_x{len(items)}_MAX4COLORES.3mf",
            nombre_ensamble=f"{nombre_lote}_cama_{idx_c:02d}",
        )
        camas_exportadas.append({"cama": idx_c, "piezas": len(items), "archivo_3mf": str(r_3mf)})

    return camas_exportadas
