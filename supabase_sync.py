"""
Supabase bridge for the Telegram worker.

Uses the Supabase PostgREST API with the service-role key stored only in Railway.
Never log credentials or message contents.
"""

import asyncio
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

log = logging.getLogger(__name__)

BASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SERVICE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

# Fail closed: the worker cannot send automatic replies until it has loaded
# the owner's current setting from Supabase.
ENABLED = False
_SETTINGS_CACHE = {
    "enabled": False,
    "system_prompt": "",
    "language_mode": "auto",
    "voice_enabled": False,
}
_LAST_COMMAND_ID = 0


def configured() -> bool:
    return bool(BASE_URL and SERVICE_KEY)


def _request_sync(method: str, path: str, payload=None, prefer: str | None = None):
    if not configured():
        return None
    url = f"{BASE_URL}/rest/v1/{path.lstrip('/')}"
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "apikey": SERVICE_KEY,
        "Authorization": f"Bearer {SERVICE_KEY}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read(500).decode("utf-8", errors="replace")
        log.error("Supabase request failed (%s %s): HTTP %s: %s", method, path, exc.code, detail)
        return None
    except Exception as exc:
        log.warning("Supabase request failed (%s %s): %s", method, path, exc)
        return None


async def request(method: str, path: str, payload=None, prefer: str | None = None):
    return await asyncio.to_thread(_request_sync, method, path, payload, prefer)


async def refresh_settings() -> dict:
    global _SETTINGS_CACHE, ENABLED
    rows = await request(
        "GET",
        "bot_settings?select=enabled,system_prompt,language_mode,voice_enabled&order=id.asc&limit=1",
    )
    if rows:
        _SETTINGS_CACHE = {**_SETTINGS_CACHE, **rows[0]}
        ENABLED = bool(_SETTINGS_CACHE.get("enabled", False))
    return dict(_SETTINGS_CACHE)


async def get_settings() -> dict:
    return dict(_SETTINGS_CACHE)


async def update_status(state: str, details: dict | None = None):
    if not configured():
        return
    payload = {
        "state": state,
        "last_seen_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "details": details or {},
    }
    await request("PATCH", "bot_status?id=eq.1", payload, "return=minimal")


async def heartbeat_loop():
    if not configured():
        log.warning("Supabase bridge disabled: SUPABASE_URL or service key missing.")
        return
    while True:
        try:
            await refresh_settings()
            state = "online" if await is_enabled() else "paused"
            await update_status(state, {"worker": "TelegramAssistant"})
        except Exception:
            log.exception("Supabase heartbeat failed")
        await asyncio.sleep(30)


async def command_loop():
    global ENABLED, _SETTINGS_CACHE, _LAST_COMMAND_ID
    if not configured():
        return
    while True:
        try:
            rows = await request(
                "GET",
                "bot_commands?select=id,command,status&status=eq.pending&order=id.asc&limit=10",
            )
            for item in rows or []:
                command_id = int(item["id"])
                if command_id <= _LAST_COMMAND_ID:
                    continue
                await request(
                    "PATCH",
                    f"bot_commands?id=eq.{command_id}&status=eq.pending",
                    {"status": "processing"},
                    "return=minimal",
                )
                command = item["command"]
                if command == "pause":
                    ENABLED = False
                    _SETTINGS_CACHE["enabled"] = False
                    result = "Worker paused."
                elif command == "resume":
                    ENABLED = True
                    _SETTINGS_CACHE["enabled"] = True
                    result = "Worker resumed."
                elif command == "restart":
                    result = "Restart command received. Use Railway's restart action to restart the worker safely."
                    await request(
                        "PATCH",
                        f"bot_commands?id=eq.{command_id}",
                        {"status": "failed", "completed_at": datetime.now(timezone.utc).isoformat(), "result": result},
                        "return=minimal",
                    )
                    _LAST_COMMAND_ID = max(_LAST_COMMAND_ID, command_id)
                    continue
                else:
                    result = "Unsupported command."
                await request(
                    "PATCH",
                    f"bot_commands?id=eq.{command_id}",
                    {"status": "completed", "completed_at": datetime.now(timezone.utc).isoformat(), "result": result},
                    "return=minimal",
                )
                await update_status("online" if ENABLED else "paused")
                _LAST_COMMAND_ID = max(_LAST_COMMAND_ID, command_id)
        except Exception:
            log.exception("Supabase command polling failed")
        await asyncio.sleep(5)


async def is_enabled() -> bool:
    settings = await get_settings()
    return bool(ENABLED and settings.get("enabled", False))


async def sync_message(user_id: int, display_name: str, username: str | None, role: str, content: str):
    if not configured():
        return
    safe_id = urllib.parse.quote(str(user_id), safe="")
    existing = await request(
        "GET",
        f"conversations?select=id&telegram_user_id=eq.{safe_id}&limit=1",
    )
    now = datetime.now(timezone.utc).isoformat()
    if existing:
        conversation_id = existing[0]["id"]
        await request(
            "PATCH",
            f"conversations?id=eq.{conversation_id}",
            {"display_name": display_name, "username": username, "last_message_at": now},
            "return=minimal",
        )
    else:
        created = await request(
            "POST",
            "conversations",
            {"telegram_user_id": str(user_id), "display_name": display_name, "username": username, "last_message_at": now},
            "return=representation",
        )
        if not created:
            return
        conversation_id = created[0]["id"]
    await request(
        "POST",
        "messages",
        {"conversation_id": conversation_id, "role": role, "content": content},
        "return=minimal",
    )


# ---------------------------------------------------------------------------
# Conversation intelligence: per-contact controls, long-term memory,
# summaries, and dashboard notification events.
# ---------------------------------------------------------------------------

async def get_recent_messages(user_id: int, limit: int = 20) -> list[dict]:
    """Load durable conversation history from Supabase, oldest first."""
    safe_id = urllib.parse.quote(str(user_id), safe="")
    conversations = await request(
        "GET",
        f"conversations?select=id&telegram_user_id=eq.{safe_id}&limit=1",
    )
    if not conversations:
        return []
    conversation_id = urllib.parse.quote(str(conversations[0]["id"]), safe="")
    rows = await request(
        "GET",
        f"messages?select=id,role,content&conversation_id=eq.{conversation_id}&order=id.desc&limit={int(limit)}",
    )
    return [
        {"role": row.get("role"), "content": row.get("content", "")}
        for row in reversed(rows or [])
        if row.get("role") in ("user", "assistant") and isinstance(row.get("content"), str)
    ]


async def get_contact_settings(user_id: int) -> dict:
    rows = await request(
        "GET",
        f"contact_settings?select=*&telegram_user_id=eq.{urllib.parse.quote(str(user_id), safe='')}&limit=1",
    )
    return rows[0] if rows else {
        "personality": "default",
        "custom_instructions": "",
        "human_takeover": False,
        "ai_enabled": True,
        "notifications_enabled": True,
    }


async def get_conversation_memory(user_id: int, limit: int = 12) -> list[str]:
    rows = await request(
        "GET",
        f"conversation_memories?select=category,memory&telegram_user_id=eq.{urllib.parse.quote(str(user_id), safe='')}&order=updated_at.desc&limit={int(limit)}",
    )
    return [f"{row.get('category', 'general')}: {row.get('memory', '')}" for row in (rows or []) if row.get("memory")]


async def save_conversation_memory(user_id: int, category: str, memory: str, confidence: float = 0.7):
    memory = (memory or "").strip()[:500]
    category = (category or "general").strip()[:60]
    if not memory:
        return
    await request(
        "POST",
        "conversation_memories",
        {
            "telegram_user_id": str(user_id),
            "category": category,
            "memory": memory,
            "confidence": max(0.0, min(1.0, float(confidence))),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        "resolution=merge-duplicates,return=minimal",
    )


async def get_conversation_summary(user_id: int) -> str:
    rows = await request(
        "GET",
        f"conversation_summaries?select=summary&telegram_user_id=eq.{urllib.parse.quote(str(user_id), safe='')}&limit=1",
    )
    return rows[0].get("summary", "") if rows else ""


async def save_conversation_summary(user_id: int, summary: str, message_count: int):
    await request(
        "POST",
        "conversation_summaries",
        {
            "telegram_user_id": str(user_id),
            "summary": (summary or "")[:5000],
            "message_count": int(message_count),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        "resolution=merge-duplicates,return=minimal",
    )


async def count_synced_messages(user_id: int) -> int:
    safe_id = urllib.parse.quote(str(user_id), safe="")
    conversations = await request(
        "GET",
        f"conversations?select=id&telegram_user_id=eq.{safe_id}&limit=1",
    )
    if not conversations:
        return 0
    rows = await request(
        "GET",
        f"messages?select=id&conversation_id=eq.{conversations[0]['id']}",
    )
    return len(rows or [])


async def record_notification(user_id: int, event_type: str, payload: dict):
    contact = await get_contact_settings(user_id)
    if not contact.get("notifications_enabled", True):
        return
    await request(
        "POST",
        "notification_events",
        {
            "telegram_user_id": str(user_id),
            "event_type": event_type[:80],
            "payload": payload,
        },
        "return=minimal",
    )
