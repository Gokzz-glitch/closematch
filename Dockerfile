# Ubuntu 24.04 base: same distro as the default WSL2 install, so local and container behave alike.
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv tesseract-ocr tesseract-ocr-eng ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv && useradd --create-home --uid 10001 app
ENV PATH=/opt/venv/bin:$PATH CLOSEMATCH_DATA=/app/data PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY closematch ./closematch
COPY tests ./tests
COPY docs ./docs
COPY pyproject.toml README.md ./
RUN mkdir -p /app/data && chown -R app:app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1
CMD ["python", "-m", "closematch", "serve", "--host", "0.0.0.0", "--port", "8000", "--demo"]
