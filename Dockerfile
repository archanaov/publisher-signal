FROM caddy:2.10.2-alpine AS proxy
FROM python:3.12-slim
COPY --from=proxy /usr/bin/caddy /usr/local/bin/caddy
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && useradd --create-home --uid 10001 signal \
 && mkdir /var/lib/publisher-signal \
 && chown signal:signal /var/lib/publisher-signal
COPY app.py appgoblin.py domain_library.py evidence_library.py source_catalog.py pitch.py signal_engine.py Caddyfile launch-render.sh ./
ENV HOME=/home/signal PYTHONUNBUFFERED=1 PUBLISHER_SIGNAL_DB=/var/lib/publisher-signal/bookmarks.sqlite
USER signal
EXPOSE 10000
CMD ["sh", "/app/launch-render.sh"]
