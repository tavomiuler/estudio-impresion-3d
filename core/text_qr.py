"""
Motor tipográfico multiplataforma (Windows + Linux Docker) y generador de Código QR 3D escaneable.
Prioriza la fuente incluida en `assets/fonts/DejaVuSans-Bold.ttf` para consistencia total.
"""

from pathlib import Path
from typing import Dict, List

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import qrcode
from shapely.affinity import translate as shp_translate
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from core.constants import DIR_ASSETS_FONTS
from core.shapes import calcular_cuadrado_inscrito_seguro, encajar_poligono_en_zona_segura
from core.vision import indice_contraste_contra_base, mascara_a_geometria_mm

FUENTES_CANDIDATAS: List[Path] = [
    DIR_ASSETS_FONTS / "DejaVuSans-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    Path("C:/Windows/Fonts/arialbd.ttf"),
    Path("C:/Windows/Fonts/segoeuib.ttf"),
    Path("C:/Windows/Fonts/verdanab.ttf"),
]


def cargar_fuente_bold(tam_px: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for ruta in FUENTES_CANDIDATAS:
        if ruta.exists():
            return ImageFont.truetype(str(ruta), tam_px)
    return ImageFont.load_default()


def _rasterizar_texto_mascara(linea1: str, linea2: str = "", tam_linea1_px: int = 160) -> np.ndarray:
    t1 = linea1.strip()
    t2 = linea2.strip()
    f1 = cargar_fuente_bold(tam_linea1_px)
    f2 = cargar_fuente_bold(int(tam_linea1_px * 0.62)) if t2 else None

    dummy = Image.new("L", (10, 10), 0)
    d = ImageDraw.Draw(dummy)
    bb1 = d.textbbox((0, 0), t1, font=f1)
    w1, h1 = bb1[2] - bb1[0], bb1[3] - bb1[1]

    w2 = h2 = 0
    gap = int(tam_linea1_px * 0.24) if t2 else 0
    if t2 and f2 is not None:
        bb2 = d.textbbox((0, 0), t2, font=f2)
        w2, h2 = bb2[2] - bb2[0], bb2[3] - bb2[1]

    pad = 32
    ancho_img = max(w1, w2) + 2 * pad
    alto_img = h1 + gap + h2 + 2 * pad

    lienzo = Image.new("L", (ancho_img, alto_img), 0)
    draw = ImageDraw.Draw(lienzo)
    draw.text(((ancho_img - w1) // 2 - bb1[0], pad - bb1[1]), t1, fill=255, font=f1)
    if t2 and f2 is not None:
        bb2 = draw.textbbox((0, 0), t2, font=f2)
        draw.text(((ancho_img - w2) // 2 - bb2[0], pad + h1 + gap - bb2[1]), t2, fill=255, font=f2)

    return np.asarray(lienzo, dtype=np.uint8) > 127


def renderizar_texto_a_poligono_mm(
    linea1: str,
    linea2: str = "",
    ancho_max_mm: float = 54.0,
    alto_max_mm: float = 18.0,
    espejar_x: bool = False,
    centro_xy: tuple[float, float] = (0.0, 0.0),
) -> Polygon | MultiPolygon:
    mask = _rasterizar_texto_mascara(linea1, linea2)
    if espejar_x:
        mask = np.fliplr(mask)

    ys, xs = np.where(mask)
    if len(xs) == 0:
        return Polygon()

    min_x, max_x = int(xs.min()), int(xs.max())
    min_y, max_y = int(ys.min()), int(ys.max())
    w_px = max(1, max_x - min_x + 1)
    h_px = max(1, max_y - min_y + 1)
    mm_por_px = min(ancho_max_mm / float(w_px), alto_max_mm / float(h_px))

    poly = mascara_a_geometria_mm(
        mask,
        mm_por_px=mm_por_px,
        cx_px=(min_x + max_x) / 2.0,
        cy_px=(min_y + max_y) / 2.0,
        simplificar_mm=0.04,
        area_min_mm2=0.14,
    )
    if centro_xy != (0.0, 0.0) and not poly.is_empty:
        poly = shp_translate(poly, xoff=centro_xy[0], yoff=centro_xy[1])
    return poly


def crear_silueta_nombre_troquelado(
    linea1: str,
    linea2: str = "",
    largo_mm: float = 65.0,
    margen_borde_mm: float = 2.6,
) -> tuple[Polygon, Polygon | MultiPolygon]:
    """Genera llavero 'nombre troquelado': base fluida continua uniendo letras/acentos + polígonos de texto."""
    ancho_letras = max(16.0, largo_mm - 2.0 * margen_borde_mm)
    alto_letras = max(10.0, largo_mm * (0.48 if linea2.strip() else 0.36))
    poly_letras = renderizar_texto_a_poligono_mm(
        linea1=linea1,
        linea2=linea2,
        ancho_max_mm=ancho_letras,
        alto_max_mm=alto_letras,
        espejar_x=False,
    )
    if poly_letras.is_empty:
        raise ValueError("No se pudo generar la geometría del texto proporcionado.")

    puente = max(margen_borde_mm + 2.8, 5.2)
    base = poly_letras.buffer(puente, quad_segs=16).buffer(-(puente - margen_borde_mm), quad_segs=16)
    if isinstance(base, MultiPolygon) and len(base.geoms) > 1:
        base = base.convex_hull.buffer(0.6, quad_segs=12)
    return base, poly_letras


def construir_qr_poligonos_en_cara(
    contenido_qr: str,
    poly_base: Polygon,
    paleta_rgb: List[tuple[int, int, int]],
    idx_base: int,
    espejar_x: bool,
    etiqueta_bajo_qr: str = "",
) -> tuple[Dict[int, Polygon | MultiPolygon], dict]:
    """
    Construye polígonos al ras sin solapamiento para Código QR 3D (+ etiqueta corta opcional)
    y devuelve `(poligonos_por_slot, info_qr_dict)`.
    """
    lums = [0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] for c in paleta_rgb]
    idx_oscuro = int(np.argmin(lums))
    idx_claro = int(np.argmax(lums))
    if idx_claro == idx_oscuro:
        raise ValueError("El código QR requiere al menos 2 colores con contraste.")

    tiene_etiqueta = bool(etiqueta_bajo_qr.strip())
    bminx, bminy, bmaxx, bmaxy = poly_base.bounds
    cx, cy, lado_placa = calcular_cuadrado_inscrito_seguro(
        poly_base, margen_borde_mm=1.6, reservar_etiqueta_abajo=tiene_etiqueta
    )
    etiqueta_lateral = False
    cx_et_lat = cy_et_lat = w_et_lat = 0.0

    # Si la pieza es apaisada/angosta en Y (ej. hueso de mascota o placa horizontal) y reservar etiqueta
    # abajo achica el QR por debajo de 23 mm, usar todo el alto disponible para el QR y poner etiqueta al lado.
    if tiene_etiqueta and lado_placa < 23.0 and (bmaxx - bminx) > (bmaxy - bminy) * 1.45:
        cx_full, cy_full, lado_full = calcular_cuadrado_inscrito_seguro(
            poly_base, margen_borde_mm=1.6, reservar_etiqueta_abajo=False
        )
        if lado_full > lado_placa + 2.0:
            interior = poly_base.buffer(-1.6)
            half_f = lado_full / 2.0
            # Intentar desplazar ligeramente el QR en X para dejar espacio lateral a la etiqueta
            mejor_x = cx_full
            for signo in (-1.0, 1.0):
                for despl in (8.0, 6.0, 4.0):
                    cand_x = cx_full + signo * despl
                    if box(cand_x - half_f, cy_full - half_f, cand_x + half_f, cy_full + half_f).within(interior):
                        mejor_x = cand_x
                        break
                if mejor_x != cx_full:
                    break
            cx, cy, lado_placa = mejor_x, cy_full, lado_full
            # Buscar cuál de los dos lados libres (izq o der del QR) tiene más ancho libre en `interior`
            franja_y = box(bminx, cy - lado_placa * 0.35, bmaxx, cy + lado_placa * 0.35).intersection(interior)
            lado_izq = franja_y.intersection(box(bminx, bminy, cx - half_f - 1.5, bmaxy))
            lado_der = franja_y.intersection(box(cx + half_f + 1.5, bminy, bmaxx, bmaxy))
            espacio_lat = lado_der if lado_der.area >= lado_izq.area else lado_izq
            if not espacio_lat.is_empty:
                eb0, _, eb1, _ = espacio_lat.bounds
                if (eb1 - eb0) >= 8.0:
                    etiqueta_lateral = True
                    cx_et_lat = (eb0 + eb1) / 2.0
                    cy_et_lat = cy
                    w_et_lat = (eb1 - eb0) * 0.92

    texto_codificar = contenido_qr.strip()
    nivel_ec = (
        qrcode.constants.ERROR_CORRECT_L
        if (len(texto_codificar) >= 22 or lado_placa < 26.0)
        else qrcode.constants.ERROR_CORRECT_M
    )
    qr = qrcode.QRCode(version=None, error_correction=nivel_ec, box_size=1, border=1)
    qr.add_data(texto_codificar)
    qr.make(fit=True)
    matriz = qr.get_matrix()
    n = len(matriz)

    # `placa_qr` aporta un margen claro adicional (quiet zone total >= 2.2 módulos) maximizando el paso en mm
    lado_qr = round(lado_placa * 0.90, 2)
    paso = lado_qr / float(n)
    mitad = lado_qr / 2.0
    mitad_placa = lado_placa / 2.0

    cajas_oscuras = []
    for f_idx, fila in enumerate(matriz):
        fila_uso = list(reversed(fila)) if espejar_x else fila
        y_top = cy + mitad - f_idx * paso
        y_bot = y_top - paso
        col = 0
        while col < n:
            if fila_uso[col]:
                ini = col
                while col < n and fila_uso[col]:
                    col += 1
                cajas_oscuras.append(box(cx - mitad + ini * paso, y_bot, cx - mitad + col * paso, y_top))
            else:
                col += 1

    geom_oscuro = unary_union(cajas_oscuras)
    r_esq = min(2.2, paso * 1.6)
    placa_qr = box(
        cx - mitad_placa + r_esq,
        cy - mitad_placa + r_esq,
        cx + mitad_placa - r_esq,
        cy + mitad_placa - r_esq,
    ).buffer(r_esq, quad_segs=10)
    geom_claro = placa_qr.difference(geom_oscuro)
    geom_marco_ext = poly_base.difference(placa_qr)

    poligonos: Dict[int, List[Polygon | MultiPolygon]] = {}

    def _add(slot: int, g: Polygon | MultiPolygon):
        if g is not None and not g.is_empty:
            poligonos.setdefault(slot, []).append(g)

    if tiene_etiqueta:
        idx_txt_qr = indice_contraste_contra_base(paleta_rgb, idx_base)
        if etiqueta_lateral:
            poly_et = renderizar_texto_a_poligono_mm(
                etiqueta_bajo_qr,
                "",
                ancho_max_mm=w_et_lat,
                alto_max_mm=min(6.0, lado_placa * 0.28),
                espejar_x=espejar_x,
                centro_xy=(cx_et_lat, cy_et_lat),
            )
            poly_et = encajar_poligono_en_zona_segura(poly_et, geom_marco_ext, margen_mm=1.4).intersection(geom_marco_ext)
        else:
            alto_et = max(3.2, min(4.6, lado_placa * 0.16))
            poly_et = renderizar_texto_a_poligono_mm(
                etiqueta_bajo_qr,
                "",
                ancho_max_mm=lado_placa * 0.94,
                alto_max_mm=alto_et,
                espejar_x=espejar_x,
                centro_xy=(cx, cy - mitad_placa - alto_et * 0.62 - 0.8),
            ).intersection(geom_marco_ext)
        if not poly_et.is_empty:
            geom_marco_ext = geom_marco_ext.difference(poly_et)
            _add(idx_txt_qr, poly_et)

    _add(idx_oscuro, geom_oscuro)
    _add(idx_claro, geom_claro)
    _add(idx_base, geom_marco_ext)

    unificados: Dict[int, Polygon | MultiPolygon] = {
        slot: (unary_union(gs) if len(gs) > 1 else gs[0]) for slot, gs in poligonos.items()
    }
    info_qr = {
        "contenido_qr": contenido_qr.strip(),
        "etiqueta_bajo_qr": etiqueta_bajo_qr.strip(),
        "lado_qr_mm": lado_qr,
        "matriz_modulos": f"{n}x{n}",
        "ancho_modulo_mm": round(paso, 3),
        "apto_boquilla_04mm": paso >= 0.72,
        "color_modulos_hex": f"#{paleta_rgb[idx_oscuro][0]:02X}{paleta_rgb[idx_oscuro][1]:02X}{paleta_rgb[idx_oscuro][2]:02X}",
        "color_fondo_qr_hex": f"#{paleta_rgb[idx_claro][0]:02X}{paleta_rgb[idx_claro][1]:02X}{paleta_rgb[idx_claro][2]:02X}",
    }
    return unificados, info_qr
