# COO Task Management Tool — Technical Blueprint V1.3 (STT engine: VoiceAI / GWDG Academic Cloud SAIA)

Delta blueprint, derived from `TechBlueprint_V1.2.md`. Everything in V1.2
stands **except** the STT engine passages listed below, which are superseded.

## Changes in V1.3 — speech-to-text switched from Mistral Voxtral to VoiceAI

- **STT engine: VoiceAI (GWDG Academic Cloud / SAIA) via REST** —
  `POST https://saia.gwdg.de/v1/audio/transcriptions`, `multipart/form-data`,
  stdlib only (`urllib.request`). **Not Mistral**: `api.mistral.ai` is used
  only for the Orchestrator LLM (`MISTRAL_API_KEY` / `MISTRAL_MODEL`,
  `app/orchestrator/mistral_llm.py`). The old `app/audio/mistral_stt.py`
  (Voxtral, `MISTRAL_STT_MODEL=voxtral-mini-transcribe-3`) is gone.
- **Model:** `VOICEAI_MODEL` in `CODE/.env`, default **`whisper-large-v3`**
  (or `whisper-large-v2`).
- **API key:** `VOICEAI` in `CODE/.env` (SAIA / Academic Cloud key), sent as
  `Authorization: Bearer <VOICEAI>`.
- **New component:** `app/audio/voiceai_stt.py` (`VoiceAISTT`), wired as the
  `transcriber` hook in `scripts/run_bot.py` (`gateway.transcriber =
  transcribe`, where `transcribe` downloads the voice file from the SimpleX
  CLI via `receive_file` and calls `stt.transcribe_file(path)`). The gateway
  media seam (`app/gateway/simplex.py`: `_extract_media` / `_handle_media` /
  `receive_file`) is unchanged from V1.1/V1.2.
- **Diarization (new in V1.3):** the SAIA endpoint takes a `diarize=true|false`
  flag. Rule: **remote/kDrive meeting recordings → diarize=true; local SimpleX
  voice messages → diarize=false** (`transcribe_file` infers it from the
  source; `VOICEAI_DIARIZE` is only the fallback for raw `transcribe_bytes`
  calls). The kDrive watcher (`app/kdrive_watcher.py`) always calls with
  `diarize=True`.
- **Format filter (new in V1.3):** VoiceAI only accepts **wav, mp3, mp4, flac**
  uploads. `transcribe_file` normalizes input before the API call: an http(s)
  URL (e.g. a kDrive link) is downloaded to a temp file first (the endpoint
  takes a local file in the multipart body, it cannot fetch remote URLs), and
  any other format (e.g. the `.ogg` voice messages SimpleX produces) is
  converted to 16 kHz mono WAV with **ffmpeg** (required on the host).
- **Prompt:** `VOICEAI_PROMPT` optionally overrides the default
  precision-transcriber prompt (module constant in `voiceai_stt.py`).
- **Scratch space:** downloads/conversions use the OS temp dir by default;
  `VOICEAI_TMPDIR` overrides it where `/tmp` is a small tmpfs (audio files can
  be hundreds of MB).
- **Timeout:** HTTP timeout 600 s (kept from V1.2 — long recordings take
  minutes server-side). Long recordings arrive as kDrive files; SimpleX voice
  notes are capped at ~5 min by the apps.
- **Privacy note (supersedes V1.1/V1.2):** voice-message and meeting audio
  bytes are sent to **`saia.gwdg.de` (GWDG Academic Cloud, Germany)** for
  transcription — not to `api.mistral.ai`. Mistral receives text only (the
  transcript and chat messages), via `MISTRAL_API_KEY`.

### Superseded V1.2 passages (STT)

| V1.2 section | V1.3 replacement |
|---|---|
| Header + "Changes in V1.2" (voxtral-mini-transcribe-3, `MISTRAL_STT_MODEL`, 500 MB cap, 3 h batch) | This document: VoiceAI / SAIA, `VOICEAI_MODEL=whisper-large-v3`, `VOICEAI` key |
| §2.5 / 2.5.1: `app/audio/mistral_stt.py`, `MistralSTT`, `POST https://api.mistral.ai/v1/audio/transcriptions` | `app/audio/voiceai_stt.py`, `VoiceAISTT`, `POST https://saia.gwdg.de/v1/audio/transcriptions` (fields: `model`, `response_format=json`, `diarize`, `prompt`, `file`) |
| §2.5.1 long-recording chunking note (3 h / 500 MB Voxtral limits) | Not applicable to VoiceAI; keep the 600 s HTTP timeout and the ffmpeg format filter |
| §6 privacy: "audio bytes sent to api.mistral.ai" | Audio bytes → `saia.gwdg.de`; Mistral sees text only |
| §7 tests: `tests/UNIT/test_mistral_stt.py` | `tests/UNIT/test_voiceai_stt.py` (multipart shape incl. `diarize`/`prompt`, Bearer auth, format sniffing, ffmpeg conversion path, URL download, missing-key error) |
| §8 run/deploy: `MISTRAL_STT_MODEL` in `.env` | `VOICEAI`, `VOICEAI_MODEL`, `VOICEAI_DIARIZE`, `VOICEAI_PROMPT`, `VOICEAI_TMPDIR`, plus `LINKtoAUDIOFILES`, `INFOMANIAK_TOKEN`, `KDRIVE_POLL_HOUR` for the daily kDrive audio pipeline (V1.3, see `app/kdrive_watcher.py`: scan `LINKtoAUDIOFILES` daily at `KDRIVE_POLL_HOUR`:00, transcribe every audio file not prefixed `TRANSCRIBED_` with diarization on, feed the transcript to the orchestrator, rename the file in kDrive to `TRANSCRIBED_<name>`; failures are retried next run) |

The gateway behavior of V1.2 §2.5.2–2.5.5 (media seam, failure replies,
idempotency via the media item's `itemId`, `/freceive` handling, XFTP preset
servers) is unchanged — only the transcriber callable behind
`gateway.transcriber` changed.

## Operational notes (V1.3)

- **Conversation context is in-memory only.** The LLM keeps a per-user history
  of the last `MAX_HISTORY = 12` turns in RAM
  (`app/orchestrator/mistral_llm.py`, `self._history`), so multi-message
  threads keep context. A bot/container restart clears it: persistent state
  is only the SQLite DB (`DATABASE_PATH`) — onboarded contacts, processed
  message IDs, pending actions. The transcript (text), not the audio, is
  what carries context; deleting a voice file after transcription
  (`VOICEAI_DELETE_AFTER`) therefore does not affect it.
- **RAM footprint is hardware-independent and bounded.** No code change is
  needed when moving to different hardware/servers: the conversation history
  is a few KB per user, and the only sizeable RAM use is transcription, which
  reads the whole audio file + multipart body (~2× file size) — use
  `VOICEAI_TMPDIR` on hosts with a small tmpfs `/tmp`.
- **Self-references resolve to the speaking user.** The pipeline passes the
  onboarded contact's Trello member (`member_id`/`member_name`) into
  `interpret`; the system prompt tells the LLM that "I"/"me"/"myself"/"io"/
  "per me" mean the speaker's board name ("{speaker}"), and the parser
  (`SELF_REFS` in `app/orchestrator/parser.py`) resolves them
  deterministically to that member ID — on the `assign:` line and in prose
  ("lo faccio io"). "Io" is never answered with "not a team member".
