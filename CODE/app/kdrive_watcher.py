"""Daily kDrive audio pipeline: scan the LINKtoAUDIOFILES folder, transcribe
every new audio file with VoiceAI (diarization ON - these are meeting
recordings) and feed the transcript to the orchestrator so tasks land on
Trello. A file counts as worked once its name carries the TRANSCRIBED_
prefix (renamed in kDrive itself; no local state, no moving files).
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .kdrive import KDriveClient

log = logging.getLogger("kdrive")

# Synthetic sender id for transcripts coming from kDrive (not a SimpleX user).
KDRIVE_USER = "kdrive"


class KDriveWatcher:
    def __init__(self, kdrive: KDriveClient, stt, pipeline):
        self.kdrive = kdrive
        self.stt = stt
        self.pipeline = pipeline

    async def poll(self) -> int:
        """One scan: transcribe every unworked audio file (names without the
        TRANSCRIBED_ prefix), then rename it. Returns how many transcripts
        were handed to the pipeline. Failures leave the file unrenamed, so
        the next run retries it."""
        done = 0
        for f in self.kdrive.list_audio_files():
            file_id, name = int(f["id"]), f.get("name", "audio")
            log.info("kDrive: new audio file %s (%s), transcribing", name, file_id)
            data = self.kdrive.download(file_id)
            # diarize=True: kDrive recordings are meetings (source-based rule)
            transcript = self.stt.transcribe_bytes(data, name, diarize=True)
            if transcript:
                await self.pipeline.handle_incoming(KDRIVE_USER,
                                                    f"kdrive:{file_id}",
                                                    transcript)
                done += 1
            else:
                log.warning("kDrive: empty transcript for %s", name)
            self.kdrive.mark_transcribed(file_id, name)
        return done


async def run_daily(watcher: KDriveWatcher, hour: int,
                    timezone: str = "Europe/Berlin") -> None:
    """Run watcher.poll() every day at `hour`:00 in the given timezone."""
    tz = ZoneInfo(timezone)
    while True:
        now = datetime.now(tz)
        target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        await asyncio.sleep((target - now).total_seconds())
        try:
            n = await watcher.poll()
            log.info("kDrive: daily poll done, %d new transcript(s)", n)
        except Exception as e:               # never kill the bot loop
            log.error("kDrive: daily poll failed: %r", e)
