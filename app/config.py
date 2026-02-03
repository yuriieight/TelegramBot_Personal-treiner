import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    BOT_TOKEN: str
    DB_PATH: str

def _get_env(name: str, default: str = "") -> str:
    v = os.getenv(name, default)
    return (v or "").strip()

settings = Settings(
    BOT_TOKEN=_get_env("BOT_TOKEN"),
    DB_PATH=_get_env("DB_PATH", "gym_bot.sqlite3"),
)

if not settings.BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is empty. Put it into .env file.")
