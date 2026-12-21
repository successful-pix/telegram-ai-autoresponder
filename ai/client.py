"""
Dual-provider async text client for Telegram replies.
Gemini is preferred; OpenAI automatically takes over if Gemini is not
configured or its request fails.
"""

import logging
import base64

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
)

log = logging.getLogger(__name__)

_gemini_client = None
_openai_client = None

if GEMINI_API_KEY:
    from google import genai
    from google.genai import types
    _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
else:
    types = None

if OPENAI_API_KEY:
    from openai import AsyncOpenAI
    _openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)


def _history_as_text(history: list[dict], user_message_wrapped: str) -> str:
    parts = []
    for item in history:
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant", "model") and isinstance(content, str):
            label = "Contact" if role == "user" else "Hoang"
            parts.append(f"{label}: {content}")
    parts.append(f"Contact: {user_message_wrapped}")
    return "\n".join(parts)


async def generate_reply(
    system_prompt: str,
    history: list[dict],
    user_message_wrapped: str,
    model: str | None = None,
) -> str:
    """Generate with Gemini first and automatically fall back to OpenAI."""
    errors = []

    if _gemini_client is not None:
        try:
            contents = []
            for item in history:
                role = item.get("role")
                content = item.get("content")
                if role not in ("user", "assistant", "model") or not isinstance(content, str):
                    continue
                contents.append({
                    "role": "model" if role in ("assistant", "model") else "user",
                    "parts": [{"text": content}],
                })
            contents.append({"role": "user", "parts": [{"text": user_message_wrapped}]})

            response = await _gemini_client.aio.models.generate_content(
                model=model or GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=350,
                    temperature=0.8,
                ),
            )
            answer = (response.text or "").strip()
            if answer:
                return answer
            raise RuntimeError("Gemini returned an empty reply.")
        except Exception as exc:
            log.exception("Gemini failed; trying OpenAI fallback.")
            errors.append(f"Gemini: {type(exc).__name__}: {exc}")

    if _openai_client is not None:
        try:
            response = await _openai_client.chat.completions.create(
                model=model or OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": _history_as_text(history, user_message_wrapped)},
                ],
                max_tokens=350,
                temperature=0.8,
            )
            answer = (response.choices[0].message.content or "").strip()
            if answer:
                return answer
            raise RuntimeError("OpenAI returned an empty reply.")
        except Exception as exc:
            log.exception("OpenAI fallback also failed.")
            errors.append(f"OpenAI: {type(exc).__name__}: {exc}")

    raise RuntimeError("All configured AI providers failed. " + " | ".join(errors))


async def analyze_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """Describe an image and transcribe visible text using configured vision providers."""
    prompt = ("Inspect this image carefully. Describe its visible contents and read all legible text exactly in its original language and script. Recognize Vietnamese, Portuguese, and other languages. Identify the language and give a concise English translation of visible text. Do not guess unclear details.")
    errors = []
    if _gemini_client is not None:
        try:
            part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            response = await _gemini_client.aio.models.generate_content(model=GEMINI_MODEL, contents=[prompt, part], config=types.GenerateContentConfig(max_output_tokens=700, temperature=0.2))
            result = (response.text or "").strip()
            if result:
                return result
            raise RuntimeError("Gemini returned an empty image description.")
        except Exception as exc:
            log.exception("Gemini image analysis failed; trying OpenAI vision.")
            errors.append(f"Gemini vision: {type(exc).__name__}: {exc}")
    if _openai_client is not None:
        try:
            encoded = base64.b64encode(image_bytes).decode("ascii")
            response = await _openai_client.chat.completions.create(model=OPENAI_MODEL, messages=[{"role": "user", "content": [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}", "detail": "high"}}]}], max_tokens=700, temperature=0.2)
            result = (response.choices[0].message.content or "").strip()
            if result:
                return result
            raise RuntimeError("OpenAI returned an empty image description.")
        except Exception as exc:
            log.exception("OpenAI image analysis failed.")
            errors.append(f"OpenAI vision: {type(exc).__name__}: {exc}")
    raise RuntimeError("All configured vision providers failed. " + " | ".join(errors))
