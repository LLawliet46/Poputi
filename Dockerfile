FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV POPUTI_DB=/data/app/poputi.sqlite3
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py catalog.py serve.py schema.sql ./
COPY static/ static/
COPY templates/ templates/
EXPOSE 8017
CMD ["python", "serve.py"]
