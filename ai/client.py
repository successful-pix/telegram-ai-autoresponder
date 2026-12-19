"""
Async Google Gemini client for cloud-hosted Telegram replies.
Conversation history is passed explicitly; no local model server is required.
"""

import logging

from google import genai
from google.genai import types

from config import GEMINI_API_KEY, GEMINI_MODEL

log = logging.getLogger(__name__)
_client = genai.Client(api_key=GEMINI_API_KEY)


async def generate_reply(
    system_prompt: str,
    history: list[dict],
    user_message_wrapped: str,
    model: str | None = None,
) -> str:
    """Generate a concise reply with Google's Gemini API."""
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

    response = await _client.aio.models.generate_content(
        model=model or GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=350,
            temperature=0.8,
        ),
    )

    content = (response.text or "").strip()
    if not content:
        raise RuntimeError("Gemini returned an empty reply.")
    return content
