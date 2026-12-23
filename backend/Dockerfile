# Conifer API image. Build from the repo root with: docker compose build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install the package and its dependencies. Only pyproject.toml and the
# conifer package are copied, so tests and local files stay out of the image.
COPY pyproject.toml ./
COPY conifer ./conifer
RUN pip install .

# Run as a non-root user.
RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "conifer.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
