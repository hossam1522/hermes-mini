"""Dictation delegates to Hermes' built-in ``/api/audio/transcribe`` route.

Nothing here talks to a speech service. The plugin must never import Hermes' private
``tools.transcription_tools`` module or read provider URLs/credentials of its own; the browser
posts recordings directly to Hermes' own authenticated ``/api/audio/transcribe`` endpoint and maps
HTTP/provider errors to friendly messages. The config probe is checked to be passive.
"""

from __future__ import annotations

import unittest
from unittest import mock

from tests.support import DASHBOARD, DisposableHome, load_module

try:
    import fastapi  # noqa: F401

    HAVE_FASTAPI = True
except Exception:  # noqa: BLE001
    HAVE_FASTAPI = False


class DictationSourceTest(unittest.TestCase):
    """Static guarantees that hold even without FastAPI installed."""

    def setUp(self):
        self.source = (DASHBOARD / "plugin_api.py").read_text(encoding="utf-8")
        self.app = (DASHBOARD / "app.js").read_text(encoding="utf-8")

    def test_no_hard_coded_provider_url_or_key_lookup(self):
        for needle in ("api.groq.com", "GROQ_API_KEY", "GROQ_TRANSCRIPTIONS_URL", "whisper-large-v3",
                       "api.openai.com", "XAI_API_KEY", "MISTRAL_API_KEY"):
            self.assertNotIn(needle, self.source, f"dictation still references {needle}")
        # It also must not read a secrets file itself: Hermes' resolver owns credentials.
        self.assertNotIn('".env"', self.source)
        self.assertNotIn("ENV_FILE_PATH", self.source)

    def test_plugin_has_no_private_transcription_imports_or_dictate_route(self):
        self.assertNotIn("transcription_tools", self.source)
        self.assertNotIn('@router.post("/dictate")', self.source)

    def test_frontend_delegates_dictation_to_hermes_audio_transcribe(self):
        helper = self.app.split("async function transcribeAudioBlob(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn('api("/api/audio/transcribe"', helper)
        self.assertIn("data_url: dataUrl", helper)
        self.assertIn("mime_type: mimeType", helper)
        self.assertIn("res.transcript", helper)
        self.assertNotIn("/api/plugins/hermes-mini/dictate", self.app)
        composer = self.app.split("async function startDictation(", 1)[1].split("\n}\n", 1)[0]
        card = self.app.split("async function finishCardDictation(", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("transcribeAudioBlob(blob)", composer)
        self.assertIn("transcribeAudioBlob(blob)", card)

    def test_frontend_maps_provider_errors_to_friendly_codes(self):
        mapper = self.app.split("function mapDictationError(", 1)[1].split("\n}\n", 1)[0]
        for code in ("too_large", "no_provider", "rate_limit", "auth", "timeout"):
            self.assertIn(f'"{code}"', mapper)


@unittest.skipUnless(HAVE_FASTAPI, "FastAPI is not installed in this environment")
class DictationConfigProbeTest(DisposableHome):
    def setUp(self):
        super().setUp()
        self.api = load_module("hermes_dashboard_plugin_hermes-mini", DASHBOARD / "plugin_api.py")

    def test_unavailable_reason_reads_stt_config_passively(self):
        with mock.patch.object(self.api.core, "vanilla_config", return_value={"stt": {"enabled": False}}):
            self.assertIsNotNone(self.api._dictation_unavailable_reason())
        with mock.patch.object(self.api.core, "vanilla_config", return_value={"stt": {"provider": "none"}}):
            self.assertIsNotNone(self.api._dictation_unavailable_reason())
        with mock.patch.object(self.api.core, "vanilla_config", return_value={"stt": {"enabled": True, "provider": "local"}}):
            self.assertIsNone(self.api._dictation_unavailable_reason())
        with mock.patch.object(self.api.core, "vanilla_config", return_value={}):
            self.assertIsNone(self.api._dictation_unavailable_reason())


if __name__ == "__main__":
    unittest.main()
