"""
Visión por computadora 2D: recorte inteligente de fondo, cuantización conjunta <= 4 colores
en espacio CIE-LAB ponderado cromáticamente y vectorización limpia a polígonos Shapely.
"""

from pathlib import Path
from typing import Dict, List, Optional

import cv2
import numpy as np
from PIL import Image
import shapely
from shapely.affinity import translate as shp_translate
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from core.constants import AREA_MIN_ISLA_MM2, MAX_COLORES_SIMULTANEOS


def nombre_color_aproximado(rgb: tuple[int, int, int]) -> str:
    paleta_ref = {
        "Negro": (25, 25, 25),
        "Blanco": (242, 242, 242),
        "Gris": (135, 135, 135),
        "Rojo": (215, 40, 40),
        "Naranja": (240, 130, 30),
        "Amarillo": (245, 210, 35),
        "Verde": (45, 175, 75),
        "Turquesa": (35, 185, 190),
        "Azul": (40, 95, 210),
        "AzulOscuro": (25, 45, 105),
        "Morado": (135, 55, 185),
        "Rosa": (235, 105, 165),
        "Cafe": (125, 75, 45),
    }
    arr = np.array(rgb, dtype=np.float32)
    mejor_nombre = "Color"
    mejor_dist = 1e9
    for nombre, ref in paleta_ref.items():
        d = float(np.linalg.norm(arr - np.array(ref, dtype=np.float32)))
        if d < mejor_dist:
            mejor_dist = d
            mejor_nombre = nombre
    return mejor_nombre


def indice_contraste_contra_base(paleta_rgb: List[tuple[int, int, int]], idx_base: int) -> int:
    """Devuelve el color de la paleta (<=4) con mayor diferencia de luminosidad frente a `idx_base`."""
    lums = [0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] for c in paleta_rgb]
    l_base = lums[idx_base]
    mejor = idx_base
    mejor_dif = -1.0
    for i, lum in enumerate(lums):
        if i != idx_base and abs(lum - l_base) > mejor_dif:
            mejor_dif = abs(lum - l_base)
            mejor = i
    return mejor


def cargar_y_segmentar_fondo(
    ruta_imagen: str | Path,
    res_trabajo_px: int = 860,
    umbral_fondo_lab: float = 24.0,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Carga PNG/JPG/WEBP, reescala de forma segura a `res_trabajo_px` para cuidar RAM
    y separa el fondo exterior (canal Alfa o flood-fill FIXED_RANGE desde esquina).
    """
    with Image.open(str(ruta_imagen)) as raw_img:
        pil_img = raw_img.convert("RGBA")
        w0, h0 = pil_img.size
        escala = res_trabajo_px / float(max(w0, h0))
        nw, nh = max(64, int(round(w0 * escala))), max(64, int(round(h0 * escala)))
        pil_img = pil_img.resize((nw, nh), Image.Resampling.LANCZOS)
        rgba_raw = np.asarray(pil_img, dtype=np.uint8)

    pad = 24
    alpha_raw = rgba_raw[:, :, 3]
    tiene_transparencia = float(np.mean(alpha_raw < 128)) > 0.02

    if tiene_transparencia:
        rgba = np.pad(rgba_raw, ((pad, pad), (pad, pad), (0, 0)), mode="constant", constant_values=0)
        rgb = rgba[:, :, :3]
        fg = rgba[:, :, 3] >= 128
    else:
        borde_px = np.concatenate(
            [rgba_raw[0, :, :3], rgba_raw[-1, :, :3], rgba_raw[:, 0, :3], rgba_raw[:, -1, :3]],
            axis=0,
        )
        color_borde = np.median(borde_px, axis=0).astype(np.uint8)
        rgb = np.pad(rgba_raw[:, :, :3], ((pad, pad), (pad, pad), (0, 0)), mode="constant", constant_values=0)
        rgb[:pad, :, :] = color_borde
        rgb[-pad:, :, :] = color_borde
        rgb[:, :pad, :] = color_borde
        rgb[:, -pad:, :] = color_borde

        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        h_p, w_p = rgb.shape[:2]
        ff_mask = np.zeros((h_p + 2, w_p + 2), dtype=np.uint8)
        tol = int(round(umbral_fondo_lab))
        cv2.floodFill(
            lab.copy(),
            ff_mask,
            seedPoint=(0, 0),
            newVal=(0, 0, 0),
            loDiff=(tol, tol, tol),
            upDiff=(tol, tol, tol),
            flags=4 | cv2.FLOODFILL_FIXED_RANGE | cv2.FLOODFILL_MASK_ONLY | (255 << 8),
        )
        fg = ~(ff_mask[1:-1, 1:-1] > 0)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    fg_u8 = cv2.morphologyEx(fg.astype(np.uint8) * 255, cv2.MORPH_OPEN, kernel)
    fg_u8 = cv2.morphologyEx(fg_u8, cv2.MORPH_CLOSE, kernel)
    return rgb, (fg_u8 > 127)


def cuantizar_paleta_conjunta_max4(
    lista_rgb_fg: List[tuple[np.ndarray, np.ndarray]],
    num_colores: int = 4,
    paleta_forzada_rgb: Optional[List[tuple[int, int, int]]] = None,
) -> tuple[List[np.ndarray], List[tuple[int, int, int]]]:
    """Calcula una sola paleta compartida <= 4 colores para 0, 1 o 2 imágenes."""
    if not lista_rgb_fg:
        if paleta_forzada_rgb:
            return [], list(paleta_forzada_rgb[:MAX_COLORES_SIMULTANEOS])
        return [], [(24, 24, 24), (242, 242, 242)]

    k_objetivo = max(1, min(int(num_colores), MAX_COLORES_SIMULTANEOS))
    labs = []
    muestras_por_imagen = []
    # Priorizar tono/croma (a, b) sobre brillo (L) para que degradados metálicos
    # (ej. dorado brillante -> bronce sombreado) permanezcan en 1 solo filamento limpio
    pesos_train = np.array([0.46, 1.75, 1.75], dtype=np.float32)

    for rgb, fg in lista_rgb_fg:
        # Posterización suave que preserva bordes nítidos (aplana texturas metálicas y reflejos)
        rgb_suave = cv2.bilateralFilter(rgb, d=7, sigmaColor=55, sigmaSpace=22)
        rgb_suave = cv2.bilateralFilter(rgb_suave, d=5, sigmaColor=40, sigmaSpace=18)
        lab = cv2.cvtColor(rgb_suave, cv2.COLOR_RGB2LAB)
        labs.append((lab, fg))
        pix = lab[fg].astype(np.float32)
        if len(pix) == 0:
            raise ValueError("Una de las imágenes no contiene figura visible distinta del fondo.")

        buckets = np.round(pix / 8.0).astype(np.int32)
        _, idx_u, conteos = np.unique(buckets, axis=0, return_index=True, return_counts=True)
        reps = np.clip(np.round(np.log2(conteos + 1.0)).astype(np.int32), 1, 10)
        muestras_por_imagen.append(np.repeat(pix[idx_u] * pesos_train, reps, axis=0))

    if paleta_forzada_rgb:
        paleta_lim = paleta_forzada_rgb[:MAX_COLORES_SIMULTANEOS]
        centros_rgb = np.array(paleta_lim, dtype=np.uint8)
        k_efectivo = len(centros_rgb)
        centros_lab = cv2.cvtColor(
            centros_rgb.reshape(1, k_efectivo, 3), cv2.COLOR_RGB2LAB
        ).reshape(k_efectivo, 3).astype(np.float32)
    else:
        muestra_conjunta = np.concatenate(muestras_por_imagen, axis=0)
        k_efectivo = max(1, min(k_objetivo, len(muestra_conjunta)))
        criterios = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.3)
        _, _, centros_w = cv2.kmeans(
            muestra_conjunta,
            k_efectivo,
            None,
            criterios,
            attempts=6,
            flags=cv2.KMEANS_PP_CENTERS,
        )
        centros_lab = centros_w / pesos_train
        centros_u8 = np.clip(np.round(centros_lab), 0, 255).astype(np.uint8).reshape(1, k_efectivo, 3)
        centros_rgb = cv2.cvtColor(centros_u8, cv2.COLOR_LAB2RGB).reshape(k_efectivo, 3)

    pesos_asig = np.array([0.54, 1.65, 1.65], dtype=np.float32)
    mapas_salida: List[np.ndarray] = []
    conteos_globales = np.zeros(k_efectivo, dtype=np.int64)
    etiquetas_crudas = []

    for lab, fg in labs:
        pix = lab[fg].astype(np.float32)
        dif = (pix[:, None, :] - centros_lab[None, :, :]) * pesos_asig
        etiq = np.argmin(np.sum(dif * dif, axis=2), axis=1).astype(np.int32)
        etiquetas_crudas.append((etiq, fg))
        conteos_globales += np.bincount(etiq, minlength=k_efectivo)

    orden = np.argsort(-conteos_globales)
    reemplazo = np.zeros(k_efectivo, dtype=np.int32)
    paleta_ordenada: List[tuple[int, int, int]] = []
    for n_idx, v_idx in enumerate(orden):
        reemplazo[v_idx] = n_idx
        c = centros_rgb[v_idx]
        paleta_ordenada.append((int(c[0]), int(c[1]), int(c[2])))

    kernel_vec = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    for etiq, fg in etiquetas_crudas:
        mapa = np.full(fg.shape, -1, dtype=np.int32)
        mapa[fg] = reemplazo[etiq]

        # Absorción selectiva de motas aisladas (< 10 px) SIN destruir contornos finos ni estrellas pequeñas
        mapa_limpio = mapa.copy()
        mascara_motas = np.zeros(fg.shape, dtype=bool)
        for idx_c in range(k_efectivo):
            m_u8 = (mapa == idx_c).astype(np.uint8)
            n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(m_u8, connectivity=8)
            if n_lbl <= 1:
                continue
            areas = stats[:, cv2.CC_STAT_AREA]
            chicos = np.where((areas < 10) & (np.arange(n_lbl) > 0))[0]
            if len(chicos) > 0:
                mascara_motas |= np.isin(lbls, chicos)

        if np.any(mascara_motas):
            mapa_limpio[mascara_motas] = -1
            # Rellenar motas eliminadas expandiendo los colores vecinos sólidos
            pendientes = mascara_motas.copy()
            for _ in range(3):
                if not np.any(pendientes):
                    break
                for idx_c in range(k_efectivo):
                    dil = cv2.dilate((mapa_limpio == idx_c).astype(np.uint8), kernel_vec) > 0
                    tomar = dil & pendientes
                    if np.any(tomar):
                        mapa_limpio[tomar] = idx_c
                        pendientes[tomar] = False
            if np.any(pendientes):
                mapa_limpio[pendientes] = mapa[pendientes]

        mapas_salida.append(mapa_limpio)

    return mapas_salida, paleta_ordenada


def mascara_a_geometria_mm(
    mascara_bool: np.ndarray,
    mm_por_px: float,
    cx_px: float,
    cy_px: float,
    simplificar_mm: float = 0.06,
    area_min_mm2: float = 0.25,
) -> Polygon | MultiPolygon:
    """Convierte una máscara binaria 2D en polígonos Shapely válidos en milímetros (eje Y corregido)."""
    u8 = (mascara_bool.astype(np.uint8)) * 255
    contornos, jerarquia = cv2.findContours(u8, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if not contornos or jerarquia is None:
        return Polygon()

    jer = jerarquia[0]
    poligonos = []

    def _pts_mm(cnt):
        pts = cnt.reshape(-1, 2).astype(np.float64)
        xs = (pts[:, 0] - cx_px) * mm_por_px
        ys = -(pts[:, 1] - cy_px) * mm_por_px
        return np.column_stack([xs, ys])

    for i, cnt in enumerate(contornos):
        if jer[i][3] != -1 or len(cnt) < 3:
            continue
        anillo_ext = _pts_mm(cnt)
        if len(anillo_ext) < 3:
            continue

        huecos = []
        hijo = jer[i][2]
        while hijo != -1:
            if len(contornos[hijo]) >= 3:
                anillo_h = _pts_mm(contornos[hijo])
                if len(anillo_h) >= 3:
                    huecos.append(anillo_h)
            hijo = jer[hijo][0]

        poly = Polygon(anillo_ext, huecos)
        if not poly.is_valid:
            poly = shapely.make_valid(poly)
        if simplificar_mm > 0:
            poly = poly.simplify(simplificar_mm, preserve_topology=True)
        if not poly.is_valid:
            poly = shapely.make_valid(poly)
        poligonos.append(poly)

    if not poligonos:
        return Polygon()

    unido = unary_union(poligonos)
    lista_limpia = []
    sub_geoms = list(unido.geoms) if hasattr(unido, "geoms") else [unido]
    for g in sub_geoms:
        if isinstance(g, Polygon) and g.area >= area_min_mm2:
            lista_limpia.append(g)
        elif isinstance(g, MultiPolygon):
            for sg in g.geoms:
                if sg.area >= area_min_mm2:
                    lista_limpia.append(sg)

    return unary_union(lista_limpia) if lista_limpia else Polygon()


def extraer_poligonos_colores_en_caja(
    mapa_colores: np.ndarray,
    fg: np.ndarray,
    num_colores_paleta: int,
    ancho_obj_mm: float,
    alto_obj_mm: float,
    espejar_horizontal: bool = False,
    centro_xy: tuple[float, float] = (0.0, 0.0),
) -> Dict[int, Polygon | MultiPolygon]:
    if espejar_horizontal:
        mapa_uso = np.fliplr(mapa_colores)
        fg_uso = np.fliplr(fg)
    else:
        mapa_uso = mapa_colores
        fg_uso = fg

    ys, xs = np.where(fg_uso)
    if len(xs) == 0:
        return {}
    min_x, max_x = int(xs.min()), int(xs.max())
    min_y, max_y = int(ys.min()), int(ys.max())
    w_px = max(1, max_x - min_x + 1)
    h_px = max(1, max_y - min_y + 1)
    cx_px = (min_x + max_x) / 2.0
    cy_px = (min_y + max_y) / 2.0
    mm_por_px = min(ancho_obj_mm / float(w_px), alto_obj_mm / float(h_px))

    resultado: Dict[int, Polygon | MultiPolygon] = {}
    for idx_c in range(num_colores_paleta):
        mask_c = mapa_uso == idx_c
        if not np.any(mask_c):
            continue
        geom = mascara_a_geometria_mm(
            mask_c,
            mm_por_px=mm_por_px,
            cx_px=cx_px,
            cy_px=cy_px,
            simplificar_mm=0.05,
            area_min_mm2=min(AREA_MIN_ISLA_MM2, 0.22),
        )
        if geom is not None and not geom.is_empty:
            if centro_xy != (0.0, 0.0):
                geom = shp_translate(geom, xoff=centro_xy[0], yoff=centro_xy[1])
            resultado[idx_c] = geom
    return resultado
