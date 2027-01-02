# Debian 12 startet auf der EX2 Ultra nicht (32-KB-Speicherseiten). Debian 11 liegt evtl. nur noch im Archiv.
FROM debian:bullseye-slim
RUN get() { apt-get update && apt-get install -y --no-install-recommends gunicorn python3-flask; }; \
    A=http://archive.debian.org; \
    main="deb $A/debian bullseye main"; \
    get || { printf '%s\n' "$main" "deb $A/debian-security bullseye-security main" > /etc/apt/sources.list; get; } \
        || { printf '%s\n' "$main" > /etc/apt/sources.list; get; }; \
    python3 -c 'import flask' && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY server.py accounts.py ./
USER 65534:65534
CMD ["gunicorn","--workers","2","--threads","3","--bind","127.0.0.1:8098","--timeout","240","server:app"]
