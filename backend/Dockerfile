FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-ai.txt ./
ARG INSTALL_CREWAI=true
RUN pip install --no-cache-dir -r requirements.txt && \
    if [ "$INSTALL_CREWAI" = "true" ]; then pip install --no-cache-dir -r requirements-ai.txt || echo "crewai install failed - mock mode only"; fi
COPY . .
RUN useradd -m app && mkdir -p uploads && chown -R app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
