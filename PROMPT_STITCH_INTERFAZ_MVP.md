# Prompt Maestro para Stitch IA — Interfaz MVP "Estudio 3D"

Copia el bloque de abajo en **Stitch IA** y amplía la sección marcada como `[ESTILO VISUAL DE CÓMIC]` con todos los detalles artísticos que quieras. Todos los pasos, controles condicionales y restricciones técnicas coinciden 1 a 1 con el motor Python ya programado en `fabrica_masa/motor_produccion_3d.py` y `fabrica_masa/ARBOL_DECISIONES.json`.

---

## Bloque listo para copiar y pegar en Stitch IA

```text
Diseña una aplicación web de escritorio (1440x900) súper intuitiva, visual y guiada paso a paso llamada "ESTUDIO 3D — FÁBRICA DE PRODUCCIÓN", pensada para que socios comerciales sin conocimientos de modelado 3D conviertan imágenes, textos y códigos QR de clientes en archivos .3MF multicolor listos para imprimir en serie.

[ESTILO VISUAL DE CÓMIC — AMPLÍA AQUÍ TU ESTILO]
- La interfaz debe estructurarse visualmente como páginas y viñetas de cómic (paneles con bordes negros gruesos tipo tinta, sombras sólidas desplazadas estilo pop-art/cómic, tramas de semitono sutiles, etiquetas de paso tipo cartucho narrativo "¡PASO 1!", globos de diálogo cortos para avisos técnicos y botones llamativos con alto contraste).
- Aunque el estilo sea de cómic llamativo, la jerarquía de formularios, cargas de imagen y vistas previas técnicas debe ser extremadamente limpia, legible y rápida de operar.

ESTRUCTURA GENERAL DE LA PANTALLA (LAYOUT DIVIDIDO EN 2 COLUMNAS):

1. BARRA SUPERIOR FIJA (HEADER):
   - Logo/Título del taller: "ESTUDIO 3D — GENERADOR MULTICOLOR".
   - Indicadores fijos de reglas físicas del taller (badges visibles siempre):
     * "LÍMITE ACTIVO: MÁX. 4 COLORES (AMS)"
     * "BOQUILLA: 0.4 MM"
     * "CAMA: 220 × 220 MM"
   - Botón secundario: "Historial de Pedidos" y "Configurar Costos".

2. COLUMNA IZQUIERDA (60% DEL ANCHO) — ÁRBOL DE DECISIONES EN VIÑETAS SECUENCIALES:

   - VIÑETA / PASO 1: "¿QUÉ PRODUCTO PIDIÓ EL CLIENTE?" (4 tarjetas grandes seleccionables con icono claro; mostrar "1. LLAVERO" seleccionado como estado activo):
     1) "1. Llavero" (Activo — insignia "MVP 100%")
     2) "2. Tarjeta" (ISO / QR / NFC)
     3) "3. Imanes" (Con cavidad para neodimio)
     4) "4. Personalizado" (Forma descrita a medida)

   - VIÑETA / PASO 2: "ELIGE LA FORMA DEL LLAVERO" (4 tarjetas de opción):
     1) "1. Forma definida por el logo o nombre" (Silueta troquelada tipo sticker)
     2) "2. Rectángulo" (Esquinas redondeadas)
     3) "3. Círculo" (Medallón)
     4) "4. Personalizado" -> Si está activo, despliega un campo de texto: "Describe la forma (ej. escudo, corazón, hueso mascota, estrella, hexágono, nube)" + botón opcional "Subir imagen de silueta/molde".

   - VIÑETA / PASO 3: "DISEÑO Y CARAS (1 LADO O 2 LADOS)":
     * Bloque CARA 1 (FRONTAL):
       - Selector de pestañas: [ Imagen / Logo ] | [ Solo Texto / Nombre ] | [ Imagen + Texto ]
       - Zona grande de arrastrar y soltar imagen ("Suelta aquí el PNG o JPG del cliente — recorte automático de fondo").
       - Campos de texto condicionales: "Texto principal (ej. SOFÍA)" y "Subtítulo opcional".
     * Selector destacado de caras (toggle grande): [ 1 SOLO LADO ] vs [ 2 LADOS (DOBLE CARA) ].
     * Bloque condicional CARA 2 (TRASERA — visible cuando está activo "2 LADOS"):
       - Selector de 4 modos para la parte trasera:
         1. "Segunda Imagen" (Dropzone para segunda imagen)
         2. "Código QR Escaneable" (Campo para pegar enlace WhatsApp / Web / WiFi)
         3. "Texto Trasero" (Línea 1 y Línea 2: ej. Teléfono, Placa, Habitación)
         4. "QR + Etiqueta" (Enlace QR + texto corto debajo como "WHATSAPP" o "ESCANÉAME")
       - Globo/aviso automático de tranquilidad: "Auto-Espejado Activo: la cara trasera se voltea sola para leerse y escanearse al derecho al despegar de la cama."

   - VIÑETA / PASO 4: "MEDIDAS, HERRAJES Y MODO DE IMPRESIÓN":
     * Medidas en milímetros: inputs numéricos limpios para "Largo / Diámetro (mm)" (ej. 65 mm), "Ancho (mm)" (condicional) y "Grosor total (mm)" (ej. 3.2 mm).
     * Estilo de perforación del aro (selector visual de 5 opciones):
       - Orejeta arriba | Orejeta izquierda | Agujero interno arriba | Agujero interno izquierda | Agujero en esquina (sin orejeta).
     * Chip Inteligente NFC (NTAG215 Ø25 mm):
       - [ Sin NFC ] | [ Bolsillo trasero ] | [ Embutido invisible en núcleo ].
       - Si elige "Embutido invisible", mostrar alerta destacada: "Pausa automática en Z = 2.0 mm (Capa 10) para insertar sticker NFC".
     * Orientación en la impresora (2 tarjetas comparativas claras):
       - "Boca Abajo (Acabado Liso PEI)" -> Frente ultra liso contra la cama, espejado automático.
       - "Normal (Relieve Arriba)" -> Logo frontal con relieve táctil +0.6 mm y cara trasera plana sin soportes.
     * Producción por Lote:
       - Campo "Cantidad de piezas" (ej. 12 uds.) + botón "Subir lista CSV de nombres distintos" para armar camas completas automáticamente.

3. COLUMNA DERECHA FIJA / STICKY (40% DEL ANCHO) — INSPECCIÓN DOBLE CARA, 4 ROLLOS Y COTIZACIÓN:

   - PANEL DE VISTA PREVIA DUAL (2 recuadros lado a lado + pestaña "Visor 3D"):
     * Recuadro A: "CARA SUPERIOR (En cama)"
     * Recuadro B: "CARA INFERIOR PEI (Al voltear en tu mano)" — mostrando por ejemplo un logo delante y un código QR con indicador verde "QR Verificado para boquilla 0.4 mm (píxel 1.48 mm)".

   - PANEL ESTRICTO DE 4 FILAMENTOS ("RANURAS AMS — MÁX. 4 COLORES"):
     * Mostrar exactamente 4 ranuras visuales de bobina de filamento (Filamento 1 Base, Filamento 2, Filamento 3, Filamento 4) con su muestra de color, código HEX (#24160E, #EED2A2, #B93726, #5C9478) y botón para cambiar/fijar el color de rollo real disponible en el taller. Nunca permitir más de 4 ranuras.

   - TARJETA DE PRODUCCIÓN Y COTIZACIÓN INSTANTÁNEA:
     * Resumen técnico: "Caben 6 pzas por cama (1 tanda) | Peso: 4.8 g/pza | Tiempo est.: 1.9 h | Herrajes: 6 argollas + 6 stickers NFC".
     * Tabla rápida de precios sugeridos: Costo real unitario vs. Precio Menudeo, Docena y Mayoreo (50+ uds).

   - BOTONES DE ACCIÓN PRINCIPAL (GRANDES Y LLAMATIVOS ESTILO CÓMIC):
     * Botón primario gigante: "¡GENERAR .3MF CON COLORES PREDEFINIDOS!"
     * Dos botones secundarios debajo: "Descargar Cama Completa (.3MF)" y "Copiar Cotización para WhatsApp".
```
