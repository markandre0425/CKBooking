import os
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from root_env_config import load_root_env_file


class RootEnvConfigTest(unittest.TestCase):
    def test_loads_explicit_root_env_file_and_overrides_existing_value(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_path = Path(tmpdir) / ".env"
            env_path.write_text("TELEGRAM_BOT_TOKEN=root-token\n", encoding="utf-8")

            original = os.environ.get("TELEGRAM_BOT_TOKEN")
            os.environ["TELEGRAM_BOT_TOKEN"] = ""
            try:
                load_root_env_file(env_path)
                self.assertEqual(os.environ.get("TELEGRAM_BOT_TOKEN"), "root-token")
            finally:
                if original is None:
                    os.environ.pop("TELEGRAM_BOT_TOKEN", None)
                else:
                    os.environ["TELEGRAM_BOT_TOKEN"] = original

    def test_scoped_scripts_no_longer_embed_live_token_literals(self):
        reminders_path = Path(__file__).resolve().parents[1] / "reminders.py"
        group_bot_path = Path(__file__).resolve().parent / "refactored-group-bot-enhanced.py"

        reminders_text = reminders_path.read_text(encoding="utf-8")
        group_bot_text = group_bot_path.read_text(encoding="utf-8")

        self.assertNotIn('BOT_TOKEN = "8283654864:', reminders_text)
        self.assertNotIn('BOT_TOKEN = "8283654864:', group_bot_text)
        self.assertNotIn('FB_PAGE_ACCESS_TOKEN = "EAAN', group_bot_text)

    def test_healthcheck_uses_bot_env_loader_instead_of_root_env_path(self):
        healthcheck_path = Path(__file__).resolve().parent / "scripts" / "healthcheck.py"
        healthcheck_text = healthcheck_path.read_text(encoding="utf-8")

        self.assertIn("load_bot_env_file", healthcheck_text)
        self.assertNotIn('/home/andre/CKBOOKING/.env', healthcheck_text)

    def test_root_gitignore_covers_runtime_artifacts(self):
        gitignore_path = Path(__file__).resolve().parents[1] / ".gitignore"
        gitignore_text = gitignore_path.read_text(encoding="utf-8")

        for pattern in [".env", "*.db", "*.log", "__pycache__/", "*.pyc", ".worktrees/"]:
            self.assertIn(pattern, gitignore_text)

    def test_root_readme_mentions_current_repo_layout(self):
        readme_path = Path(__file__).resolve().parents[1] / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")

        self.assertIn("fb_bot/", readme_text)
        self.assertIn("fb_post/", readme_text)
        self.assertIn("fb_post/fb_poster.py", readme_text)
        self.assertNotIn("python3 fb_poster.py --generate-week", readme_text)


if __name__ == "__main__":
    unittest.main()
