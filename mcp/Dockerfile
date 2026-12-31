# The MCP server, a small container beside AdventureLog. Build context: this directory.
FROM python:3.13-slim

RUN useradd --system --no-create-home mcp
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY adventurelog_mcp adventurelog_mcp

USER mcp
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8017
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen(f\"http://127.0.0.1:{os.environ.get('MCP_PORT', '8017')}/health\", timeout=4)"]
ENTRYPOINT ["python", "-m", "adventurelog_mcp"]
