"""Infomaniak kDrive client (stdlib only), per DOCS/infomaniak_api_*.json.

Base: https://api.infomaniak.com, auth: Authorization: Bearer <INFOMANIAK_TOKEN>.
- List a folder:  GET /3/drive/{drive_id}/files/{folder_id}/files
                  ?limit=1000&order_by=added_at[&cursor=...]
                  -> {"result": "success", "data": [{id, name, type, ...}],
                      "has_more": bool, "cursor": str|null}
- Download:       GET /2/drive/{drive_id}/files/{file_id}/download
                  -> application/octet-stream

The folder link in LINKtoAUDIOFILES has the form
https://ksuite.infomaniak.com/<x>/kdrive/app/drive/<drive_id>/files/<folder_id>.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

from .config import settings

API_BASE = "https://api.infomaniak.com"

# Extensions treated as audio for the transcription pipeline (VoiceAI itself
# accepts wav/mp3/mp4/flac; anything else is converted by the STT filter).
AUDIO_EXTENSIONS = {".wav", ".mp3", ".mp4", ".m4a", ".flac", ".ogg", ".oga",
                    ".opus", ".webm", ".aac", ".aiff", ".wma"}

# Files already transcribed are renamed with this prefix (no DB, no moving:
# the folder itself shows worked vs unworked files).
TRANSCRIBED_PREFIX = "TRANSCRIBED_"

_LINK_RE = re.compile(r"/drive/(\d+)/files/(\d+)")


def parse_drive_link(link: str) -> tuple[int, int]:
    """Extract (drive_id, folder_id) from a ksuite kDrive URL."""
    m = _LINK_RE.search(link or "")
    if not m:
        raise ValueError(f"not a kDrive folder link: {link!r}")
    return int(m.group(1)), int(m.group(2))


def is_audio_name(name: str) -> bool:
    return os.path.splitext(name)[1].lower() in AUDIO_EXTENSIONS


class KDriveClient:
    def __init__(self, token: str | None = None, link: str | None = None):
        self.token = token if token is not None else settings.infomaniak_token
        link = link if link is not None else settings.link_to_audio_files
        self.drive_id, self.folder_id = parse_drive_link(link)

    def _get_json(self, path: str, params: dict | None = None) -> dict:
        if not self.token:
            raise RuntimeError("INFOMANIAK_TOKEN is not set - cannot read kDrive")
        url = API_BASE + path
        if params:
            from urllib.parse import urlencode
            url += "?" + urlencode(params)
        req = urllib.request.Request(url, method="GET")
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read())
        if payload.get("result") != "success":
            raise RuntimeError(f"kDrive API error on {path}: {payload}")
        return payload

    def list_folder(self) -> list[dict]:
        """All children of the configured folder (paginated), files only."""
        out: list[dict] = []
        cursor = None
        while True:
            params: dict = {"limit": 1000, "order_by": "added_at"}
            if cursor:
                params["cursor"] = cursor
            payload = self._get_json(
                f"/3/drive/{self.drive_id}/files/{self.folder_id}/files", params)
            out.extend(item for item in payload.get("data", [])
                       if item.get("type") == "file")
            if not payload.get("has_more"):
                return out
            cursor = payload.get("cursor")

    def _post_json(self, path: str, body: dict) -> dict:
        if not self.token:
            raise RuntimeError("INFOMANIAK_TOKEN is not set - cannot write kDrive")
        req = urllib.request.Request(
            API_BASE + path, data=json.dumps(body).encode(), method="POST")
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = json.loads(resp.read())
        if payload.get("result") != "success":
            raise RuntimeError(f"kDrive API error on {path}: {payload}")
        return payload

    def list_audio_files(self) -> list[dict]:
        """Unworked audio files only: names already carrying the
        TRANSCRIBED_ prefix are skipped."""
        return [f for f in self.list_folder()
                if is_audio_name(f.get("name", ""))
                and not f.get("name", "").startswith(TRANSCRIBED_PREFIX)]

    def mark_transcribed(self, file_id: int, name: str) -> None:
        """Rename the file to TRANSCRIBED_<name> (POST .../rename)."""
        self._post_json(f"/2/drive/{self.drive_id}/files/{file_id}/rename",
                        {"name": TRANSCRIBED_PREFIX + name})

    def download(self, file_id: int) -> bytes:
        if not self.token:
            raise RuntimeError("INFOMANIAK_TOKEN is not set - cannot download")
        req = urllib.request.Request(
            f"{API_BASE}/2/drive/{self.drive_id}/files/{file_id}/download",
            method="GET")
        req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=600) as resp:
            return resp.read()
