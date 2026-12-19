FROM python:3.12-slim
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 stockfish && rm -rf /var/lib/apt/lists/*
ENV STOCKFISH=/usr/games/stockfish
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src src
COPY configs configs
COPY app app
COPY reports/dev reports/dev
COPY fixtures fixtures
CMD ["python","-m","uvicorn","app.api:create_app","--factory","--no-access-log","--host","0.0.0.0","--port","8000"]
