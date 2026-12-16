FROM python:3.12-slim

WORKDIR /app

# Dependencias del sistema
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Crear carpeta de logs
RUN mkdir -p logs

# Variables por defecto (se sobrescriben en Railway)
ENV PYTHONUNBUFFERED=1
ENV DRY_RUN=true

CMD ["python", "main.py"]