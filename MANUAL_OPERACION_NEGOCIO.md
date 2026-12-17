# Estudio Automatizado de Impresión 3D por Encargo

Esta carpeta (`Documentos/Estudio-Impresion-3D`) es la base operativa de tu negocio. Como un cliente puede pedirte **desde un dragón o la escultura de su mascota hasta el engrane roto de una licuadora o una caja para electrónica**, el sistema combina **3 rutas automatizadas** para que nunca tengas que modelar a mano.

---

## Cómo Atender CUALQUIER Pedido en 3 Rutas

### Ruta A — Figuras, Mascotas, Bustos, Personajes, Arte y Decoración (IA 3D: Tripo 3D / Meshy)
*Cuando la pieza es orgánica o artística (el código CAD no sirve aquí, pero la IA 3D brilla).*
1. El cliente te manda una foto, boceto o descripción (incluso podemos generar primero una imagen limpia de referencia aquí en el chat).
2. Generamos el modelo 3D orgánico (`.glb` / `.obj`) directamente con el plugin de **Tripo 3D** o **Meshy**.
3. Nuestro motor [`motores/procesador_mallas.py`](motores/procesador_mallas.py) convierte automáticamente ese modelo crudo de IA en una pieza imprimible real:
   - Cierra huecos y repara caras rotas (`trimesh`).
   - Lo escala exactamente a los milímetros que pidió el cliente (ej. `150 mm` de alto).
   - Corta una base plana perfecta en `Z = 0` para que no se despegue de la cama (y opcionalmente le une un pedestal con [`crear_pedestal_figura_ia`](motores/ruta_cad_parametrico.py)).

### Ruta B — Repuestos, Soportes, Cajas, Adaptadores y Mecánica Exacta (`Build123d`)
*Cuando la pieza tiene medidas exactas, tornillos o encajes (la IA tipo Tripo/Meshy deforma los milímetros, pero nuestro código CAD acierta a la décima de milímetro).*
1. El cliente te da las medidas (o una foto junto a una regla / vernier).
2. Usamos las plantillas listas en [`motores/ruta_cad_parametrico.py`](motores/ruta_cad_parametrico.py) (cajas con tapa y postes M3, escuadras reforzadas, adaptadores de tubos/mangueras, pedestales) o me pides en el chat *"hazme esta pieza con estas medidas"* y yo genero el `.STEP` y `.STL` exactos y te los abro en el **Visor 3D Interactivo**.

### Ruta C — El Cliente ya trae su archivo `.STL` / `.OBJ` (o lo bajas de catálogo)
1. Guardas el archivo en `pedidos/<ID>_<Cliente>/01_referencias_cliente/`.
2. El sistema audita si la malla está rota, verifica si cabe en la cama de tu impresora y calcula al instante la cotización.

---

## Cotización y Orden por Cliente Automática

Para todo pedido (venga de Ruta A, B o C), [`negocio/cotizador.py`](negocio/cotizador.py) mide el volumen real del `.STL`, estima gramos de filamento, horas de impresión, luz, desgaste de máquina, recargo por diseño/IA y te genera `04_cotizacion_cliente.md` con tu costo interno y el **precio final sugerido al cliente**.

> **Ajusta tus precios reales:** Abre [`config/impresoras_y_materiales.py`](config/impresoras_y_materiales.py) para poner la moneda de tu país, cuánto te cuesta el kilo de PLA/PETG y el tamaño exacto de tu impresora.
