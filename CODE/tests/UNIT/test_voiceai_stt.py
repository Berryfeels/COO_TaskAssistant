"""Unit tests for app/audio/voiceai_stt.py: the VoiceAI (GWDG SAIA) speech-
to-text client backing the SimpleX gateway's transcriber hook. No network:
urllib.request.urlopen is stubbed; the multipart body is asserted."""
import json
import os
import tempfile
import unittest
from unittest import mock

from app.audio.voiceai_stt import (API_URL, DEFAULT_PROMPT,
                                   SUPPORTED_EXTENSIONS, VoiceAISTT)


class _Resp:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _wav_bytes() -> bytes:
    return b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 32


class TestTranscribeRequest(unittest.TestCase):
    def test_multipart_request_shape_and_text_response(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["req"] = req
            captured["body"] = req.data
            return _Resp({"text": " ciao, aggiungi una card  "})

        stt = VoiceAISTT(api_key="k", model="whisper-large-v3")
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            text = stt.transcribe_bytes(_wav_bytes(), "voice.wav")
        self.assertEqual(text, "ciao, aggiungi una card")     # stripped
        req = captured["req"]
        self.assertEqual(req.full_url, API_URL)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer k")
        ctype = req.get_header("Content-type")
        self.assertIn("multipart/form-data", ctype)
        boundary = ctype.split("boundary=")[1]
        body = captured["body"]
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3', body)
        self.assertIn(b'name="response_format"\r\n\r\njson', body)
        self.assertIn(b'name="diarize"\r\n\r\ntrue', body)
        self.assertIn(b'name="prompt"\r\n\r\n' + DEFAULT_PROMPT.encode(), body)
        self.assertIn(b'name="file"; filename="voice.wav"', body)
        self.assertRegex(body, rb"Content-Type: audio/\S*wav")   # audio/wav or audio/x-wav
        self.assertIn(_wav_bytes(), body)
        self.assertTrue(body.rstrip().endswith(f"--{boundary}--".encode()))

    def test_diarize_false_and_custom_prompt_are_sent(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["body"] = req.data
            return _Resp({"text": "ok"})

        stt = VoiceAISTT(api_key="k", model="whisper-large-v2",
                         diarize=False, prompt="custom context")
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            stt.transcribe_bytes(b"x", "a.mp3")
        self.assertIn(b'name="diarize"\r\n\r\nfalse', captured["body"])
        self.assertIn(b'name="prompt"\r\n\r\ncustom context', captured["body"])
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v2', captured["body"])

    def test_missing_api_key_raises_before_any_request(self):
        stt = VoiceAISTT(api_key="", model="m")
        with mock.patch("urllib.request.urlopen",
                        lambda *a, **kw: self.fail("must not call the API")):
            with self.assertRaises(RuntimeError):
                stt.transcribe_bytes(b"x")


class TestFormatFilter(unittest.TestCase):
    def _tmp(self, suffix: str, content: bytes) -> str:
        fh = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        fh.write(content)
        fh.close()
        self.addCleanup(lambda: os.path.exists(fh.name) and os.unlink(fh.name))
        return fh.name

    def test_supported_formats_pass_through_without_ffmpeg(self):
        path = self._tmp(".wav", _wav_bytes())
        stt = VoiceAISTT(api_key="k")
        with mock.patch("app.audio.voiceai_stt._convert_to_wav",
                        lambda *a, **kw: self.fail("must not convert a supported file")):
            self.assertEqual(stt._ensure_supported(path), path)

    def test_ogg_is_converted_via_ffmpeg(self):
        path = self._tmp(".ogg", b"OggS" + b"\x00" * 32)
        stt = VoiceAISTT(api_key="k")
        with mock.patch("app.audio.voiceai_stt._convert_to_wav",
                        return_value="/tmp/converted.wav") as conv:
            self.assertEqual(stt._ensure_supported(path), "/tmp/converted.wav")
        conv.assert_called_once_with(path, tmpdir=None)

    def test_custom_tmpdir_is_used_for_conversion(self):
        path = self._tmp(".ogg", b"OggS" + b"\x00" * 32)
        stt = VoiceAISTT(api_key="k", tmpdir="/var/bigdisk")
        with mock.patch("app.audio.voiceai_stt._convert_to_wav",
                        return_value="/var/bigdisk/converted.wav") as conv:
            self.assertEqual(stt._ensure_supported(path),
                             "/var/bigdisk/converted.wav")
        conv.assert_called_once_with(path, tmpdir="/var/bigdisk")

    def test_transcribe_file_keeps_caller_file_and_sends_converted_bytes(self):
        path = self._tmp(".ogg", b"OggS" + b"\x00" * 32)
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["body"] = req.data
            return _Resp({"text": "converted ok"})

        stt = VoiceAISTT(api_key="k", delete_after=False)
        with mock.patch("app.audio.voiceai_stt._convert_to_wav",
                        return_value=self._tmp(".wav", _wav_bytes())) as conv, \
                mock.patch("urllib.request.urlopen", fake_urlopen):
            text = stt.transcribe_file(path)
        self.assertEqual(text, "converted ok")
        self.assertIn(b'name="file"; filename="', captured["body"])
        # local file (SimpleX voice message) -> no diarization
        self.assertIn(b'name="diarize"\r\n\r\nfalse', captured["body"])
        conv.assert_called_once_with(path, tmpdir=None)
        self.assertTrue(os.path.exists(path))   # kept: delete_after=False

    def test_transcribe_file_deletes_local_file_after_success_by_default(self):
        path = self._tmp(".wav", _wav_bytes())
        stt = VoiceAISTT(api_key="k")            # delete_after defaults to True
        with mock.patch("urllib.request.urlopen",
                        lambda req, *a, **kw: _Resp({"text": "ok"})):
            text = stt.transcribe_file(path)
        self.assertEqual(text, "ok")
        self.assertFalse(os.path.exists(path))   # voice file consumed

    def test_transcribe_file_deletes_local_file_even_on_failure(self):
        path = self._tmp(".wav", _wav_bytes())
        stt = VoiceAISTT(api_key="k")

        def boom(req, *a, **kw):
            raise RuntimeError("API down")

        with mock.patch("urllib.request.urlopen", boom):
            with self.assertRaises(RuntimeError):
                stt.transcribe_file(path)
        self.assertFalse(os.path.exists(path))   # deleted also on failure

    def test_transcribe_file_delete_after_false_keeps_file_on_failure(self):
        path = self._tmp(".wav", _wav_bytes())
        stt = VoiceAISTT(api_key="k", delete_after=False)

        def boom(req, *a, **kw):
            raise RuntimeError("API down")

        with mock.patch("urllib.request.urlopen", boom):
            with self.assertRaises(RuntimeError):
                stt.transcribe_file(path)
        self.assertTrue(os.path.exists(path))
        os.unlink(path)

    def test_transcribe_file_downloads_remote_url_first(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            url = req.full_url if hasattr(req, "full_url") else req
            if str(url).endswith("voice.wav"):      # the download, not the API
                return _RespRaw(_wav_bytes())
            captured["body"] = req.data
            return _Resp({"text": "from kdrive"})

        stt = VoiceAISTT(api_key="k")
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            text = stt.transcribe_file("https://ksuite.infomaniak.com/x/voice.wav")
        self.assertEqual(text, "from kdrive")
        self.assertIn(_wav_bytes(), captured["body"])
        # remote URL (Infomaniak/kDrive recording) -> diarization on
        self.assertIn(b'name="diarize"\r\n\r\ntrue', captured["body"])

    def test_diarize_can_be_overridden_per_call(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["body"] = req.data
            return _Resp({"text": "ok"})

        stt = VoiceAISTT(api_key="k", delete_after=False)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fh:
            fh.write(_wav_bytes())
            path = fh.name
        try:
            with mock.patch("urllib.request.urlopen", fake_urlopen):
                stt.transcribe_file(path, diarize=True)     # force on for local
            self.assertIn(b'name="diarize"\r\n\r\ntrue', captured["body"])
        finally:
            os.unlink(path)


class _RespRaw:
    """Stream-like fake for the download path (shutil.copyfileobj loops
    until read() returns b'')."""

    def __init__(self, body: bytes):
        self._body = body
        self._sent = False

    def read(self, *a):
        if self._sent:
            return b""
        self._sent = True
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestSniffing(unittest.TestCase):
    def test_supported_extensions_constant(self):
        self.assertEqual(SUPPORTED_EXTENSIONS, {".wav", ".mp3", ".mp4", ".flac"})


if __name__ == "__main__":
    unittest.main()
