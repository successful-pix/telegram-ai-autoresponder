"""
Async wrapper around the OpenRouter API using the OpenAI-compatible SDK.
"""

from openai import AsyncOpenAI
from config import OPENROUTER_API_KEY, OPENROUTER_MODEL

_client = AsyncOpenAI(
    api_key=OPENROUTER_API_KEY,
    base_url="https://openrouter.ai/api/v1",
)


async def generate_reply(
    system_prompt: str,
    history: list[dict],
    user_message_wrapped: str,
    model: str | None = None,
) -> str:
    """
    Send a request to OpenRouter and return the assistant's reply.
    """

    messages = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message_wrapped})

    response = await _client.chat.completions.create(
        model=model or OPENROUTER_MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=512,
    )

    content = response.choices[0].message.content
    return (content or "").strip()
