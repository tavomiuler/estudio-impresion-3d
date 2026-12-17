"""
Servidor HTTP endurecido de ESTUDIO 3D — FÁBRICA DE PRODUCCIÓN (Local + Render $0).
- 0.0.0.0:$PORT en nube, 127.0.0.1:8765 por defecto en local.
- Autenticación por PIN (Admin / Socio) con cookies HttpOnly firmadas.
- Límite estricto de carga (12 MB), validación `is_relative_to`, candado de generación 3D
  + `gc.collect()` para operar cómodamente por debajo de 512 MB RAM en Render Gratis.
"""

import base64
import csv
from datetime import datetime
import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
import threading
import traceback
from urllib.parse import parse_qs, unquote, urlparse

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from backend.auth import (
    autenticar_pin,
    auth_habilitada,
    cookie_cierre_sesion,
    filtrar_economia_por_rol,
    rol_desde_headers,
)
from backend.storage import (
    cargar_costos,
    guardar_costos,
    guardar_data_url,
    hex_a_rgb,
    limpiar_pedidos_antiguos_nube,
    listar_historial_pedidos,
    resolver_archivo_pedido_seguro,
    ruta_relativa_url,
)
from core.constants import DIR_ASSETS_DEMOS, DIR_PEDIDOS
from core.mesh_builder import producir_lote_personalizado, producir_pedido
from core.pricing import calcular_economia_pedido
from core.schema import EspecificacionPedido

DIR_FRONTEND = RAIZ_PROYECTO / "frontend"
DIR_STATIC = DIR_FRONTEND / "static"

MAX_BODY_BYTES = 12 * 1024 * 1024  # 12 MB máximo por petición POST
GENERATION_LOCK = threading.Lock()


class ManejadorEstudio3D(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _ip_cliente(self) -> str:
        fwd = self.headers.get("X-Forwarded-For")
        if fwd:
            return fwd.split(",")[0].strip()
        return self.client_address[0]

    def _enviar_headers_seguridad(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "no-referrer")

    def _enviar_json(self, estado: int, datos: dict, extra_headers: dict | None = None):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self._enviar_headers_seguridad()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _enviar_bytes(
        self,
        estado: int,
        contenido: bytes,
        content_type: str,
        filename: str = "",
        cache_control: str = "no-store",
    ):
        self.send_response(estado)
        self._enviar_headers_seguridad()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(contenido)))
        self.send_header("Cache-Control", cache_control)
        if filename:
            safe_name = re.sub(r'[^a-zA-Z0-9._-]', "_", filename)
            self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.end_headers()
        self.wfile.write(contenido)

    def _servir_estatico(self, rel_path: str):
        raiz = DIR_STATIC.resolve()
        try:
            destino = (raiz / rel_path.lstrip("/")).resolve()
            if not destino.is_relative_to(raiz) or not destino.is_file():
                self._enviar_json(404, {"ok": False, "error": "Recurso estático no encontrado."})
                return
        except Exception:
            self._enviar_json(404, {"ok": False, "error": "Ruta inválida."})
            return

        mime, _ = mimetypes.guess_type(str(destino))
        if destino.suffix.lower() == ".css":
            mime = "text/css; charset=utf-8"
        elif destino.suffix.lower() == ".js":
            mime = "application/javascript; charset=utf-8"
        elif destino.suffix.lower() == ".ico":
            mime = "image/x-icon"
        elif destino.suffix.lower() == ".svg":
            mime = "image/svg+xml"
        self._enviar_bytes(200, destino.read_bytes(), mime or "application/octet-stream", cache_control="public, max-age=3600")

    def do_GET(self):
        parsed = urlparse(self.path)
        ruta = parsed.path

        # Rutas públicas (shell PWA, estáticos, health check y estado de sesión)
        if ruta in ("/", "/index.html"):
            self._enviar_bytes(200, (DIR_FRONTEND / "index.html").read_bytes(), "text/html; charset=utf-8")
            return

        if ruta == "/manifest.json":
            self._enviar_bytes(
                200,
                (DIR_FRONTEND / "manifest.json").read_bytes(),
                "application/manifest+json; charset=utf-8",
                cache_control="public, max-age=3600",
            )
            return

        if ruta == "/favicon.ico":
            ico = DIR_STATIC / "icons" / "favicon.ico"
            if ico.exists():
                self._enviar_bytes(200, ico.read_bytes(), "image/x-icon", cache_control="public, max-age=86400")
            else:
                self._enviar_bytes(204, b"", "image/x-icon")
            return

        if ruta.startswith("/static/"):
            self._servir_estatico(ruta[len("/static/"):])
            return

        if ruta == "/api/salud":
            self._enviar_json(200, {"ok": True, "motor": "Estudio-3D-v2", "auth": auth_habilitada()})
            return

        if ruta == "/api/sesion":
            rol = rol_desde_headers(self.headers)
            self._enviar_json(
                200,
                {
                    "ok": True,
                    "auth_habilitada": auth_habilitada(),
                    "autenticado": rol is not None,
                    "rol": rol,
                },
            )
            return

        # A partir de aquí, todas las rutas /api/* requieren sesión válida si auth está activa
        rol = rol_desde_headers(self.headers)
        if rol is None:
            self._enviar_json(401, {"ok": False, "error": "Sesión requerida. Ingresa tu PIN."})
            return

        if ruta == "/api/costos":
            costos = cargar_costos()
            if rol != "admin":
                # Socios reciben solo multiplicadores/mínimos de referencia comercial, nunca costos internos de insumo
                publicos = {
                    "moneda": costos["moneda"],
                    "minimo_menudeo": costos["minimo_menudeo"],
                    "minimo_docena": costos["minimo_docena"],
                    "minimo_mayoreo": costos["minimo_mayoreo"],
                }
                self._enviar_json(200, {"ok": True, "rol": rol, "costos": publicos})
            else:
                self._enviar_json(200, {"ok": True, "rol": rol, "costos": costos})
            return

        if ruta == "/api/historial":
            self._enviar_json(200, {"ok": True, "pedidos": listar_historial_pedidos()})
            return

        if ruta == "/api/demo-imagen":
            qs = parse_qs(parsed.query)
            tipo = qs.get("tipo", ["azteca"])[0]
            nombre = "logo_cohete_cliente.jpg" if tipo == "cohete" else "ehecachichtli_original.jpg"
            src = DIR_ASSETS_DEMOS / nombre
            if not src.exists():
                self._enviar_json(404, {"ok": False, "error": "Imagen de ejemplo no encontrada."})
                return
            b64 = base64.b64encode(src.read_bytes()).decode("ascii")
            self._enviar_json(200, {"ok": True, "nombre": src.name, "data_url": f"data:image/jpeg;base64,{b64}"})
            return

        if ruta == "/api/archivo":
            qs = parse_qs(parsed.query)
            rel_str = unquote(qs.get("ruta", [""])[0])
            destino = resolver_archivo_pedido_seguro(rel_str)
            if destino is None:
                self._enviar_json(404, {"ok": False, "error": "Archivo no encontrado."})
                return
            mime, _ = mimetypes.guess_type(str(destino))
            if destino.suffix.lower() == ".3mf":
                mime = "model/3mf"
            elif destino.suffix.lower() == ".glb":
                mime = "model/gltf-binary"
            forzar = qs.get("descargar", ["0"])[0] == "1"
            self._enviar_bytes(200, destino.read_bytes(), mime or "application/octet-stream", filename=destino.name if forzar else "")
            return

        self._enviar_json(404, {"ok": False, "error": f"Ruta no encontrada: {ruta}"})

    def _leer_json_body(self) -> tuple[dict | None, str | None, int]:
        try:
            largo = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None, "Cabecera Content-Length inválida.", 400
        if largo < 0 or largo > MAX_BODY_BYTES:
            return None, f"La petición excede el límite permitido de {MAX_BODY_BYTES // (1024 * 1024)} MB.", 413
        crudo = self.rfile.read(largo) if largo > 0 else b"{}"
        try:
            return json.loads(crudo.decode("utf-8")), None, 200
        except Exception:
            return None, "JSON inválido en el cuerpo de la petición.", 400

    def do_POST(self):
        parsed = urlparse(self.path)
        body, err_msg, err_code = self._leer_json_body()
        if err_msg is not None or body is None:
            self._enviar_json(err_code, {"ok": False, "error": err_msg})
            return

        if parsed.path == "/api/login":
            if not auth_habilitada():
                self._enviar_json(200, {"ok": True, "rol": "admin", "auth_habilitada": False})
                return
            rol, set_cookie, err = autenticar_pin(str(body.get("pin", "")), self._ip_cliente())
            if err or not rol or not set_cookie:
                self._enviar_json(401, {"ok": False, "error": err or "PIN inválido."})
                return
            self._enviar_json(200, {"ok": True, "rol": rol, "auth_habilitada": True}, extra_headers={"Set-Cookie": set_cookie})
            return

        if parsed.path == "/api/logout":
            self._enviar_json(200, {"ok": True}, extra_headers={"Set-Cookie": cookie_cierre_sesion()})
            return

        rol = rol_desde_headers(self.headers)
        if rol is None:
            self._enviar_json(401, {"ok": False, "error": "Sesión requerida. Ingresa tu PIN."})
            return

        if parsed.path == "/api/costos":
            if rol != "admin":
                self._enviar_json(403, {"ok": False, "error": "Solo el administrador puede modificar los costos del taller."})
                return
            try:
                guardados = guardar_costos(body)
                self._enviar_json(200, {"ok": True, "costos": guardados})
            except ValueError as e:
                self._enviar_json(400, {"ok": False, "error": str(e)})
            except Exception:
                self._enviar_json(500, {"ok": False, "error": "Error al guardar configuración de costos."})
            return

        if parsed.path == "/api/generar":
            try:
                with GENERATION_LOCK:
                    resp = self._procesar_generacion(body, rol)
                self._enviar_json(200, resp)
            except ValueError as e:
                self._enviar_json(400, {"ok": False, "error": str(e)})
            except Exception:
                traceback.print_exc()
                self._enviar_json(500, {"ok": False, "error": "Error interno generando el modelo 3D. Verifica los datos e intenta de nuevo."})
            finally:
                gc.collect()
            return

        self._enviar_json(404, {"ok": False, "error": f"Ruta POST no encontrada: {parsed.path}"})

    def _procesar_generacion(self, body: dict, rol: str) -> dict:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        producto = str(body.get("producto", "llavero"))
        forma = str(body.get("forma", "rectangulo"))
        nombre_crudo = (body.get("texto_frontal_linea1") or body.get("descripcion_forma") or producto).strip()
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", nombre_crudo)[:24].strip("_") or producto
        carpeta_pedido = DIR_PEDIDOS / f"WEB_{ts}_{producto}_{slug}"
        carpeta_imgs = carpeta_pedido / "00_imagenes"

        ruta_img1 = guardar_data_url(body["imagen_frontal_data_url"], carpeta_imgs, "frontal") if body.get("imagen_frontal_data_url") else None
        ruta_img2 = guardar_data_url(body["imagen_trasera_data_url"], carpeta_imgs, "trasera") if body.get("imagen_trasera_data_url") else None
        ruta_silueta = guardar_data_url(body["silueta_molde_data_url"], carpeta_imgs, "molde_silueta") if body.get("silueta_molde_data_url") else None

        paleta_fija = body.get("paleta_forzada_hex")
        paleta_forzada = [hex_a_rgb(h) for h in paleta_fija[:4]] if isinstance(paleta_fija, list) and len(paleta_fija) >= 2 else None
        color_base_rgb = hex_a_rgb(body["color_base_hex"]) if body.get("color_base_hex") else None

        spec = EspecificacionPedido(
            producto=producto,
            forma=forma,
            carpeta_salida=str(carpeta_pedido),
            nombre_modelo=f"{producto}_{slug}",
            tipo_cara_frontal=body.get("tipo_cara_frontal", "solo_texto"),
            ruta_imagen_frontal=str(ruta_img1) if ruta_img1 else None,
            texto_frontal_linea1=str(body.get("texto_frontal_linea1", "")),
            texto_frontal_linea2=str(body.get("texto_frontal_linea2", "")),
            largo_mm=float(body.get("largo_mm", 65.0)),
            ancho_mm=float(body["ancho_mm"]) if body.get("ancho_mm") not in (None, "") else None,
            grosor_mm=float(body["grosor_mm"]) if body.get("grosor_mm") not in (None, "") else None,
            caras=int(body.get("caras", 1)),
            tipo_cara_trasera=body.get("tipo_cara_trasera", "qr_y_texto"),
            ruta_imagen_trasera=str(ruta_img2) if ruta_img2 else None,
            contenido_qr_trasero=str(body.get("contenido_qr_trasero", "")),
            texto_trasero_linea1=str(body.get("texto_trasero_linea1", "")),
            texto_trasero_linea2=str(body.get("texto_trasero_linea2", "")),
            orientacion=body.get("orientacion", "boca_abajo"),
            descripcion_forma=str(body.get("descripcion_forma", "")),
            ruta_silueta_personalizada=str(ruta_silueta) if ruta_silueta else None,
            herraje_personalizado=str(body.get("herraje_personalizado", "ninguno")),
            estilo_argolla=body.get("estilo_argolla", "orejeta_arriba"),
            medida_neodimio=str(body.get("medida_neodimio", "8x2")),
            cantidad_imanes=int(body.get("cantidad_imanes", 1)),
            modo_nfc=body.get("modo_nfc", "ninguno"),
            num_colores=min(4, max(2, int(body.get("num_colores", 4)))),
            paleta_forzada_rgb=paleta_forzada,
            color_base_rgb=color_base_rgb,
            cantidad=max(1, min(500, int(body.get("cantidad", 1)))),
            exportar_glb=True,
            exportar_stl=False,
        )

        csv_texto = (body.get("csv_texto") or "").strip()
        costos = cargar_costos()

        if csv_texto:
            lector = csv.DictReader(io.StringIO(csv_texto))
            variantes = []
            for fila in lector:
                norm = {k.strip().lower(): (v or "").strip() for k, v in fila.items() if k}
                t1 = norm.get("texto_frontal_linea1") or norm.get("texto_principal") or norm.get("nombre") or ""
                t2 = norm.get("texto_frontal_linea2") or norm.get("texto_secundario") or norm.get("subtitulo") or ""
                tr1 = norm.get("texto_trasero_linea1") or norm.get("telefono") or ""
                tr2 = norm.get("texto_trasero_linea2") or ""
                qr = norm.get("contenido_qr_trasero") or norm.get("qr") or ""
                if any([t1, tr1, qr]):
                    variantes.append(
                        {
                            "texto_frontal_linea1": t1 or spec.texto_frontal_linea1,
                            "texto_frontal_linea2": t2 or spec.texto_frontal_linea2,
                            "texto_trasero_linea1": tr1 or spec.texto_trasero_linea1,
                            "texto_trasero_linea2": tr2 or spec.texto_trasero_linea2,
                            "contenido_qr_trasero": qr or spec.contenido_qr_trasero,
                        }
                    )
            if not variantes:
                raise ValueError("El CSV no tiene filas válidas (usa columna 'nombre' o 'texto_principal').")
            if len(variantes) > 60:
                raise ValueError("Máximo 60 nombres distintos por lote CSV para proteger la memoria.")

            res_lote = producir_lote_personalizado(spec, variantes, carpeta_pedido, nombre_lote=f"lote_{slug}", costos=costos)
            res = res_lote["primera_ficha"]
            url_3mf_unit = ruta_relativa_url(res["archivos"]["3mf_multicolor"])
            url_3mf_cama = ruta_relativa_url(res_lote["camas_3mf"][0]["archivo_3mf"])
            cantidad_real = len(variantes)
            economia = calcular_economia_pedido(
                dims_mm=res["dimensiones_mm"],
                cantidad=cantidad_real,
                num_colores=res["total_colores_usados"],
                insumos=res.get("insumos_extra", {}),
                costos=costos,
            )
        else:
            res = producir_pedido(spec, costos=costos)
            url_3mf_unit = ruta_relativa_url(res["archivos"]["3mf_multicolor"])
            camas = res["archivos"].get("camas_lote_3mf", [])
            url_3mf_cama = ruta_relativa_url(camas[0]["archivo_3mf"]) if camas else url_3mf_unit
            cantidad_real = spec.cantidad
            economia = res["economia"]

        limpiar_pedidos_antiguos_nube()
        economia_filtrada = filtrar_economia_por_rol(economia, rol)

        res_salida = dict(res)
        if rol != "admin":
            res_salida["costo_unitario_est"] = None
            res_salida["economia"] = economia_filtrada

        return {
            "ok": True,
            "rol": rol,
            "resumen": res_salida,
            "economia": economia_filtrada,
            "es_lote_csv": bool(csv_texto),
            "cantidad_total": cantidad_real,
            "urls": {
                "preview_png": ruta_relativa_url(res["archivos"]["vista_previa_ambas_caras_png"]),
                "descargar_3mf_unitario": url_3mf_unit + "&descargar=1",
                "descargar_3mf_cama": url_3mf_cama + "&descargar=1",
                "descargar_glb_color": (
                    ruta_relativa_url(res["archivos"]["glb_vista_3d"]) + "&descargar=1"
                    if res["archivos"].get("glb_vista_3d")
                    else ""
                ),
            },
        }

    def log_message(self, fmt, *args):
        sys.stdout.write(f"[Estudio3D] {self._ip_cliente()} - {fmt % args}\n")
        sys.stdout.flush()


def iniciar_servidor(host: str | None = None, puerto: int | None = None):
    cargar_costos()
    env_port = os.environ.get("PORT")
    puerto_final = int(puerto or env_port or 8765)
    host_final = host or os.environ.get("ESTUDIO_HOST") or ("0.0.0.0" if env_port else "127.0.0.1")
    servidor = ThreadingHTTPServer((host_final, puerto_final), ManejadorEstudio3D)
    print(f"ESTUDIO 3D v2 activo en http://{host_final}:{puerto_final} (auth={'ON' if auth_habilitada() else 'LOCAL'})")
    sys.stdout.flush()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    p_arg = int(sys.argv[1]) if len(sys.argv) > 1 else None
    iniciar_servidor(puerto=p_arg)
