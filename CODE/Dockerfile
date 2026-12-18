# COO Assistant bot image.
# Pure Python (stdlib + websockets) + ffmpeg for the VoiceAI STT format filter.
# The simplex-chat CLI is NOT in this image: run it on the host (or use the
# `simplex` service in docker-compose.yml) and point SIMPLEX_WS_URL at it.
#
# Build context is the REPO ROOT (see docker-compose.yml), because the bot
# resolves DOCS/actions_list.txt relative to the repo root.
FROM python:3.13-slim

# ffmpeg: converts non-wav/mp3/mp4/flac audio (e.g. .ogg SimpleX voice
# messages) to WAV before calling the VoiceAI (SAIA) transcription API.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY CODE/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY CODE/app/ ./app/
COPY CODE/scripts/ ./scripts/
# The action catalogue is resolved as <repo-root>/DOCS/actions_list.txt
# (app/orchestrator/parser.py); mirror that layout inside the image.
COPY DOCS/actions_list.txt /DOCS/actions_list.txt

# Persistent state (onboarded contacts, processed message IDs, pending
# actions) lives in DATABASE_PATH - mount a volume over /data.
ENV DATABASE_PATH=/data/coo.db
VOLUME ["/data"]

# Settings come from the environment (see docker-compose.yml / .env); the bot
# fails fast at startup if TRELLO_KEY, TRELLO_TOKEN, TRELLO_BOARD_ID or
# MISTRAL_API_KEY are missing.
CMD ["python3", "scripts/run_bot.py"]
