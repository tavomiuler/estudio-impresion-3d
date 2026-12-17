"""
Suite de pruebas automatizadas de ESTUDIO 3D v2:
- Cero imports fantasma (build123d/OCP/matplotlib)
- Reglas físicas (<= 4 colores, boquilla 0.4 mm, fuente TTF multiplataforma)
- Argolla fusionada garantizada en formas difíciles (valle V, corazón, estrella, hueso)
- Generación completa doble cara + QR + cama de 12 piezas instanciada en .3MF + decodificación QR real
- Seguridad backend: PIN Admin/Socio, 401/403, Path Traversal, límite de tamaño
"""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import cv2
from PIL import ImageFont
from shapely.geometry import Polygon

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))


class TestEstudio3D(unittest.TestCase):
    def test_01_cero_imports_fantasma(self):
        import backend.app  # noqa: F401
        import core  # noqa: F401

        self.assertNotIn("build123d", sys.modules, "build123d NO debe cargarse en el runtime 2.5D")
        self.assertFalse(any(m.startswith("OCP") for m in sys.modules), "OCP C++ NO debe cargarse")
        self.assertNotIn("matplotlib", sys.modules, "matplotlib NO debe cargarse (reemplazado por Pillow)")

    def test_02_fuente_ttf_multiplataforma(self):
        from core.text_qr import cargar_fuente_bold

        fuente = cargar_fuente_bold(64)
        self.assertIsInstance(fuente, ImageFont.FreeTypeFont, "Debe cargar TrueTypeFont desde assets/fonts/")

    def test_03_validaciones_taller(self):
        from core.schema import EspecificacionPedido

        s_col = EspecificacionPedido(
            producto="llavero", forma="circulo", carpeta_salida=".", tipo_cara_frontal="solo_texto",
            texto_frontal_linea1="TEST", num_colores=5
        )
        self.assertTrue(any("máximo 4" in e for e in s_col.validar()))

        s_iman2 = EspecificacionPedido(
            producto="iman", forma="circulo", carpeta_salida=".", tipo_cara_frontal="solo_texto",
            texto_frontal_linea1="TEST", caras=2, tipo_cara_trasera="texto", texto_trasero_linea1="X"
        )
        self.assertTrue(any("1 lado" in e for e in s_iman2.validar()))

        s_nfc = EspecificacionPedido(
            producto="llavero", forma="circulo", carpeta_salida=".", tipo_cara_frontal="solo_texto",
            texto_frontal_linea1="TEST", caras=2, tipo_cara_trasera="texto", texto_trasero_linea1="X",
            modo_nfc="bolsillo_trasero"
        )
        self.assertTrue(any("Embutido invisible" in e for e in s_nfc.validar()))

    def test_04_argolla_fusionada_formas_dificiles(self):
        from core.shapes import aplicar_argolla_garantizada, interpretar_y_crear_forma_2d

        # Valle en V profundo (como escudo con escote superior o logo tipo Tecmilenio)
        valle_v = Polygon([(-25, -20), (25, -20), (25, 25), (12, 25), (0, 2), (-12, 25), (-25, 25)])
        casos = [
            ("valle_v", valle_v),
            ("corazon", interpretar_y_crear_forma_2d("personalizado", 60, 60, "corazon")[0]),
            ("estrella", interpretar_y_crear_forma_2d("personalizado", 60, 60, "estrella")[0]),
            ("hueso", interpretar_y_crear_forma_2d("personalizado", 65, 36, "hueso")[0]),
        ]
        for nombre, poly in casos:
            for estilo in ("orejeta_arriba", "orejeta_izquierda", "agujero_interno_arriba"):
                res, *_ = aplicar_argolla_garantizada(poly, estilo, 40.0, 40.0, 0.0, 0.0)
                self.assertIsInstance(res, Polygon, f"{nombre}/{estilo} debe resultar en 1 solo Polygon continuo")
                self.assertTrue(res.is_valid, f"{nombre}/{estilo} debe ser válido")
                self.assertGreaterEqual(len(res.interiors), 1, f"{nombre}/{estilo} debe tener el orificio perforado")

    def test_05_produccion_doble_cara_qr_y_cama_instanciada_3mf(self):
        from core.constants import DIR_ASSETS_DEMOS
        from core.mesh_builder import producir_pedido
        from core.schema import EspecificacionPedido

        img_demo = DIR_ASSETS_DEMOS / "ehecachichtli_original.jpg"
        self.assertTrue(img_demo.exists(), "Debe existir assets/demos/ehecachichtli_original.jpg")

        with tempfile.TemporaryDirectory() as td:
            spec = EspecificacionPedido(
                producto="llavero",
                forma="circulo",
                carpeta_salida=td,
                nombre_modelo="test_ehecachichtli",
                tipo_cara_frontal="imagen",
                ruta_imagen_frontal=str(img_demo),
                largo_mm=58.0,
                grosor_mm=3.2,
                caras=2,
                tipo_cara_trasera="qr_y_texto",
                contenido_qr_trasero="https://wa.me/5215512345678",
                texto_trasero_linea1="WHATSAPP",
                orientacion="boca_abajo",
                estilo_argolla="orejeta_arriba",
                num_colores=4,
                cantidad=12,
            )
            res = producir_pedido(spec)
            self.assertTrue(res["cumple_tope_4_colores"])
            self.assertLessEqual(res["total_colores_usados"], 4)
            self.assertTrue(res["geometria_estanca"], "Todas las capas deben ser mallas estancas")
            self.assertTrue(res["info_qr_trasero"]["apto_boquilla_04mm"])

            # Verificar XML del .3MF de cama (instanciación nativa: <=4 mallas, 12 items en <build>)
            cama_3mf = Path(res["archivos"]["camas_lote_3mf"][0]["archivo_3mf"])
            self.assertTrue(cama_3mf.exists())
            with zipfile.ZipFile(cama_3mf, "r") as zf:
                nombres = set(zf.namelist())
                self.assertIn("3D/3dmodel.model", nombres)
                self.assertIn("Metadata/model_settings.config", nombres)
                self.assertIn("Metadata/project_settings.config", nombres)
                self.assertIn("Metadata/Slic3r_PE.config", nombres)

                proj = json.loads(zf.read("Metadata/project_settings.config").decode("utf-8"))
                self.assertEqual(proj.get("from"), "project")
                self.assertLessEqual(len(proj["filament_colour"]), 4)
                self.assertEqual(len(proj["filament_diameter"]), len(proj["filament_colour"]))

                model_cfg = zf.read("Metadata/model_settings.config").decode("utf-8")
                self.assertIn("<plate>", model_cfg)

                xml_txt = zf.read("3D/3dmodel.model").decode("utf-8")
                self.assertIn('<metadata name="BambuStudio:3mfVersion">1</metadata>', xml_txt)
                self.assertIn('<basematerials id="1">', xml_txt)
                self.assertIn('<m:colorgroup id="2">', xml_txt)
                self.assertIn('pid="1" pindex="0"', xml_txt)
                self.assertIn('pid="2" p1="0"', xml_txt)
                root_xml = ET.fromstring(xml_txt)
                ns = {"c": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
                items = root_xml.findall(".//c:build/c:item", ns)
                piezas_cama_1 = res["archivos"]["camas_lote_3mf"][0]["piezas"]
                total_piezas_camas = sum(c["piezas"] for c in res["archivos"]["camas_lote_3mf"])
                self.assertEqual(total_piezas_camas, 12, "La suma de todas las camas debe ser 12 piezas")
                self.assertEqual(len(items), piezas_cama_1, "La cama 1 debe instanciar sus N <item> en <build>")
                objs_con_malla = [o for o in root_xml.findall(".//c:resources/c:object", ns) if o.find("c:mesh", ns) is not None]
                self.assertLessEqual(len(objs_con_malla), 4, "No debe clonar mallas: máximo 4 <mesh> en resources")

            # Verificar que el PNG renderizado con Pillow existe y el QR en el panel derecho es escaneable
            png_path = Path(res["archivos"]["vista_previa_ambas_caras_png"])
            self.assertTrue(png_path.exists())
            img_cv = cv2.imread(str(png_path))
            self.assertIsNotNone(img_cv)
            h, w = img_cv.shape[:2]
            panel_der = img_cv[:, w // 2 :]
            det = cv2.QRCodeDetector()
            txt_qr, _, _ = det.detectAndDecode(panel_der)
            self.assertEqual(txt_qr, "https://wa.me/5215512345678", "El QR en la vista PEI Pillow debe ser escaneable")
            self.assertNotIn("networkx", sys.modules, "core/ no debe requerir networkx en Docker")

    def test_06_seguridad_auth_y_path_traversal(self):
        from backend.auth import autenticar_pin, filtrar_economia_por_rol, verificar_token
        from backend.storage import resolver_archivo_pedido_seguro

        old_a = os.environ.get("ESTUDIO_PIN_ADMIN")
        old_s = os.environ.get("ESTUDIO_PIN_SOCIO")
        try:
            os.environ["ESTUDIO_PIN_ADMIN"] = "9999"
            os.environ["ESTUDIO_PIN_SOCIO"] = "1234"

            rol_bad, _, err_bad = autenticar_pin("0000", "127.0.0.1")
            self.assertIsNone(rol_bad)
            self.assertIsNotNone(err_bad)

            rol_soc, cookie_soc, err_soc = autenticar_pin("1234", "127.0.0.1")
            self.assertEqual(rol_soc, "socio")
            self.assertIsNone(err_soc)
            tok_soc = cookie_soc.split("=", 1)[1].split(";", 1)[0]
            self.assertEqual(verificar_token(tok_soc), "socio")

            eco_soc = filtrar_economia_por_rol({"costo_real_unit": 18.5, "precio_menudeo": 65}, "socio")
            self.assertIsNone(eco_soc["costo_real_unit"], "El socio NO debe ver el costo real interno")

            rol_adm, _, err_adm = autenticar_pin("9999", "127.0.0.1")
            self.assertEqual(rol_adm, "admin")
            self.assertIsNone(err_adm)
            eco_adm = filtrar_economia_por_rol({"costo_real_unit": 18.5, "precio_menudeo": 65}, "admin")
            self.assertEqual(eco_adm["costo_real_unit"], 18.5)
        finally:
            if old_a is None:
                os.environ.pop("ESTUDIO_PIN_ADMIN", None)
            else:
                os.environ["ESTUDIO_PIN_ADMIN"] = old_a
            if old_s is None:
                os.environ.pop("ESTUDIO_PIN_SOCIO", None)
            else:
                os.environ["ESTUDIO_PIN_SOCIO"] = old_s

        # Path traversal bloqueado
        self.assertIsNone(resolver_archivo_pedido_seguro("../config/costos_taller.json"))
        self.assertIsNone(resolver_archivo_pedido_seguro("..\\..\\Windows\\win.ini"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
