# syntax=docker/dockerfile:1

# ---- Stage 1: build the React frontend ----
FROM node:20-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python backend + Chrome ----
FROM python:3.12-slim

WORKDIR /app

# Chrome (for nodriver) + Xvfb so Chrome can run HEADED inside the container.
# nodriver must never run headless (anti-bot), so we give it a virtual display.
# x11vnc + noVNC expose that virtual display over the web so a human can do the
# first login / solve a CAPTCHA from any browser on a screenless server.
RUN apt-get update && apt-get install -y \
    chromium \
    chromium-driver \
    fonts-liberation \
    xvfb \
    x11vnc \
    novnc \
    websockify \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY --from=frontend-build /app/frontend/dist ./frontend/dist
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# RUNNING_IN_DOCKER makes store adapters pass --no-sandbox / --disable-dev-shm-usage.
ENV RUNNING_IN_DOCKER=1 \
    DATA_DIR=/app/data \
    DISPLAY=:99 \
    CHROME_PATH=/usr/bin/chromium \
    ENABLE_VNC=1

EXPOSE 8080 6080

# Entrypoint starts Xvfb (for headed Chrome) then execs uvicorn.
CMD ["/usr/local/bin/docker-entrypoint.sh"]
