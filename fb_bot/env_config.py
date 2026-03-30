import os
from pathlib import Path

from dotenv import load_dotenv


BOT_ENV_PATH = Path(__file__).with_name(".env")


def load_bot_env_file(env_path=BOT_ENV_PATH):
    """Loads the bot's colocated .env file explicitly."""
    return load_dotenv(dotenv_path=env_path, override=True)


def require_env_vars(var_names, context_name="fb_bot runtime"):
    """Raises a clear error when required environment variables are missing."""
    missing = [name for name in var_names if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            f"Missing required environment variables in {context_name}: {', '.join(missing)}"
        )
