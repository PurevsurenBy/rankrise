# One image for every rankrise process (docs/plan.md section 2.1); `bot` is the default command.
# Built natively per architecture in CI and published as ghcr.io/<owner>/rankrise:sha-<commit>.

FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.14.9-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src

# Dependencies first so code changes reuse this layer.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

FROM python:3.14.9-slim-trixie AS runtime
# Empty unless CI passes it; the app then reports the installed package version.
ARG APP_VERSION=
ARG GIT_COMMIT=unknown
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    APP_VERSION=$APP_VERSION \
    GIT_COMMIT=$GIT_COMMIT
LABEL org.opencontainers.image.source="https://github.com/PurevsurenBy/rankrise" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version=$APP_VERSION \
      org.opencontainers.image.revision=$GIT_COMMIT

# pg_dump for `rankrise backup`. It must not be older than the Postgres server (see
# deploy/compose.yaml). Debian's own package is, so this one is from PostgreSQL's repository.
ADD --chmod=644 https://www.postgresql.org/media/keys/ACCC4CF8.asc /usr/share/keyrings/pgdg.asc
RUN echo "deb [signed-by=/usr/share/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install --yes --no-install-recommends postgresql-client-18 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --system --uid 10001 --no-create-home rankrise
COPY --from=build /app/.venv /app/.venv
USER rankrise
WORKDIR /app

ENTRYPOINT ["rankrise"]
CMD ["bot"]
