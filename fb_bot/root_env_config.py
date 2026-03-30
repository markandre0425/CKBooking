from pathlib import Path

from dotenv import load_dotenv


ROOT_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def load_root_env_file(env_path=ROOT_ENV_PATH):
    """Loads the repo root .env file explicitly."""
    return load_dotenv(dotenv_path=env_path, override=True)
