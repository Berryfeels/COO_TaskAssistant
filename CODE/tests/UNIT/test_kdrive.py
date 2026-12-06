"""Unit tests for app/kdrive.py and app/kdrive_watcher.py. No network:
urllib.request.urlopen is stubbed; the kDrive JSON and the STT/pipeline
hooks are fakes."""
import asyncio
import json
import unittest
from unittest import mock

from app.kdrive import KDriveClient, TRANSCRIBED_PREFIX, is_audio_name, parse_drive_link
from app.kdrive_watcher import KDriveWatcher

LINK = "https://ksuite.infomaniak.com/1692329/kdrive/app/drive/2516846/files/2312168"


class _Resp:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestLinkParsing(unittest.TestCase):
    def test_parse_drive_link(self):
        self.assertEqual(parse_drive_link(LINK), (2516846, 2312168))

    def test_parse_rejects_non_kdrive_url(self):
        with self.assertRaises(ValueError):
            parse_drive_link("https://example.com/foo")

    def test_audio_extensions(self):
        self.assertTrue(is_audio_name("meeting.ogg"))
        self.assertTrue(is_audio_name("rec.WAV"))
        self.assertFalse(is_audio_name("notes.txt"))
        self.assertFalse(is_audio_name("archive.zip"))


class TestListFolder(unittest.TestCase):
    def test_pagination_and_file_filter(self):
        pages = [
            {"result": "success", "has_more": True, "cursor": "c2",
             "data": [{"id": 1, "name": "a.wav", "type": "file"},
                      {"id": 2, "name": "sub", "type": "directory"}]},
            {"result": "success", "has_more": False, "cursor": None,
             "data": [{"id": 3, "name": "b.mp3", "type": "file"},
                      {"id": 4, "name": "c.txt", "type": "file"},
                      {"id": 5, "name": TRANSCRIBED_PREFIX + "old.wav",
                       "type": "file"}]},
        ]
        seen_urls = []

        def fake_urlopen(req, *a, **kw):
            seen_urls.append(req.full_url)
            return _Resp(json.dumps(pages[len(seen_urls) - 1]).encode())

        kd = KDriveClient(token="t", link=LINK)
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            audio = kd.list_audio_files()
        # directories, non-audio and already-TRANSCRIBED_ files are excluded
        self.assertEqual([f["name"] for f in audio], ["a.wav", "b.mp3"])
        self.assertIn("/3/drive/2516846/files/2312168/files", seen_urls[0])
        self.assertIn("cursor=c2", seen_urls[1])

    def test_mark_transcribed_posts_rename(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data)
            captured["auth"] = req.get_header("Authorization")
            return _Resp(json.dumps({"result": "success"}).encode())

        kd = KDriveClient(token="t", link=LINK)
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            kd.mark_transcribed(11, "meeting.ogg")
        self.assertEqual(captured["url"],
                         "https://api.infomaniak.com/2/drive/2516846/files/11/rename")
        self.assertEqual(captured["body"], {"name": "TRANSCRIBED_meeting.ogg"})
        self.assertEqual(captured["auth"], "Bearer t")

    def test_bearer_token_header(self):
        captured = {}

        def fake_urlopen(req, *a, **kw):
            captured["auth"] = req.get_header("Authorization")
            return _Resp(json.dumps(
                {"result": "success", "has_more": False,
                 "data": []}).encode())

        kd = KDriveClient(token="secret-token", link=LINK)
        with mock.patch("urllib.request.urlopen", fake_urlopen):
            kd.list_folder()
        self.assertEqual(captured["auth"], "Bearer secret-token")

    def test_missing_token_raises_before_request(self):
        kd = KDriveClient(token="", link=LINK)
        with mock.patch("urllib.request.urlopen",
                        lambda *a, **kw: self.fail("must not call the API")):
            with self.assertRaises(RuntimeError):
                kd.list_folder()


class _FakeSTT:
    def __init__(self):
        self.calls = []

    def transcribe_bytes(self, data, filename, diarize=None):
        self.calls.append((filename, diarize, data))
        return f"transcript of {filename}"


class _FakePipeline:
    def __init__(self):
        self.received = []

    async def handle_incoming(self, user_id, message_id, text):
        self.received.append((user_id, message_id, text))


class _FakeKDrive:
    def __init__(self, files, downloads):
        self.drive_id = 2516846
        self._files = files
        self._downloads = downloads
        self.renamed = []

    def list_audio_files(self):
        return self._files

    def download(self, fid):
        return self._downloads[fid]

    def mark_transcribed(self, fid, name):
        self.renamed.append((fid, name))


class TestWatcherPoll(unittest.TestCase):
    def _watcher(self, files, downloads):
        kd = _FakeKDrive(files, downloads)
        stt = _FakeSTT()
        pipe = _FakePipeline()
        return KDriveWatcher(kd, stt, pipe), kd, stt, pipe

    def test_new_audio_is_transcribed_with_diarization_then_renamed(self):
        files = [{"id": 11, "name": "meeting.ogg", "type": "file"}]
        w, kd, stt, pipe = self._watcher(files, {11: b"OGG"})
        n = asyncio.run(w.poll())
        self.assertEqual(n, 1)
        self.assertEqual(stt.calls, [("meeting.ogg", True, b"OGG")])
        self.assertEqual(pipe.received,
                         [("kdrive", "kdrive:11", "transcript of meeting.ogg")])
        self.assertEqual(kd.renamed, [(11, "meeting.ogg")])

    def test_empty_transcript_still_renames_but_skips_pipeline(self):
        files = [{"id": 12, "name": "silence.wav", "type": "file"}]
        w, kd, stt, pipe = self._watcher(files, {12: b"WAV"})
        stt.transcribe_bytes = lambda *a, **kw: ""
        n = asyncio.run(w.poll())
        self.assertEqual(n, 0)
        self.assertEqual(pipe.received, [])
        self.assertEqual(kd.renamed, [(12, "silence.wav")])


if __name__ == "__main__":
    unittest.main()
