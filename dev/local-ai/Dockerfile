FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /bin/uv
RUN \
    uv pip install --system --no-cache --only-binary :all: sherpa-onnx==1.13.8 numpy==2.2.6
WORKDIR /app
COPY transcription.py .
EXPOSE 8080
CMD ["python", "transcription.py"]
