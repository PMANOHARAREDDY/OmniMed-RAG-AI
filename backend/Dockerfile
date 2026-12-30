FROM python:3.12-slim

WORKDIR /app

# Install build-free system deps for FAISS/Pillow runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY backend/ ./

RUN python scripts/build_bm25_index.py && \
    python scripts/build_faiss_index.py && \
    python scripts/generate_benchmark_data.py

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py purge_expired_images && gunicorn omnimed_backend.wsgi:application --bind 0.0.0.0:8000 --workers 1 --timeout 120"]
