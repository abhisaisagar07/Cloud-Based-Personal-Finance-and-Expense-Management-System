FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
# Persistent storage: mount a volume / EBS volume at /data (see docker-compose / AWS docs)
ENV DATABASE_PATH=/data/finance.db PORT=5000
RUN mkdir -p /data
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/health')"
# gunicorn with 4 workers = supports multiple concurrent users behind the ALB
CMD ["gunicorn", "--workers", "4", "--bind", "0.0.0.0:5000", "app:app"]
