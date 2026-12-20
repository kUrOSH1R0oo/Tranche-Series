# Seven Winds Travel & Tours -- production image (gunicorn on port 8000).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so Docker layer caching rebuilds fast on code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Application code and static frontend; the database lives in the mounted
# volume at /app/instance, never in the image.
COPY app.py requirements.txt ./
COPY sw_tours/ ./sw_tours/
COPY css/ ./css/
COPY js/ ./js/
COPY assets/ ./assets/
COPY nations/ ./nations/
COPY index.html customer.html director.html ./
COPY docker-entrypoint.sh ./

# Non-root user; /app/instance is the SQLite data dir (volume mount point).
RUN useradd --create-home --uid 1000 seven \
    && mkdir -p /app/instance \
    && chmod +x /app/docker-entrypoint.sh \
    && chown -R seven:seven /app
USER seven

EXPOSE 8000

# Init schema + demo data (idempotent), create the director from env vars if
# provided, then serve with gunicorn.
ENTRYPOINT ["./docker-entrypoint.sh"]
