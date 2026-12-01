"""Opt-in smoke tests for the local AI stack through Whisper Alfred providers.

Run with LOCAL_AI_INTEGRATION=1 python3 -m unittest discover -s test -p 'test_local_ai.py'.
The containers must already be running on localhost.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "workflow" / "runtime"


class LocalAiLauncherTest(unittest.TestCase):
    def test_launcher_uses_compose_file_beside_it_from_another_directory(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docker = temp / "docker"
        docker.write_text('#!/bin/sh\nif [ "$1" = compose ]; then printf "%s\\n" "$3"; fi\n')
        docker.chmod(0o755)
        env = {**os.environ, "PATH": f"{temp}:/usr/bin:/bin",
               "DOCKER_HOST": "unix:///dev/null", "DOCKER_CONTEXT": ""}
        launcher = ROOT / "local-ai" / "local-ai.sh"
        self.assertTrue(launcher.is_file(), f"Missing launcher at {launcher}")
        result = subprocess.run([launcher, "stop"], cwd=temp, check=True, text=True,
                                capture_output=True, timeout=10, env=env)
        compose_file = launcher.with_name("compose.yaml")
        self.assertTrue(compose_file.is_file())
        self.assertEqual(result.stdout.strip(), str(compose_file))

    def test_service_selection_limits_compose_and_cleanup_work(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docker = temp / "docker"
        docker.write_text('''#!/bin/sh
if [ "$1" = compose ]; then
    shift 3
    printf '%s\\n' "$*" >> "$DOCKER_LOG"
fi
''')
        docker.chmod(0o755)
        python = temp / "python3"
        python.write_text('#!/bin/sh\nprintf "cleanup probe\\n" >> "$DOCKER_LOG"\n')
        python.chmod(0o755)
        log = temp / "docker.log"
        models = temp / "models"
        env = {**os.environ, "PATH": f"{temp}:/usr/bin:/bin", "DOCKER_HOST": "unix:///dev/null",
               "DOCKER_CONTEXT": "", "DOCKER_LOG": str(log), "LOCAL_AI_MODEL_ROOT": str(models),
               "CLEANUP_MODEL": "unused-for-transcription"}
        launcher = ROOT / "local-ai" / "local-ai.sh"
        start = subprocess.run([launcher, "start", "transcription"], check=False, text=True,
                               capture_output=True, timeout=10, env=env)
        self.assertEqual(start.returncode, 0, start.stderr)
        self.assertIn("Parakeet Ultra", start.stdout)
        self.assertNotIn("Checking cleanup", start.stdout)
        self.assertFalse((models / "ollama").exists())
        self.assertEqual(log.read_text().splitlines(), ["up --detach --wait --wait-timeout 900 transcription"])

        stop = subprocess.run([launcher, "stop", "cleanup"], check=False, text=True,
                              capture_output=True, timeout=10, env=env)
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertEqual(log.read_text().splitlines()[-1], "stop ollama")

        log.write_text("")
        update = subprocess.run([launcher, "update", "cleanup"], check=True, text=True,
                                capture_output=True, timeout=10, env={**env, "CLEANUP_MODEL": "gemma4:e2b"})
        self.assertIn("\nCleanup\n", update.stdout)
        self.assertNotIn("\nTranscription\n", update.stdout)
        self.assertEqual(log.read_text().splitlines(), [
            "pull ollama",
            "up --detach --wait --wait-timeout 900 ollama",
            "exec -T ollama ollama pull gemma4:e2b",
            "cleanup probe",
            "exec -T ollama ollama --version",
            "images -q ollama",
            "exec -T ollama ollama list",
        ])

    def test_launcher_groups_progress_models_and_service_details(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        docker = temp / "docker"
        docker.write_text("""#!/bin/sh
case "$*" in
    *'ollama show '*) exit 1 ;;
    *'ollama pull '*) echo 'pulling manifest' ;;
    *'exec -T transcription python '*) echo 'model-revision' ;;
    *'images -q transcription') echo 'transcription-image-id' ;;
    *'images -q ollama') echo 'cleanup-image-id' ;;
    *'ollama --version') echo 'ollama version is 0.40.18' ;;
esac
""")
        docker.chmod(0o755)
        python = temp / "python3"
        python.write_text("#!/bin/sh\nexit 0\n")
        python.chmod(0o755)
        models = temp / "Local AI"
        env = {**os.environ, "PATH": f"{temp}:/usr/bin:/bin", "DOCKER_HOST": "unix:///dev/null",
               "DOCKER_CONTEXT": "", "LOCAL_AI_MODEL_ROOT": str(models)}
        for action, model, progress in (("start", "gemma4:e2b", "Downloading"),
                                        ("update", "qwen3.5:4b", "Refreshing")):
            with self.subTest(action=action):
                result = subprocess.run([ROOT / "local-ai" / "local-ai.sh", action], text=True,
                                        capture_output=True, check=True, timeout=10,
                                        env={**env, "CLEANUP_MODEL": model})
                summary, sections = result.stdout.split("\nTranscription\n", 1)
                self.assertLess(summary.index(f"{progress} cleanup model {model}"),
                                summary.index("pulling manifest"))
                transcription, cleanup = sections.split("\nCleanup\n", 1)
                for field in ("Parakeet Ultra (INT8)", "/v1/audio/transcriptions", str(models / "parakeet-ultra")):
                    self.assertIn(field, transcription)
                for field in (model, "/v1/chat/completions", str(models / "ollama")):
                    self.assertIn(field, cleanup)
                if action == "update":
                    self.assertIn("model-revision", transcription)
                    self.assertIn("transcription-image-id", transcription)
                    self.assertIn("ollama version is", cleanup)
                    self.assertIn("cleanup-image-id", cleanup)


@unittest.skipUnless(os.environ.get("LOCAL_AI_INTEGRATION") == "1", "set LOCAL_AI_INTEGRATION=1")
class LocalAiIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(patch.object(sys, "path", [str(RUNTIME), *sys.path]))
        import providers

        cls.providers = providers

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "TRANSCRIPTION_PROVIDER": "local",
            "LOCAL_TRANSCRIPTION_ENDPOINT": "http://127.0.0.1:8080/v1/audio/transcriptions",
            "TRANSCRIPTION_MODEL": "local",
            "CLEANUP_PROVIDER": "local",
            "LOCAL_CLEANUP_ENDPOINT": "http://127.0.0.1:11434/v1/chat/completions",
            "CLEANUP_SYSTEM_PROMPT": "",
        }))

    def test_transcription_accepts_wav_and_m4a(self):
        ffmpeg = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg")
        if not ffmpeg:
            self.fail("ffmpeg is required to encode the M4A fixture")
        model_root = Path(os.environ.get("LOCAL_AI_MODEL_ROOT") or
                          Path.home() / "Library/Application Support/Whisper Alfred/Local AI")
        fixtures = sorted((model_root / "parakeet-ultra").glob("*/test_wavs/en.wav"))
        self.assertTrue(fixtures, f"Launch Parakeet Ultra to populate test audio in {model_root}")
        wav = fixtures[-1]
        fixture_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        m4a = fixture_dir / "sample.m4a"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav),
                        "-ar", "16000", "-ac", "1", "-c:a", "aac", "-b:a", "64k", str(m4a)],
                       check=True, timeout=30)
        for audio in (wav, m4a):
            with self.subTest(format=audio.suffix):
                transcript = self.providers.transcribe(audio)["raw_text"].lower()
                self.assertIn("ask not what your country", transcript)
                self.assertIn("you can do for your country", transcript)

    def test_cleanup_models_preserve_facts_and_return_plain_transcript(self):
        samples = (
            ("um i will not meet anna in berlin at eight", r"^i\b", r"\bnot\b|n't\b", r"\b(eight|8)\b"),
            ("äh ich treffe anna nicht um acht in berlin", r"^ich\b", r"\bnicht\b", r"\b(acht|8)\b"),
        )
        for model in ("gemma4:e2b", "qwen3.5:4b"):
            os.environ["CLEANUP_MODEL"] = model
            for raw, opening, negation, time in samples:
                with self.subTest(model=model, sample=raw):
                    result = self.providers.polish(raw)
                    text = result["polished_text"].lower()
                    self.assertEqual(result["model"], model)
                    self.assertIn("anna", text)
                    self.assertIn("berlin", text)
                    self.assertRegex(text, opening)
                    self.assertRegex(text, negation)
                    self.assertRegex(text, time)
                    self.assertNotIn("\n", text)
