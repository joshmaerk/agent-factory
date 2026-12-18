FROM python:3.12.16-alpine3.24
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# Use minimal Alpine runtime with currently available security updates.
RUN apk upgrade --no-cache && apk add --no-cache tzdata
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -c 'import psycopg; print(psycopg.pq.__impl__)' && adduser -D -u 10001 factory && mkdir /data && chown factory:factory /data
COPY app ./app
COPY tests ./tests
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
