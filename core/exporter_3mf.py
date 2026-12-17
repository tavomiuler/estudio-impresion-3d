"""
Exportador universal `.3MF` y `.GLB` con COLORES PREDEFINIDOS listos al abrir:

1. Bambu Studio / OrcaSlicer / Creality Print / Anycubic Slicer Next (`bbs_3mf.cpp`):
   - Incluye `xmlns:BambuStudio`, `xmlns:p`, `<metadata name="BambuStudio:3mfVersion">1</metadata>` y `p:UUID`.
   - Incluye `Metadata/project_settings.config` completo con `"from": "project"`, `"filament_colour"`,
     `"filament_type"`, `"filament_diameter"`, `"filament_is_support"`, `"filament_settings_id"` para que
     el laminador cree automáticamente las 2–4 bobinas con sus colores `#RRGGBB` reales al abrir el proyecto.
   - Incluye `Metadata/model_settings.config` con `<plate>` y asignación `<metadata key="extruder" value="1..4"/>`
     en cada sub-parte sólida.
2. PrusaSlicer:
   - Incluye `Metadata/Slic3r_PE.config` con `extruder_colour` y `filament_colour` separados por `;`.
3. Windows 3D Builder / Visor 3D / Cura / Estándar 3MF Core 1.0:
   - Incluye `<basematerials id="1">` con `displaycolor="#RRGGBBFF"` referenciado válidamente mediante
     `pid="1" pindex="{idx}"` en `<object>` y `pid="1" p1="{idx}"` en `<triangle>` (sin `requiredextensions`
     bloqueantes para visores estándar), además de `<m:colorgroup id="2">`.
"""

from dataclasses import dataclass
import io
import json
from pathlib import Path
from typing import List, Optional, Sequence
from xml.sax.saxutils import escape
import zipfile

import numpy as np
import trimesh


@dataclass
class CapaColor3D:
    nombre: str
    rgb: tuple[int, int, int]
    malla: trimesh.Trimesh
    extrusor_idx: int
    z_min_mm: float = 0.0
    z_max_mm: float = 0.0

    @property
    def hex_rgb(self) -> str:
        r, g, b = [max(0, min(255, int(c))) for c in self.rgb]
        return f"#{r:02X}{g:02X}{b:02X}"

    @property
    def hex_rgba_3mf(self) -> str:
        return f"{self.hex_rgb}FF"


def _uuid_det(num: int) -> str:
    return f"{num:08x}-3d00-4000-8000-{num:012x}"


def _escribir_modelo_xml(
    buf: io.StringIO,
    capas: List[CapaColor3D],
    nombre_ensamble: str,
    posiciones_xy: Optional[Sequence[tuple[float, float]]] = None,
) -> tuple[int, List[tuple[int, CapaColor3D]], int]:
    """Escribe `3D/3dmodel.model` universal compatible con Bambu/Orca, Prusa y Visores 3MF."""
    w = buf.write
    w('<?xml version="1.0" encoding="UTF-8"?>\n')
    w(
        '<model unit="millimeter" xml:lang="es-ES" '
        'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
        'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
        'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" '
        'xmlns:m="http://schemas.microsoft.com/3dmanufacturing/material/2015/02">\n'
    )
    w('  <metadata name="Application">BambuStudio-01.09.05.51</metadata>\n')
    w('  <metadata name="BambuStudio:3mfVersion">1</metadata>\n')
    w(f'  <metadata name="Title">{escape(nombre_ensamble)}</metadata>\n')
    w('  <resources>\n')

    # 1. Core 3MF <basematerials id="1"> (leído por 3D Builder, Visor 3D, Cura, PrusaSlicer)
    w('    <basematerials id="1">\n')
    for capa in capas:
        etiqueta = escape(f"Filamento_{capa.extrusor_idx}_{capa.nombre}_{capa.hex_rgb}")
        w(f'      <base name="{etiqueta}" displaycolor="{capa.hex_rgba_3mf}" />\n')
    w('    </basematerials>\n')

    # 2. Materials Extension <m:colorgroup id="2"> (estándar 3MF Materials)
    w('    <m:colorgroup id="2">\n')
    for capa in capas:
        w(f'      <m:color color="{capa.hex_rgba_3mf}" />\n')
    w('    </m:colorgroup>\n')

    ids_objetos: List[tuple[int, CapaColor3D]] = []
    for idx, capa in enumerate(capas):
        obj_id = idx + 3
        ids_objetos.append((obj_id, capa))
        verts = np.asarray(capa.malla.vertices, dtype=np.float64)
        caras = np.asarray(capa.malla.faces, dtype=np.int64)
        nombre_obj = escape(f"{capa.extrusor_idx}_{capa.nombre}_{capa.hex_rgb}")
        w(
            f'    <object id="{obj_id}" p:UUID="{_uuid_det(obj_id)}" '
            f'name="{nombre_obj}" type="model" pid="1" pindex="{idx}">\n'
        )
        w('      <mesh>\n        <vertices>\n')
        for vx, vy, vz in verts:
            w(f'          <vertex x="{vx:.4f}" y="{vy:.4f}" z="{vz:.4f}" />\n')
        w('        </vertices>\n        <triangles>\n')
        for v1, v2, v3 in caras:
            w(f'          <triangle v1="{int(v1)}" v2="{int(v2)}" v3="{int(v3)}" pid="2" p1="{idx}" />\n')
        w('        </triangles>\n      </mesh>\n    </object>\n')

    parent_id = len(capas) + 10
    w(
        f'    <object id="{parent_id}" p:UUID="{_uuid_det(parent_id)}" '
        f'name="{escape(nombre_ensamble)}" type="model">\n'
    )
    w('      <components>\n')
    for obj_id, _ in ids_objetos:
        w(f'        <component objectid="{obj_id}" p:UUID="{_uuid_det(100 + obj_id)}" />\n')
    w('      </components>\n    </object>\n  </resources>\n  <build p:UUID="00000000-3d00-4000-8000-000000000001">\n')

    # Centrar en cama estándar (110, 110) para que al abrir proyecto aparezca dentro del plato
    cx_plato, cy_plato = 110.0, 110.0
    if posiciones_xy and len(posiciones_xy) > 0:
        for inst_i, (px, py) in enumerate(posiciones_xy, start=1):
            tx, ty = cx_plato + float(px), cy_plato + float(py)
            w(
                f'    <item objectid="{parent_id}" p:UUID="{_uuid_det(1000 + inst_i)}" '
                f'transform="1 0 0 0 1 0 0 0 1 {tx:.3f} {ty:.3f} 0" printable="1" />\n'
            )
        num_instancias = len(posiciones_xy)
    else:
        w(
            f'    <item objectid="{parent_id}" p:UUID="{_uuid_det(1001)}" '
            f'transform="1 0 0 0 1 0 0 0 1 {cx_plato:.3f} {cy_plato:.3f} 0" printable="1" />\n'
        )
        num_instancias = 1

    w('  </build>\n</model>\n')
    return parent_id, ids_objetos, num_instancias


def exportar_3mf_multicolor(
    capas: List[CapaColor3D],
    ruta_salida_3mf: str | Path,
    nombre_ensamble: str = "Producto_Multicolor",
    posiciones_xy: Optional[Sequence[tuple[float, float]]] = None,
) -> Path:
    if not capas:
        raise ValueError("No hay capas 3D para exportar a .3MF.")

    ruta_out = Path(ruta_salida_3mf)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)

    buf_xml = io.StringIO()
    parent_id, ids_objetos, num_instancias = _escribir_modelo_xml(
        buf_xml, capas, nombre_ensamble, posiciones_xy
    )

    # 1. Metadata/model_settings.config (Bambu Studio / OrcaSlicer / Creality Print)
    cfg_xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<config>',
        f'  <object id="{parent_id}">',
        f'    <metadata key="name" value="{escape(nombre_ensamble)}"/>',
        '    <metadata key="extruder" value="1"/>',
    ]
    for obj_id, capa in ids_objetos:
        nombre_parte = escape(f"{capa.extrusor_idx}_{capa.nombre}_{capa.hex_rgb}")
        n_faces = int(len(capa.malla.faces))
        cfg_xml.extend(
            [
                f'    <part id="{obj_id}" subtype="normal_part">',
                f'      <metadata key="name" value="{nombre_parte}"/>',
                '      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>',
                f'      <metadata key="extruder" value="{capa.extrusor_idx}"/>',
                f'      <mesh_stat face_count="{n_faces}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>',
                '    </part>',
            ]
        )
    cfg_xml.append('  </object>')
    cfg_xml.extend(
        [
            '  <plate>',
            '    <metadata key="plater_id" value="1"/>',
            '    <metadata key="plater_name" value="Cama 1"/>',
            '    <metadata key="locked" value="false"/>',
        ]
    )
    for inst_idx in range(num_instancias):
        cfg_xml.extend(
            [
                '    <model_instance>',
                f'      <metadata key="object_id" value="{parent_id}"/>',
                f'      <metadata key="instance_id" value="{inst_idx}"/>',
                f'      <metadata key="identify_id" value="{100 + inst_idx}"/>',
                '    </model_instance>',
            ]
        )
    cfg_xml.extend(['  </plate>', '</config>'])

    # 2. Metadata/project_settings.config (JSON con todos los arrays sincronizados para Bambu / Orca)
    colores_por_slot = {capa.extrusor_idx: capa.hex_rgb for capa in capas}
    max_slot = max(colores_por_slot.keys()) if colores_por_slot else 1
    lista_colores = [colores_por_slot.get(s, "#FFFFFF") for s in range(1, max_slot + 1)]
    n_fil = len(lista_colores)
    project_settings = {
        "from": "project",
        "printer_settings_id": "Bambu Lab A1 0.4 nozzle",
        "print_settings_id": "0.20mm Standard @BBL A1",
        "filament_colour": lista_colores,
        "filament_type": ["PLA"] * n_fil,
        "filament_settings_id": ["Generic PLA"] * n_fil,
        "filament_vendor": ["Generic"] * n_fil,
        "filament_diameter": ["1.75"] * n_fil,
        "filament_is_support": ["0"] * n_fil,
        "nozzle_diameter": ["0.4"],
        "layer_height": "0.2",
        "initial_layer_print_height": "0.2",
    }

    # 3. Metadata/Slic3r_PE.config (para PrusaSlicer)
    col_semicolon = ";".join(lista_colores)
    slic3r_pe_cfg = (
        f"; Generado por Estudio 3D v2\n"
        f"extruder_colour = {col_semicolon}\n"
        f"filament_colour = {col_semicolon}\n"
        f"filament_type = {';'.join(['PLA'] * n_fil)}\n"
        f"nozzle_diameter = {';'.join(['0.4'] * n_fil)}\n"
        f"layer_height = 0.2\n"
    )

    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
        '  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />\n'
        '  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />\n'
        '  <Default Extension="config" ContentType="text/plain" />\n'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
        '  <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />\n'
        '</Relationships>'
    )

    with zipfile.ZipFile(str(ruta_out), mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("3D/3dmodel.model", buf_xml.getvalue())
        zf.writestr("Metadata/model_settings.config", "\n".join(cfg_xml))
        zf.writestr("Metadata/project_settings.config", json.dumps(project_settings, indent=2, ensure_ascii=False))
        zf.writestr("Metadata/Slic3r_PE.config", slic3r_pe_cfg)

    return ruta_out


def exportar_glb_vista_color(capas: List[CapaColor3D], ruta_salida_glb: str | Path) -> Path:
    ruta_out = Path(ruta_salida_glb)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)
    escena = trimesh.Scene()
    for idx, capa in enumerate(capas):
        copia = capa.malla.copy()
        r, g, b = [max(0, min(255, int(c))) for c in capa.rgb]
        copia.visual = trimesh.visual.TextureVisuals(
            material=trimesh.visual.material.PBRMaterial(
                baseColorFactor=[r / 255.0, g / 255.0, b / 255.0, 1.0],
                metallicFactor=0.05,
                roughnessFactor=0.55,
            )
        )
        escena.add_geometry(copia, node_name=f"Color_{idx + 1}_{capa.nombre}")
    escena.export(str(ruta_out))
    return ruta_out


def exportar_stl_unificado(capas: List[CapaColor3D], ruta_salida_stl: str | Path) -> Path:
    ruta_out = Path(ruta_salida_stl)
    ruta_out.parent.mkdir(parents=True, exist_ok=True)
    malla_total = trimesh.util.concatenate([c.malla for c in capas])
    malla_total.export(str(ruta_out))
    return ruta_out
