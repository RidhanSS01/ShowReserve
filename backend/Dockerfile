FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DJANGO_SETTINGS_MODULE=showreserve.settings.production
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Bake the search model into the image, so that containers start without downloading it.
ENV EMBEDDING_CACHE_DIR=/opt/models
RUN DJANGO_SETTINGS_MODULE=showreserve.settings.test python manage.py embed_movies --download-only \
 && chmod -R a+rX /opt/models
# Placeholders that only satisfy the production settings checks; collectstatic connects to nothing.
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgresql://build/build REDIS_URL=redis://build TRUSTED_PROXY_COUNT=0 \
    python manage.py collectstatic --noinput
RUN useradd --system --create-home app
USER app

EXPOSE 8000
# Threads, so that a slow assistant answer holds up one thread and not a whole worker.
CMD ["gunicorn", "showreserve.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--threads", "8", "--access-logfile", "-"]
