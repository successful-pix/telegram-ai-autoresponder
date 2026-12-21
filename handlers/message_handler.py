"""
Multilingual Telegram auto-responder.

Features:
- Detects the language of incoming messages.
- Replies in the same language.
- Selects a female voice matching the detected language.
- Waits exactly 1 minute before sending replies.
- Preserves conversation history and reply limits.
- Supports incoming voice messages through Deepgram.
"""

import asyncio
import os
import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from langdetect import detect, detect_langs, DetectorFactory, LangDetectException

from pyrogram import Client, filters, raw
from pyrogram.types import Message
from pyrogram.enums import ChatAction

import config
import supabase_sync

from config import CONTEXT_WINDOW

from db.manager import (
    add_message,
    get_recent_messages,
)

from ai.prompts import build_system_prompt, wrap_user_message
from ai.client import generate_reply, analyze_image
from ai.transcribe import transcribe_voice
from ai.tts import synthesize_voice


log = logging.getLogger(__name__)
DetectorFactory.seed = 0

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



def _is_picture_request(text: str) -> bool:
    pattern = (
        r"\b(send|show|share)\s+(me\s+)?(a\s+)?(your\s+)?(picture|photo|pic|selfie)\b|"
        r"\b(can\s+i\s+see\s+(your\s+)?(picture|photo|pic|selfie))\b|"
        r"\b(manda|envia|me\s+manda|me\s+envia)\s+(uma\s+)?(foto|fotografia|selfie)\b|"
        r"\b(envoie|envoyez)\s+(moi\s+)?(une\s+)?(photo|photographie|selfie)\b|"
        r"\b(env[ií]ame|m[aá]ndame)\s+(una\s+)?(foto|fotograf[ií]a|selfie)\b|" +
        r"\b(your\s+(picture|photo|pic|selfie)|picture\s+of\s+you|photo\s+of\s+you)\b"
    )
    return bool(re.search(pattern, text or "", flags=re.IGNORECASE))


async def _has_sent_picture(client: Client, user_id: int, limit: int = 30) -> bool:
    """Only confirm a picture if this account sent one recently in this exact chat."""
    try:
        now = datetime.now().astimezone()
        async for previous in client.get_chat_history(user_id, limit=limit):
            if not (previous.outgoing and previous.photo and previous.date):
                continue
            sent_at = previous.date
            if sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=now.tzinfo)
            age_hours = (now - sent_at.astimezone(now.tzinfo)).total_seconds() / 3600
            if 0 <= age_hours <= 24:
                log.info("Verified recent outgoing photo for user %d (message id=%s).", user_id, previous.id)
                return True
    except Exception:
        log.exception("Could not verify a recent outgoing picture for user %d", user_id)
    return False


def _is_voice_request(text: str) -> bool:
    """Recognize requests or invitations to exchange voice notes/calls."""
    pattern = (
        r"\b(voice\s*note|voice\s*message|audio\s*message|voice\s*clip)\b|"
        r"\b(reply|respond|answer)\s+(?:(?:to\s+)?me\s+)?in\s+(a\s+)?(voice|audio)\b|"
        r"\bin\s+(a\s+)?(voice|audio)\s+(reply|message)\b|"
        r"\b(hear|listen to)\s+(your|the)\s+voice\b|"
        r"\b(send|give|record|make)\s+me\s+(your\s+)?(a\s+)?(voice|audio)\b|"
        r"\b(send|share|leave)\s+you\s+(a\s+)?(voice\s*note|voice\s*message|audio)\b|"
        r"\b(love|would love|wish|want)\s+to\s+(send|hear|exchange)\s+(you\s+)?(a\s+)?(voice\s*note|voice\s*message|audio)\b|"
        r"\b(voice\s+call|video\s+call|talk\s+on\s+a\s+call|speak\s+on\s+the\s+phone)\b|"
        r"\b(can\s+i\s+hear\s+your\s+voice)\b|"
        r"\b(manda|envia)\s+(um\s+)?(áudio|audio|mensagem de voz)\b|"
        r"\b(quero ouvir sua voz|manda um áudio|envia um áudio|adoraria ouvir sua voz)\b|"
        r"(gửi cho tôi|cho tôi nghe)\s*(một\s*)?(tin nhắn thoại|giọng nói|voice)"
    )
    return bool(re.search(pattern, text or "", flags=re.IGNORECASE))


async def _notify_owner_picture_request(client: Client, user, language: str) -> None:
    """Send a background voice alert to Saved Messages when a contact asks for a picture."""
    alert_text = f"Someone needs your picture. Message from {user.first_name or 'a Telegram contact'}."
    alert_path = os.path.join(config.DATA_DIR, f"picture_alert_{user.id}.ogg")
    try:
        await client.send_message("me", "📸 Picture request: " + alert_text)
        await synthesize_voice(alert_text, alert_path, voice="en-US-AriaNeural")
        await client.send_voice("me", alert_path)
        log.info("Sent picture-request voice alert for Telegram user %d", user.id)
    except Exception:
        log.exception("Could not send picture-request voice alert for user %d", user.id)
    finally:
        if os.path.exists(alert_path):
            try:
                os.remove(alert_path)
            except OSError:
                pass


def _confident_language(text: str) -> str | None:
    """Return a language only when there is enough text and a strong detector signal."""
    sample = (text or "").strip()
    # Count real Unicode words; the old double-escaped pattern matched a literal backslash-w.
    if len(sample) < 12 or len(re.findall(r"\w+", sample, flags=re.UNICODE)) < 2:
        return None
    try:
        candidates = detect_langs(sample)
        if not candidates or candidates[0].prob < 0.85:
            return None
        language = candidates[0].lang
        return "zh-cn" if language.startswith("zh") else language
    except (LangDetectException, Exception):
        return None


async def detect_chat_language(user_id: int, text: str) -> str:
    """Use the latest message when clear; otherwise retain the contact's recent language."""
    detected = _confident_language(text)
    if detected:
        return detected

    try:
        # Use durable Supabase history first so language context survives worker restarts.
        previous_messages = await supabase_sync.get_recent_messages(user_id, limit=30)
        if not previous_messages:
            previous_messages = await get_recent_messages(user_id, limit=30)
        for item in reversed(previous_messages):
            if item.get("role") != "user":
                continue
            previous_language = _confident_language(item.get("content", ""))
            if previous_language:
                log.info(
                    "Ambiguous/short message from user %d; retaining recent language=%s.",
                    user_id, previous_language
                )
                return previous_language
    except Exception:
        log.exception("Could not recover recent language for user %d", user_id)

    return "en"


def get_female_voice(language: str) -> str:
    return VOICE_MAP.get(language, "en-US-AriaNeural")


async def _resolve_text(message: Message, user_id: int) -> str | None:
    if message.voice:
        if not config.VOICE_ENABLED:
            log.debug("Voice message from %d ignored: Deepgram disabled.", user_id)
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
            log.error("Voice transcription failed for user %d: %s", user_id, exc)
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

    text = (message.text or message.caption or "").strip()
    if text:
        return text

    if message.photo:
        return "[The sender shared a photo.]"
    if message.video:
        return "[The sender shared a video. The video itself has not been analyzed.]"
    if message.document:
        return f"[The sender shared a document: {message.document.file_name or 'file'}]"
    if message.audio:
        return f"[The sender shared an audio file: {message.audio.title or 'audio'}]"
    if message.animation:
        return "[The sender shared an animation or GIF.]"
    if message.sticker:
        return f"[The sender shared a sticker: {message.sticker.emoji or 'sticker'}]"
    if message.video_note:
        return "[The sender shared a video note.]"
    return None


async def _send_reply(
    message: Message,
    reply_text: str,
    as_voice: bool,
    language: str,
    voice_enabled: bool = False,
    force_voice: bool = False,
    voice_override: str | None = None,
) -> bool:
    if (as_voice and (config.VOICE_REPLY_ENABLED or voice_enabled)) or force_voice:
        voice = voice_override or get_female_voice(language)
        ogg_path = os.path.join(
            config.DATA_DIR,
            f"reply_{message.from_user.id}_{message.id}.ogg",
        )
        try:
            await synthesize_voice(reply_text, ogg_path, voice=voice)
            await message.reply_voice(ogg_path)
            return True
        except Exception as exc:
            log.exception("Voice generation failed: %s", exc)
            if force_voice:
                # Never mark the chat read when the requested voice note failed.
                return False
        finally:
            if os.path.exists(ogg_path):
                try:
                    os.remove(ogg_path)
                except OSError:
                    pass

    await message.reply(reply_text)
    return True


def register(app: Client):
    @app.on_message(
        filters.private
        & ~filters.me
        & filters.incoming
        & (
            filters.text
            | filters.voice
            | filters.photo
            | filters.video
            | filters.document
            | filters.audio
            | filters.animation
            | filters.sticker
            | filters.video_note
        )
    )
    async def handle_private(client: Client, message: Message):
        user = message.from_user
        user_id = user.id
        is_voice = bool(message.voice)
        is_contact = getattr(user, "is_contact", False)

        # Keep the account offline while processing the incoming message.
        # Do not mark the conversation as read until the reply is about to be sent.
        log.info(
            "Incoming private %s message id=%s from user=%d (contact=%s).",
            "voice" if is_voice else "text",
            message.id,
            user_id,
            is_contact,
        )
        try:
            await client.invoke(raw.functions.account.UpdateStatus(offline=True))
        except Exception as exc:
            log.warning("Could not set account offline while processing user %d: %s", user_id, exc)

        # Fail closed unless the dashboard has explicitly enabled the bot.
        if not await supabase_sync.is_enabled():
            log.warning("Ignoring message id=%s from user=%d: bot is disabled.", message.id, user_id)
            return

        settings = await supabase_sync.get_settings()
        contact_settings = await supabase_sync.get_contact_settings(user_id)

        text = await _resolve_text(message, user_id)
        if text is None:
            return

        # Analyse the downloaded photo before generating the conversational reply.
        if message.photo:
            image_path = None
            try:
                image_path = await message.download(file_name=os.path.join(config.DATA_DIR, f"image_{user_id}_{message.id}.jpg"))
                with open(image_path, "rb") as image_file:
                    image_bytes = image_file.read()
                if not image_bytes:
                    raise RuntimeError("Downloaded image was empty.")
                image_description = await analyze_image(image_bytes, "image/jpeg")
                text = "[IMAGE ANALYSIS: Treat this as the actual photo content. Do not ask what picture was sent.]\n" + image_description
                if message.caption:
                    text += "\nSender caption: " + message.caption.strip()
                log.info("Successfully analysed photo for user %d, message %s.", user_id, message.id)
            except Exception:
                log.exception("Image analysis failed for user %d, message %s.", user_id, message.id)
                text = "[A photo was received, but image analysis failed. Do not pretend to know its contents; politely ask the sender to resend it.]"
            finally:
                if image_path and os.path.exists(image_path):
                    try:
                        os.remove(image_path)
                    except OSError:
                        pass

        language = await detect_chat_language(user_id, text)
        picture_request = _is_picture_request(text)
        picture_already_sent = await _has_sent_picture(client, user_id) if picture_request else False
        if picture_request and not picture_already_sent:
            await _notify_owner_picture_request(client, user, language=language)

        voice_request = _is_voice_request(text)

        # Save every incoming message, including messages handled manually, so
        # later replies can use the real conversation history.
        await add_message(user_id, "user", text)
        await supabase_sync.sync_message(
            user_id, user.first_name or str(user_id), user.username, "user", text
        )

        if contact_settings.get("human_takeover") or not contact_settings.get("ai_enabled", True):
            if contact_settings.get("human_takeover"):
                notice = f"Human takeover is ON for {user.first_name or user_id}. Message received; no automatic reply was sent."
                await supabase_sync.record_notification(user_id, "human_takeover", {"message_preview": text[:250]})
                try:
                    await client.send_message("me", notice + "\\nMessage: " + text[:500])
                except Exception:
                    log.exception("Could not notify owner about human takeover for user %d", user_id)
            else:
                log.info("AI replies disabled for selected contact user=%d; skipping.", user_id)
            return

        from ai.features import detect_emotion, emotion_instruction
        emotion = detect_emotion(text)
        log.info("Detected language=%s emotion=%s for user %d", language, emotion, user_id)

        personality = (contact_settings.get("personality") or "default").lower()
        # Default replies should sound like an everyday personal chat, not a
        # formal business assistant. Professional tone is only explicit opt-in.
        use_romantic_voice = personality != "professional"
        system_prompt = build_system_prompt(use_romantic_voice)
        system_prompt += (
            "\\n\\nNATURAL CHAT STYLE (IMPORTANT):\\n"
            "Write like a real person casually messaging someone they know. "
            "Use simple everyday words, natural contractions where appropriate, "
            "and short varied sentences. Be warm and relaxed when the conversation "
            "is affectionate. Avoid corporate or customer-service language, formal "
            "introductions, polished essay-like paragraphs, excessive explanations, "
            "repeated apologies, generic assistant phrases, and unnecessary questions. "
            "Do not narrate what you are doing. Usually keep a reply to one or two "
            "natural sentences unless the person genuinely needs more detail."
        )

        # Always use the live Germany clock (including automatic daylight-saving changes).
        germany_now = datetime.now(ZoneInfo("Europe/Berlin"))
        germany_time = germany_now.strftime("%A, %d %B %Y, %H:%M")
        system_prompt += (
            "\n\nLIVE TIME REFERENCE:\n"
            f"Current local date and time in Germany (Europe/Berlin): {germany_time}. "
            "If asked for the time or date in Germany, use this exact value. "
            "Do not guess and do not use the sender's local time."
        )
        if voice_request and language != "pt":
            system_prompt += (
                "\n\nVOICE REPLY REQUIRED: Send this reply as an actual Telegram voice note. "
                "Write a short, affectionate, romantic, natural message with loving words that "
                "fits the conversation. Speak in the language explicitly requested by the sender "
                "(for example, if they ask for English, speak English); otherwise use the sender’s "
                "latest message language. "
                "Never say or imply that you cannot record, cannot send audio, cannot generate "
                "a voice message, or need to wait until a call. Never discuss AI, text-to-speech, "
                "recording limitations, or technology in this reply. Simply say something warm "
                "and loving that sounds natural when spoken. Do not claim it is a clone of the "
                "account owner's real voice."
            )
        dashboard_prompt = (settings.get("system_prompt") or "").strip()
        if dashboard_prompt:
            system_prompt += "\n\nAdditional dashboard instructions:\n" + dashboard_prompt

        custom_instructions = (contact_settings.get("custom_instructions") or "").strip()
        if custom_instructions:
            system_prompt += "\n\nContact-specific instructions:\n" + custom_instructions

        system_prompt += "\n\nEMOTIONAL CONTEXT:\n" + emotion_instruction(emotion)
        memories = await supabase_sync.get_conversation_memory(user_id)
        summary = await supabase_sync.get_conversation_summary(user_id)
        if summary:
            system_prompt += "\n\nPREVIOUS CONVERSATION SUMMARY (context only):\n" + summary
        if memories:
            system_prompt += "\n\nLONG-TERM MEMORIES (use only when relevant):\n- " + "\n- ".join(memories)

        if settings.get("language_mode") == "english":
            language_instruction = "Reply in natural English."
        else:
            language_instruction = (
                f"The sender's current conversation language is '{language}'. Reply in that language unless the latest incoming message clearly contains a different language. "
                "Do not switch languages because of names, emojis, quoted words, copied fragments, or an uncertain language guess. "
                "If the latest message is short or ambiguous, continue in the established language of this conversation. "
                "Understand the message fully, translating it internally if needed, then reply naturally and fluently in THAT SAME LANGUAGE. Never default to Portuguese or English just because "
                "of the account owner's profile. If the sender writes Vietnamese, answer in Vietnamese; if Spanish, answer in "
                "Spanish; if French, answer in French; if Arabic, answer in Arabic; and likewise for any other language you can "
                "understand. Do not include a translation unless the sender asks for one. Keep names and meaning accurate."
            )
        system_prompt += "\n\nIMPORTANT LANGUAGE RULE:\n" + language_instruction
        system_prompt += "\nKeep your reply natural, friendly, and conversational."

        # Supabase is the durable source of truth. SQLite is a fallback if the
        # cloud history request is temporarily unavailable.
        history = await supabase_sync.get_recent_messages(user_id, limit=max(CONTEXT_WINDOW, 20))
        if not history:
            history = await get_recent_messages(user_id, limit=max(CONTEXT_WINDOW, 20))

        # The current incoming message was saved before context retrieval.
        # Remove that final copy because it is passed separately below.
        if history and history[-1]["role"] == "user" and history[-1]["content"] == text:
            history = history[:-1]

        # Telegram's swipe-to-reply/quote feature identifies the exact message
        # the sender is answering. Give that quoted message explicit priority.
        replied = message.reply_to_message
        replied_text = ""
        if replied:
            replied_text = (replied.text or replied.caption or "").strip()
            if not replied_text:
                replied_text = "[The replied-to message contains media or no text.]"

        wrapped_text = text
        if replied_text:
            wrapped_text = (
                "The sender used Telegram's reply-to-message feature to respond to "
                "the following specific message. Answer their latest text in direct "
                "context of the quoted message. Do not confuse it with older messages.\n"
                f"<quoted_message>\n{replied_text}\n</quoted_message>\n"
                f"<sender_reply>\n{text}\n</sender_reply>"
            )
        wrapped = wrap_user_message(wrapped_text)

        try:
            # The OpenAI model is configured by OPENAI_MODEL in the cloud environment.
            reply_text = await generate_reply(system_prompt, history, wrapped)
        except Exception:
            log.exception("OpenAI reply generation failed for user %d", user_id)
            return

        # Check actual Telegram history before promising a picture again.
        # If this account already sent one, point the contact to that message.
        if picture_request:
            if picture_already_sent:
                picture_replies = {
                    "en": "I sent you a picture recently. It should be above in our chat.",
                    "pt": "Te enviei uma foto recentemente. Ela deve estar aqui na nossa conversa.",
                    "vi": "Bạn có thể xem bức ảnh mình đã gửi ở phía trên nhé 😊",
                    "es": "Puedes ver la foto que te envié más arriba 😊",
                    "fr": "Tu peux voir la photo que je t’ai envoyée juste au-dessus 😊",
                    "de": "Du kannst das Foto sehen, das ich dir oben geschickt habe 😊",
                    "it": "Puoi vedere la foto che ti ho mandato qui sopra 😊",
                    "nl": "Je kunt de foto zien die ik je hierboven heb gestuurd 😊",
                    "ru": "Посмотри фото, которое я отправила выше 😊",
                    "tr": "Sana yukarıda gönderdiğim fotoğrafı görebilirsin 😊",
                    "hi": "आप ऊपर मेरी भेजी हुई तस्वीर देख सकते हैं 😊",
                    "ar": "يمكنك رؤية الصورة التي أرسلتها لك أعلاه 😊",
                    "id": "Kamu bisa melihat foto yang sudah kukirim di atas 😊",
                    "th": "ดูรูปที่ฉันส่งให้ด้านบนได้เลยนะ 😊",
                    "ja": "上に送った写真を見てね 😊",
                    "ko": "위에 내가 보낸 사진을 확인해 봐 😊",
                    "zh-cn": "你可以看看我刚才在上面发给你的照片哦 😊",
                }
                reply_text = picture_replies.get(language, "I sent you a picture recently. It should be above in our chat.")
            else:
                picture_replies = {
                    "en": "I haven't sent you a picture here yet. I'll let you know when I can send one.",
                    "pt": "Ainda não te enviei uma foto por aqui. Te aviso quando puder enviar.",
                    "vi": "Khi nào rảnh một chút mình sẽ gửi cho bạn nhé 😊",
                    "es": "Te la enviaré en cuanto tenga un momentito 😊",
                    "fr": "Je te l’enverrai dès que j’aurai un petit moment 😊",
                    "de": "Ich schicke es dir, sobald ich kurz Zeit habe 😊",
                    "it": "Te la mando appena ho un momento 😊",
                    "nl": "Ik stuur hem zodra ik even tijd heb 😊",
                    "ru": "Я отправлю тебе, как только появится минутка 😊",
                    "tr": "Biraz fırsat bulur bulmaz sana göndereceğim 😊",
                    "hi": "थोड़ा समय मिलते ही मैं आपको भेज दूँगी 😊",
                    "ar": "سأرسلها لك عندما يتوفر لديّ بعض الوقت 😊",
                    "id": "Nanti kukirim begitu ada sedikit waktu ya 😊",
                    "th": "เดี๋ยวมีเวลาสักหน่อยแล้วจะส่งให้นะ 😊",
                    "ja": "少し時間ができたら送るね 😊",
                    "ko": "잠깐 시간 날 때 보내줄게 😊",
                    "zh-cn": "我有空的时候就发给你哦 😊",
                }
                reply_text = picture_replies.get(language, "I haven't sent you a picture here yet. I'll let you know when I can send one.")

        # A voice request is an invitation to start speaking, not a request
        # for the AI to explain audio limitations. Use a fixed acknowledgement
        # for English requests so a model-generated disclaimer can never be spoken.
        elif voice_request and language == "pt":
            reply_text = (
                "Eu não falo português. Só falo vietnamita. "
                "Estou usando o Google Tradutor para me comunicar com você."
            )
        elif voice_request and (
            re.search(r"\b(in\s+english|english\s+please|speak\s+english)\b", text, re.IGNORECASE)
            or language == "en"
        ):
            reply_text = "Okay, I'm talking. What would you like me to say?"

        # Enforce the no-repeated-nickname rule even if a model ignores its prompt.
        cleaned_reply = re.sub(r"(?i)\bmeu\s+amor\b", "", reply_text)
        cleaned_reply = re.sub(r"\s{2,}", " ", cleaned_reply).strip()
        cleaned_reply = re.sub(r"\s+([,.!?])", r"\1", cleaned_reply)
        cleaned_reply = re.sub(r"^[,!.?]+\s*", "", cleaned_reply).strip()
        if cleaned_reply != reply_text:
            log.info("Removed unwanted repeated pet name from reply for user %d.", user_id)
            reply_text = cleaned_reply

        # Wait exactly 60 seconds after composing the reply.
        delay_seconds = 60
        log.info("Waiting exactly %d seconds before replying to user %d (message id=%s).", delay_seconds, user_id, message.id)
        await asyncio.sleep(delay_seconds)

        # If a newer message arrived during the wait, let its handler answer
        # using the updated context instead of sending a stale/duplicate reply.
        try:
            async for latest_message in client.get_chat_history(user_id, limit=1):
                if latest_message.id > message.id:
                    log.info(
                        "Skipping stale reply for user %d: newer incoming message id=%s exists.",
                        user_id, latest_message.id
                    )
                    return
                break
        except Exception:
            log.exception("Could not check latest chat message for user %d; continuing.", user_id)

        # Check again so Pause Bot also cancels replies already waiting to send.
        if not await supabase_sync.is_enabled():
            log.info("Discarding queued reply for user %d because the bot was paused.", user_id)
            return

        # Only now appear online, show the typing/recording indicator, and mark
        # this conversation as read immediately before sending the reply.
        try:
            await client.invoke(raw.functions.account.UpdateStatus(offline=False))
        except Exception as exc:
            log.warning("Could not set account online before replying to user %d: %s", user_id, exc)

        action = ChatAction.RECORD_AUDIO if is_voice else ChatAction.TYPING
        try:
            await client.send_chat_action(user_id, action)
        except Exception as exc:
            log.warning("Could not send chat action to user %d; continuing: %s", user_id, exc)

        try:
            sent_successfully = await _send_reply(
                message,
                reply_text,
                as_voice=is_voice and not (voice_request and language == "pt"),
                language=language,
                voice_enabled=bool(settings.get("voice_enabled", False)) and not (voice_request and language == "pt"),
                force_voice=voice_request and language != "pt",
                voice_override=get_female_voice(language) if voice_request and language != "pt" else None,
            )
            if not sent_successfully:
                log.warning("Reply was not sent for user %d; leaving chat unread.", user_id)
                return
        except Exception:
            log.exception("Telegram failed to send reply for user %d, message id=%s", user_id, message.id)
            return

        # Only mark the conversation read after Telegram confirms the reply
        # was sent. A failed/abandoned reply must never mark the chat as seen.
        try:
            await client.read_chat_history(user_id)
            log.info("Marked Telegram chat as read after successful reply to user %d.", user_id)
        except Exception as exc:
            log.warning("Could not mark Telegram chat as read for user %d: %s", user_id, exc)

        await add_message(user_id, "assistant", reply_text)
        await supabase_sync.sync_message(
            user_id, user.first_name or str(user_id), user.username, "assistant", reply_text
        )

        # Maintain long-term memory and compact summaries in Supabase.
        try:
            from ai.features import extract_memories, summarize_conversation
            message_count = await supabase_sync.count_synced_messages(user_id)
            if message_count and message_count % 10 == 0:
                extended_history = await get_recent_messages(user_id, limit=30)
                await extract_memories(user_id, extended_history)
            if message_count and message_count % 20 == 0:
                extended_history = await get_recent_messages(user_id, limit=30)
                await summarize_conversation(user_id, extended_history, message_count)
        except Exception:
            log.exception("Conversation intelligence update failed for user %d", user_id)

        await supabase_sync.record_notification(
            user_id,
            "message_replied",
            {"emotion": emotion, "language": language, "message_preview": text[:250], "reply_preview": reply_text[:250]},
        )
        if emotion in ("sad", "angry", "worried"):
            await supabase_sync.record_notification(
                user_id, "emotional_attention", {"emotion": emotion, "message_preview": text[:300]}
            )

        username = f"@{user.username}" if user.username else user.first_name
        notification = (
            "🤖 Automatic reply sent\n"
            f"👤 From: {username} (ID: {user_id})\n"
            f"🌍 Language: {language}\n"
            f"💬 Message: {text[:300]}\n"
            f"📝 Reply: {reply_text[:300]}\n"
        )

        try:
            await client.send_message("me", notification)
        except Exception as exc:
            log.warning("Could not notify owner: %s", exc)

    @app.on_message(filters.private & filters.me & filters.outgoing & (filters.text | filters.caption))
    async def capture_owner_message(client: Client, message: Message):
        """Persist manually sent owner messages for the next incoming turn."""
        chat_id = message.chat.id
        owner_text = (message.text or message.caption or "").strip()
        if not owner_text:
            return
        try:
            recent = await supabase_sync.get_recent_messages(chat_id, limit=3)
            if not recent:
                recent = await get_recent_messages(chat_id, limit=3)
            # Avoid duplicating an automatic reply already saved by its send path.
            if recent and recent[-1].get("role") == "assistant" and recent[-1].get("content") == owner_text:
                return
            await add_message(chat_id, "assistant", owner_text)
            await supabase_sync.sync_message(
                chat_id, message.chat.first_name or str(chat_id),
                getattr(message.chat, "username", None), "assistant", owner_text
            )
            log.info("Saved owner outgoing message for chat %s (message id=%s).", chat_id, message.id)
            count = await supabase_sync.count_synced_messages(chat_id)
            if count and count % 10 == 0:
                from ai.features import extract_memories
                history = await supabase_sync.get_recent_messages(chat_id, limit=30)
                await extract_memories(chat_id, history)
            if count and count % 20 == 0:
                from ai.features import summarize_conversation
                history = await supabase_sync.get_recent_messages(chat_id, limit=30)
                await summarize_conversation(chat_id, history, count)
        except Exception:
            log.exception("Could not save owner outgoing message for chat %s", chat_id)

