# syntax=docker/dockerfile:1

# Etapa de construcción: compila el wheel con el código y los datos JSON.
FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m pip install --upgrade build \
 && python -m build --wheel --outdir /dist

# Etapa final: solo el wheel instalado, sin toolchain y con usuario sin privilegios.
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN groupadd --system --gid 1001 itv \
 && useradd --system --uid 1001 --gid itv --create-home --home-dir /home/itv itv
COPY --from=build /dist/*.whl /tmp/
RUN python -m pip install /tmp/*.whl && rm -f /tmp/*.whl
USER itv
WORKDIR /home/itv
EXPOSE 8765 8080
# Por defecto, MCP por streamable-http escuchando en todas las interfaces.
# stdio: `docker run -i --rm itv-es itv-mcp --transport stdio`.
# Visor: `docker run --rm -p 8080:8080 itv-es itv web --host 0.0.0.0 --port 8080`.
CMD ["itv-mcp", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8765"]
