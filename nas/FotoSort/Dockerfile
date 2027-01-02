FROM debian:bullseye-slim
RUN apt-get update && apt-get install -y --no-install-recommends gunicorn python3-flask && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY server.py accounts.py .
USER 65534:65534
CMD ["gunicorn","--workers","2","--threads","3","--bind","127.0.0.1:18097","--timeout","240","server:app"]
