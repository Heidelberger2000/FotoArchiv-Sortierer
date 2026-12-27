FROM python:3.12-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
WORKDIR /build
COPY requirements.txt .
RUN python -m venv /opt/venv && /opt/venv/bin/python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt

FROM python:3.12-slim
LABEL org.opencontainers.image.title="FotoArchiv Sortierer" \
      org.opencontainers.image.description="Lokaler Foto-Sortierer mit Web-UI für Docker und Synology" \
      org.opencontainers.image.source="https://github.com/Heidelberger2000/FotoArchiv-Sortierer" \
      org.opencontainers.image.licenses="GPL-3.0-only"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PHOTO_ROOT=/photos DATA_ROOT=/data PATH="/opt/venv/bin:$PATH"
WORKDIR /app
RUN groupadd -g 1000 fotoarchiv && useradd --no-log-init -u 1000 -g 1000 -M fotoarchiv \
    && mkdir -p /photos/inbox /photos/sorted /data \
    && printf "FotoArchiv Sortierer\n" > /data/.fotoarchiv-volume \
    && chown -R 1000:1000 /photos /data && chmod 700 /data && chmod 600 /data/.fotoarchiv-volume
COPY --from=build /opt/venv /opt/venv
COPY --chown=1000:1000 app/ /app/app/
COPY LICENSE /app/LICENSE
USER 1000:1000
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3).close()"]
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8080","--workers","1","--no-proxy-headers"]
