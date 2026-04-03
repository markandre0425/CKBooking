import os
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from env_config import load_bot_env_file, require_env_vars


class EnvConfigTest(unittest.TestCase):
    def test_loads_explicit_env_file_and_overrides_empty_existing_value(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text("FB_APP_SECRET=test-secret\n", encoding="utf-8")

            original = os.environ.get("FB_APP_SECRET")
            os.environ["FB_APP_SECRET"] = ""
            try:
                load_bot_env_file(env_path)
                self.assertEqual(os.environ.get("FB_APP_SECRET"), "test-secret")
            finally:
                if original is None:
                    os.environ.pop("FB_APP_SECRET", None)
                else:
                    os.environ["FB_APP_SECRET"] = original

    def test_require_env_vars_raises_when_fb_app_secret_is_missing(self):
        original = os.environ.get("FB_APP_SECRET")
        os.environ.pop("FB_APP_SECRET", None)
        try:
            with self.assertRaises(RuntimeError):
                require_env_vars(["FB_APP_SECRET"], context_name="fb_bot runtime")
        finally:
            if original is not None:
                os.environ["FB_APP_SECRET"] = original


if __name__ == "__main__":
    unittest.main()
