import json
import os
import plistlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "workflow" / "runtime" / "launch"


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.env = {
            "PATH": "/usr/bin:/bin",
            "alfred_workflow_data": str(self.root / "data"),
            "alfred_workflow_cache": str(self.root / "cache"),
            "FFMPEG_BIN": str(self.root / "ffmpeg"),
        }
        self.recordings = self.root / "data" / "recordings"
        self.archive = self.root / "data" / "archive"
        self.requests = []
        self.messages = self.root / "osascript.log"
        osascript = self.root / "osascript"
        osascript.write_text(f"""#!{sys.executable}
import os
import sys
with open({str(self.messages)!r}, "a") as log:
    print(sys.argv[-1], file=log)
if '"Use Key"' in sys.argv[-2] and os.getenv("TEST_CONFIRM_PROVIDER") == "yes":
    print("Use Key")
    sys.exit(0)
if "display dialog" in sys.argv[-2] and os.getenv("TEST_CONFIRM_PURGE") != "yes":
    print("User canceled. (-128)", file=sys.stderr)
    sys.exit(1)
""")
        osascript.chmod(0o755)
        self.env["WHISPER_OSASCRIPT"] = str(osascript)

    def command(self, *args):
        return subprocess.run(
            [RUNTIME, *args], env=self.env, text=True,
            capture_output=True, timeout=15, check=True,
        ).stdout.strip()

    def test_missing_ffmpeg_blocks_capture_but_not_prune_menu(self):
        self.assertIn("ffmpeg", self.result("toggle")[1])
        self.assertEqual(self.result("toggle")[0], "error")
        items = json.loads(self.command("prune-menu"))["items"]
        self.assertIn("Delete Audio Files Only", [item["title"] for item in items])

    def result(self, *args):
        result = json.loads(self.command(*args))["alfredworkflow"]
        return result["variables"]["WHISPER_RESULT"], result["arg"]

    def fake_ffmpeg(self):
        fake = Path(self.env["FFMPEG_BIN"])
        fake.write_text(f"""#!{sys.executable}
import pathlib
import os
import signal
import sys
import time
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
output = sys.argv[-1].split("|", 1)[0].split("]", 1)[1]
pathlib.Path(output).write_bytes(b"audio" * 100)
pathlib.Path({str(self.root / "capture-pids")!r}).write_text(f"{{os.getppid()}} {{os.getpid()}}")
while True:
    print("frame", flush=True)
    time.sleep(0.03)
""")
        fake.chmod(0o755)

    def stub_provider(self, transcript="raw transcript", cleanup="polished transcript", wait_first=None):
        requests = self.requests

        class Provider(BaseHTTPRequestHandler):
            def do_CONNECT(self):
                requests.append((self.path, b""))
                self.send_error(502, "Cloud requests are disabled in workflow tests")

            def do_POST(self):
                if self.headers.get("User-Agent") != "Whisper-Alfred":
                    self.send_error(403, "Expected the workflow's HTTP client identity")
                    return
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, body))
                if self.path == "/transcribe":
                    if wait_first and sum(path == "/transcribe" for path, _ in requests) == 1:
                        wait_first.wait(10)
                    result = {"text": transcript} if transcript else {"error": "fixture"}
                else:
                    result = {"choices": [{"message": {"content": cleanup}}]} if cleanup else {}
                payload = json.dumps(result).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        endpoint = f"http://127.0.0.1:{server.server_port}"
        self.env.update(TRANSCRIPTION_PROVIDER="local", PARAKEET_ENDPOINT=endpoint + "/transcribe",
                        CLEANUP_PROVIDER="local", LOCAL_CLEANUP_ENDPOINT=endpoint + "/cleanup")

    def start(self):
        pids = self.root / "capture-pids"
        pids.unlink(missing_ok=True)
        self.fake_ffmpeg()
        mode, query = self.result("toggle")
        self.assertEqual(mode, "start", query)
        self.env["RECORDING_QUERY"] = query
        recording_id = query.split(":")[1]
        self.addCleanup(self.discard_if_active)
        for _ in range(60):
            if pids.exists() and len(pids.read_text().split()) == 2:
                break
            time.sleep(0.05)
        else:
            self.fail("Fake capture did not become ready")
        return recording_id

    def discard_if_active(self):
        # Resolve a still-active capture without reading or writing real workflow data.
        self.command("hud", "cancel")
        self.command("hud", "discard")
        self.command("cancel")

    def rows(self):
        return json.loads(self.command("history", "refresh"))["update"]["ids"]["historyList"]["data"]["src"]

    def test_wave_recording_pastes_polished_text_and_history_keeps_both(self):
        raw = 'raw "text"\nGrüße'
        self.stub_provider(transcript=raw)
        self.env["AUDIO_FORMAT"] = "wav"
        recording = self.start()
        self.assertTrue((self.recordings / recording / "audio.wav").exists())
        self.command("hud", "Stop")
        for _ in range(30):
            if self.messages.exists():
                break
            time.sleep(0.05)
        self.assertEqual(self.messages.read_text().strip(), f"stop:{recording}")
        self.assertEqual(self.result("toggle", f"stop:{recording}"), ("paste", "polished transcript"))
        self.assertEqual(self.result("toggle", f"stop:{recording}"), ("noop", ""))
        row, = self.rows()
        self.assertEqual(row["cellRaw.text"], raw)
        self.assertEqual(row["cellPolished.text"], "polished transcript")
        self.assertEqual([path for path, _ in self.requests], ["/transcribe", "/cleanup"])
        self.assertIn(b'filename="audio.wav"', self.requests[0][1])
        self.assertEqual(json.loads(self.requests[1][1])["messages"][1]["content"], raw)

    def test_failed_transcription_retains_audio_and_does_not_paste(self):
        self.stub_provider(transcript=None)
        recording = self.start()
        self.assertEqual(self.result("toggle", f"stop:{recording}")[0], "error")
        self.assertTrue((self.recordings / recording / "audio.m4a").exists())
        self.assertEqual(len(self.requests), 1)

    def test_hosted_transcription_requires_confirmation_before_connecting(self):
        self.stub_provider()
        self.env.update(
            TRANSCRIPTION_PROVIDER="elevenlabs",
            TRANSCRIPTION_API_KEY="dummy-elevenlabs-key",
            https_proxy=self.env["LOCAL_CLEANUP_ENDPOINT"].rsplit("/", 1)[0],
        )
        recording = self.start()
        mode, message = self.result("toggle", f"stop:{recording}")

        self.assertEqual(mode, "error")
        self.assertIn("Transcription API Key was not confirmed", message)
        self.assertTrue((self.recordings / recording / "audio.m4a").exists())
        self.assertEqual(self.requests, [])

        self.env["TEST_CONFIRM_PROVIDER"] = "yes"
        recording = self.start()
        mode, message = self.result("toggle", f"stop:{recording}")

        self.assertEqual(mode, "error")
        self.assertIn("Could not get a valid response from elevenlabs", message)
        self.assertTrue((self.recordings / recording / "audio.m4a").exists())
        self.assertEqual(self.requests, [("api.elevenlabs.io:443", b"")])

    def test_cleanup_failure_pastes_raw_text(self):
        self.stub_provider(cleanup=None)
        recording = self.start()
        self.assertEqual(self.result("toggle", f"stop:{recording}"), ("paste", "raw transcript"))
        self.assertEqual(self.rows()[0]["cellRaw.text"], "raw transcript")
        self.assertIn("Cleanup failed", self.messages.read_text())

    def test_local_cleanup_models_request_no_reasoning(self):
        self.stub_provider()
        for model in ("qwen3.5:4b", "gemma4:e2b"):
            with self.subTest(model=model):
                self.env["CLEANUP_MODEL"] = model
                recording = self.start()
                self.assertEqual(self.result("toggle", f"stop:{recording}"), ("paste", "polished transcript"))
                cleanup = json.loads(self.requests[-1][1])
                self.assertEqual(cleanup["model"], model)
                self.assertEqual(cleanup["reasoning_effort"], "none")

    def test_mixed_provider_failure_does_not_fall_back_to_local_cleanup(self):
        self.stub_provider()
        self.env["CLEANUP_PROVIDER"] = "groq"
        recording = self.start()
        self.assertEqual(self.result("toggle", f"stop:{recording}"), ("paste", "raw transcript"))
        self.assertEqual([path for path, _ in self.requests], ["/transcribe"])
        self.assertIn("Cleanup API Key", self.messages.read_text())

    def test_disabled_cleanup_skips_endpoint(self):
        self.stub_provider()
        self.env["ENABLE_CLEANUP"] = "false"
        recording = self.start()
        self.assertEqual(self.result("toggle", f"stop:{recording}"), ("paste", "raw transcript"))
        self.assertEqual([path for path, _ in self.requests], ["/transcribe"])

    def wait_for_limit(self):
        for _ in range(25):
            update = json.loads(self.command("hud"))["update"]["ids"]
            if update["statusLabel"]["text"] == "Recording limit reached":
                self.assertEqual(update["stopBtn"]["text"], "Transcribe")
                self.assertEqual(update["cancelBtn"]["text"], "Discard")
                return
            time.sleep(0.1)
        self.fail("HUD did not reach the duration limit")

    def test_limit_waits_and_can_transcribe_the_existing_audio(self):
        self.stub_provider()
        self.env["MAX_RECORDING_DURATION"] = "1"
        recording = self.start()
        self.wait_for_limit()
        self.assertEqual(self.result("toggle"), ("noop", ""))
        self.assertEqual(json.loads(self.command("hud", "Stop")), {})
        self.assertEqual(json.loads(self.command("hud", "Cancel")), {})
        self.assertEqual(self.requests, [])
        self.assertEqual(self.result("toggle", f"transcribe:{recording}"), ("paste", "polished transcript"))

    def test_limit_discard_does_not_send_audio(self):
        self.stub_provider()
        self.env["MAX_RECORDING_DURATION"] = "1"
        recording = self.start()
        self.wait_for_limit()
        self.command("hud", "Discard")
        self.assertFalse((self.recordings / recording).exists())
        self.assertEqual(self.requests, [])

    def test_stop_and_cancel_have_one_outcome(self):
        self.stub_provider()
        recording = self.start()
        stop = subprocess.Popen([RUNTIME, "toggle", f"stop:{recording}"],
                                env=self.env, stdout=subprocess.PIPE, text=True)
        self.command("cancel")
        mode = json.loads(stop.communicate(timeout=15)[0])["alfredworkflow"]["variables"]["WHISPER_RESULT"]
        self.assertIn(mode, {"paste", "noop"})
        self.assertEqual((self.recordings / recording).exists(), mode == "paste")
        self.assertEqual(len(self.requests), 2 if mode == "paste" else 0)

    def test_early_ffmpeg_exit_reports_capture_error(self):
        path = Path(self.env["FFMPEG_BIN"])
        path.write_text("#!/bin/sh\nprintf 'Invalid capture option\\n' >&2\nexit 1\n")
        path.chmod(0o755)
        kind, message = self.result("toggle")
        self.assertEqual(kind, "error")
        self.assertIn("ffmpeg", message)
        self.assertIn("Invalid capture option", message)

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_ffmpeg_accepts_capture_options_and_finalizes_audio(self):
        ffmpeg = shutil.which("ffmpeg")
        path = Path(self.env["FFMPEG_BIN"])
        path.write_text(f"""#!{sys.executable}
import os
import sys
args = sys.argv[1:]
source = args.index("avfoundation")
args[source - 1:source + 3] = ["-re", "-f", "lavfi", "-i", "sine=frequency=440"]
os.execv({ffmpeg!r}, [{ffmpeg!r}, *args])
""")
        path.chmod(0o755)
        self.stub_provider()
        kind, query = self.result("toggle")
        self.assertEqual(kind, "start", query)
        self.env["RECORDING_QUERY"] = query
        self.addCleanup(self.discard_if_active)
        recording = query.split(":")[1]
        time.sleep(0.4)
        result = self.result("toggle", f"stop:{recording}")
        capture_log = Path(self.env["alfred_workflow_cache"]) / f"{recording}.ffmpeg.log"
        self.assertEqual(result, ("paste", "polished transcript"), capture_log.read_text())
        self.assertTrue((self.recordings / recording / "audio.m4a").is_file())

    def test_worker_death_releases_live_capture_even_without_a_limit(self):
        self.env["MAX_RECORDING_DURATION"] = "0"
        recording = self.start()
        worker, capture = map(int, (self.root / "capture-pids").read_text().split())
        os.kill(worker, signal.SIGKILL)
        for _ in range(50):
            try:
                os.kill(capture, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            self.fail("Orphaned capture is still alive")
        self.assertEqual(self.result("toggle")[0], "error")
        self.assertTrue((self.recordings / recording / "audio.m4a").exists())

    def test_overlapping_runs_preserve_both_recording_ids(self):
        resume = Event()
        self.stub_provider(wait_first=resume)
        first = self.start()
        with subprocess.Popen([RUNTIME, "toggle", f"stop:{first}"],
                              env=self.env, stdout=subprocess.PIPE, text=True) as first_stop:
            try:
                for _ in range(60):
                    if self.requests:
                        break
                    time.sleep(0.05)
                self.assertTrue(self.requests)
                second = self.start()
                self.assertNotEqual(first, second)
                self.assertEqual(self.result("toggle", f"stop:{second}"), ("paste", "polished transcript"))
            finally:
                resume.set()
            first_result = json.loads(first_stop.communicate(timeout=15)[0])["alfredworkflow"]
        self.assertEqual(first_result["arg"], "polished transcript")
        self.assertEqual({row["uid"] for row in self.rows()}, {first, second})

    def test_transfer_history_and_audio_only_removal_preserve_originals(self):
        self.recordings.mkdir(parents=True)
        self.archive.mkdir()
        original = self.recordings / "old.json"
        old_text = {"timestamp": "2025-01-02T03:04:05Z", "audio_file": "/outside",
                    "transcription": {"raw_text": "old transcript"}}
        original.write_text(json.dumps(old_text))
        original_audio = self.recordings / "old.m4a"
        original_audio.write_bytes(b"previous audio")
        (self.archive / "archived.json").write_text(json.dumps(old_text))
        self.assertEqual(len(self.rows()), 2)
        marker = self.recordings.parent / ".transfer-0.8.3.json"
        marker.unlink()
        self.assertEqual(len(self.rows()), 2)
        self.assertTrue(marker.exists())
        self.command("prune", "recordings")
        self.assertTrue(all(not row["cellAudio.text"] for row in self.rows()))
        self.assertTrue(all(row["cellRaw.text"] == "old transcript" for row in self.rows()))
        self.assertEqual(original_audio.read_bytes(), b"previous audio")
        self.assertEqual(json.loads(original.read_text()), old_text)
        self.command("prune", "archive")
        self.assertEqual(len(self.rows()), 2)
        self.assertTrue(all(row["uid"].endswith(":archive") for row in self.rows()))

    def test_archive_and_age_prune_skip_active_recording(self):
        recording = self.start()
        self.command("prune", "archive")
        self.assertTrue((self.recordings / recording).exists())
        self.command("prune", "auto")
        self.assertTrue((self.recordings / recording).exists())
        self.command("cancel")
        self.assertFalse((self.recordings / recording).exists())

    def test_purge_requires_confirmation_and_leaves_archived_entries(self):
        fixture = {"transcription": {"raw_text": "synthetic transcript"}}
        for root, key in ((self.recordings, "a" * 32), (self.archive, "b" * 32)):
            entry = root / key
            entry.mkdir(parents=True)
            (entry / "audio.m4a").write_bytes(b"audio")
            (entry / "transcript.json").write_text(json.dumps(fixture))
        self.command("prune", "force")
        self.assertEqual(len(self.rows()), 2)
        self.assertIn("delete 1 recordings and 1 transcripts", self.messages.read_text())
        self.env["TEST_CONFIRM_PURGE"] = "yes"
        self.command("prune", "force")
        row, = self.rows()
        self.assertTrue(row["uid"].endswith(":archive"))


class PackageTest(unittest.TestCase):
    def test_archive_contains_live_entry_points_and_no_user_data(self):
        with zipfile.ZipFile(ROOT / "Whisper Alfred.alfredworkflow") as archive:
            self.assertIsNone(archive.testzip())
            names = archive.namelist()
            plist = plistlib.loads(archive.read("info.plist"))
            self.assertEqual(plist["version"], (ROOT / "VERSION").read_text().strip())
            self.assertEqual(plist["readme"], (ROOT / "workflow" / "README.md").read_text())
            self.assertEqual(json.loads(archive.read("history.alfredui/resources/history_data.json")), [])
            keys = {"TRANSCRIPTION_API_KEY", "CLEANUP_API_KEY", "MISTRAL_API_KEY", "GROQ_API_KEY"}
            self.assertTrue(keys <= set(plist["variablesdontexport"]))
            configuration = plist["userconfigurationconfig"]
            variables = [setting["variable"] for setting in configuration]
            transcription = variables.index("TRANSCRIPTION_PROVIDER")
            cleanup = variables.index("CLEANUP_PROVIDER")
            self.assertEqual(variables[transcription + 1], "TRANSCRIPTION_API_KEY")
            self.assertEqual(variables[cleanup + 1], "CLEANUP_API_KEY")
            transcription_options = dict(configuration[transcription]["config"]["pairs"])
            cleanup_options = dict(configuration[cleanup]["config"]["pairs"])
            self.assertEqual(transcription_options.get("ElevenLabs"), "elevenlabs")
            self.assertNotIn("ElevenLabs", cleanup_options)
            self.assertEqual(variables, [
                "TRANSCRIPTION_PROVIDER", "TRANSCRIPTION_API_KEY", "PARAKEET_ENDPOINT", "TRANSCRIPTION_MODEL",
                "ENABLE_CLEANUP", "CLEANUP_PROVIDER", "CLEANUP_API_KEY", "LOCAL_CLEANUP_ENDPOINT",
                "CLEANUP_MODEL", "CLEANUP_SYSTEM_PROMPT",
                "WHISPER_KEYWORD", "AUDIO_FORMAT", "MAX_RECORDING_DURATION", "RETENTION_DAYS", "MAX_RECORDINGS",
            ])
            defaults = {setting["variable"]: setting["config"]["default"] for setting in configuration}
            self.assertEqual(defaults["TRANSCRIPTION_PROVIDER"], "mistral")
            self.assertEqual(defaults["CLEANUP_PROVIDER"], "mistral")
            self.assertEqual(defaults["PARAKEET_ENDPOINT"], "http://127.0.0.1:8080/v1/audio/transcriptions")
            self.assertEqual(defaults["LOCAL_CLEANUP_ENDPOINT"], "http://127.0.0.1:11434/v1/chat/completions")
            for setting in configuration:
                if setting["variable"] in keys:
                    self.assertEqual(setting["config"]["default"], "")
            self.assertIn("runtime/launch", names)
            self.assertIn("history.alfredui/run", names)
            self.assertIn("hud.alfredui/run", names)
            self.assertFalse(any(name.endswith((".sh", ".pyc")) for name in names))
            objects = {obj["uid"]: obj for obj in plist["objects"]}
            for source, connections in plist["connections"].items():
                self.assertIn(source, objects)
                for connection in connections:
                    self.assertIn(connection["destinationuid"], objects)
                    if output := connection.get("sourceoutputuid"):
                        self.assertIn(output, {item["uid"] for item in objects[source]["config"]["conditions"]})
            for obj in objects.values():
                if script := obj["config"].get("script"):
                    self.assertIn("./runtime/launch", script)
