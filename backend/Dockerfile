# Stage 1: Build C++20 SIMD VectorCore shared library
FROM debian:bookworm-slim AS cpp-builder
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake && rm -rf /var/lib/apt/lists/*
WORKDIR /cpp
COPY cpp-engine/ /cpp/
RUN cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j$(nproc)

# Stage 2: Python Runtime
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VECTORCORE_LIB_PATH=/app/lib/libvectorcore.so

RUN useradd --create-home --shell /bin/bash appuser
WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /app/lib
COPY --from=cpp-builder /cpp/build/libvectorcore.so /app/lib/libvectorcore.so
COPY backend/app /app/app

USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
