FROM python:3.11

WORKDIR /app

COPY . .

RUN pip install --upgrade pip &&     pip install --no-cache-dir         aiohttp==3.9.5         httpx==0.27.0         requests==2.31.0         pycryptodome==3.20.0         protobuf==4.25.3         colorama==0.4.6         google-play-scraper==1.2.4         urllib3==2.2.1         protobuf-decoder==0.3.0

ENV PORT=8080

CMD ["python", "app.py"]
