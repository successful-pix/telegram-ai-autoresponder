"""
Create a Pyrogram session string for the Telegram account owner.

Run this ONLY on your own trusted computer:
    python session_export.py

The script asks Telegram for the login code and (if enabled) 2FA password
locally in the terminal. Never paste the generated string into chat, GitHub,
a screenshot, or a log. Add it directly as Railway variable SESSION_STRING.
"""

import asyncio
import getpass
import os

from pyrogram import Client


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Set {name} in your local environment first.")
    return value


async def main() -> None:
    api_id = int(required("TELEGRAM_API_ID"))
    api_hash = required("TELEGRAM_API_HASH")
    phone = required("TELEGRAM_PHONE")

    client = Client(
        name="telegram-session-export",
        api_id=api_id,
        api_hash=api_hash,
        in_memory=True,
        phone_number=phone,
    )

    await client.start()
    try:
        me = await client.get_me()
        session_string = await client.export_session_string()
        print("\nTelegram account authenticated.")
        print(f"Account: @{me.username}" if me.username else f"Account ID: {me.id}")
        print("\nCopy the session string below directly into Railway Variables")
        print("as SESSION_STRING. Treat it like your Telegram password.\n")
        print(session_string)
    finally:
        await client.stop()


if __name__ == "__main__":
    asyncio.run(main())
