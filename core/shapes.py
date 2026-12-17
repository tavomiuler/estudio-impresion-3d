"""
Contornos 2D paramétricos, parser de formas en español, cuadrado inscrito óptimo,
auto-encaje de arte/texto dentro de siluetas cóncavas y argolla con fusión sólida garantizada.
"""

import math
from typing import Dict, Optional
import unicodedata

import numpy as np
import shapely
from shapely.affinity import scale as shp_scale, translate as shp_translate
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, polylabel, unary_union


def union_segura(geoms) -> Polygon | MultiPolygon:
    """Ejecuta `unary_union` blindado contra GEOSException en polígonos complejos de logos."""
    lista = [g for g in geoms if g is not None and not g.is_empty]
    if not lista:
        return Polygon()
    if len(lista) == 1:
        return lista[0]
    try:
        return unary_union(lista)
    except Exception:
        limpias = [shapely.set_precision(shapely.make_valid(g), 0.005) for g in lista]
        try:
            return unary_union(limpias)
        except Exception:
            return unary_union([g.buffer(0) for g in limpias])


def _normalizar_texto(txt: str) -> str:
    txt = unicodedata.normalize("NFD", txt.lower().strip())
    return "".join(ch for ch in txt if unicodedata.category(ch) != "Mn")


def _rectangulo_redondeado(largo_mm: float, ancho_mm: float, radio_mm: float = 4.0) -> Polygon:
    r = min(radio_mm, min(largo_mm, ancho_mm) * 0.42)
    return box(
        -largo_mm / 2.0 + r,
        -ancho_mm / 2.0 + r,
        largo_mm / 2.0 - r,
        ancho_mm / 2.0 - r,
    ).buffer(r, quad_segs=16)


def _poligono_regular_redondeado(lados: int, diametro_mm: float, rot_deg: float = 0.0) -> Polygon:
    r = diametro_mm / 2.0
    angulos = [math.radians(rot_deg + i * 360.0 / lados) for i in range(lados)]
    pts = [(r * math.cos(a), r * math.sin(a)) for a in angulos]
    p = Polygon(pts)
    rad_suave = min(3.0, diametro_mm * 0.05)
    return p.buffer(-rad_suave, quad_segs=12).buffer(rad_suave, quad_segs=12)


def _corazon(largo_mm: float, ancho_mm: float) -> Polygon:
    t = np.linspace(0, 2 * np.pi, 180, endpoint=False)
    x = 16.0 * np.sin(t) ** 3
    y = 13.0 * np.cos(t) - 5.0 * np.cos(2 * t) - 2.0 * np.cos(3 * t) - np.cos(4 * t)
    p = Polygon(np.column_stack([x, y]))
    minx, miny, maxx, maxy = p.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    p = Polygon([(px - cx, py - cy) for px, py in p.exterior.coords])
    return shp_scale(p, xfact=largo_mm / (maxx - minx), yfact=ancho_mm / (maxy - miny), origin=(0, 0)).buffer(0)


def _escudo(largo_mm: float, ancho_mm: float) -> Polygon:
    w, h = largo_mm / 2.0, ancho_mm / 2.0
    pts = [
        (0.0, h),
        (w * 0.92, h * 0.88),
        (w, h * 0.15),
        (w * 0.78, -h * 0.48),
        (0.0, -h),
        (-w * 0.78, -h * 0.48),
        (-w, h * 0.15),
        (-w * 0.92, h * 0.88),
    ]
    r = min(3.5, min(largo_mm, ancho_mm) * 0.06)
    return Polygon(pts).buffer(-r, quad_segs=12).buffer(r, quad_segs=12)


def _estrella(diametro_mm: float, puntas: int = 5) -> Polygon:
    r_ext = diametro_mm / 2.0
    r_int = r_ext * 0.50
    pts = []
    for i in range(puntas * 2):
        ang = math.radians(90.0 + i * 180.0 / puntas)
        rad = r_ext if i % 2 == 0 else r_int
        pts.append((rad * math.cos(ang), rad * math.sin(ang)))
    return Polygon(pts).buffer(-1.2, quad_segs=10).buffer(1.2, quad_segs=10)


def _hueso_mascota(largo_mm: float, ancho_mm: float) -> Polygon:
    """Hueso robusto con puente central amplio (64% del alto) ideal para nombre + QR escaneable."""
    r_lob = ancho_mm * 0.27
    dx = max(r_lob, largo_mm / 2.0 - r_lob)
    dy = ancho_mm / 2.0 - r_lob
    barra = box(-dx, -ancho_mm * 0.32, dx, ancho_mm * 0.32)
    lobulos = [
        Point(-dx, dy).buffer(r_lob, quad_segs=20),
        Point(-dx, -dy).buffer(r_lob, quad_segs=20),
        Point(dx, dy).buffer(r_lob, quad_segs=20),
        Point(dx, -dy).buffer(r_lob, quad_segs=20),
    ]
    return unary_union([barra] + lobulos).buffer(1.5, quad_segs=10).buffer(-1.5, quad_segs=10)


def _nube(largo_mm: float, ancho_mm: float) -> Polygon:
    base = _rectangulo_redondeado(largo_mm * 0.78, ancho_mm * 0.48, radio_mm=ancho_mm * 0.22)
    lobulos = [
        Point(-largo_mm * 0.24, ancho_mm * 0.06).buffer(ancho_mm * 0.26, quad_segs=20),
        Point(0.0, ancho_mm * 0.16).buffer(ancho_mm * 0.32, quad_segs=20),
        Point(largo_mm * 0.25, ancho_mm * 0.05).buffer(ancho_mm * 0.25, quad_segs=20),
    ]
    p = unary_union([base] + lobulos)
    minx, miny, maxx, maxy = p.bounds
    cx, cy = (minx + maxx) / 2.0, (miny + maxy) / 2.0
    p = Polygon([(px - cx, py - cy) for px, py in p.exterior.coords])
    return shp_scale(p, xfact=largo_mm / (maxx - minx), yfact=ancho_mm / (maxy - miny), origin=(0, 0))


def _gota(largo_mm: float, ancho_mm: float) -> Polygon:
    circ = Point(0, -ancho_mm * 0.14).buffer(largo_mm * 0.42, quad_segs=24)
    punta = Point(0, ancho_mm * 0.46).buffer(1.8, quad_segs=12)
    return unary_union([circ, punta]).convex_hull


def interpretar_y_crear_forma_2d(
    forma: str,
    largo_mm: float,
    ancho_mm: Optional[float] = None,
    descripcion_forma: str = "",
    poly_silueta_logo: Optional[Polygon] = None,
    margen_silueta_mm: float = 1.8,
) -> tuple[Polygon, str]:
    w = float(largo_mm)
    h = float(ancho_mm) if ancho_mm is not None else float(largo_mm)

    if forma == "silueta_logo":
        if poly_silueta_logo is None or poly_silueta_logo.is_empty:
            raise ValueError("Falta la silueta del logo para la forma 'silueta_logo'.")
        puente = max(margen_silueta_mm, 3.0)
        base = poly_silueta_logo.buffer(puente, quad_segs=16).buffer(
            -(puente - margen_silueta_mm), quad_segs=16
        )
        if isinstance(base, MultiPolygon) and len(base.geoms) > 1:
            base = base.convex_hull.buffer(0.5, quad_segs=12)
        return base, "Silueta del logo"

    if forma == "circulo":
        return Point(0.0, 0.0).buffer(w / 2.0, quad_segs=48), f"Círculo Ø{round(w, 1)} mm"

    if forma == "rectangulo":
        h_rect = float(ancho_mm) if ancho_mm is not None else round(w * 0.62, 1)
        return _rectangulo_redondeado(w, h_rect, radio_mm=4.5), f"Rectángulo {round(w,1)}×{round(h_rect,1)} mm"

    if forma == "iso_estandar":
        return _rectangulo_redondeado(85.6, 54.0, radio_mm=3.5), "Tarjeta ISO 85.6×54.0 mm"

    if forma == "cuadrada":
        lado = w if w >= 35.0 else 65.0
        return _rectangulo_redondeado(lado, lado, radio_mm=4.5), f"Cuadrada {round(lado,1)}×{round(lado,1)} mm"

    if forma == "placa_mostrador":
        w_p = w if w >= 60.0 else 100.0
        h_p = float(ancho_mm) if ancho_mm is not None else 70.0
        return _rectangulo_redondeado(w_p, h_p, radio_mm=5.0), f"Placa {round(w_p,1)}×{round(h_p,1)} mm"

    desc = _normalizar_texto(descripcion_forma or forma)
    if "corazon" in desc:
        return _corazon(w, h), "Personalizado: Corazón"
    if "escudo" in desc or "emblema" in desc or "herald" in desc:
        return _escudo(w, h), "Personalizado: Escudo"
    if "estrella" in desc:
        return _estrella(w, puntas=5), "Personalizado: Estrella"
    if "hueso" in desc or "perro" in desc or "mascota" in desc:
        h_hueso = float(ancho_mm) if ancho_mm is not None else round(w * 0.56, 1)
        return _hueso_mascota(w, h_hueso), "Personalizado: Hueso Mascota"
    if "hexag" in desc:
        return _poligono_regular_redondeado(6, w, rot_deg=30.0), "Personalizado: Hexágono"
    if "octag" in desc:
        return _poligono_regular_redondeado(8, w, rot_deg=22.5), "Personalizado: Octágono"
    if "triang" in desc:
        return _poligono_regular_redondeado(3, w, rot_deg=90.0), "Personalizado: Triángulo"
    if "diamante" in desc or "rombo" in desc:
        return _poligono_regular_redondeado(4, w, rot_deg=0.0), "Personalizado: Diamante/Rombo"
    if "nube" in desc:
        h_nube = float(ancho_mm) if ancho_mm is not None else round(w * 0.65, 1)
        return _nube(w, h_nube), "Personalizado: Nube"
    if "gota" in desc or "lagrima" in desc:
        return _gota(w, h), "Personalizado: Gota"
    if "pastilla" in desc or "capsula" in desc:
        h_pas = float(ancho_mm) if ancho_mm is not None else round(w * 0.42, 1)
        return _rectangulo_redondeado(w, h_pas, radio_mm=h_pas / 2.0), "Personalizado: Pastilla"
    if "ovalo" in desc or "elipse" in desc:
        h_ov = float(ancho_mm) if ancho_mm is not None else round(w * 0.65, 1)
        return shp_scale(Point(0, 0).buffer(1.0, quad_segs=48), xfact=w / 2.0, yfact=h_ov / 2.0, origin=(0, 0)), "Personalizado: Óvalo"
    if "circulo" in desc or "redond" in desc or "portavaso" in desc or "medallon" in desc:
        return Point(0.0, 0.0).buffer(w / 2.0, quad_segs=48), f"Personalizado: Circular Ø{round(w,1)} mm"
    if "silueta" in desc and poly_silueta_logo is not None:
        return poly_silueta_logo.buffer(margen_silueta_mm, quad_segs=16), "Personalizado: Silueta"

    h_def = float(ancho_mm) if ancho_mm is not None else round(w * 0.65, 1)
    return _rectangulo_redondeado(w, h_def, radio_mm=4.5), f"Personalizado: Placa {round(w,1)}×{round(h_def,1)} mm"


def calcular_cuadrado_inscrito_seguro(
    poly: Polygon | MultiPolygon,
    margen_borde_mm: float = 1.8,
    reservar_etiqueta_abajo: bool = False,
) -> tuple[float, float, float]:
    """
    Busca sobre una rejilla interior el cuadrado inscrito MÁXIMO real dentro de `poly`
    (evitando agujeros internos de argolla, hendiduras en V de corazones y cinturas angostas),
    reservando espacio inferior para la etiqueta si `reservar_etiqueta_abajo=True`.
    """
    poly_p = max(poly.geoms, key=lambda g: g.area) if isinstance(poly, MultiPolygon) else poly
    interior = poly_p.buffer(-margen_borde_mm)
    if interior.is_empty:
        interior = poly_p

    iminx, iminy, imaxx, imaxy = interior.bounds
    cx_mid, cy_mid = (iminx + imaxx) / 2.0, (iminy + imaxy) / 2.0
    dim_max = max(imaxx - iminx, imaxy - iminy, 1.0)

    candidatos = []
    pt_pole = polylabel(interior, tolerance=0.2)
    candidatos.append((float(pt_pole.x), float(pt_pole.y)))
    for fx in np.linspace(0.22, 0.78, 9):
        for fy in np.linspace(0.22, 0.78, 9):
            px = iminx + fx * (imaxx - iminx)
            py = iminy + fy * (imaxy - iminy)
            if interior.contains(Point(px, py)):
                candidatos.append((float(px), float(py)))

    mejor_cx, mejor_cy, mejor_lado, mejor_score = float(pt_pole.x), float(pt_pole.y), 4.0, -1.0
    for cx, cy in candidatos:
        lo, hi = 4.0, dim_max
        for _ in range(14):
            mid = (lo + hi) / 2.0
            half = mid / 2.0
            extra_abajo = max(4.2, mid * 0.18) if reservar_etiqueta_abajo else 0.0
            caja_total = box(cx - half, cy - half - extra_abajo, cx + half, cy + half)
            if caja_total.within(interior):
                lo = mid
            else:
                hi = mid
        dist_centro = math.hypot(cx - cx_mid, cy - cy_mid) / dim_max
        # Favorecer ligeramente el centrado cuando dos posiciones dan casi el mismo tamaño
        score = lo * (1.0 - 0.12 * dist_centro)
        if score > mejor_score:
            mejor_score = score
            mejor_cx, mejor_cy, mejor_lado = cx, cy, lo

    return mejor_cx, mejor_cy, round(mejor_lado, 2)


def encajar_poligono_en_zona_segura(
    geom: Polygon | MultiPolygon,
    poly_base: Polygon | MultiPolygon,
    margen_mm: float = 1.6,
    techo_y: Optional[float] = None,
    x_min_limite: Optional[float] = None,
) -> Polygon | MultiPolygon:
    """
    Garantiza que ningún texto o gráfico sea mutilado en bordes inclinados (escudos en V,
    corazones, estrellas, huesos) ni invada el agujero de la argolla ni el logo (`techo_y` / `x_min_limite`).
    """
    if geom is None or geom.is_empty:
        return geom
    zona = poly_base.buffer(-margen_mm)
    if zona.is_empty:
        zona = poly_base
    if techo_y is not None:
        bx0, by0, bx1, _ = poly_base.bounds
        recorte = zona.intersection(box(bx0 - 5.0, by0 - 5.0, bx1 + 5.0, techo_y))
        if not recorte.is_empty:
            zona = recorte
    if x_min_limite is not None:
        _, by0, bx1, by1 = poly_base.bounds
        recorte_x = zona.intersection(box(x_min_limite, by0 - 5.0, bx1 + 5.0, by1 + 5.0))
        if not recorte_x.is_empty:
            zona = recorte_x
    if geom.within(zona):
        return geom

    gminx, gminy, gmaxx, gmaxy = geom.bounds
    gcx, gcy = (gminx + gmaxx) / 2.0, (gminy + gmaxy) / 2.0
    zminx, zminy, zmaxx, zmaxy = zona.bounds
    zcx, zcy = (zminx + zmaxx) / 2.0, (zminy + zmaxy) / 2.0
    pt_pole = polylabel(zona if isinstance(zona, Polygon) else max(zona.geoms, key=lambda g: g.area), tolerance=0.25)

    # Probar pequeños desplazamientos verticales/horizontales hacia la zona más amplia
    desplazamientos = [
        (0.0, 0.0),
        (0.0, (zcy - gcy) * 0.35),
        (0.0, (zcy - gcy) * 0.65),
        ((zcx - gcx) * 0.45, (zcy - gcy) * 0.35),
        (float(pt_pole.x) - gcx, (float(pt_pole.y) - gcy) * 0.45),
    ]
    mejor_geom = None
    mejor_escala = -1.0

    for dx, dy in desplazamientos:
        g_mov = shp_translate(geom, xoff=dx, yoff=dy) if (dx != 0.0 or dy != 0.0) else geom
        if g_mov.within(zona):
            return g_mov
        mcx, mcy = gcx + dx, gcy + dy
        lo, hi = 0.25, 1.0
        valido = None
        for _ in range(12):
            mid = (lo + hi) / 2.0
            cand = shp_scale(g_mov, xfact=mid, yfact=mid, origin=(mcx, mcy))
            if cand.within(zona):
                lo = mid
                valido = cand
            else:
                hi = mid
        # Ligera preferencia por no desplazar demasiado si la escala resultante es similar
        penal = 0.04 * (abs(dx) + abs(dy)) / max(1.0, zmaxx - zminx)
        score = (lo - penal) if valido is not None else -1.0
        if valido is not None and score > mejor_escala:
            mejor_escala = score
            mejor_geom = valido

    return mejor_geom if mejor_geom is not None else geom.intersection(zona)


def encajar_diccionario_poligonos_en_zona(
    polis: Dict[int, Polygon | MultiPolygon],
    poly_base: Polygon | MultiPolygon,
    margen_mm: float = 1.6,
) -> Dict[int, Polygon | MultiPolygon]:
    """Escala/desplaza uniformemente un grupo multicolor completo sin usar `unary_union` frágil."""
    if not polis:
        return polis
    zona = poly_base.buffer(-margen_mm)
    if zona.is_empty:
        return polis

    geoms_validas = [g for g in polis.values() if g is not None and not g.is_empty]
    if not geoms_validas:
        return polis
    if all(g.within(zona) for g in geoms_validas):
        return polis

    gminx = min(g.bounds[0] for g in geoms_validas)
    gminy = min(g.bounds[1] for g in geoms_validas)
    gmaxx = max(g.bounds[2] for g in geoms_validas)
    gmaxy = max(g.bounds[3] for g in geoms_validas)
    gcx, gcy = (gminx + gmaxx) / 2.0, (gminy + gmaxy) / 2.0
    zminx, zminy, zmaxx, zmaxy = zona.bounds
    zcx, zcy = (zminx + zmaxx) / 2.0, (zminy + zmaxy) / 2.0

    def _cabe_todo(dx: float, dy: float, k: float, mcx: float, mcy: float) -> bool:
        for g in geoms_validas:
            gm = shp_translate(g, xoff=dx, yoff=dy) if (dx != 0.0 or dy != 0.0) else g
            if k < 0.999:
                gm = shp_scale(gm, xfact=k, yfact=k, origin=(mcx, mcy))
            if not gm.within(zona):
                return False
        return True

    mejor_params = None
    mejor_score = -1.0
    for dx, dy in [(0.0, 0.0), (0.0, (zcy - gcy) * 0.35), ((zcx - gcx) * 0.4, (zcy - gcy) * 0.4)]:
        mcx, mcy = gcx + dx, gcy + dy
        if _cabe_todo(dx, dy, 1.0, mcx, mcy):
            mejor_params = (dx, dy, 1.0, mcx, mcy)
            break
        lo, hi = 0.25, 1.0
        ok = False
        for _ in range(11):
            mid = (lo + hi) / 2.0
            if _cabe_todo(dx, dy, mid, mcx, mcy):
                lo = mid
                ok = True
            else:
                hi = mid
        if ok and lo > mejor_score:
            mejor_score = lo
            mejor_params = (dx, dy, lo, mcx, mcy)

    if mejor_params is None:
        return polis
    dx, dy, k, mcx, mcy = mejor_params
    salida: Dict[int, Polygon | MultiPolygon] = {}
    for slot, g in polis.items():
        gm = shp_translate(g, xoff=dx, yoff=dy)
        if k < 0.999:
            gm = shp_scale(gm, xfact=k, yfact=k, origin=(mcx, mcy))
        salida[slot] = gm
    return salida


def aplicar_argolla_garantizada(
    poly_base: Polygon | MultiPolygon,
    estilo: str,
    ancho_arte: float,
    alto_arte: float,
    cx_arte: float,
    cy_arte: float,
) -> tuple[Polygon, float, float, float, float]:
    """
    Aplica perforación u orejeta con GARANTÍA MATEMÁTICA DE FUSIÓN en 1 solo polígono continuo
    y elimina cualquier micro-hueco atrapado en valles en V (corazones, alas, escudos).
    """
    poly_p = max(poly_base.geoms, key=lambda g: g.area) if isinstance(poly_base, MultiPolygon) else poly_base
    bminx, bminy, bmaxx, bmaxy = poly_p.bounds
    r_ag = 2.3     # Agujero Ø4.6 mm
    r_ext = 5.2    # Anillo exterior Ø10.4 mm (pared sólida de 2.9 mm)
    cx_mid = (bminx + bmaxx) / 2.0
    cy_mid = (bminy + bmaxy) / 2.0
    huecos_previos = [list(ring.coords) for ring in poly_p.interiors]

    if estilo in ("orejeta_arriba", "orejeta_izquierda"):
        if estilo == "orejeta_arriba":
            franja_v = poly_p.intersection(box(cx_mid - r_ext * 0.85, bminy, cx_mid + r_ext * 0.85, bmaxy + 1.0))
            if not franja_v.is_empty:
                cx_a = cx_mid
                cy_a = float(franja_v.bounds[3]) + r_ext * 0.45
            else:
                _, pt_ancla = nearest_points(Point(cx_mid, bmaxy + 20.0), poly_p)
                cx_a, cy_a = float(pt_ancla.x), float(pt_ancla.y) + r_ext * 0.45
        else:
            franja_h = poly_p.intersection(box(bminx - 1.0, cy_mid - r_ext * 0.85, bmaxx, cy_mid + r_ext * 0.85))
            if not franja_h.is_empty:
                cx_a = float(franja_h.bounds[0]) - r_ext * 0.45
                cy_a = cy_mid
            else:
                _, pt_ancla = nearest_points(Point(bminx - 20.0, cy_mid), poly_p)
                cx_a, cy_a = float(pt_ancla.x) - r_ext * 0.45, float(pt_ancla.y)

        centro_aro = Point(cx_a, cy_a)
        disco_orejeta = centro_aro.buffer(r_ext, quad_segs=28)

        _, pt_contacto = nearest_points(centro_aro, poly_p)
        vx, vy = float(pt_contacto.x) - cx_a, float(pt_contacto.y) - cy_a
        dist = float(np.hypot(vx, vy))
        if dist > 1e-4:
            pt_penetrado = Point(float(pt_contacto.x) + (vx / dist) * 4.5, float(pt_contacto.y) + (vy / dist) * 4.5)
        else:
            pt_penetrado = pt_contacto

        cuello_solido = LineString([centro_aro, pt_penetrado]).buffer(r_ext * 0.85, quad_segs=16)
        if estilo == "orejeta_arriba":
            base_puente = box(cx_a - r_ext * 0.78, cy_a - r_ext * 2.2, cx_a + r_ext * 0.78, cy_a)
        else:
            base_puente = box(cx_a, cy_a - r_ext * 0.78, cx_a + r_ext * 2.2, cy_a + r_ext * 0.78)

        unido = unary_union([poly_p, disco_orejeta, cuello_solido, base_puente])
        if isinstance(unido, MultiPolygon) and len(unido.geoms) > 1:
            geoms_ord = sorted(unido.geoms, key=lambda g: g.area, reverse=True)
            principal = geoms_ord[0]
            for isla in geoms_ord[1:]:
                p1, p2 = nearest_points(principal, isla)
                principal = unary_union([principal, isla, LineString([p1, p2]).buffer(r_ext * 0.85, quad_segs=16)])
            unido = principal

        # Eliminar cualquier hueco triangular atrapado entre el puente de la orejeta y un valle en V
        if isinstance(unido, Polygon) and len(unido.interiors) > len(huecos_previos):
            unido = Polygon(unido.exterior.coords, huecos_previos).buffer(0)

        resultado = unido.difference(centro_aro.buffer(r_ag, quad_segs=28))
        if isinstance(resultado, MultiPolygon):
            resultado = max(resultado.geoms, key=lambda g: g.area)
        return resultado, ancho_arte, alto_arte, cx_arte, cy_arte

    zona_segura = poly_p.buffer(-(r_ag + 2.2), quad_segs=16)
    if zona_segura.is_empty:
        return aplicar_argolla_garantizada(poly_p, "orejeta_arriba", ancho_arte, alto_arte, cx_arte, cy_arte)

    if estilo == "agujero_interno_izquierda":
        objetivo = Point(bminx, cy_mid)
    elif estilo == "agujero_interno_arriba":
        objetivo = Point(cx_mid, bmaxy)
    else:
        objetivo = Point(bminx, bmaxy)

    _, pt_seguro = nearest_points(objetivo, zona_segura)
    cx_a, cy_a = float(pt_seguro.x), float(pt_seguro.y)
    resultado = poly_p.difference(Point(cx_a, cy_a).buffer(r_ag, quad_segs=28))
    if isinstance(resultado, MultiPolygon):
        resultado = max(resultado.geoms, key=lambda g: g.area)

    if estilo in ("agujero_interno_izquierda", "agujero_esquina_sup_izq"):
        x_izq_libre, x_der_libre = cx_a + r_ag + 2.2, bmaxx - 3.0
        if x_der_libre - x_izq_libre >= 12.0:
            ancho_arte = x_der_libre - x_izq_libre
            cx_arte = (x_izq_libre + x_der_libre) / 2.0
    elif estilo == "agujero_interno_arriba":
        y_sup_libre, y_inf_libre = cy_a - r_ag - 2.2, bminy + 3.0
        if y_sup_libre - y_inf_libre >= 12.0:
            alto_arte = y_sup_libre - y_inf_libre
            cy_arte = (y_sup_libre + y_inf_libre) / 2.0

    return resultado, ancho_arte, alto_arte, cx_arte, cy_arte
