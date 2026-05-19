FROM python:3.11-slim

LABEL maintainer="brianundo"
LABEL description="AI Research CLI — Research anything from your terminal"

# Prevent Python from writing .pyc files and enable unbuffered output
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory
WORKDIR /app

# Install system dependencies for weasyprint (optional PDF export)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    libcairo2 \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY research.py research_web.py ./
COPY examples/ ./examples/

# Create cache and history directories
RUN mkdir -p /root/.research-cli/history /root/.research-cli/cache

# Health check
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/health')" || exit 1

# Expose web interface port
EXPOSE 5000

# Default command: run web interface
CMD ["python", "research_web.py", "--host", "0.0.0.0"]
