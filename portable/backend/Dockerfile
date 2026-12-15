FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# Apply available Debian security updates before installing the application.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && apt-get install -y --no-install-recommends tzdata libpq5 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home factory && mkdir /data && chown factory:factory /data
COPY app ./app
COPY tests ./tests
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
