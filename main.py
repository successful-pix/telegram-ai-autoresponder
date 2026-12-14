"""
Entry point — boots Pyrogram, initialises the DB, registers handlers.

Authentication safety:
- Reuse the persistent Pyrogram session file, or provide SESSION_STRING.
- Never request a fresh Telegram login code automatically on every restart.
"""

import asyncio
import logging
import os

from pyrogram import Client
from pyrogram.errors import FloodWait

import config
from db.manager import init_db
from handlers import message_handler
import supabase_sync

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)


async def main() -> None:
    log.info("Initialising database …")
    await init_db()

    session_string = os.getenv("SESSION_STRING", "").strip()
    session_file = config.SESSION_PATH + ".session"

    if not session_string and not os.path.isfile(session_file):
        raise RuntimeError(
            "Telegram session is missing. The worker will not request another "
            "login code automatically. Restore the persistent file "
            f"'{session_file}' or set SESSION_STRING in Railway Variables."
        )

    client_options = {
        "api_id": config.API_ID,
        "api_hash": config.API_HASH,
    }

    if session_string:
        log.info("Using Telegram SESSION_STRING authentication.")
        app = Client(
            name="telegram-userbot",
            session_string=session_string,
            **client_options,
        )
    else:
        log.info("Reusing existing Telegram session file: %s", session_file)
        app = Client(
            name=config.SESSION_PATH,
            **client_options,
        )

    message_handler.register(app)

    log.info("Starting userbot …")
    try:
        async with app:
            log.info("Userbot is online. Listening for private messages.")
            heartbeat = asyncio.create_task(supabase_sync.heartbeat_loop())
            commands = asyncio.create_task(supabase_sync.command_loop())
            try:
                await asyncio.Event().wait()
            finally:
                heartbeat.cancel()
                commands.cancel()
                await asyncio.gather(heartbeat, commands, return_exceptions=True)
                await supabase_sync.update_status("offline")
    except FloodWait as exc:
        log.error(
            "Telegram rate-limited authentication. Wait %s seconds before "
            "attempting any manual login. The worker will not retry login "
            "or request another code.",
            exc.value,
        )
        raise


if __name__ == "__main__":
    asyncio.run(main())
