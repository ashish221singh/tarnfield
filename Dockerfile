FROM node:22-bookworm-slim AS node
FROM python:3.12-slim-bookworm AS dependencies
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=10000
WORKDIR /app
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && node --version && useradd --uid 10001 --create-home desk
FROM dependencies AS runtime
COPY src/ src/
COPY web/ web/
COPY config/ config/
COPY agents/ agents/
COPY samples-v4/ samples-v4/
COPY samples-v5/ samples-v5/
USER desk
ENV TARNFIELD_HOSTED=1
EXPOSE 10000
CMD ["python","-m","src.host"]
