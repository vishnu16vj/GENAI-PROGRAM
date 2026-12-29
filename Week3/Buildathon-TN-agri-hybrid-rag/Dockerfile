
FROM python:3.10-slim

# Install system dependency required by faiss-cpu on Linux
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (cached layer)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Make entrypoint executable
RUN chmod +x /app/entrypoint.sh

# Ensure data and storage directories exist
RUN mkdir -p /app/data /app/storage

EXPOSE 8501

ENTRYPOINT ["/app/entrypoint.sh"]