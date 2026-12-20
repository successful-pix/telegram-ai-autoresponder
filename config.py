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

# Either cloud text provider may be configured. Gemini is tried first;
# OpenAI is the automatic fallback when Gemini is missing or unavailable.
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
if not GEMINI_API_KEY and not OPENAI_API_KEY:
    raise EnvironmentError("Set at least one text provider key: GEMINI_API_KEY or OPENAI_API_KEY.")

# Deepgram (optional)
DEEPGRAM_API_KEY: str = os.getenv("DEEPGRAM_API_KEY", "")
DEEPGRAM_MODEL: str = os.getenv("DEEPGRAM_MODEL", "nova-3")
DEEPGRAM_LANGUAGE: str = os.getenv("DEEPGRAM_LANGUAGE", "multi")
VOICE_ENABLED: bool = os.getenv("VOICE_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")


def _flag(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


# Voice replies
VOICE_REPLY_ENABLED: bool = _flag("VOICE_REPLY_ENABLED", "false")
TTS_VOICE: str = os.getenv("TTS_VOICE", "en-US-AriaNeural")

# Dialogue limits
CONTEXT_WINDOW: int = int(os.getenv("CONTEXT_WINDOW", "20"))
MAX_MESSAGES_PER_SESSION: int = int(os.getenv("MAX_MESSAGES_PER_SESSION", "6"))

# Paths
DATA_DIR: str = os.path.join(os.path.dirname(__file__), "data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH: str = os.path.join(DATA_DIR, "history.db")
SESSION_PATH: str = os.path.join(DATA_DIR, "ownbot")
