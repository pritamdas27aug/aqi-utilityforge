FROM python:3.12-slim

# Fly.io mounts persistent volumes as root; its short-lived deployment overrides
# this build arg so the app can write /app/data. Docker Compose keeps appuser.
ARG APP_USER=appuser

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# .dockerignore keeps .env, data/, tests and local virtualenvs out of the image.
COPY . .

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

USER ${APP_USER}

EXPOSE 8000

# The public hostname is validated by the app, but internal health checks use
# the container address, so /api/health is exempt from the Host allow-list.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()"

# One worker only: sign-in, chat and recovery throttles are kept in memory.
# Port 8000 must stay private; Caddy handles public HTTPS on 80/443.
CMD ["uvicorn", "app.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--proxy-headers", \
     "--forwarded-allow-ips=*"]
