"""Settings from environment with spec defaults."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    timezone: str = "Europe/Berlin"
    database_path: str = "coo.db"

    trello_key: str = ""
    trello_token: str = ""
    trello_board_id: str = ""
    trello_board_sandbox_id: str = ""     # sandbox board for scripts/*_test.py (the bot uses trello_board_id)
    trello_default_list_id: str = ""       # where creates land when no column is named
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"
    # VoiceAI (GWDG Academic Cloud / SAIA) speech-to-text
    voiceai_api_key: str = ""
    voiceai_model: str = "whisper-large-v3"
    voiceai_diarize: bool = True    # fallback for transcribe_bytes; transcribe_file infers it from the source (remote=kDrive -> true, local=SimpleX -> false)
    voiceai_prompt: str = ""        # empty -> module default (see voiceai_stt)
    voiceai_tmpdir: str = ""        # empty -> OS temp dir (universal default)
    voiceai_delete_after: bool = True  # delete a local voice file after successful transcription
    link_to_audio_files: str = ""   # kDrive folder URL (drive/<id>/files/<id>)
    infomaniak_token: str = ""      # Infomaniak API token (drive scope)
    kdrive_poll_hour: int = 18      # daily kDrive audio scan, local timezone
    kdrive_trigger_users: str = "Stefano Di Puma,Robert"  # allowed to trigger a kDrive scan by chat command
    simplex_ws_url: str = "ws://127.0.0.1:5225"


def missing_required(s: Settings) -> list[str]:
    """Names of required settings that are empty. Checked at startup: without
    them every Trello/Mistral call fails deep in the pipeline with a cryptic
    HTTP error (e.g. an empty TRELLO_BOARD_ID makes Trello answer 400
    "invalid id" on /boards//members)."""
    values = {"TRELLO_KEY": s.trello_key, "TRELLO_TOKEN": s.trello_token,
              "TRELLO_BOARD_ID": s.trello_board_id,
              "MISTRAL_API_KEY": s.mistral_api_key}
    return [name for name, value in values.items() if not value]


def _load() -> Settings:
    return Settings(
        timezone=_env("TIMEZONE", "Europe/Berlin"),
        database_path=_env("DATABASE_PATH", "coo.db"),
        trello_key=_env("TRELLO_KEY", ""),
        trello_token=_env("TRELLO_TOKEN", ""),
        trello_board_id=_env("TRELLO_BOARD_ID", ""),
        trello_board_sandbox_id=_env("TRELLO_BOARD_SANDBOX_ID", ""),
        trello_default_list_id=_env("TRELLO_DEFAULT_LIST_ID", ""),
        mistral_api_key=_env("MISTRAL_API_KEY", ""),
        mistral_model=_env("MISTRAL_MODEL", "mistral-small-latest"),
        voiceai_api_key=_env("VOICEAI", ""),
        voiceai_model=_env("VOICEAI_MODEL", "whisper-large-v3"),
        voiceai_diarize=_env("VOICEAI_DIARIZE", "true").lower() in ("1", "true", "yes"),
        voiceai_prompt=_env("VOICEAI_PROMPT", ""),
        voiceai_tmpdir=_env("VOICEAI_TMPDIR", ""),
        voiceai_delete_after=_env("VOICEAI_DELETE_AFTER", "true").lower() in ("1", "true", "yes"),
        link_to_audio_files=_env("LINKtoAUDIOFILES", ""),
        infomaniak_token=_env("INFOMANIAK_TOKEN", ""),
        kdrive_poll_hour=int(_env("KDRIVE_POLL_HOUR", "18")),
        kdrive_trigger_users=_env("KDRIVE_TRIGGER_USERS", "Stefano Di Puma,Robert"),
        simplex_ws_url=_env("SIMPLEX_WS_URL", "ws://127.0.0.1:5225"),
    )


settings = _load()
