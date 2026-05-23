# ─────────────────────────────────────────────────────────────────
# Springer Capital – Referral Pipeline  |  Dockerfile
# ─────────────────────────────────────────────────────────────────

# Use official slim Python 3.11 image as base
FROM python:3.11-slim

# Set working directory inside the container
WORKDIR /app

# Copy only the requirements file first (leverages Docker layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source code
COPY pipeline.py .
COPY profiling.py .

# Copy data files into the container
COPY data/ ./data/

# Create the output directory
RUN mkdir -p /app/output

# Default command: run the profiling script first, then the main pipeline
CMD ["sh", "-c", "python profiling.py && python pipeline.py"]
