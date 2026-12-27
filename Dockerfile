FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.lock ./
COPY maximum_delta ./maximum_delta
COPY apps/__init__.py ./apps/__init__.py
COPY apps/api ./apps/api
RUN pip install --no-cache-dir -r requirements.lock

COPY scripts/docker-entrypoint.sh /usr/local/bin/maximum-delta-entrypoint
RUN chmod +x /usr/local/bin/maximum-delta-entrypoint \
    && mkdir -p /app/data

EXPOSE 8000

ENTRYPOINT ["maximum-delta-entrypoint"]
