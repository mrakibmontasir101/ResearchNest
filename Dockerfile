# ResearchNest: one container serves the Django API and the built React app.

# Stage 1: build the React frontend
FROM node:20-alpine AS frontend
WORKDIR /app
COPY implementation/code/frontend/package.json implementation/code/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY implementation/code/frontend/ ./
RUN npm run build

# Stage 2: Python runtime for Django
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend
COPY implementation/code/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY implementation/code/backend/ ./
COPY --from=frontend /app/dist /app/frontend/dist
RUN SECRET_KEY=build-only DATABASE_URL=sqlite:////tmp/build.sqlite3 python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["sh", "start.sh"]
