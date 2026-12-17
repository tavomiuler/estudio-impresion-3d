"""
Persistencia segura y thread-safe de costos, historial, subidas base64 y limpieza en nube.
"""

import base64
import json
import os
from pathlib import Path
import shutil
import threading
from typing import Optional

from core.constants import COSTOS_DEFAULT, DIR_CONFIG, DIR_PEDIDOS

RUTA_COSTOS = DIR_CONFIG / "costos_taller.json"
_LOCK_COSTOS = threading.Lock()
MAX_IMG_BYTES = 10 * 1024 * 1024  # 10 MB por imagen


def cargar_costos() -> dict:
    with _LOCK_COSTOS:
        if RUTA_COSTOS.exists():
            try:
                datos = json.loads(RUTA_COSTOS.read_text(encoding="utf-8"))
                merged = dict(COSTOS_DEFAULT)
                merged.update(datos)
                return merged
            except Exception:
                pass
        RUTA_COSTOS.parent.mkdir(parents=True, exist_ok=True)
        RUTA_COSTOS.write_text(json.dumps(COSTOS_DEFAULT, indent=2, ensure_ascii=False), encoding="utf-8")
        return dict(COSTOS_DEFAULT)


def guardar_costos(nuevos: dict) -> dict:
    with _LOCK_COSTOS:
        actual = dict(COSTOS_DEFAULT)
        if RUTA_COSTOS.exists():
            try:
                actual.update(json.loads(RUTA_COSTOS.read_text(encoding="utf-8")))
            except Exception:
                pass
        for k, v_def in COSTOS_DEFAULT.items():
            if k in nuevos:
                if isinstance(v_def, str):
                    actual[k] = str(nuevos[k]).strip()[:12] or v_def
                else:
                    val = float(nuevos[k])
                    if val < 0 or val > 100000:
                        raise ValueError(f"Valor fuera de rango para {k}: {val}")
                    actual[k] = val
        RUTA_COSTOS.parent.mkdir(parents=True, exist_ok=True)
        RUTA_COSTOS.write_text(json.dumps(actual, indent=2, ensure_ascii=False), encoding="utf-8")
        return actual


def hex_a_rgb(hex_str: str) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return (30, 30, 30)
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return (30, 30, 30)


def guardar_data_url(data_url: str, carpeta: Path, nombre_base: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    if "," in data_url:
        cabecera, cuerpo = data_url.split(",", 1)
        cab_l = cabecera.lower()
        ext = ".png"
        if "image/jpeg" in cab_l or "image/jpg" in cab_l:
            ext = ".jpg"
        elif "image/webp" in cab_l:
            ext = ".webp"
    else:
        cuerpo = data_url
        ext = ".png"

    datos = base64.b64decode(cuerpo, validate=False)
    if len(datos) > MAX_IMG_BYTES:
        raise ValueError("La imagen supera el límite máximo permitido de 10 MB.")
    if len(datos) < 32:
        raise ValueError("El archivo de imagen está vacío o dañado.")

    destino = carpeta / f"{nombre_base}{ext}"
    destino.write_bytes(datos)
    return destino


def resolver_archivo_pedido_seguro(rel_str: str) -> Optional[Path]:
    """Protección estricta contra Path Traversal usando `Path.is_relative_to()`."""
    raiz = DIR_PEDIDOS.resolve()
    limpia = (rel_str or "").lstrip("/\\")
    if not limpia:
        return None
    try:
        destino = (raiz / limpia).resolve()
        if destino.is_relative_to(raiz) and destino.is_file():
            return destino
    except Exception:
        return None
    return None


def ruta_relativa_url(ruta_abs: str | Path) -> str:
    p = Path(ruta_abs).resolve()
    rel = p.relative_to(DIR_PEDIDOS.resolve()).as_posix()
    return f"/api/archivo?ruta={rel}"


def listar_historial_pedidos(limite: int = 30) -> list:
    items = []
    if not DIR_PEDIDOS.exists():
        return items
    fichas = sorted(DIR_PEDIDOS.rglob("*_ficha.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for fpath in fichas[:limite]:
        try:
            data = json.loads(fpath.read_text(encoding="utf-8"))
            arch = data.get("archivos", {})
            p_3mf = arch.get("3mf_multicolor", "")
            p_png = arch.get("vista_previa_ambas_caras_png", "")
            p_glb = arch.get("glb_vista_3d", "")
            if not p_3mf or not Path(p_3mf).exists():
                continue
            camas = arch.get("camas_lote_3mf", [])
            url_cama = ""
            if camas and Path(camas[0].get("archivo_3mf", "")).exists():
                url_cama = ruta_relativa_url(camas[0]["archivo_3mf"])
            items.append(
                {
                    "nombre": fpath.stem.replace("_ficha", ""),
                    "carpeta": fpath.parent.name,
                    "producto": data.get("producto", "llavero"),
                    "forma": data.get("forma_resuelta", ""),
                    "caras": data.get("caras", 1),
                    "orientacion": data.get("orientacion", ""),
                    "colores": [f.get("hex", "#111827") for f in data.get("filamentos_3mf", [])],
                    "dimensiones_mm": data.get("dimensiones_mm", []),
                    "url_3mf": ruta_relativa_url(p_3mf) + "&descargar=1",
                    "url_glb": (ruta_relativa_url(p_glb) + "&descargar=1") if p_glb and Path(p_glb).exists() else "",
                    "url_cama": (url_cama + "&descargar=1") if url_cama else "",
                    "url_png": ruta_relativa_url(p_png) if p_png and Path(p_png).exists() else "",
                }
            )
        except Exception:
            continue
    return items


def limpiar_pedidos_antiguos_nube(max_carpetas_web: int = 25) -> None:
    """En modo nube (Render efímero), conserva solo los últimos N pedidos `WEB_*` para cuidar disco."""
    if not (os.environ.get("RENDER") or os.environ.get("ESTUDIO_MODO_NUBE") == "1"):
        return
    if not DIR_PEDIDOS.exists():
        return
    web_dirs = sorted(
        [d for d in DIR_PEDIDOS.iterdir() if d.is_dir() and d.name.startswith("WEB_")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for viejo in web_dirs[max_carpetas_web:]:
        shutil.rmtree(viejo, ignore_errors=True)
