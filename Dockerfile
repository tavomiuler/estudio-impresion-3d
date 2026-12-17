# Imagen Docker ultra ligera para ESTUDIO 3D (Render Free 512 MB RAM)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ESTUDIO_MODO_NUBE=1

# Librerías mínimas del sistema para OpenCV headless y fuentes TTF
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgl1 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-cloud.txt .
RUN pip install --no-cache-dir -r requirements-cloud.txt

# Copiar únicamente el código de producción limpio (sin legacy_cad ni pedidos locales)
COPY core/ ./core/
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY assets/ ./assets/
COPY config/costos_taller.json ./config/costos_taller.json

RUN mkdir -p /app/pedidos

EXPOSE 8765

CMD ["python", "backend/app.py"]
