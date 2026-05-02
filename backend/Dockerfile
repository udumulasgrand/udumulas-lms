FROM python:3.11-slim

WORKDIR /app

# Install system dependencies (curl needed for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps first (better layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Make sure stale local SQLite/.env files from the host don't leak in
RUN rm -f .env udumulas_lms.db 2>/dev/null || true

# Create runtime dirs
RUN mkdir -p uploads/id_proofs logs backups

EXPOSE 8000

# Health check - use the actual endpoint (/api/health) and give the app
# enough time to boot (DB connect + create_all + seed = ~10-20s on cold start).
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD curl -fsS http://localhost:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
