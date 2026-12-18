# COO Assistant — DevOp / Deployment README

How to run, deploy and maintain the COO Assistant bot (SimpleX chat → LLM →
Trello, plus voice transcription and the daily kDrive audio pipeline).

## 1. Prerequisites

| Component | Version / notes |
|---|---|
| Python | ≥ 3.11 (uses `zoneinfo`, `dataclass`, union types) |
| `websockets` | the only Python dependency (`pip install websockets`, see `CODE/pyproject.toml`) |
| `ffmpeg` | required on the host — the STT format filter converts non-wav/mp3/mp4/flac audio (e.g. `.ogg` voice messages) to WAV before calling VoiceAI |
| `simplex-chat` CLI | with the WebSocket API enabled on a TCP port (default 5225) |
| Network access | `api.mistral.ai` (LLM), `saia.gwdg.de` (VoiceAI STT), `api.trello.com`, `api.infomaniak.com` (kDrive), and the local SimpleX CLI port |

## 2. Configuration (`.env`)

Copy `CODE/.env` and fill in (the file is git-ignored — on servers use
environment variables / CI-CD variables instead, same names):

| Variable | Purpose |
|---|---|
| `TRELLO_KEY`, `TRELLO_TOKEN`, `TRELLO_BOARD_ID` | Trello API + target board (required) |
| `TRELLO_DEFAULT_LIST_ID` | list where new cards land when no column is named |
| `TRELLO_BOARD_SANDBOX_ID` | sandbox board for `scripts/*_test.py` only |
| `MISTRAL_API_KEY`, `MISTRAL_MODEL` | LLM (text orchestration) |
| `VOICEAI` | GWDG Academic Cloud / SAIA API key (speech-to-text) |
| `VOICEAI_MODEL` | `whisper-large-v3` (default) or `whisper-large-v2` |
| `VOICEAI_DIARIZE` | fallback flag for raw byte uploads; file-based calls infer it from the source (kDrive recordings → on, SimpleX voice messages → off) |
| `VOICEAI_PROMPT` | optional override of the default precision-transcriber prompt |
| `VOICEAI_TMPDIR` | optional scratch dir for downloads/conversions; defaults to the OS temp dir (`/tmp`, `$TMPDIR`, `%TEMP%`) — set it on servers where `/tmp` is a small tmpfs |
| `VOICEAI_DELETE_AFTER` | `true` (default): delete a received SimpleX voice file after transcription — **always, success or failure** — so audio never accumulates on the host/server. Applies only to local voice-message files; kDrive meeting recordings are processed in memory and never touched on disk. Set `false` to keep files |
| `LINKtoAUDIOFILES` | kDrive folder URL `…/kdrive/app/drive/<drive_id>/files/<folder_id>` polled daily |
| `INFOMANIAK_TOKEN` | Infomaniak API token with `drive` scope (Manager → API tokens) |
| `KDRIVE_POLL_HOUR` | hour of the daily kDrive scan, local time (default `18`) |
| `SIMPLEX_WS_URL` | WebSocket URL of the simplex-chat CLI (default `ws://127.0.0.1:5225`) |
| `DATABASE_PATH`, `TIMEZONE` | SQLite file (default `coo.db`) and timezone (default `Europe/Berlin`) |

The bot fails fast at startup if `TRELLO_KEY`, `TRELLO_TOKEN`,
`TRELLO_BOARD_ID` or `MISTRAL_API_KEY` are missing.

## 3. Running locally

Terminal 1 — the SimpleX CLI with the WebSocket API:

```bash
simplex-chat -d ~/.simplex/coo-bot.db -p 5225 --user-display-name "COO Assistant"
```

Terminal 2 — the bot (loads `CODE/.env` automatically):

```bash
cd CODE
python3 scripts/run_bot.py
```

The bot connects to `SIMPLEX_WS_URL`, answers text and voice messages, and
runs the daily kDrive pipeline. Do not attach a second WebSocket client to
the same CLI port while the bot runs — the CLI delivers each event to one
client only.

### What the bot does

- **Text/voice chat message** → transcribed (voice, VoiceAI, no diarization)
  → LLM interprets → Trello card created/updated **immediately** (no
  confirmation wait) → reply with the result.
- **Daily at `KDRIVE_POLL_HOUR`:00** (default 18:00, `TIMEZONE`): lists
  `LINKtoAUDIOFILES`, transcribes every audio file whose name does not start
  with `TRANSCRIBED_` (VoiceAI, **diarization on**), feeds the transcript to
  the orchestrator (tasks land on Trello), then renames the file in kDrive to
  `TRANSCRIBED_<name>`. Failed files are not renamed and are retried at the
  next run.

## 4. Tests

```bash
cd CODE
python3 -m pytest tests/          # from the repo root use: python3 -m pytest CODE/tests
```

Unit tests are offline (HTTP stubbed). Scripts in `CODE/scripts/` exercise
the real services (Trello sandbox, Mistral, SimpleX) — never run them
against the production board.

## 5. Deployment

### 5.1 Docker Compose (local / BHT server)

```bash
docker compose build
docker compose up -d                                  # bot only, SimpleX CLI on the host
docker compose --profile simplex up -d                # also run the CLI in a container
```

- `bot` (`CODE/Dockerfile`, build context = repo root): `python:3.13-slim` +
  `ffmpeg` + `websockets`. Reads `CODE/.env` via `env_file` (git-ignored; on
  servers prefer real environment variables / CI-CD secrets). State
  (`DATABASE_PATH=/data/coo.db`) lives in the `coo-data` volume and survives
  redeploys. `SIMPLEX_WS_URL` defaults to `ws://host.docker.internal:5225` —
  i.e. the SimpleX CLI runs on the host (see §3, terminal 1); with the
  `simplex` profile the CLI runs as a sibling container instead and you set
  `SIMPLEX_WS_URL=ws://simplex:5225`.
- Set `VOICEAI_TMPDIR` if the container/host `/tmp` is a small tmpfs (audio
  files can be hundreds of MB).

### 5.2 24/7 on your Mac (no server access needed — demo/team setup)

Two always-on pieces: the SimpleX CLI as a **launchd agent** (starts at
login, auto-restarts) and the bot as a **Docker container**
(`restart: unless-stopped`).

```bash
# 1. SimpleX CLI as a login agent (idempotent):
cp deploy/com.coo-assistant.simplex.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.coo-assistant.simplex.plist
#    logs: ~/Library/Logs/coo-simplex.log   (stop: launchctl unload ...)

# 2. The bot container:
docker compose up -d --build        # connects to ws://host.docker.internal:5225

# 3. Docker Desktop: enable "Start Docker Desktop when you log in" so the
#    container comes back after a reboot. Keep the Mac awake during use:
#    System Settings → Energy Saver → prevent sleep, or run `caffeinate -d`.
```

- The CLI profile (`~/.simplex/coo-bot.db`) holds the bot's SimpleX contact
  address — get it from `~/Library/Logs/coo-simplex.log` at first start and
  share it with the team (SimpleX app → connect). It is stable across
  restarts; the bot's state (`coo.db`) is in the `coo-data` Docker volume.
- Check health: `docker compose ps` (bot = Up) and
  `docker compose logs --tail 20 bot` (should show
  `SimpleX: connected to ws://host.docker.internal:5225`).
- Stop everything: `docker compose down` + `launchctl unload`.
- When the EAB server SSH arrives, redeploy with §5.1 on the server and share
  the new contact address.

### 5.3 "Completely on GitLab" — CI/CD yes, hosting no

GitLab.com offers **no managed database service and no managed always-on
compute** (no equivalent of GitHub Codespaces): pipelines, the Container
Registry and CI/CD variables yes — a permanently running container no.
And none is needed for the DB: the bot uses **SQLite** (`coo.db`), so
persistence is just a Docker volume on whatever host runs the container.

What you *can* do fully from GitLab (`.gitlab-ci.yml`, already in the repo):

1. **test** — offline unit tests on every push.
2. **build** — Docker image pushed to the project's **Container Registry**
   (`$CI_REGISTRY_IMAGE/coo-assistant`) on `main`.
3. **deploy** — manual job on `main`: syncs the repo to a deploy host over
   SSH, writes the protected CI/CD variables as `CODE/.env` there, then
   `docker compose pull && up -d`. State survives in the `coo-data` volume.

The only external requirement is **one always-on host with Docker** reachable
by SSH: an EAB self-hosted GitLab runner, or any small VPS. Configure the
protected variables listed in `.gitlab-ci.yml` (DEPLOY_HOST/USER/SSH_KEY/
PATH + all bot settings) and the deploy is one click on `main`.

### 5.4 Bare metal / GitLab CI runner (no Docker)

- No build step: pure Python + `websockets`; install `ffmpeg` on the image.
- Provide all `.env` variables as protected environment variables (never
  commit `.env`).
- Run `simplex-chat` as a service/supervisor process with `-p 5225`, then
  start `python3 CODE/scripts/run_bot.py` under a process manager
  (systemd/supervisor) with auto-restart.
- Set `VOICEAI_TMPDIR` if the host `/tmp` is a small tmpfs (audio files can
  be hundreds of MB).
- Persistent state is only `DATABASE_PATH` (`coo.db`): mount a volume if you
  need onboarding state and processed-message IDs to survive redeploys.
  The kDrive pipeline itself keeps no state — worked files are recognized by
  their `TRANSCRIBED_` prefix in the folder.
- **Conversation context is in-memory only**: the LLM remembers the last 12
  turns per user (`MAX_HISTORY` in `app/orchestrator/mistral_llm.py`) in the
  container's RAM, so multi-message threads keep context — but a bot restart
  clears it (only the SQLite DB persists). This needs no code change on
  different hardware: the history is a few KB per user; the only notable RAM
  use is transcription (~2× the audio file size in memory), which is why
  `VOICEAI_TMPDIR` exists for small-tmpfs hosts.
