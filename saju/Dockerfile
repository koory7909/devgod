# Railway·Fly.io·Cloud Run 등 컨테이너 호스팅용
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV HOST=0.0.0.0 PORT=8000 TRUST_PROXY=1 PYTHONUNBUFFERED=1
EXPOSE 8000
USER nobody
CMD ["python", "server.py"]
