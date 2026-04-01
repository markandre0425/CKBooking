import os
from pathlib import Path
from dotenv import load_dotenv

# Canonical paths for the two distinct env layers in this repo.
BOT_ENV_PATH = Path(__file__).resolve().parent / ".env"
ROOT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_bot_env_file(env_path=BOT_ENV_PATH):
    """Loads the bot's colocated .env file explicitly.
    Colocated env is the master for fb_bot runtime.
    """
    if not env_path.exists():
        print(f"⚠️ Warning: Bot-local .env not found at {env_path}")
        return False
    return load_dotenv(dotenv_path=env_path, override=True)


def load_root_env_file(env_path=ROOT_ENV_PATH):
    """Loads the root-level .env file explicitly.
    Used by utility scripts that live at the repo root.
    """
    if not env_path.exists():
        print(f"⚠️ Warning: Root .env not found at {env_path}")
        return False
    return load_dotenv(dotenv_path=env_path, override=True)


def require_env_vars(var_names, context_name="fb_bot runtime"):
    """Raises a clear error when required environment variables are missing."""
    missing = [name for name in var_names if not os.environ.get(name)]
    if missing:
        error_msg = f"❌ CRITICAL CONFIG ERROR: Missing required environment variables in {context_name}: {', '.join(missing)}"
        print(error_msg)
        raise RuntimeError(error_msg)
