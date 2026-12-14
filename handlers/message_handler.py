"""
Multilingual Telegram auto-responder.

Features:
- Detects the language of incoming messages.
- Replies in the same language.
- Selects a female voice matching the detected language.
- Waits randomly between 2 and 5 minutes.
- Preserves conversation history and reply limits.
- Supports incoming voice messages through Deepgram.
"""

import asyncio
import os
import random
import logging

from langdetect import detect, DetectorFactory, LangDetectException

from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ChatAction

import config
import supabase_sync

from config import CONTEXT_WINDOW, MAX_MESSAGES_PER_SESSION

from db.manager import (
    add_message,
    get_recent_messages,
    get_reply_count,
    increment_reply_count,
    is_paused,
    pause_user,
)

from ai.prompts import build_system_prompt, wrap_user_message
from ai.client import generate_reply
from ai.transcribe import transcribe_voice
from ai.tts import synthesize_voice


log = logging.getLogger(__name__)

# Make language detection more consistent.
DetectorFactory.seed = 0


# Female voices for supported languages.
VOICE_MAP = {
    "en": "en-US-AriaNeural",
    "pt": "pt-BR-FranciscaNeural",
    "es": "es-ES-ElviraNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "it": "it-IT-ElsaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "vi": "vi-VN-HoaiMyNeural",
    "tr": "tr-TR-EmelNeural",
    "hi": "hi-IN-SwaraNeural",
    "ar": "ar-EG-SalmaNeural",
    "ja": "ja-JP-NanamiNeural",
    "ko": "ko-KR-SunHiNeural",
    "zh-cn": "zh-CN-XiaoxiaoNeural",
    "nl": "nl-NL-ColetteNeural",
    "pl": "pl-PL-ZofiaNeural",
    "uk": "uk-UA-PolinaNeural",
    "id": "id-ID-GadisNeural",
    "th": "th-TH-PremwadeeNeural",
}


_SIGNOFF_STRANGER = (
    "Thank you for contacting me. "
    "I will pass your information to the account owner, "
    "who will get back to you as soon as possible."
)


def detect_message_language(text: str) -> str:
    """
    Detect the language of a message.
    Defaults to English when detection is uncertain.
    """

    try:
        if not text or len(text.strip()) < 3:
            return "en"

        language = detect(text)

        # Normalize simplified/traditional Chinese handling.
        if language.startswith("zh"):
            return "zh-cn"

        return language

    except LangDetectException:
        return "en"

    except Exception as exc:
        log.warning("Language detection failed: %s", exc)
        return "en"


def get_female_voice(language: str) -> str:
    """
    Return the female voice matching the detected language.
    """

    return VOICE_MAP.get(language, "en-US-AriaNeural")


async def _resolve_text(message: Message, user_id: int) -> str | None:
    """
    Extract text or transcribe an incoming voice message.
    """

    if message.voice:

        if not config.VOICE_ENABLED:
            log.debug(
                "Voice message from %d ignored: Deepgram disabled.",
                user_id,
            )
            return None

        file_path = None

        try:
            file_path = await message.download(
                file_name=os.path.join(
                    config.DATA_DIR,
                    f"voice_{user_id}_{message.id}.ogg",
                )
            )

            text = (await transcribe_voice(file_path)).strip()

        except Exception as exc:

            log.error(
                "Voice transcription failed for user %d: %s",
                user_id,
                exc,
            )

            await message.reply(
                "Sorry, I couldn't understand your voice message. "
                "Could you please type it?"
            )

            return None

        finally:

            if file_path and os.path.exists(file_path):

                try:
                    os.remove(file_path)

                except OSError:
                    pass

        if not text:

            await message.reply(
                "I couldn't hear anything clearly. "
                "Could you please send a text message?"
            )

            return None

        return text

    text = (message.text or "").strip()

    return text or None


async def _send_reply(
    message: Message,
    reply_text: str,
    as_voice: bool,
    language: str,
    voice_enabled: bool = False,
) -> None:

    """
    Send a voice reply using a female voice matching the language.
    Falls back to text if voice generation fails.
    """

    if as_voice and (config.VOICE_REPLY_ENABLED or voice_enabled):

        voice = get_female_voice(language)

        ogg_path = os.path.join(
            config.DATA_DIR,
            f"reply_{message.from_user.id}_{message.id}.ogg",
        )

        try:

            await synthesize_voice(
                reply_text,
                ogg_path,
                voice=voice,
            )

            await message.reply_voice(ogg_path)

            return

        except Exception as exc:

            log.error(
                "Voice generation failed: %s",
                exc,
            )

        finally:

            if os.path.exists(ogg_path):

                try:
                    os.remove(ogg_path)

                except OSError:
                    pass

    await message.reply(reply_text)


def register(app: Client):

    @app.on_message(
        filters.private
        & ~filters.me
        & filters.incoming
        & (filters.text | filters.voice)
    )

    async def handle_private(client: Client, message: Message):

        user = message.from_user

        user_id = user.id

        is_voice = bool(message.voice)

        is_contact = getattr(user, "is_contact", False)

        # Respect dashboard pause and local per-user pause.
        if not await supabase_sync.is_enabled():
            return

        settings = await supabase_sync.get_settings()

        # Check whether the user is paused.
        if await is_paused(user_id):

            log.debug("User %d is paused.", user_id)

            return

        # Stranger reply limit.
        if not is_contact:

            count = await get_reply_count(user_id)

            if count >= MAX_MESSAGES_PER_SESSION:

                await message.reply(_SIGNOFF_STRANGER)

                await pause_user(user_id, seconds=3600)

                return

        # Resolve incoming text.
        text = await _resolve_text(message, user_id)

        if text is None:
            return

        # Detect language.
        language = detect_message_language(text)

        log.info(
            "Detected language for user %d: %s",
            user_id,
            language,
        )

        # Save incoming message.
        await add_message(user_id, "user", text)
        await supabase_sync.sync_message(
            user_id, user.first_name or str(user_id), user.username, "user", text
        )

        # Show typing or recording.
        action = (
            ChatAction.RECORD_AUDIO
            if is_voice
            else ChatAction.TYPING
        )

        await client.send_chat_action(user_id, action)

        # Build the appropriate contact/stranger prompt.
        system_prompt = build_system_prompt(is_contact)
        dashboard_prompt = (settings.get("system_prompt") or "").strip()
        if dashboard_prompt:
            system_prompt += "\n\nAdditional dashboard instructions:\n" + dashboard_prompt

        # Tell the AI which language to use.
        system_prompt += (
            "\n\nIMPORTANT LANGUAGE RULE:\n"
            f"The incoming message is written in language code: {language}.\n"
            "Reply naturally in the same language as the incoming message.\n"
            "Do not switch to Russian or English unless the person uses it.\n"
            "Keep your reply natural, friendly, and conversational."
        )

        # Get conversation history.
        history = await get_recent_messages(
            user_id,
            limit=CONTEXT_WINDOW,
        )

        if history and history[-1]["role"] == "user":

            history = history[:-1]

        # Generate response using OpenRouter.
        wrapped = wrap_user_message(text)

        try:

            reply_text = await generate_reply(
                system_prompt,
                history,
                wrapped,
                model=settings.get("ai_model"),
            )

        except Exception as exc:

            log.error(
                "OpenRouter error for user %d: %s",
                user_id,
                exc,
            )

            await message.reply(
                "Sorry, I'm having a little technical problem. "
                "Please try again shortly."
            )

            return

        # Human-like delay: 2 to 5 minutes.
        await asyncio.sleep(
            random.uniform(120, 300)
        )

        # Send reply in the appropriate format.
        await _send_reply(
            message,
            reply_text,
            as_voice=is_voice,
            language=language,
            voice_enabled=bool(settings.get("voice_enabled", False)),
        )

        # Save assistant response.
        await add_message(
            user_id,
            "assistant",
            reply_text,
        )
        await supabase_sync.sync_message(
            user_id, user.first_name or str(user_id), user.username, "assistant", reply_text
        )

        # Update stranger reply counter.
        new_count = (
            await increment_reply_count(user_id)
            if not is_contact
            else None
        )

        # Notify account owner.
        username = (
            f"@{user.username}"
            if user.username
            else user.first_name
        )

        session_line = (
            f"Replies: {new_count}/{MAX_MESSAGES_PER_SESSION}\n"
            if not is_contact
            else "Contact: unlimited conversation\n"
        )

        notification = (
            "🤖 Automatic reply sent\n"
            f"👤 From: {username} (ID: {user_id})\n"
            f"🌍 Language: {language}\n"
            f"💬 Message: {text[:300]}\n"
            f"📝 Reply: {reply_text[:300]}\n"
            f"{session_line}"
        )

        try:

            await client.send_message(
                "me",
                notification,
            )

        except Exception as exc:

            log.warning(
                "Could not notify owner: %s",
                exc,
            )

        # Final sign-off for strangers.
        if (
            not is_contact
            and new_count >= MAX_MESSAGES_PER_SESSION
        ):

            await asyncio.sleep(
                random.uniform(1.0, 2.0)
            )

            await message.reply(_SIGNOFF_STRANGER)

            await pause_user(
                user_id,
                seconds=3600,
            )

            log.info(
                "Auto-signed off user %d.",
                user_id,
            )
