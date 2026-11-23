# M2.1 diagnostic-only MCP runtime with internal PostgreSQL driver available.
# Database write operations are NOT exposed as MCP tools.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LIFE_HTTP_HOST=0.0.0.0 \
    LIFE_HTTP_PORT=8000
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[mcp,postgres,oauth]"
USER 65532:65532
EXPOSE 8000
CMD ["python", "-m", "life_mcp.mcp_http"]
