FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/home/finora
WORKDIR /app
COPY deploy/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m -u 10001 finora && mkdir /home/finora/.finora && chown finora:finora /home/finora/.finora
COPY finora_studio.py finora_api.py finora_auth.py finora_web.py finora.html ./
COPY src/ai_assistant/copilot.py src/ai_assistant/finora_groq.py ./src/ai_assistant/
COPY src/database/load_postgres.py ./src/database/
COPY deploy/container.py .
RUN python container.py adapt
USER finora
EXPOSE 8000
CMD ["python","-m","uvicorn","finora_web:app","--host","0.0.0.0","--port","8000"]
