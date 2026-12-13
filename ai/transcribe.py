"""
Multilingual voice-message transcription via Deepgram.

Uses Deepgram Nova-3 multilingual mode to recognize supported
languages automatically.

Telegram voice notes are OGG/Opus, which Deepgram accepts directly.
"""

import logging

from deepgram import (
    DeepgramClient,
    PrerecordedOptions,
    FileSource,
)

import config

log = logging.getLogger(__name__)

_client = (
    DeepgramClient(config.DEEPGRAM_API_KEY)
    if config.VOICE_ENABLED
    else None
)


async def transcribe_voice(file_path: str) -> str:
    """
    Transcribe a local audio file and return the recognized text.

    Uses multilingual detection when configured with language="multi".

    Raises:
        RuntimeError: If Deepgram is not configured.
        Exception: If transcription fails.
    """

    if _client is None:
        raise RuntimeError(
            "Deepgram is not configured. "
            "Check DEEPGRAM_API_KEY in Railway Variables."
        )

    try:

        with open(file_path, "rb") as audio_file:
            payload: FileSource = {
                "buffer": audio_file.read()
            }

        options = PrerecordedOptions(
            model=config.DEEPGRAM_MODEL,
            language=config.DEEPGRAM_LANGUAGE,
            smart_format=True,
        )

        response = await (
            _client.listen.asyncrest
            .v("1")
            .transcribe_file(payload, options)
        )

        transcript = (
            response.results.channels[0]
            .alternatives[0]
            .transcript
        )

        transcript = transcript.strip()

        if not transcript:
            log.warning(
                "Deepgram returned an empty transcription."
            )
            return ""

        log.info(
            "Successfully transcribed voice message."
        )

        return transcript

    except Exception as exc:

        log.error(
            "Deepgram transcription error: %s",
            exc,
        )

        raise
