"""VoiceAI speech-to-text (GWDG Academic Cloud / SAIA) via REST, stdlib only.

Endpoint: POST https://saia.gwdg.de/v1/audio/transcriptions
multipart/form-data: model (whisper-large-v2|whisper-large-v3), file (the
audio), response_format=text, diarize=true|false, optional prompt.
-> {"text": "..."}.

Format filter: VoiceAI only accepts wav, mp4, mp3 and flac uploads, so
`transcribe_file` normalizes its input before calling the API - an http(s)
URL (e.g. a kDrive file link, see LINKtoAUDIOFILES) is downloaded to a temp
file first (the endpoint takes a local file in the multipart body, it cannot
fetch remote URLs itself), and any other format (e.g. the .ogg voice
messages SimpleX produces) is converted to 16 kHz mono WAV with ffmpeg.

Used as the `transcriber` hook of SimpleXGateway; the gateway then just gets
a different callable.
"""
from __future__ import annotations

import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import urllib.request
import uuid

from ..config import settings

API_URL = "https://saia.gwdg.de/v1/audio/transcriptions"

# Formats the VoiceAI endpoint accepts for the `file` field (dev docs curl).
SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".mp4", ".flac"}

DEFAULT_MODEL = "whisper-large-v3"

DEFAULT_PROMPT = (
    "You are a transcriber of precision. You do not invent. If a segment "
    "(a word or a sentence) of the audio file is difficult to understand "
    "(over 85% of probability of success) you write \"Segment unclear; "
    "Words count: <n>\" where n is the amount of words that are not clear "
    "enough to have been transcribed."
)

# Magic bytes for the supported formats, used when the file has no
# (recognizable) extension, e.g. after a URL download.
_MAGIC = (
    (b"RIFF", ".wav"),      # RIFF....WAVE
    (b"fLaC", ".flac"),
    (b"ID3", ".mp3"),
)


def _sniff_extension(data: bytes, fallback: str) -> str:
    ext = os.path.splitext(fallback)[1].lower()
    if ext in SUPPORTED_EXTENSIONS or ext == ".ogg":
        return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    for magic, ext in _MAGIC:
        if data[:len(magic)] == magic:
            return ext
    if data[:3] == b"\xff\xfb" or data[:2] == b"\xff\xf3":    # mp3 frame sync
        return ".mp3"
    if data[4:8] == b"ftyp":
        return ".mp4"
    if data[:4] == b"OggS":
        return ".ogg"
    return ext or ".bin"


def _convert_to_wav(path: str, tmpdir: str | None = None) -> str:
    """Re-encode an unsupported audio file to 16 kHz mono WAV via ffmpeg.
    Returns the new temp path (caller owns cleanup)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            f"Cannot send {os.path.basename(path)!r} to VoiceAI: format not "
            f"in {sorted(SUPPORTED_EXTENSIONS)} and ffmpeg is not installed "
            "to convert it")
    fd, out = tempfile.mkstemp(suffix=".wav", prefix="voiceai_", dir=tmpdir)
    os.close(fd)
    proc = subprocess.run(
        [ffmpeg, "-y", "-i", path, "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", out],
        capture_output=True, timeout=600)
    if proc.returncode != 0 or not os.path.getsize(out):
        os.unlink(out)
        raise RuntimeError(
            f"ffmpeg could not convert {os.path.basename(path)!r} to WAV: "
            f"{proc.stderr.decode(errors='replace')[-300:]}")
    return out


class VoiceAISTT:
    def __init__(self, api_key: str | None = None, model: str | None = None,
                 diarize: bool | None = None, prompt: str | None = None,
                 tmpdir: str | None = None, delete_after: bool | None = None):
        self.api_key = api_key if api_key is not None else settings.voiceai_api_key
        self.model = model or settings.voiceai_model or DEFAULT_MODEL
        self.diarize = settings.voiceai_diarize if diarize is None else diarize
        self.prompt = (prompt if prompt is not None else settings.voiceai_prompt
                       ) or DEFAULT_PROMPT
        # Delete a local input file after transcription, SUCCESS OR FAILURE
        # (privacy: voice messages must never accumulate on the host/server).
        # Scope: only local files passed to transcribe_file (SimpleX voice
        # messages). kDrive meeting recordings go through transcribe_bytes
        # (in-memory bytes) and are never touched on disk. Remote URLs are
        # never touched either (their download is a temp file, always removed).
        self.delete_after = (settings.voiceai_delete_after if delete_after is None
                             else delete_after)
        # Scratch space for downloads/conversions: the OS temp dir by default
        # ($TMPDIR, /tmp, %TEMP% - present and writable on every machine,
        # local or CI/server); VOICEAI_TMPDIR overrides it where /tmp is a
        # small tmpfs and audio files would not fit.
        self.tmpdir = tmpdir or settings.voiceai_tmpdir or None

    # -- public API ---------------------------------------------------------
    def transcribe_file(self, path: str, diarize: bool | None = None) -> str:
        """Transcribe a local audio file or a remote http(s) URL (e.g. a
        kDrive link from LINKtoAUDIOFILES). Remote files are downloaded to a
        temp file because the API only accepts local multipart uploads.

        Speaker diarization follows the source unless explicitly overridden:
        remote (Infomaniak/kDrive) recordings are meetings -> diarize=true;
        local files (SimpleX voice messages) are single-speaker -> false."""
        remote = path.startswith(("http://", "https://"))
        if diarize is None:
            diarize = remote
        local_input = None if remote else path
        tmp_files: list[str] = []
        if remote:
            path = self._download(path, tmpdir=self.tmpdir)
            tmp_files.append(path)
        try:
            converted = self._ensure_supported(path)
            if converted != path:
                tmp_files.append(converted)
                path = converted
            with open(path, "rb") as fh:
                data = fh.read()
            text = self.transcribe_bytes(data, os.path.basename(path),
                                         diarize=diarize)
        finally:
            for p in tmp_files:            # only files we created, never the input
                try:
                    os.unlink(p)
                except OSError:
                    pass
            if self.delete_after and local_input:
                # voice message consumed (also on failure): no accumulation
                try:
                    os.unlink(local_input)
                except OSError:
                    pass
        return text

    def transcribe_bytes(self, data: bytes, filename: str = "audio.wav",
                         diarize: bool | None = None) -> str:
        if not self.api_key:
            raise RuntimeError("VOICEAI API key is not set - cannot transcribe")
        if diarize is None:
            diarize = self.diarize
        boundary = "----voiceaiSTT" + uuid.uuid4().hex
        ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        fields = (("model", self.model),
                  ("response_format", "json"),
                  ("diarize", "true" if diarize else "false"),
                  ("prompt", self.prompt))
        body = bytearray()
        for key, value in fields:
            body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                     f'name="{key}"\r\n\r\n{value}\r\n').encode()
        body += (f"--{boundary}\r\nContent-Disposition: form-data; "
                 f'name="file"; filename="{filename}"\r\n'
                 f"Content-Type: {ctype}\r\n\r\n").encode()
        body += data
        body += f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(API_URL, data=bytes(body), method="POST")
        req.add_header("Authorization", f"Bearer {self.api_key}")
        req.add_header("Content-Type",
                        f"multipart/form-data; boundary={boundary}")
        # 600s: long recordings can take minutes server-side
        with urllib.request.urlopen(req, timeout=600) as resp:
            payload = json.loads(resp.read())
        return (payload.get("text") or "").strip()

    # -- helpers ------------------------------------------------------------
    def _ensure_supported(self, path: str) -> str:
        """Format filter: pass through wav/mp3/mp4/flac, convert everything
        else to WAV. Returns the path to upload (may be a temp copy)."""
        with open(path, "rb") as fh:
            head = fh.read(16)
        ext = _sniff_extension(head, path)
        if ext in SUPPORTED_EXTENSIONS:
            return path
        return _convert_to_wav(path, tmpdir=self.tmpdir)

    @staticmethod
    def _download(url: str, tmpdir: str | None = None) -> str:
        """Fetch a remote audio file (kDrive share link, direct download URL)
        into a temp file and return its path."""
        suffix = os.path.splitext(url.split("?")[0])[1].lower() or ".bin"
        fd, tmp = tempfile.mkstemp(suffix=suffix, prefix="voiceai_dl_",
                                   dir=tmpdir)
        try:
            with urllib.request.urlopen(url, timeout=300) as resp, \
                    os.fdopen(fd, "wb") as fh:
                shutil.copyfileobj(resp, fh)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return tmp
