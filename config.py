```python
import os
from dotenv import load_dotenv

load_dotenv()


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise EnvironmentError(f"Required environment variable '{name}' is not set.")
    return value


# Telegram
API_ID: int = int(_require("TELEGRAM_API_ID"))
API_HASH: str = _require("TELEGRAM_API_HASH")
PHONE: str = _require("TELEGRAM_PHONE")

# OpenRouter
OPENROUTER_API_KEY: str = _require("OPENROUTER_API_KEY")
OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "openrouter/free")

# Deepgram (optional)
DEEPGRAM_API_KEY: str = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_MODEL: str = os.getenv("DEEPGRAM_MODEL", "nova-2")
DEEPGRAM_LANGUAGE: str = os.getenv("DEEPGRAM_LANGUAGE", "ru")
VOICE_ENABLED: bool = bool(DEEPGRAM_API_KEY)


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


# Voice replies
VOICE_REPLY_ENABLED: bool = _flag("VOICE_REPLY_ENABLED", "false")
TTS_VOICE: str = os.getenv("TTS_VOICE", "en-US-AriaNeural")

# Dialogue limits
CONTEXT_WINDOW: int = int(os.getenv("CONTEXT_WINDOW", "6"))
MAX_MESSAGES_PER_SESSION: int = int(os.getenv("MAX_MESSAGES_PER_SESSION", "6"))

# Paths
DATA_DIR: str = os.path.join(os.path.dirname(__file__), "data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH: str = os.path.join(DATA_DIR, "history.db")
SESSION_PATH: str = os.path.join(DATA_DIR, "ownbot")
```
