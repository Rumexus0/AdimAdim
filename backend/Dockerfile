FROM python:3.12-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 libheif1 && rm -rf /var/lib/apt/lists/*

COPY backend/pyproject.toml ./pyproject.toml
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" pydantic pydantic-settings python-multipart sqlalchemy "psycopg[binary]" httpx google-genai pillow pillow-heif pypdfium2 numpy opencv-python-headless sympy "antlr4-python3-runtime==4.11.*" pint rdkit pyyaml

COPY backend/app ./app
COPY prompts ./prompts
ENV PROMPTS_DIR=/app/prompts
RUN mkdir -p /app/data

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
