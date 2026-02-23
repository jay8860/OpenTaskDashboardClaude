# Stage 1: Build React Frontend
FROM node:20-alpine AS frontend_build
WORKDIR /app/frontend

# Copy package.json and install dependencies
COPY frontend/package*.json ./
RUN npm install

# Copy source code and build
COPY frontend/ ./
RUN npm run build

# Stage 2: Setup Python Backend
FROM python:3.11-slim
WORKDIR /app

# Install System Dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy Backend Code
COPY backend/ ./backend/

# Copy Built Frontend Assets from Stage 1
COPY --from=frontend_build /app/frontend/dist ./frontend/dist

# Create persistent data directories for SQLite databases
# On Railway, mount a volume to /app/backend/data to persist between deploys
RUN mkdir -p /app/backend/data/tenants

# Run from inside /app/backend/ so relative imports work
WORKDIR /app/backend

# Expose port (Railway sets $PORT at runtime)
EXPOSE 8000

# Start server
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
