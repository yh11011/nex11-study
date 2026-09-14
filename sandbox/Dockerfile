FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends file binutils socat && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir flask==3.1.2 pycryptodome==3.23.0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /challenge
USER 65534:65534
