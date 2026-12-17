"""
Orquestador 2.5D limpio y modular: extrusión Shapely->Trimesh, booleanas manifold3d,
construcción de caras 1 y 2, NFC/imanes/argolla, exportación `.3MF` y vista Pillow.
"""

import copy
import gc
import json
from pathlib import Path
from typing import Dict, List, Optional

import manifold3d
import numpy as np
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import nearest_points, polylabel, unary_union
import trimesh

from core.constants import (
    ESPESOR_COLOR_INCRUSTADO_MM,
    ESPESOR_NUCLEO_DOBLE_CARA_MIN_MM,
    IMANES_NEODIMIO_DISCO,
    MAX_COLORES_SIMULTANEOS,
)
from core.exporter_3mf import (
    CapaColor3D,
    exportar_3mf_multicolor,
    exportar_glb_vista_color,
    exportar_stl_unificado,
)
from core.platter import anidar_piezas_distintas_en_camas, exportar_camas_iguales_instanciadas
from core.preview_pil import renderizar_vista_previa_ambas_caras_pil
from core.pricing import calcular_economia_pedido
from core.schema import EspecificacionPedido
from core.shapes import (
    aplicar_argolla_garantizada,
    encajar_diccionario_poligonos_en_zona,
    encajar_poligono_en_zona_segura,
    interpretar_y_crear_forma_2d,
    union_segura,
)
from core.text_qr import (
    construir_qr_poligonos_en_cara,
    crear_silueta_nombre_troquelado,
    renderizar_texto_a_poligono_mm,
)
from core.vision import (
    cargar_y_segmentar_fondo,
    cuantizar_paleta_conjunta_max4,
    extraer_poligonos_colores_en_caja,
    indice_contraste_contra_base,
    mascara_a_geometria_mm,
    nombre_color_aproximado,
)


def extrudir_shapely_a_trimesh(geom, z_min: float, altura: float) -> Optional[trimesh.Trimesh]:
    if geom is None or geom.is_empty or altura <= 0:
        return None
    polis: List[Polygon] = []
    if isinstance(geom, Polygon):
        polis = [geom]
    elif hasattr(geom, "geoms"):
        for g in geom.geoms:
            if isinstance(g, Polygon):
                polis.append(g)
            elif isinstance(g, MultiPolygon):
                polis.extend(list(g.geoms))

    mallas = []
    for p in polis:
        if p.is_empty or p.area < 0.10:
            continue
        p_limpio = p.buffer(-0.015, quad_segs=4).buffer(0.015, quad_segs=4)
        sub_p = (
            [p_limpio]
            if isinstance(p_limpio, Polygon)
            else (list(p_limpio.geoms) if isinstance(p_limpio, MultiPolygon) else [])
        )
        for sp in sub_p:
            if not sp.is_empty and sp.area >= 0.10:
                m = trimesh.creation.extrude_polygon(sp, height=altura)
                if not m.is_watertight:
                    for eps in (0.035, 0.06, 0.10):
                        sp_alt = sp.simplify(eps, preserve_topology=True).buffer(-eps * 0.5, quad_segs=4).buffer(eps * 0.5, quad_segs=4)
                        if isinstance(sp_alt, Polygon) and not sp_alt.is_empty and sp_alt.area >= 0.10:
                            m_alt = trimesh.creation.extrude_polygon(sp_alt, height=altura)
                            if m_alt.is_watertight:
                                m = m_alt
                                break
                if m.is_watertight and len(m.faces) > 0:
                    m.apply_translation([0.0, 0.0, z_min])
                    mallas.append(m)

    if not mallas:
        return None
    return trimesh.util.concatenate(mallas)


def restar_cilindros_manifold(
    malla_base: trimesh.Trimesh,
    cilindros: List[tuple[float, float, float, float, float]],
) -> trimesh.Trimesh:
    if not cilindros:
        return malla_base
    m_actual = manifold3d.Manifold(
        manifold3d.Mesh(
            vert_properties=np.asarray(malla_base.vertices, dtype=np.float32),
            tri_verts=np.asarray(malla_base.faces, dtype=np.uint32),
        )
    )
    for cx, cy, cz, rad, h in cilindros:
        cort = manifold3d.Manifold.cylinder(
            height=float(h), radius_low=float(rad), radius_high=float(rad), circular_segments=48
        ).translate((float(cx), float(cy), float(cz)))
        m_actual = m_actual - cort

    out_mesh = m_actual.to_mesh()
    return trimesh.Trimesh(
        vertices=np.asarray(out_mesh.vert_properties[:, :3], dtype=np.float64),
        faces=np.asarray(out_mesh.tri_verts, dtype=np.int64),
        process=True,
    )


def _agregar_capa(acum: Dict[int, List[trimesh.Trimesh]], slot: int, malla: Optional[trimesh.Trimesh]):
    if malla is not None and len(malla.faces) > 0:
        acum.setdefault(slot, []).append(malla)


def _resolver_contorno_base(
    spec: EspecificacionPedido, fg_1: Optional[np.ndarray]
) -> tuple[Polygon, str, Optional[Polygon | MultiPolygon]]:
    if spec.forma == "silueta_logo" and spec.tipo_cara_frontal == "solo_texto":
        base, p_txt = crear_silueta_nombre_troquelado(
            linea1=spec.texto_frontal_linea1,
            linea2=spec.texto_frontal_linea2,
            largo_mm=spec.largo_mm,
            margen_borde_mm=max(2.4, spec.margen_silueta_mm),
        )
        return base, "Silueta de nombre troquelado", p_txt

    poly_silueta = None
    if spec.forma == "silueta_logo" or (spec.producto == "personalizado" and spec.ruta_silueta_personalizada):
        if spec.ruta_silueta_personalizada and Path(spec.ruta_silueta_personalizada).exists():
            _, fg_molde = cargar_y_segmentar_fondo(spec.ruta_silueta_personalizada)
        else:
            fg_molde = fg_1

        if fg_molde is not None:
            ys_m, xs_m = np.where(fg_molde)
            w_m = max(1, int(xs_m.max() - xs_m.min() + 1))
            h_m = max(1, int(ys_m.max() - ys_m.min() + 1))
            mm_px_m = (spec.largo_mm - 2.0 * spec.margen_silueta_mm) / float(max(w_m, h_m))
            poly_silueta = mascara_a_geometria_mm(
                fg_molde,
                mm_por_px=mm_px_m,
                cx_px=(xs_m.min() + xs_m.max()) / 2.0,
                cy_px=(ys_m.min() + ys_m.max()) / 2.0,
                simplificar_mm=0.08,
                area_min_mm2=0.5,
            )

    forma_ef = "silueta_logo" if (spec.ruta_silueta_personalizada and poly_silueta is not None) else spec.forma
    base, etiqueta = interpretar_y_crear_forma_2d(
        forma=forma_ef,
        largo_mm=spec.largo_mm,
        ancho_mm=spec.ancho_mm,
        descripcion_forma=spec.descripcion_forma,
        poly_silueta_logo=poly_silueta,
        margen_silueta_mm=spec.margen_silueta_mm,
    )
    return base, etiqueta, None


def _calcular_grosores_y_cavidades(
    spec: EspecificacionPedido,
    poly_base: Polygon,
    usa_iman: bool,
    insumos: Dict[str, int],
) -> tuple[float, List[tuple[float, float, float, float, float]], Optional[dict]]:
    h_color = ESPESOR_COLOR_INCRUSTADO_MM
    agujeros_3d: List[tuple[float, float, float, float, float]] = []
    info_nfc = None

    if usa_iman:
        diam_im, esp_im = IMANES_NEODIMIO_DISCO[spec.medida_neodimio]
        prof_iman = round(esp_im + 0.20, 2)
        grosor_min = round(max(3.6, h_color + 1.20 + prof_iman), 2)
        grosor_total = max(grosor_min, float(spec.grosor_mm or grosor_min))
    elif spec.modo_nfc == "embutido_interno":
        grosor_total = max(3.40, float(spec.grosor_mm or 3.60))
    elif spec.caras == 2:
        grosor_min = round(2.0 * h_color + ESPESOR_NUCLEO_DOBLE_CARA_MIN_MM, 2)
        grosor_total = max(grosor_min, float(spec.grosor_mm or 3.0))
    else:
        default_h = 2.2 if spec.producto == "tarjeta" else 2.8
        grosor_total = max(1.8, float(spec.grosor_mm or default_h))

    bminx, _, bmaxx, _ = poly_base.bounds
    poly_p = max(poly_base.geoms, key=lambda g: g.area) if isinstance(poly_base, MultiPolygon) else poly_base

    if usa_iman:
        diam_im, esp_im = IMANES_NEODIMIO_DISCO[spec.medida_neodimio]
        prof_iman = round(esp_im + 0.20, 2)
        r_cav = (diam_im + 0.20) / 2.0
        pt_c = polylabel(poly_p, tolerance=0.25)
        pts_im = [(float(pt_c.x), float(pt_c.y))]
        if spec.cantidad_imanes >= 2 and (bmaxx - bminx) > diam_im * 2.6:
            zona_im = poly_p.buffer(-(r_cav + 1.8))
            for frac in (0.22, 0.18, 0.15, 0.12):
                dx_im = (bmaxx - bminx) * frac
                if dx_im < r_cav * 1.35:
                    break
                for dy_im in (0.0, -(poly_p.bounds[3] - poly_p.bounds[1]) * 0.06):
                    p_izq = Point(pt_c.x - dx_im, pt_c.y + dy_im)
                    p_der = Point(pt_c.x + dx_im, pt_c.y + dy_im)
                    if not zona_im.is_empty and zona_im.contains(p_izq) and zona_im.contains(p_der):
                        pts_im = [(float(p_izq.x), float(p_izq.y)), (float(p_der.x), float(p_der.y))]
                        break
                if len(pts_im) == 2:
                    break
        for xi, yi in pts_im:
            if spec.orientacion == "boca_abajo":
                agujeros_3d.append((xi, yi, grosor_total - prof_iman, r_cav, prof_iman + 0.6))
            else:
                agujeros_3d.append((xi, yi, -0.5, r_cav, prof_iman + 0.5))
        insumos[f"Imán de neodimio disco {spec.medida_neodimio} mm"] = len(pts_im)

    if spec.modo_nfc in ("bolsillo_trasero", "embutido_interno"):
        pt_nfc = polylabel(poly_p, tolerance=0.25)
        radio_disp = float(poly_p.exterior.distance(pt_nfc))
        r_nfc = 13.0
        if radio_disp < r_nfc + 1.4:
            raise ValueError(
                f"La pieza es demasiado angosta para chip NFC Ø25 mm "
                f"(diámetro libre interior: {round(radio_disp * 2, 1)} mm; mínimo requerido: 29 mm)."
            )
        if spec.modo_nfc == "bolsillo_trasero":
            if spec.orientacion == "boca_abajo":
                agujeros_3d.append((pt_nfc.x, pt_nfc.y, grosor_total - 0.85, r_nfc, 1.35))
            else:
                agujeros_3d.append((pt_nfc.x, pt_nfc.y, -0.5, r_nfc, 1.35))
        else:
            z_piso, h_cav = 1.00, 1.00
            z_pausa = round(z_piso + h_cav, 2)
            agujeros_3d.append((pt_nfc.x, pt_nfc.y, z_piso, r_nfc, h_cav))
            info_nfc = {
                "tipo": "embutido_interno_sellado",
                "diametro_cavidad_mm": 26.0,
                "rango_z_cavidad_mm": [z_piso, z_pausa],
                "pausa_impresora_z_mm": z_pausa,
                "capa_pausa_020mm": int(round(z_pausa / 0.20)),
                "instruccion_operador": (
                    f"Agrega una PAUSA en tu laminador en Z = {z_pausa} mm (Capa {int(round(z_pausa / 0.20))}), "
                    "pega el sticker NFC NTAG215 Ø25 mm en el hueco central y reanuda para sellarlo invisible."
                ),
            }
        insumos["Sticker NFC NTAG215 (25 mm)"] = 1

    return grosor_total, agujeros_3d, info_nfc


def producir_pedido(
    spec: EspecificacionPedido,
    costos: Optional[dict] = None,
    _devolver_capas: bool = False,
) -> dict:
    errores = spec.validar()
    if errores:
        raise ValueError("Validación fallida del árbol de decisiones:\n- " + "\n- ".join(errores))

    lista_imgs: List[tuple[np.ndarray, np.ndarray]] = []
    idx_mapa_front = idx_mapa_back = None
    fg_1 = fg_2 = None

    if spec.tipo_cara_frontal in ("imagen", "imagen_y_texto") and spec.ruta_imagen_frontal:
        rgb_1, fg_1 = cargar_y_segmentar_fondo(spec.ruta_imagen_frontal)
        idx_mapa_front = len(lista_imgs)
        lista_imgs.append((rgb_1, fg_1))

    if spec.caras == 2 and spec.tipo_cara_trasera == "imagen" and spec.ruta_imagen_trasera:
        rgb_2, fg_2 = cargar_y_segmentar_fondo(spec.ruta_imagen_trasera)
        idx_mapa_back = len(lista_imgs)
        lista_imgs.append((rgb_2, fg_2))

    mapas_col, paleta_rgb = cuantizar_paleta_conjunta_max4(
        lista_imgs, num_colores=spec.num_colores, paleta_forzada_rgb=spec.paleta_forzada_rgb
    )
    assert len(paleta_rgb) <= MAX_COLORES_SIMULTANEOS, "Se excedió el límite físico de 4 colores."

    if spec.color_base_rgb is not None:
        arr_b = np.array(spec.color_base_rgb, dtype=np.float32)
        idx_base = int(np.argmin([np.linalg.norm(np.array(c, dtype=np.float32) - arr_b) for c in paleta_rgb]))
    else:
        idx_base = int(np.argmin([0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] for c in paleta_rgb]))
    idx_txt_contraste = indice_contraste_contra_base(paleta_rgb, idx_base)

    poly_base, etiqueta_forma, poly_txt_troquelado = _resolver_contorno_base(spec, fg_1)
    bminx, bminy, bmaxx, bmaxy = poly_base.bounds
    cx_arte, cy_arte = (bminx + bmaxx) / 2.0, (bminy + bmaxy) / 2.0
    if spec.forma == "silueta_logo":
        ancho_arte = (bmaxx - bminx) - 2.0 * spec.margen_silueta_mm
        alto_arte = (bmaxy - bminy) - 2.0 * spec.margen_silueta_mm
    else:
        margen_in = 3.2 if spec.forma in ("circulo", "personalizado") else 2.8
        factor_seg = 0.84 if spec.forma in ("circulo", "personalizado") else 0.90
        ancho_arte = max(12.0, (bmaxx - bminx - 2.0 * margen_in) * factor_seg)
        alto_arte = max(12.0, (bmaxy - bminy - 2.0 * margen_in) * factor_seg)

    insumos: Dict[str, int] = {}
    usa_aro = (spec.producto == "llavero") or (spec.producto == "personalizado" and spec.herraje_personalizado == "argolla_llavero")
    usa_iman = (spec.producto == "iman") or (spec.producto == "personalizado" and spec.herraje_personalizado == "iman_neodimio")
    usa_colgar = spec.producto == "personalizado" and spec.herraje_personalizado == "agujero_colgar"

    if usa_aro:
        poly_base, ancho_arte, alto_arte, cx_arte, cy_arte = aplicar_argolla_garantizada(
            poly_base, spec.estilo_argolla, ancho_arte, alto_arte, cx_arte, cy_arte
        )
        insumos["Argolla metálica de llavero 25 mm"] = 1
    elif usa_colgar:
        zona_colg = poly_base.buffer(-4.2, quad_segs=16)
        if not zona_colg.is_empty:
            _, pt_c = nearest_points(Point(cx_arte, bmaxy), zona_colg)
            poly_base = poly_base.difference(Point(pt_c.x, pt_c.y).buffer(2.0, quad_segs=20))

    grosor_total, agujeros_3d, info_nfc = _calcular_grosores_y_cavidades(spec, poly_base, usa_iman, insumos)
    h_color = ESPESOR_COLOR_INCRUSTADO_MM

    acum: Dict[int, List[trimesh.Trimesh]] = {}
    info_qr = None

    def _polis_cara_1(espejar_x: bool) -> Dict[int, Polygon | MultiPolygon]:
        if spec.tipo_cara_frontal == "solo_texto":
            if poly_txt_troquelado is not None and not espejar_x:
                p_txt = poly_txt_troquelado
            else:
                p_txt = renderizar_texto_a_poligono_mm(
                    spec.texto_frontal_linea1, spec.texto_frontal_linea2, ancho_arte, alto_arte, espejar_x, (cx_arte, cy_arte)
                )
                p_txt = encajar_poligono_en_zona_segura(p_txt, poly_base, margen_mm=1.5)
            return {idx_txt_contraste: p_txt} if p_txt is not None and not p_txt.is_empty else {}

        assert idx_mapa_front is not None and fg_1 is not None
        if spec.tipo_cara_frontal == "imagen":
            polis_1 = extraer_poligonos_colores_en_caja(
                mapas_col[idx_mapa_front], fg_1, len(paleta_rgb), ancho_arte, alto_arte, espejar_x, (cx_arte, cy_arte)
            )
            if spec.forma != "silueta_logo":
                polis_1 = encajar_diccionario_poligonos_en_zona(polis_1, poly_base, margen_mm=1.5)
            return polis_1

        # En piezas horizontales alargadas (huesos de mascota, pastillas, placas anchas),
        # acomodar [ICONO A LA IZQUIERDA] + [TEXTO GRANDE A LA DERECHA] como placa comercial real.
        if ancho_arte > alto_arte * 1.45:
            x_izq_arte = cx_arte - ancho_arte / 2.0
            lado_ico = min(alto_arte * 0.88, ancho_arte * 0.34)
            cx_ico = x_izq_arte + lado_ico * 0.54
            polis = extraer_poligonos_colores_en_caja(
                mapas_col[idx_mapa_front], fg_1, len(paleta_rgb), lado_ico, lado_ico, espejar_x, (cx_ico, cy_arte)
            )
            polis = encajar_diccionario_poligonos_en_zona(polis, poly_base, margen_mm=1.5)
            x_ini_txt = (max(g.bounds[2] for g in polis.values() if not g.is_empty) + 2.0) if polis else (x_izq_arte + lado_ico + 2.0)
            x_fin_txt = cx_arte + ancho_arte / 2.0
            w_txt = max(12.0, x_fin_txt - x_ini_txt)
            cx_txt = (x_ini_txt + x_fin_txt) / 2.0
            p_txt = renderizar_texto_a_poligono_mm(
                spec.texto_frontal_linea1, spec.texto_frontal_linea2, w_txt, alto_arte * 0.78, espejar_x, (cx_txt, cy_arte)
            )
            p_txt = encajar_poligono_en_zona_segura(p_txt, poly_base, margen_mm=1.5, x_min_limite=x_ini_txt)
            if not p_txt.is_empty:
                polis[idx_txt_contraste] = unary_union([polis[idx_txt_contraste], p_txt]) if idx_txt_contraste in polis else p_txt
            return polis

        polis = extraer_poligonos_colores_en_caja(
            mapas_col[idx_mapa_front], fg_1, len(paleta_rgb), ancho_arte * 0.88, alto_arte * 0.56, espejar_x, (cx_arte, cy_arte + alto_arte * 0.17)
        )
        polis = encajar_diccionario_poligonos_en_zona(polis, poly_base, margen_mm=1.5)
        techo_txt = (min(g.bounds[1] for g in polis.values() if not g.is_empty) - 1.2) if polis else None
        p_txt = renderizar_texto_a_poligono_mm(
            spec.texto_frontal_linea1, spec.texto_frontal_linea2, ancho_arte * 0.88, alto_arte * 0.26, espejar_x, (cx_arte, cy_arte - alto_arte * 0.29)
        )
        p_txt = encajar_poligono_en_zona_segura(p_txt, poly_base, margen_mm=1.6, techo_y=techo_txt)
        if not p_txt.is_empty:
            polis[idx_txt_contraste] = union_segura([polis[idx_txt_contraste], p_txt]) if idx_txt_contraste in polis else p_txt
        return polis

    def _emitir_flush(polis: Dict[int, Polygon | MultiPolygon], z_ini: float, alt: float):
        otros = []
        for idx_c, geom_c in polis.items():
            try:
                rec = geom_c.intersection(poly_base)
            except Exception:
                rec = geom_c.buffer(0).intersection(poly_base.buffer(0))
            if rec.is_empty:
                continue
            if idx_c != idx_base:
                otros.append(rec)
                _agregar_capa(acum, idx_c, extrudir_shapely_a_trimesh(rec, z_ini, alt))
        if otros:
            u_otros = union_segura(otros)
            try:
                poly_comp = poly_base.difference(u_otros)
            except Exception:
                poly_comp = poly_base.buffer(0).difference(u_otros.buffer(0))
        else:
            poly_comp = poly_base
        _agregar_capa(acum, idx_base, extrudir_shapely_a_trimesh(poly_comp, z_ini, alt))

    def _emitir_relieve(polis: Dict[int, Polygon | MultiPolygon], z_ini: float, alt: float):
        for idx_c, geom_c in polis.items():
            try:
                rec = geom_c.intersection(poly_base)
            except Exception:
                rec = geom_c.buffer(0).intersection(poly_base.buffer(0))
            if not rec.is_empty:
                _agregar_capa(acum, idx_c, extrudir_shapely_a_trimesh(rec, z_ini, alt))

    if spec.caras == 1:
        if spec.orientacion == "boca_abajo":
            _emitir_flush(_polis_cara_1(espejar_x=True), 0.0, h_color)
            m_resp = extrudir_shapely_a_trimesh(poly_base, h_color, grosor_total - h_color)
            if agujeros_3d and m_resp is not None:
                m_resp = restar_cilindros_manifold(m_resp, agujeros_3d)
            _agregar_capa(acum, idx_base, m_resp)
            notas_orientacion = "Boca abajo sobre placa PEI (acabado liso). Cara 1 espejada automáticamente."
        else:
            h_base = round(grosor_total - h_color, 2) if not usa_iman else grosor_total
            m_base = extrudir_shapely_a_trimesh(poly_base, 0.0, h_base)
            if agujeros_3d and m_base is not None:
                m_base = restar_cilindros_manifold(m_base, agujeros_3d)
            _agregar_capa(acum, idx_base, m_base)
            _emitir_relieve(_polis_cara_1(espejar_x=False), h_base, h_color)
            notas_orientacion = f"Normal con relieve de +{h_color} mm en la parte superior."
    else:
        if spec.tipo_cara_trasera in ("codigo_qr", "qr_y_texto"):
            et_qr = spec.texto_trasero_linea1 if spec.tipo_cara_trasera == "qr_y_texto" else ""
            polis_qr, info_qr = construir_qr_poligonos_en_cara(
                spec.contenido_qr_trasero, poly_base, paleta_rgb, idx_base, espejar_x=True, etiqueta_bajo_qr=et_qr
            )
            for slot_q, geom_q in polis_qr.items():
                _agregar_capa(acum, slot_q, extrudir_shapely_a_trimesh(geom_q, 0.0, h_color))
        elif spec.tipo_cara_trasera == "texto":
            p_t2 = renderizar_texto_a_poligono_mm(
                spec.texto_trasero_linea1, spec.texto_trasero_linea2, ancho_arte, alto_arte, True, (cx_arte, cy_arte)
            )
            p_t2 = encajar_poligono_en_zona_segura(p_t2, poly_base, margen_mm=1.6)
            _emitir_flush({idx_txt_contraste: p_t2}, 0.0, h_color)
        else:
            assert idx_mapa_back is not None and fg_2 is not None
            polis_2 = extraer_poligonos_colores_en_caja(
                mapas_col[idx_mapa_back], fg_2, len(paleta_rgb), ancho_arte, alto_arte, True, (cx_arte, cy_arte)
            )
            polis_2 = encajar_diccionario_poligonos_en_zona(polis_2, poly_base, margen_mm=1.6)
            _emitir_flush(polis_2, 0.0, h_color)

        h_nucleo = round(grosor_total - 2.0 * h_color, 2)
        m_nuc = extrudir_shapely_a_trimesh(poly_base, h_color, h_nucleo)
        if agujeros_3d and m_nuc is not None:
            m_nuc = restar_cilindros_manifold(m_nuc, agujeros_3d)
        _agregar_capa(acum, idx_base, m_nuc)

        if spec.orientacion == "boca_abajo":
            _emitir_flush(_polis_cara_1(espejar_x=False), h_color + h_nucleo, h_color)
            notas_orientacion = f"Doble cara plana en ambos lados (núcleo {h_nucleo} mm). Cara 2 espejada contra PEI."
        else:
            _emitir_relieve(_polis_cara_1(espejar_x=False), round(grosor_total - h_color, 2), h_color)
            notas_orientacion = f"Doble cara con relieve +{h_color} mm arriba y Cara 2 al ras contra PEI (cero soportes)."

    # Consolidar en <= 4 ranuras AMS
    orden_ranuras = [idx_base] + [i for i in range(len(paleta_rgb)) if i != idx_base and i in acum]
    capas_finales: List[CapaColor3D] = []
    for slot_num, idx_c in enumerate(orden_ranuras, start=1):
        mallas_slot = acum.get(idx_c, [])
        if not mallas_slot:
            continue
        m_comb = trimesh.util.concatenate(mallas_slot)
        rgb_c = paleta_rgb[idx_c]
        etiqueta = f"Base_{nombre_color_aproximado(rgb_c)}" if idx_c == idx_base else nombre_color_aproximado(rgb_c)
        capas_finales.append(
            CapaColor3D(
                nombre=etiqueta,
                rgb=rgb_c,
                malla=m_comb,
                extrusor_idx=slot_num,
                z_min_mm=round(float(m_comb.bounds[0][2]), 2),
                z_max_mm=round(float(m_comb.bounds[1][2]), 2),
            )
        )

    assert len(capas_finales) <= MAX_COLORES_SIMULTANEOS, "Violación del límite de 4 colores."

    union_tmp = trimesh.util.concatenate([c.malla for c in capas_finales])
    b0, b1 = union_tmp.bounds
    shift = [-(b0[0] + b1[0]) / 2.0, -(b0[1] + b1[1]) / 2.0, -b0[2]]
    for c in capas_finales:
        c.malla.apply_translation(shift)
    dims = [round(float(v), 2) for v in (b1 - b0)]
    vol_cm3 = sum(float(abs(c.malla.volume)) for c in capas_finales) / 1000.0
    es_estanco = all(
        all(bool(m_sub.is_watertight) for m_sub in acum.get(idx_c, []))
        for idx_c in orden_ranuras
    )
    del union_tmp

    # Exportación ligera
    dir_out = Path(spec.carpeta_salida)
    dir_out.mkdir(parents=True, exist_ok=True)
    r_3mf = exportar_3mf_multicolor(
        capas_finales, dir_out / f"{spec.nombre_modelo}_MAX4COLORES.3mf", nombre_ensamble=spec.nombre_modelo
    )
    r_png = renderizar_vista_previa_ambas_caras_pil(
        capas_finales,
        dir_out / f"{spec.nombre_modelo}_vista_ambas_caras.png",
        f"{spec.producto.upper()} ({etiqueta_forma}) — {spec.caras} lado(s) | {spec.orientacion} | {len(capas_finales)} colores",
    )
    r_glb = exportar_glb_vista_color(capas_finales, dir_out / f"{spec.nombre_modelo}_vista_3d.glb") if spec.exportar_glb else None
    r_stl = exportar_stl_unificado(capas_finales, dir_out / f"{spec.nombre_modelo}_unificado.stl") if spec.exportar_stl else None

    camas_lote = exportar_camas_iguales_instanciadas(
        capas_finales, dims, spec.cantidad, dir_out, spec.nombre_modelo
    )
    economia = calcular_economia_pedido(
        dims_mm=dims,
        cantidad=spec.cantidad,
        num_colores=len(capas_finales),
        insumos=insumos,
        costos=costos,
        volumen_real_cm3=vol_cm3,
    )

    resumen = {
        "producto": spec.producto,
        "forma_resuelta": etiqueta_forma,
        "tipo_cara_frontal": spec.tipo_cara_frontal,
        "caras": spec.caras,
        "tipo_cara_trasera": spec.tipo_cara_trasera if spec.caras == 2 else "ninguna",
        "estilo_argolla": spec.estilo_argolla if usa_aro else "ninguno",
        "orientacion": spec.orientacion,
        "notas_orientacion": notas_orientacion,
        "dimensiones_mm": dims,
        "geometria_estanca": es_estanco,
        "total_colores_usados": len(capas_finales),
        "cumple_tope_4_colores": len(capas_finales) <= MAX_COLORES_SIMULTANEOS,
        "info_qr_trasero": info_qr,
        "info_nfc_embutido": info_nfc,
        "filamentos_3mf": [
            {"filamento_slot": c.extrusor_idx, "nombre": c.nombre, "hex": c.hex_rgb, "rango_z_mm": [c.z_min_mm, c.z_max_mm]}
            for c in capas_finales
        ],
        "insumos_extra": insumos,
        "economia": economia,
        "costo_unitario_est": economia["costo_real_unit"],
        "moneda": economia["moneda"],
        "archivos": {
            "3mf_multicolor": str(r_3mf),
            "vista_previa_ambas_caras_png": str(r_png),
            "camas_lote_3mf": camas_lote,
            **({"glb_vista_3d": str(r_glb)} if r_glb else {}),
            **({"stl_unificado": str(r_stl)} if r_stl else {}),
        },
    }
    (dir_out / f"{spec.nombre_modelo}_ficha.json").write_text(
        json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if _devolver_capas:
        resumen["_capas"] = capas_finales
    else:
        gc.collect()
    return resumen


def producir_lote_personalizado(
    spec_base: EspecificacionPedido,
    variantes: List[dict],
    carpeta_salida_lote: str | Path,
    nombre_lote: str = "lote_personalizado",
    costos: Optional[dict] = None,
) -> dict:
    dir_lote = Path(carpeta_salida_lote)
    dir_indiv = dir_lote / "01_piezas_individuales"
    dir_camas = dir_lote / "02_camas_3mf_lote"
    dir_indiv.mkdir(parents=True, exist_ok=True)
    dir_camas.mkdir(parents=True, exist_ok=True)

    piezas_capas: List[tuple[List[CapaColor3D], float, float]] = []
    fichas = []
    for idx, var in enumerate(variantes, start=1):
        s_i = copy.deepcopy(spec_base)
        s_i.cantidad = 1
        s_i.carpeta_salida = str(dir_indiv)
        etq = (var.get("texto_frontal_linea1") or var.get("texto_trasero_linea1") or f"pza{idx}").strip()
        slug = "".join(ch for ch in etq if ch.isalnum())[:12] or f"pza{idx}"
        s_i.nombre_modelo = f"{nombre_lote}_{idx:02d}_{slug}"
        for campo in ("texto_frontal_linea1", "texto_frontal_linea2", "texto_trasero_linea1", "texto_trasero_linea2", "contenido_qr_trasero"):
            if campo in var and var[campo] is not None:
                setattr(s_i, campo, str(var[campo]))
        res_i = producir_pedido(s_i, costos=costos, _devolver_capas=True)
        capas_i: List[CapaColor3D] = res_i.pop("_capas")
        dx, dy, _ = res_i["dimensiones_mm"]
        piezas_capas.append((capas_i, dx, dy))
        fichas.append(res_i)

    camas_exportadas = anidar_piezas_distintas_en_camas(piezas_capas, dir_camas, nombre_lote)
    gc.collect()
    return {
        "nombre_lote": nombre_lote,
        "total_piezas_distintas": len(variantes),
        "camas_3mf": camas_exportadas,
        "piezas_generadas": [f["archivos"]["3mf_multicolor"] for f in fichas],
        "primera_ficha": fichas[0] if fichas else None,
    }
