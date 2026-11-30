import hashlib
import json
import subprocess
import tempfile
import urllib.request
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import sherpa_onnx

MODEL_REVISION = "402e1190ce85b9793118ee223db21fb0d12f52db"
MODEL_FILES = {
    "encoder.int8.onnx": "b43072e1b721f18a3df03fcfeb763ff7c4debdf29843598a3aba2f703e2780a3",
    "decoder.int8.onnx": "1fab98fe6c12aded87d2da66272cc9e148d0a0044ce3850a12fe56302ec4a922",
    "joiner.int8.onnx": "8a71aaccfdba3d451775507a889afd2257d2e754463fd81095a8c8f290f924c2",
    "tokens.txt": "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
    "test_wavs/en.wav": "148b936b43ce7c546a866e64da059f0458aee2d65e617f16e9d94f06e8d99ed6",
}
MODEL_DIR = Path("/models") / MODEL_REVISION
MODEL_URL = f"https://huggingface.co/csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-ultra-int8/resolve/{MODEL_REVISION}"
MAX_UPLOAD_BYTES = 128 * 1024 * 1024


def download(path, checksum):
    target = MODEL_DIR / path
    if target.is_file():
        with target.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() == checksum:
                return
    print(f"Downloading Parakeet Ultra {path}", flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    digest = hashlib.sha256()
    with urllib.request.urlopen(f"{MODEL_URL}/{path}", timeout=60) as response, temporary.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != checksum:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch for {path}")
    temporary.replace(target)


def ensure_model():
    for name, checksum in MODEL_FILES.items():
        download(name, checksum)


def load_recognizer():
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(MODEL_DIR / "encoder.int8.onnx"),
        decoder=str(MODEL_DIR / "decoder.int8.onnx"),
        joiner=str(MODEL_DIR / "joiner.int8.onnx"),
        tokens=str(MODEL_DIR / "tokens.txt"),
        model_type="nemo_transducer",
    )


def transcribe(recognizer, audio):
    with tempfile.NamedTemporaryFile(suffix=".audio") as source:
        source.write(audio)
        source.flush()
        result = subprocess.run(["ffmpeg", "-v", "error", "-i", source.name, "-f", "f32le",
                                 "-ac", "1", "-ar", "16000", "pipe:1"], check=True,
                                stdout=subprocess.PIPE, timeout=300)
    samples = np.frombuffer(result.stdout, dtype=np.float32)
    if samples.size < 400:
        raise ValueError("Audio must contain at least 25 ms of samples")
    stream = recognizer.create_stream()
    stream.accept_waveform(16000, samples)
    recognizer.decode_stream(stream)
    return stream.result.text


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def do_GET(self):
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/v1/audio/transcriptions":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0:
                raise ValueError("Content-Length must be positive")
            if size > MAX_UPLOAD_BYTES:
                self.send_error(413, "Audio upload exceeds 128 MiB")
                return
            content_type = self.headers.get("Content-Type", "")
            if self.headers.get_content_type() != "multipart/form-data":
                raise ValueError("multipart/form-data required")
            body = self.rfile.read(size)
            prefix = f"Content-Type: {content_type}\r\n\r\n".encode()
            form = BytesParser(policy=policy.default).parsebytes(prefix + body)
            audio = [part.get_payload(decode=True) for part in form.iter_parts()
                     if part.get_param("name", header="content-disposition") == "file"]
            if len(audio) != 1 or not audio[0]:
                raise ValueError("One multipart file field is required")
            payload = json.dumps({"text": transcribe(recognizer, audio[0])}).encode()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.send_error(400, str(error))
            return
        except RuntimeError as error:
            self.log_error("Transcription failed: %s", error)
            self.send_error(500, "Transcription failed")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    ensure_model()
    recognizer = load_recognizer()
    if not transcribe(recognizer, (MODEL_DIR / "test_wavs/en.wav").read_bytes()).strip():
        raise RuntimeError("Parakeet Ultra did not transcribe its warm-up sample")
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
