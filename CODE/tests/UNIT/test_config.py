"""Unit tests for app/config.py: spec defaults and .env overrides."""
import os
import unittest
from unittest import mock

from app.config import _load, missing_required


class TestSettings(unittest.TestCase):
    def test_defaults_match_the_spec(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            s = _load()
        self.assertEqual(s.timezone, "Europe/Berlin")
        self.assertEqual(s.database_path, "coo.db")
        self.assertEqual(s.simplex_ws_url, "ws://127.0.0.1:5225")
        self.assertEqual(s.mistral_model, "mistral-small-latest")
        self.assertEqual(s.voiceai_model, "whisper-large-v3")
        self.assertTrue(s.voiceai_diarize)
        self.assertEqual(s.voiceai_api_key, "")
        self.assertEqual(s.link_to_audio_files, "")
        self.assertEqual(s.infomaniak_token, "")
        self.assertEqual(s.kdrive_poll_hour, 18)
        self.assertEqual(s.trello_board_sandbox_id, "")

    def test_env_overrides(self):
        env = {"TIMEZONE": "Europe/Rome", "DATABASE_PATH": "/tmp/x.db",
               "TRELLO_KEY": "k",
               "TRELLO_TOKEN": "t", "TRELLO_BOARD_ID": "b123",
               "TRELLO_BOARD_SANDBOX_ID": "sb1",
               "TRELLO_DEFAULT_LIST_ID": "L1", "MISTRAL_API_KEY": "mk",
               "MISTRAL_MODEL": "mistral-large-latest",
               "VOICEAI": "gwdg-key", "VOICEAI_MODEL": "whisper-large-v2",
               "VOICEAI_DIARIZE": "false", "VOICEAI_PROMPT": "ctx",
               "LINKtoAUDIOFILES": "https://ksuite.infomaniak.com/x",
               "INFOMANIAK_TOKEN": "tok", "KDRIVE_POLL_HOUR": "9",
               "SIMPLEX_WS_URL": "ws://10.0.0.1:9999"}
        with mock.patch.dict(os.environ, env, clear=True):
            s = _load()
        self.assertEqual(s.timezone, "Europe/Rome")
        self.assertEqual(s.database_path, "/tmp/x.db")
        self.assertEqual(s.trello_key, "k")
        self.assertEqual(s.trello_token, "t")
        self.assertEqual(s.trello_board_id, "b123")
        self.assertEqual(s.trello_board_sandbox_id, "sb1")
        self.assertEqual(s.trello_default_list_id, "L1")
        self.assertEqual(s.mistral_api_key, "mk")
        self.assertEqual(s.mistral_model, "mistral-large-latest")
        self.assertEqual(s.voiceai_api_key, "gwdg-key")
        self.assertEqual(s.voiceai_model, "whisper-large-v2")
        self.assertFalse(s.voiceai_diarize)
        self.assertEqual(s.voiceai_prompt, "ctx")
        self.assertEqual(s.link_to_audio_files, "https://ksuite.infomaniak.com/x")
        self.assertEqual(s.infomaniak_token, "tok")
        self.assertEqual(s.kdrive_poll_hour, 9)
        self.assertEqual(s.simplex_ws_url, "ws://10.0.0.1:9999")


class TestMissingRequired(unittest.TestCase):
    def test_all_four_missing_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(missing_required(_load()),
                             ["TRELLO_KEY", "TRELLO_TOKEN", "TRELLO_BOARD_ID",
                              "MISTRAL_API_KEY"])

    def test_none_missing_when_set(self):
        env = {"TRELLO_KEY": "k", "TRELLO_TOKEN": "t", "TRELLO_BOARD_ID": "b",
               "MISTRAL_API_KEY": "m"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(missing_required(_load()), [])

    def test_partial_config_reports_only_the_missing_ones(self):
        env = {"TRELLO_KEY": "k", "MISTRAL_API_KEY": "m"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(missing_required(_load()),
                             ["TRELLO_TOKEN", "TRELLO_BOARD_ID"])


if __name__ == "__main__":
    unittest.main()
