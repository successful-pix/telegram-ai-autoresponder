"""
Async client for a local Ollama model using its OpenAI-compatible API.
No OpenRouter account or API key is required.
"""

from openai import AsyncOpenAI
from config import OLLAMA_BASE_URL, OLLAMA_MODEL

_client = AsyncOpenAI(
    api_key="ollama",
    base_url=OLLAMA_BASE_URL,
)


async def generate_reply(
    system_prompt: str,
    history: list[dict],
    user_message_wrapped: str,
    model: str | None = None,
) -> str:
    """Generate a reply using the local Ollama model."""

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message_wrapped})

    response = await _client.chat.completions.create(
        model=model or OLLAMA_MODEL,
        messages=messages,
        temperature=0.3,
        max_tokens=256,
    )

    content = response.choices[0].message.content
    return (content or "").strip()
