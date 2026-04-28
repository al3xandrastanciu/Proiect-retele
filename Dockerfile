# ── Build stage ─────────────────────────────────────────────────────────────
# Use a slim Python image to keep the final image small
FROM python:3.11-slim

# ── Metadata ─────────────────────────────────────────────────────────────────
LABEL description="Distributed message routing server"

# ── Working directory inside the container ───────────────────────────────────
WORKDIR /app

# ── Copy source files ────────────────────────────────────────────────────────
COPY server.py         .
COPY client.py         .
COPY storage_manager.py .

# ── Environment variables (overridden by docker-compose) ─────────────────────
# SERVER_NAME      — name of this server instance  (e.g. ServerAlpha)
# SERVER_PORT      — TCP port to listen on          (e.g. 5000)
# LOCAL_RECIPIENTS — comma-separated local users    (e.g. alice,bob)
# NEIGHBORS        — comma-separated host:port list (e.g. server_beta:5001)
ENV SERVER_NAME=ServerDefault
ENV SERVER_PORT=5000
ENV LOCAL_RECIPIENTS=""
ENV NEIGHBORS=""

# ── Expose the server port ────────────────────────────────────────────────────
# NOTE: the actual port is set via SERVER_PORT env var; this is documentation only.
EXPOSE 5000

# ── Start the server ──────────────────────────────────────────────────────────
# The __main__ block in server.py reads all config from env vars automatically.
CMD ["python", "server.py"]
