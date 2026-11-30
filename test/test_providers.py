import hashlib
import json
from urllib.error import HTTPError
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflow" / "runtime"))

import library
import providers


class ProviderResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.payload


class ProviderOpener:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        response = next(self.responses)
        if isinstance(response, BaseException):
            raise response
        return ProviderResponse(response)


class ProviderRequestTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.audio = Path(self.directory.name) / "sample.m4a"
        self.audio.write_bytes(b"synthetic audio")
        self.data = Path(self.directory.name) / "workflow-data"
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.data_patch = patch.object(library, "DATA", self.data)
        self.data_patch.start()
        self.addCleanup(self.data_patch.stop)

    def run_confirmation(self, output="Use Key\n", returncode=0):
        return patch("providers.subprocess.run", return_value=subprocess.CompletedProcess(
            args=["/usr/bin/osascript"], returncode=returncode, stdout=output, stderr=""
        ))

    def test_transcription_requires_key_for_selected_cloud_provider(self):
        os.environ["TRANSCRIPTION_PROVIDER"] = "groq"
        with self.assertRaisesRegex(providers.ProviderError, "Transcription API Key"):
            providers.transcribe(self.audio)

    def test_unset_providers_use_groq_for_transcription_and_cleanup(self):
        os.environ.update(TRANSCRIPTION_API_KEY="dummy-groq-key", CLEANUP_API_KEY="dummy-groq-key")
        opener = ProviderOpener([
            {"text": "synthetic transcript"},
            {"choices": [{"message": {"content": "Clean transcript."}}]},
        ])
        with self.run_confirmation(), patch("providers.build_opener", return_value=opener):
            transcription = providers.transcribe(self.audio)
            cleanup = providers.polish(transcription["raw_text"])
        self.assertEqual((transcription["provider"], transcription["model"]), ("groq", "whisper-large-v3-turbo"))
        self.assertEqual((cleanup["provider"], cleanup["model"]), ("groq", "openai/gpt-oss-20b"))

    def test_cleanup_requires_separate_key_for_selected_cloud_provider(self):
        os.environ["CLEANUP_PROVIDER"] = "mistral"
        with self.assertRaisesRegex(providers.ProviderError, "Cleanup API Key"):
            providers.polish("synthetic transcript")

    def test_local_providers_need_no_cloud_api_keys(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="local", CLEANUP_PROVIDER="local")
        opener = ProviderOpener([
            {"text": "synthetic transcript"},
            {"choices": [{"message": {"content": "clean transcript"}}]},
        ])
        with patch("providers.build_opener", return_value=opener):
            result = providers.transcribe(self.audio)
            polished = providers.polish(result["raw_text"])

        self.assertEqual(result["raw_text"], "synthetic transcript")
        self.assertEqual(polished["polished_text"], "clean transcript")
        self.assertEqual(len(opener.requests), 2)

    def test_key_is_confirmed_once_and_reused_across_stages_for_same_provider(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="mistral", CLEANUP_PROVIDER="mistral",
                         TRANSCRIPTION_API_KEY="dummy-shared-key", CLEANUP_API_KEY="dummy-shared-key")
        opener = ProviderOpener([
            {"text": "synthetic transcript"},
            {"choices": [{"message": {"content": "clean transcript"}}]},
        ])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            providers.transcribe(self.audio)
            providers.polish("synthetic transcript")

        self.assertEqual(confirm.call_count, 1)
        self.assertIn("Does the key in Transcription API Key belong to mistral?", confirm.call_args.args[0][-1])
        self.assertNotIn("dummy-shared-key", confirm.call_args.args[0][-1])
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(
            [request.full_url for request, _ in opener.requests],
            ["https://api.mistral.ai/v1/audio/transcriptions",
             "https://api.mistral.ai/v1/chat/completions"],
        )
        self.assertEqual([request.get_header("Authorization") for request, _ in opener.requests],
                         ["Bearer dummy-shared-key", "Bearer dummy-shared-key"])
        registry = json.loads((self.data / "provider-keys.json").read_text())
        fingerprint = hashlib.sha256(b"dummy-shared-key").hexdigest()
        self.assertEqual(registry, {fingerprint: "mistral"})
        self.assertNotIn("dummy-shared-key", (self.data / "provider-keys.json").read_text())

    def test_known_key_is_rejected_for_another_provider_before_network_request(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="mistral", TRANSCRIPTION_API_KEY="dummy-provider-key")
        opener = ProviderOpener([{"text": "first"}])
        with self.run_confirmation(), patch("providers.build_opener", return_value=opener):
            providers.transcribe(self.audio)

        os.environ["TRANSCRIPTION_PROVIDER"] = "groq"
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            with self.assertRaisesRegex(providers.ProviderError, "Replace Transcription API Key"):
                providers.transcribe(self.audio)

        self.assertEqual(len(opener.requests), 1)
        confirm.assert_not_called()

    def test_unauthorized_key_can_be_confirmed_for_the_correct_provider(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="mistral", TRANSCRIPTION_API_KEY="dummy-misselected-key")
        unauthorized = HTTPError("https://api.mistral.ai/v1/audio/transcriptions", 401, "Unauthorized", {}, None)
        opener = ProviderOpener([unauthorized, {"text": "transcript"}])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            with self.assertRaises(providers.ProviderError):
                providers.transcribe(self.audio)

            os.environ["TRANSCRIPTION_PROVIDER"] = "groq"
            result = providers.transcribe(self.audio)

        self.assertEqual(result["raw_text"], "transcript")
        self.assertEqual(confirm.call_count, 2)
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(opener.requests[1][0].full_url, "https://api.groq.com/openai/v1/audio/transcriptions")

    def test_elevenlabs_uses_its_endpoint_key_and_scribe_v3_despite_saved_model_override(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="elevenlabs", TRANSCRIPTION_API_KEY="dummy-elevenlabs-key",
                         TRANSCRIPTION_MODEL="custom-groq-model")
        opener = ProviderOpener([{"text": "ElevenLabs transcript"}])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            transcript = providers.transcribe(self.audio)

        request, timeout = opener.requests[0]
        self.assertEqual(transcript["raw_text"], "ElevenLabs transcript")
        self.assertEqual(request.full_url, "https://api.elevenlabs.io/v1/speech-to-text")
        self.assertEqual(request.get_header("Xi-api-key"), "dummy-elevenlabs-key")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertIn(b'name="model_id"\r\n\r\nscribe_v3', request.data)
        self.assertIn(b'name="file"; filename="sample.m4a"', request.data)
        self.assertIn(b"Content-Type: audio/mp4", request.data)
        self.assertEqual(timeout, 60)
        self.assertEqual(confirm.call_count, 1)

    def test_switching_back_from_elevenlabs_restores_groq_model_override(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="elevenlabs", TRANSCRIPTION_API_KEY="dummy-elevenlabs-key",
                         TRANSCRIPTION_MODEL="custom-groq-model")
        opener = ProviderOpener([
            {"text": "ElevenLabs transcript"},
            {"text": "Groq transcript"},
        ])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            elevenlabs = providers.transcribe(self.audio)
            os.environ.update(TRANSCRIPTION_PROVIDER="groq", TRANSCRIPTION_API_KEY="dummy-groq-key")
            groq = providers.transcribe(self.audio)

        self.assertEqual(elevenlabs["model"], "scribe_v3")
        self.assertEqual(groq["model"], "custom-groq-model")
        self.assertEqual(opener.requests[0][0].full_url, "https://api.elevenlabs.io/v1/speech-to-text")
        self.assertEqual(opener.requests[1][0].full_url, "https://api.groq.com/openai/v1/audio/transcriptions")
        self.assertEqual(confirm.call_count, 2)
        self.assertIn(b'name="model"\r\n\r\ncustom-groq-model', opener.requests[1][0].data)

    def test_elevenlabs_transcription_uses_independent_cleanup_provider_and_key(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="elevenlabs", TRANSCRIPTION_API_KEY="dummy-elevenlabs-key",
                         CLEANUP_PROVIDER="mistral", CLEANUP_API_KEY="dummy-cleanup-key")
        opener = ProviderOpener([
            {"text": "raw transcript"},
            {"choices": [{"message": {"content": "cleaned transcript"}}]},
        ])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            transcript = providers.transcribe(self.audio)
            cleaned = providers.polish(transcript["raw_text"])

        self.assertEqual(cleaned["polished_text"], "cleaned transcript")
        self.assertEqual(confirm.call_count, 2)
        self.assertEqual(
            [request.full_url for request, _ in opener.requests],
            ["https://api.elevenlabs.io/v1/speech-to-text", "https://api.mistral.ai/v1/chat/completions"],
        )
        self.assertEqual(opener.requests[0][0].get_header("Xi-api-key"), "dummy-elevenlabs-key")
        self.assertEqual(opener.requests[1][0].get_header("Authorization"), "Bearer dummy-cleanup-key")
        self.assertEqual(json.loads(opener.requests[1][0].data)["messages"][1]["content"], "raw transcript")

    def test_elevenlabs_transcription_failure_keeps_cleanup_on_its_selected_provider(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="elevenlabs", TRANSCRIPTION_API_KEY="dummy-elevenlabs-key",
                         CLEANUP_PROVIDER="mistral", CLEANUP_API_KEY="dummy-cleanup-key")
        unauthorized = HTTPError("https://api.elevenlabs.io/v1/speech-to-text", 401, "Unauthorized", {}, None)
        opener = ProviderOpener([
            unauthorized,
            {"choices": [{"message": {"content": "cleaned transcript"}}]},
        ])
        with self.run_confirmation() as confirm, patch("providers.build_opener", return_value=opener):
            with self.assertRaises(providers.ProviderError):
                providers.transcribe(self.audio)
            cleanup = providers.polish("synthetic transcript")

        self.assertEqual(cleanup["polished_text"], "cleaned transcript")
        self.assertEqual(confirm.call_count, 2)
        self.assertEqual(
            [request.full_url for request, _ in opener.requests],
            ["https://api.elevenlabs.io/v1/speech-to-text", "https://api.mistral.ai/v1/chat/completions"],
        )
        self.assertEqual(opener.requests[0][0].get_header("Xi-api-key"), "dummy-elevenlabs-key")
        self.assertEqual(opener.requests[1][0].get_header("Authorization"), "Bearer dummy-cleanup-key")

    def test_declining_new_key_confirmation_stops_before_network_request(self):
        os.environ.update(TRANSCRIPTION_PROVIDER="groq", TRANSCRIPTION_API_KEY="dummy-unconfirmed-key")
        opener = ProviderOpener([])
        with self.run_confirmation(output="", returncode=1) as confirm, patch(
                "providers.build_opener", return_value=opener):
            with self.assertRaisesRegex(providers.ProviderError, "was not confirmed"):
                providers.transcribe(self.audio)

        self.assertEqual(confirm.call_count, 1)
        self.assertEqual(len(opener.requests), 0)


if __name__ == "__main__":
    unittest.main()
