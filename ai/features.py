"""
Conversation intelligence helpers for Hoang's Telegram worker.
Only non-sensitive, useful conversational facts are retained.
"""

import json
import logging
import re

from ai.client import generate_reply

log = logging.getLogger(__name__)

_EMOTION_TERMS = {
    "sad": ("sad", "triste", "chateado", "chateada", "sozinho", "sozinha", "chorar", "saudade"),
    "angry": ("angry", "bravo", "brava", "raiva", "irritado", "irritada", "ódio"),
    "worried": ("worried", "preocupado", "preocupada", "medo", "ansioso", "ansiosa", "nervoso", "nervosa"),
    "happy": ("happy", "feliz", "alegre", "contente", "animado", "animada", "amor", "❤️", "😍"),
}

def detect_emotion(text: str) -> str:
    value = (text or "").lower()
    scores = {name: sum(1 for term in terms if term in value) for name, terms in _EMOTION_TERMS.items()}
    emotion, score = max(scores.items(), key=lambda item: item[1])
    return emotion if score else "neutral"


def emotion_instruction(emotion: str) -> str:
    return {
        "sad": "The sender may be sad. Respond with empathy and reassurance; do not minimize their feelings.",
        "angry": "The sender may be upset. Stay calm, acknowledge their concern, and do not escalate.",
        "worried": "The sender may be worried. Be gentle, clear, and reassuring without making promises.",
        "happy": "The sender sounds happy or affectionate. Match their positive energy naturally.",
    }.get(emotion, "Respond naturally to the sender's emotional tone.")


async def extract_memories(user_id: int, history: list[dict]) -> int:
    if not history:
        return 0
    prompt = (
        "Extract at most 4 stable, useful, non-sensitive facts the other person "
        "explicitly shared about themselves or their preferences. Do not infer. "
        "Never save passwords, verification codes, financial account details, "
        "precise addresses, health information, or intimate secrets. "
        "Return ONLY valid JSON: [{\"category\":\"preference\",\"memory\":\"...\",\"confidence\":0.8}]. "
        "If there are no suitable facts, return []."
    )
    try:
        raw = await generate_reply(prompt, history[-20:], "Review this conversation and extract suitable memories.")
        items = json.loads(raw)
        if not isinstance(items, list):
            return 0
        import supabase_sync
        saved = 0
        for item in items[:4]:
            if not isinstance(item, dict) or not isinstance(item.get("memory"), str):
                continue
            memory = item["memory"].strip()
            if len(memory) < 4 or len(memory) > 500:
                continue
            await supabase_sync.save_conversation_memory(
                user_id,
                str(item.get("category", "general")),
                memory,
                float(item.get("confidence", 0.7)),
            )
            saved += 1
        return saved
    except Exception:
        log.exception("Long-term memory extraction failed for user %d", user_id)
        return 0


async def summarize_conversation(user_id: int, history: list[dict], message_count: int) -> str:
    if not history:
        return ""
    prompt = (
        "Create a compact factual conversation memory for future replies. "
        "Include stable preferences, relationship context, open questions, and plans "
        "that were explicitly discussed. Exclude speculation and sensitive data. "
        "Do not write a reply to the person. Return only the summary."
    )
    try:
        summary = await generate_reply(prompt, history[-30:], "Summarize the conversation so far.")
        import supabase_sync
        await supabase_sync.save_conversation_summary(user_id, summary, message_count)
        return summary
    except Exception:
        log.exception("Conversation summary failed for user %d", user_id)
        return ""
