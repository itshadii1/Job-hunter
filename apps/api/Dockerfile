FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

WORKDIR /code

# All runtime deps ship as manylinux wheels (psycopg2-binary bundles libpq), so
# no build toolchain is needed — keeps the image small and free-tier builds fast.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

# Render/Fly/Railway inject $PORT; default to 8000 for local `docker run`.
ENV PORT=8000
EXPOSE 8000

# Shell form so ${PORT} expands at runtime.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
