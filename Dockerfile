# PromptMe in one container: the dashboard plus every challenge it starts.
# The model is NOT inside: point OLLAMA_HOST at an Ollama (or gateway).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# Run as an unprivileged user; challenges write their state (stores,
# progress, logs) under /app.
RUN useradd --create-home --uid 10001 promptme \
    && mkdir -p /app/data /app/logs /app/run /app/tls \
    && chown -R promptme:promptme /app
USER promptme

# 5000 dashboard (every challenge is reachable at /c/<id>/ through it);
# 5001-5020 the challenges' own ports, for direct access if published.
# 7100-7101 the MCP service (MCP, lab controls), when this image runs as the pod's
# MCP machine (docker-compose.mcp.yml).
EXPOSE 5000-5020 7100-7101
CMD ["python", "main.py"]
