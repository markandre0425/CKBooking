import os
from pathlib import Path


DEFAULT_DB_PATH = Path("/home/andre/CKBOOKING/ck_booking.db")
DB_PATH_ENV_NAME = "CKBOOKING_DB_PATH"


def get_db_path():
    """Returns the canonical booking database path for this repo."""
    return Path(os.environ.get(DB_PATH_ENV_NAME, str(DEFAULT_DB_PATH)))
