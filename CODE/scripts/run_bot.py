#!/usr/bin/env python3
"""Run the COO assistant end to end with text (build step 3).

Requirements:
- a local simplex-chat CLI with the WebSocket API enabled (SIMPLEX_WS_URL,
  default ws://127.0.0.1:5225)
- TRELLO_KEY / TRELLO_TOKEN / TRELLO_BOARD_ID and MISTRAL_API_KEY in .env

    python3 scripts/run_bot.py

Loads .env from the CODE directory, wires the real components (no mocks):
SimpleXGateway <-> Pipeline <-> MistralLLM <-> TrelloClient.
The SQLite DB is persistent (DATABASE_PATH, default coo.db in CODE/):
onboarded contacts, processed message IDs and pending actions survive
restarts.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def load_dotenv() -> None:
    """Minimal .env loader: KEY=VALUE lines, no override of real env."""
    path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


async def main_async() -> None:
    import logging

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    from app.audio.voiceai_stt import VoiceAISTT
    from app.config import settings
    from app.confirm.pending import PendingService
    from app.gateway.onboarding import Onboarding
    from app.kdrive import KDriveClient
    from app.kdrive_watcher import KDriveWatcher, run_daily
    from app.gateway.simplex import SimpleXGateway
    from app.orchestrator.mistral_llm import MistralLLM
    from app.pipeline import Pipeline
    from app.storage.db import DB
    from app.trello.client import TrelloClient

    db = DB(settings.database_path)              # PERSISTENT: restarts keep state
    trello = TrelloClient(settings.trello_key, settings.trello_token,
                          board_id=settings.trello_board_id,
                          default_list_id=settings.trello_default_list_id)
    llm = MistralLLM(api_key=settings.mistral_api_key,
                     model=settings.mistral_model)
    stt = VoiceAISTT(api_key=settings.voiceai_api_key,
                     model=settings.voiceai_model,
                     diarize=settings.voiceai_diarize,
                     prompt=settings.voiceai_prompt or None,
                     delete_after=settings.voiceai_delete_after)
    pending = PendingService(db, settings)
    gateway = SimpleXGateway(settings.simplex_ws_url)

    async def transcribe(payload: dict) -> str:
        """Speech-to-text hook for the SimpleX gateway: download the voice
        file from the CLI, then transcribe it with VoiceAI (GWDG SAIA,
        whisper-large-v3). `payload` is the media item:
        {"msgContent": {...}, "file": {"fileId": ..., ...}}."""
        f = payload.get("file") or {}
        file_id = f.get("fileId") or f.get("file_id")
        if not file_id:
            raise ValueError("voice message carries no file reference "
                             f"(keys: {sorted(payload.get('msgContent') or {})})")
        path = await gateway.receive_file(str(file_id),
                                          file_name=f.get("fileName"),
                                          file_size=f.get("fileSize"))
        return stt.transcribe_file(path)

    gateway.transcriber = transcribe
    pipeline = Pipeline(db, trello, llm, pending, gateway, settings)
    gateway.pipeline = pipeline
    gateway.admit = Onboarding(db, trello, gateway).admit

    # Daily kDrive pipeline: scan LINKtoAUDIOFILES at KDRIVE_POLL_HOUR:00,
    # transcribe new audio files (VoiceAI, diarization on) and set the tasks.
    watcher = KDriveWatcher(KDriveClient(), stt, pipeline)
    pipeline.kdrive_scan_hook = watcher.poll   # on-demand scan by chat command

    print(f"COO assistant: connecting to SimpleX at {settings.simplex_ws_url}")
    await asyncio.gather(
        gateway.run(),
        run_daily(watcher, settings.kdrive_poll_hour, settings.timezone))


def main() -> int:
    load_dotenv()
    from app.config import missing_required, settings
    missing = missing_required(settings)
    if missing:
        # fail fast: with empty Trello/Mistral settings the bot starts fine
        # but every board call fails later with a bare HTTPError 400
        print("COO assistant: missing required settings: " + ", ".join(missing))
        print("Set them in CODE/.env (git-ignored, see CODE/README.md) "
              "or export them, then restart.")
        return 2
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nCOO assistant stopped.")
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
