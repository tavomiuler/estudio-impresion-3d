"""
Renderizador ligero y 100% thread-safe en Pillow puro para vistas previas duales
(Cara Superior en cama + Cara Inferior PEI volteada en tu mano).
Reemplaza por completo a `matplotlib` ahorrando ~90 MB de RAM y eliminando crashes multihilo.
"""

from pathlib import Path
from typing import List

import numpy as np
from PIL import Image, ImageDraw
import trimesh

from core.exporter_3mf import CapaColor3D
from core.text_qr import cargar_fuente_bold


def renderizar_vista_previa_ambas_caras_pil(
    capas: List[CapaColor3D],
    ruta_png: str | Path,
    titulo_general: str,
) -> Path:
    """
    Genera PNG nítido de 2 paneles (1280×620 px) usando únicamente Pillow (thread-safe).
    """
    ruta_out = Path(ruta_png)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)

    todas = trimesh.util.concatenate([c.malla for c in capas])
    b_min, b_max = todas.bounds
    cx = float((b_min[0] + b_max[0]) / 2.0)
    cy = float((b_min[1] + b_max[1]) / 2.0)
    radio = max(float(b_max[0] - b_min[0]), float(b_max[1] - b_min[1])) * 0.58 + 3.0
    z_min_global = float(b_min[2])
    z_max_global = float(b_max[2])

    w_img, h_img = 1280, 620
    pad_top = 64
    pad_side = 28
    gap_mid = 24
    panel_w = (w_img - 2 * pad_side - gap_mid) // 2
    panel_h = h_img - pad_top - 24
    sub_top = 38
    draw_area = min(panel_w - 24, panel_h - sub_top - 20)
    escala = draw_area / (2.0 * max(radio, 1e-3))

    img = Image.new("RGB", (w_img, h_img), (255, 253, 245))
    draw = ImageDraw.Draw(img)

    f_titulo = cargar_fuente_bold(22)
    f_sub = cargar_fuente_bold(15)

    # Título superior centrado
    bb_t = draw.textbbox((0, 0), titulo_general, font=f_titulo)
    tw = bb_t[2] - bb_t[0]
    draw.text(((w_img - tw) // 2, 18), titulo_general, fill=(17, 24, 39), font=f_titulo)

    # Cajas de paneles
    x_p1, y_p = pad_side, pad_top
    x_p2 = pad_side + panel_w + gap_mid
    for xp, sub in [
        (x_p1, "Cara Superior (como queda arriba en la cama)"),
        (x_p2, "Cara Inferior PEI (vista al voltearla en tu mano)"),
    ]:
        draw.rounded_rectangle(
            [xp, y_p, xp + panel_w, y_p + panel_h],
            radius=10,
            fill=(244, 245, 247),
            outline=(17, 24, 39),
            width=3,
        )
        bb_s = draw.textbbox((0, 0), sub, font=f_sub)
        sw = bb_s[2] - bb_s[0]
        draw.text((xp + (panel_w - sw) // 2, y_p + 10), sub, fill=(17, 24, 39), font=f_sub)

    p1_cx = x_p1 + panel_w / 2.0
    p1_cy = y_p + sub_top + (panel_h - sub_top) / 2.0
    p2_cx = x_p2 + panel_w / 2.0
    p2_cy = p1_cy

    # Panel 1: Cara Superior (+Z) — pintor por Z ascendente para relieves y bolsillos
    tris_panel1: List[tuple[float, tuple[int, int, int], np.ndarray]] = []
    for capa in capas:
        v, f, n = capa.malla.vertices, capa.malla.faces, capa.malla.face_normals
        z_centros = v[f][:, :, 2].mean(axis=1)
        es_sup_ext = (n[:, 2] > 0.5) & (z_centros >= z_max_global - 0.70)
        es_bolsillo = (n[:, 2] > 0.5) & (z_centros > z_min_global + 1.05) & (z_centros < z_max_global - 0.70)

        for mascara_f, factor_luz in [(es_sup_ext, 1.0), (es_bolsillo, 1.45)]:
            idxs = np.where(mascara_f)[0]
            if len(idxs) == 0:
                continue
            r, g, b = capa.rgb
            if factor_luz > 1.0:
                col = (
                    min(255, int(r * factor_luz + 30)),
                    min(255, int(g * factor_luz + 30)),
                    min(255, int(b * factor_luz + 30)),
                )
            else:
                col = (int(r), int(g), int(b))
            sel_z = z_centros[idxs]
            sel_xy = v[f[idxs]][:, :, :2]
            for z_val, tri_xy in zip(sel_z, sel_xy):
                tris_panel1.append((float(z_val), col, tri_xy))

    tris_panel1.sort(key=lambda item: item[0])
    for _, col, tri_xy in tris_panel1:
        pts = [
            (p1_cx + (float(tri_xy[0, 0]) - cx) * escala, p1_cy - (float(tri_xy[0, 1]) - cy) * escala),
            (p1_cx + (float(tri_xy[1, 0]) - cx) * escala, p1_cy - (float(tri_xy[1, 1]) - cy) * escala),
            (p1_cx + (float(tri_xy[2, 0]) - cx) * escala, p1_cy - (float(tri_xy[2, 1]) - cy) * escala),
        ]
        draw.polygon(pts, fill=col)

    # Panel 2: Cara Inferior PEI (-Z en Z=0, volteada en X como en tu mano)
    for capa in capas:
        v, f, n = capa.malla.vertices, capa.malla.faces, capa.malla.face_normals
        z_centros = v[f][:, :, 2].mean(axis=1)
        sel = f[(n[:, 2] < -0.5) & (z_centros <= z_min_global + 0.05)]
        if len(sel) == 0:
            continue
        col = (int(capa.rgb[0]), int(capa.rgb[1]), int(capa.rgb[2]))
        tris = v[sel][:, :, :2]
        for tri_xy in tris:
            pts = [
                (p2_cx - (float(tri_xy[0, 0]) - cx) * escala, p2_cy - (float(tri_xy[0, 1]) - cy) * escala),
                (p2_cx - (float(tri_xy[1, 0]) - cx) * escala, p2_cy - (float(tri_xy[1, 1]) - cy) * escala),
                (p2_cx - (float(tri_xy[2, 0]) - cx) * escala, p2_cy - (float(tri_xy[2, 1]) - cy) * escala),
            ]
            draw.polygon(pts, fill=col)

    img.save(str(ruta_out), format="PNG", optimize=True)
    return ruta_out
