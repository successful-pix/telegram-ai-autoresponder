"""
Multilingual text-to-speech for Telegram voice replies.

Uses Microsoft Edge TTS female voices.
Converts generated MP3 audio into Ogg/Opus
so Telegram displays it as a proper voice note.
"""

import asyncio
import logging
import os

import edge_tts
import imageio_ffmpeg

import config

log = logging.getLogger(__name__)

_FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


async def synthesize_voice(
    text: str,
    out_path: str,
    voice: str | None = None,
) -> str:
    """
    Synthesize text into an Ogg/Opus voice note.

    Args:
        text: Text to speak.
        out_path: Destination Ogg file.
        voice: Optional language-specific TTS voice.
               Falls back to config.TTS_VOICE.

    Returns:
        Path to generated voice note.
    """

    mp3_path = out_path + ".mp3"

    selected_voice = voice or config.TTS_VOICE

    try:

        communicate = edge_tts.Communicate(
            text,
            selected_voice,
        )

        await communicate.save(mp3_path)

        if (
            not os.path.exists(mp3_path)
            or os.path.getsize(mp3_path) == 0
        ):
            raise RuntimeError(
                "Edge TTS produced no audio."
            )

        proc = await asyncio.create_subprocess_exec(
            _FFMPEG,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            mp3_path,
            "-c:a",
            "libopus",
            "-b:a",
            "48k",
            "-ar",
            "48000",
            "-ac",
            "1",
            out_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )

        _, stderr = await proc.communicate()

        if proc.returncode != 0:

            raise RuntimeError(
                f"FFmpeg failed ({proc.returncode}): "
                f"{stderr.decode(errors='ignore')[:300]}"
            )

        log.info(
            "Voice generated successfully using %s",
            selected_voice,
        )

        return out_path

    finally:

        if os.path.exists(mp3_path):

            try:
                os.remove(mp3_path)

            except OSError:
                pass
