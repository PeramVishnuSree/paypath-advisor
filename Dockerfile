# PayPath — container image for the Gradio demo (roadmap M7, demo-scoped).
# Note: this image serves the UI. It expects an Ollama endpoint (set OLLAMA_BASE_URL)
# or a hosted model provider; for a public demo, point it at a hosted model rather
# than bundling local GPU inference.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=7860

WORKDIR /app

# Install deps first for better layer caching.
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# App code and data.
COPY src ./src
COPY data ./data

# Run as a non-root user.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 7860

# Secrets (SCORECARD_API_KEY, model keys) come from the platform's env/secret store,
# never baked into the image. .env is excluded via .dockerignore.
CMD ["python", "-m", "src.app"]
