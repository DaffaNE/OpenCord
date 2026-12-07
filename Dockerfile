# OpenCord container image.
#
# The OpenCode CLI is not bundled. Mount a host copy into the container and
# point OPENCORD_EXECUTABLE at it. See docker-compose.yml.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
    && apt-get install --yes --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin opencord

WORKDIR /app

COPY pyproject.toml README.md ./
COPY opencord ./opencord
RUN pip install .

RUN mkdir -p /app/state /app/state/logs \
    && chown -R opencord:opencord /app

USER opencord

ENV OPENCORD_CONFIG=/app/config.yaml

ENTRYPOINT ["opencord"]
