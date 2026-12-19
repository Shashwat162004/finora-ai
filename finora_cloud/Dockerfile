FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m studio
COPY db.py server.py finora_auth.py finora_studio.py studio.html ./
USER studio
CMD ["sh","-c","exec uvicorn server:app --host 0.0.0.0 --port ${PORT:-10000} --limit-concurrency 16 --no-access-log"]
