# Shared task image: pinned Hermes (from its own lockfile) + the mock enterprise MCP world.
# Built by setup (scripts/steps/08_experimentalist.sh); pins come from configs/versions.env as build args.
# Every task's environment/Dockerfile is just `FROM spindrift-hermes-world:0.6.0`.
ARG PYTHON_BASE=python:3.11-slim-bookworm
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.9
FROM ${UV_IMAGE} AS uv
FROM ${PYTHON_BASE}
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl git ripgrep xz-utils ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv

ARG HERMES_REPO=https://github.com/NousResearch/hermes-agent.git
ARG HERMES_COMMIT=345cd2b057a452236de401d3534b8502a7465e8d
LABEL spindrift.hermes_commit=$HERMES_COMMIT
RUN git init /opt/hermes-agent \
    && git -C /opt/hermes-agent remote add origin "$HERMES_REPO" \
    && git -C /opt/hermes-agent fetch --depth 1 origin "$HERMES_COMMIT" \
    && git -C /opt/hermes-agent checkout --quiet --detach FETCH_HEAD
# --frozen installs exactly what uv.lock records (same as setup's host install). The MCP SDK extra is
# needed by the mock server's stdio transport; fall back if the pin has no such extra.
RUN cd /opt/hermes-agent \
    && (UV_PROJECT_ENVIRONMENT=/opt/hermes-agent/.venv uv sync --frozen --no-dev --extra mcp --python 3.11 \
        || UV_PROJECT_ENVIRONMENT=/opt/hermes-agent/.venv uv sync --frozen --no-dev --python 3.11)

COPY pa_style_mock_mcp /opt/enterprise/pa_style_mock_mcp
COPY world.json /opt/enterprise/world.json
ENV PYTHONPATH=/opt/enterprise
RUN mkdir -p /app/traces /logs/agent /logs/artifacts /logs/verifier && chmod -R 777 /app /logs
WORKDIR /workspace
RUN /opt/hermes-agent/.venv/bin/hermes --version \
    && /opt/hermes-agent/.venv/bin/python -c "import pa_style_mock_mcp, mcp"
