"""
Async OpenAI client for cloud-hosted Telegram replies.

The worker uses the OpenAI Responses API. No local model server is required.
"""

from openai import AsyncOpenAI

from config import OPENAI_API_KEY, OPENAI_MODEL

_client = AsyncOpenAI(
    api_key=OPENAI_API_KEY,
    timeout=45.0,
    max_retries=2,
)


async def generate_reply(
    system_prompt: str,
    history: list[dict],
    user_message_wrapped: str,
    model: str | None = None,
) -> str:
    """Generate a concise reply with OpenAI's cloud API."""

    input_messages = list(history)
    input_messages.append({"role": "user", "content": user_message_wrapped})

    response = await _client.responses.create(
        model=model or OPENAI_MODEL,
        instructions=system_prompt,
        input=input_messages,
        max_output_tokens=350,
        reasoning={"effort": "none"},
        # Conversation history is already stored by this application.
        # Do not retain an additional copy as an OpenAI Response object.
        store=False,
    )

    content = (response.output_text or "").strip()
    if not content:
        raise RuntimeError("OpenAI returned an empty reply.")

    return content
