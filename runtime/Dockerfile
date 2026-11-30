FROM python:3.12.14-slim-trixie@sha256:f77ac9e44ae96ef2c90b8053ea08c31f8be030f824196b0ae4db6d462c84e51f
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ git unzip \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/g4-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/g4-requirements.txt \
    && test "$(g++ -dumpfullversion)" = "14.2.0"
COPY reference_dot.c /tmp/g4-reference-dot.c
RUN gcc -O2 -fPIC -shared /tmp/g4-reference-dot.c -o /opt/g4-reference-dot.so -lm -ldl -pthread
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
WORKDIR /g4
