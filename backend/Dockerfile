FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Use shell form so ${PORT:-8000} expands: Railway (and some other PaaS
# hosts) inject a PORT env var and expect the app to bind to it, while
# local Docker Compose runs don't set PORT at all, so we fall back to 8000.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}