"""
Optional voice transcription through OpenAI.
Text replies use Gemini; voice transcription remains available only when
OPENAI_API_KEY is configured.
"""

import logging

from openai import AsyncOpenAI
from config import OPENAI_API_KEY

log = logging.getLogger(__name__)
_client = AsyncOpenAI(api_key=OPENAI_API_KEY, timeout=60.0, max_retries=2) if OPENAI_API_KEY else None


async def transcribe_voice(file_path: str) -> str:
    """Transcribe an OGG/Opus Telegram voice note in its original language."""
    if _client is None:
        raise RuntimeError(
            "Voice transcription is unavailable: configure OPENAI_API_KEY or add a Gemini audio transcription implementation."
        )
    try:
        with open(file_path, "rb") as audio_file:
            result = await _client.audio.transcriptions.create(
                model="gpt-4o-mini-transcribe",
                file=audio_file,
            )
        transcript = (result.text or "").strip()
        if not transcript:
            log.warning("OpenAI returned an empty voice transcription.")
        else:
            log.info("Voice message transcribed successfully.")
        return transcript
    except Exception:
        log.exception("OpenAI voice transcription failed.")
        raise
