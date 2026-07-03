FROM python:3.11-slim

WORKDIR /app

# Prevents Python from buffering stdout/stderr. Without this, print()
# output (like the expiry-listener's startup/status logs) can sit in a
# buffer and never reach the platform's log collector if the container
# stops before the buffer flushes — showing "Starting Container" then
# "Stopping Container" with nothing in between, even though the code ran.
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Use shell form so ${PORT:-8000} expands: Railway (and some other PaaS
# hosts) inject a PORT env var and expect the app to bind to it, while
# local Docker Compose runs don't set PORT at all, so we fall back to 8000.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}