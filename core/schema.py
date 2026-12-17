"""
Contrato de datos del Árbol de Decisiones (`EspecificacionPedido`) y validaciones físicas.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from core.constants import (
    ALTURA_CAPA_MM,
    BOQUILLA_MM,
    ESPESOR_COLOR_INCRUSTADO_MM,
    IMANES_NEODIMIO_DISCO,
    MAX_COLORES_SIMULTANEOS,
)

TipoProducto = Literal["llavero", "tarjeta", "iman", "personalizado"]
TipoCaraFrontal = Literal["imagen", "solo_texto", "imagen_y_texto"]
TipoCaraTrasera = Literal["imagen", "codigo_qr", "texto", "qr_y_texto"]
EstiloArgolla = Literal[
    "orejeta_arriba",
    "orejeta_izquierda",
    "agujero_interno_arriba",
    "agujero_interno_izquierda",
    "agujero_esquina_sup_izq",
]
ModoNFC = Literal["ninguno", "bolsillo_trasero", "embutido_interno"]
OrientacionImpresion = Literal["boca_abajo", "normal"]


ARBOL_DECISIONES_UI: Dict[str, Any] = {
    "version_esquema": "2.0.0",
    "restricciones_taller": {
        "max_colores_simultaneos": MAX_COLORES_SIMULTANEOS,
        "boquilla_mm": BOQUILLA_MM,
        "altura_capa_mm": ALTURA_CAPA_MM,
        "espesor_color_mm": ESPESOR_COLOR_INCRUSTADO_MM,
    },
    "productos": ["llavero", "tarjeta", "iman", "personalizado"],
}


@dataclass
class EspecificacionPedido:
    producto: TipoProducto
    forma: str
    carpeta_salida: str
    nombre_modelo: str = "pedido_3d"

    # Contenido Cara 1 (Frontal)
    tipo_cara_frontal: TipoCaraFrontal = "imagen"
    ruta_imagen_frontal: Optional[str] = None
    texto_frontal_linea1: str = ""
    texto_frontal_linea2: str = ""

    # Dimensiones
    largo_mm: float = 60.0
    ancho_mm: Optional[float] = None
    grosor_mm: Optional[float] = None

    # Doble cara y orientación
    caras: int = 1
    tipo_cara_trasera: TipoCaraTrasera = "imagen"
    ruta_imagen_trasera: Optional[str] = None
    contenido_qr_trasero: str = ""
    texto_trasero_linea1: str = ""
    texto_trasero_linea2: str = ""
    orientacion: OrientacionImpresion = "boca_abajo"

    # Personalización de forma (opción 4)
    descripcion_forma: str = ""
    ruta_silueta_personalizada: Optional[str] = None
    herraje_personalizado: str = "ninguno"

    # Herrajes por producto
    estilo_argolla: EstiloArgolla = "orejeta_arriba"
    posicion_argolla: Optional[Literal["arriba", "izquierda"]] = None
    medida_neodimio: str = "8x2"
    cantidad_imanes: int = 1
    modo_nfc: ModoNFC = "ninguno"
    incluir_nfc: bool = False
    margen_silueta_mm: float = 1.8

    # Colores (estrictamente <= 4) y lote
    num_colores: int = 4
    paleta_forzada_rgb: Optional[List[tuple[int, int, int]]] = None
    color_base_rgb: Optional[tuple[int, int, int]] = None
    cantidad: int = 1

    # Opciones de exportación (desactivar GLB/STL extra en nube ahorra RAM y disco)
    exportar_glb: bool = False
    exportar_stl: bool = False

    def __post_init__(self):
        if self.posicion_argolla == "izquierda" and self.estilo_argolla == "orejeta_arriba":
            self.estilo_argolla = "orejeta_izquierda"
        if self.incluir_nfc and self.modo_nfc == "ninguno":
            self.modo_nfc = "bolsillo_trasero"

    def validar(self) -> List[str]:
        """Valida restricciones físicas (máx. 4 colores, boquilla 0.40 mm, caras, texto/QR y NFC)."""
        errores: List[str] = []

        if self.producto not in ("llavero", "tarjeta", "iman", "personalizado"):
            errores.append(f"Producto no soportado: {self.producto}")

        if self.num_colores < 1 or self.num_colores > MAX_COLORES_SIMULTANEOS:
            errores.append(
                f"Límite físico del taller: máximo {MAX_COLORES_SIMULTANEOS} colores simultáneos "
                f"(recibido: {self.num_colores})."
            )

        if self.paleta_forzada_rgb and len(self.paleta_forzada_rgb) > MAX_COLORES_SIMULTANEOS:
            errores.append(
                f"La paleta forzada excede {MAX_COLORES_SIMULTANEOS} colores "
                f"({len(self.paleta_forzada_rgb)} recibidos)."
            )

        if self.largo_mm < 20.0 or self.largo_mm > 210.0:
            errores.append(f"Largo/diámetro fuera de cama útil (20–210 mm): {self.largo_mm} mm.")

        if self.ancho_mm is not None and (self.ancho_mm < 15.0 or self.ancho_mm > 210.0):
            errores.append(f"Ancho fuera de cama útil (15–210 mm): {self.ancho_mm} mm.")

        if self.tipo_cara_frontal in ("imagen", "imagen_y_texto"):
            if not self.ruta_imagen_frontal or not Path(self.ruta_imagen_frontal).exists():
                errores.append(f"No existe la imagen frontal: {self.ruta_imagen_frontal}")

        if self.tipo_cara_frontal in ("solo_texto", "imagen_y_texto"):
            if not self.texto_frontal_linea1.strip():
                errores.append("Falta el texto principal de la Cara 1.")

        if self.caras not in (1, 2):
            errores.append(f"Cantidad de caras inválida: {self.caras} (debe ser 1 o 2).")

        if self.producto == "iman" and self.caras == 2:
            errores.append("Un imán lleva la cavidad del neodimio atrás; solo puede imprimirse por 1 lado.")

        if self.producto == "iman" and self.medida_neodimio not in IMANES_NEODIMIO_DISCO:
            errores.append(
                f"Medida de neodimio desconocida: {self.medida_neodimio}. "
                f"Opciones: {', '.join(IMANES_NEODIMIO_DISCO.keys())}."
            )

        if self.caras == 2:
            if self.tipo_cara_trasera == "imagen":
                if not self.ruta_imagen_trasera or not Path(self.ruta_imagen_trasera).exists():
                    errores.append("Impresión por 2 lados (imagen): falta la segunda imagen.")
            elif self.tipo_cara_trasera == "codigo_qr":
                if not self.contenido_qr_trasero.strip():
                    errores.append("Cara 2 tipo Código QR requiere URL o texto para codificar.")
            elif self.tipo_cara_trasera == "texto":
                if not self.texto_trasero_linea1.strip():
                    errores.append("Cara 2 tipo Texto requiere al menos la línea 1.")
            elif self.tipo_cara_trasera == "qr_y_texto":
                if not self.contenido_qr_trasero.strip():
                    errores.append("Cara 2 tipo QR + Etiqueta requiere el enlace o texto del QR.")
            else:
                errores.append(f"Tipo de Cara 2 no soportado: {self.tipo_cara_trasera}")

        if self.modo_nfc == "bolsillo_trasero" and self.caras == 2:
            errores.append(
                "El bolsillo NFC trasero abierto requiere 1 solo lado. "
                "Para 2 lados + NFC usa 'Embutido invisible en núcleo'."
            )

        if self.orientacion not in ("boca_abajo", "normal"):
            errores.append(f"Orientación inválida: {self.orientacion}")

        if self.forma == "personalizado" and not self.descripcion_forma.strip() and not self.ruta_silueta_personalizada:
            errores.append("Forma personalizada requiere una descripción o una imagen de molde/silueta.")

        if self.cantidad < 1 or self.cantidad > 500:
            errores.append(f"Cantidad inválida (1–500): {self.cantidad}")

        return errores
