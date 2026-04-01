# Use an official Python runtime as a parent image
FROM python:3.10-slim

# Set the working directory in the container
WORKDIR /app

# Install system dependencies required by OpenCV and YOLO
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements early for better caching
COPY backend/requirements.txt .

# Upgrade pip and install PyTorch CPU first (smaller, faster)
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Install Python dependencies with extended timeout for large packages
RUN pip install --default-timeout=2000 --no-cache-dir --prefer-binary -r requirements.txt

# Copy backend code
COPY backend/src ./src
COPY backend/*.py ./
COPY backend/*.pt ./

# Copy frontend dist (built files)
COPY frontend/dist ./frontend/dist

# Create directories for logs and data
RUN mkdir -p /app/logs /app/data

# Set environment variables for database and other configurations
ENV DB_DATA_DIR=/app/data \
    PYTHONUNBUFFERED=1

# Make port 8000 available to the world outside this container
EXPOSE 8000

# Health check to ensure container is responsive
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health').read()" || exit 1

# Initialize database if needed, then run the FastAPI server
# Use JSON form for proper signal handling (SIGTERM for graceful shutdown)
CMD ["/bin/sh", "-c", "python init_db.py && uvicorn src.server:app --host 0.0.0.0 --port 8000 --timeout-keep-alive 120 --workers 1"]
