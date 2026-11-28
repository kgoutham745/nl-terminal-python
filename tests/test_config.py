import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nl_terminal.config import Settings


class SettingsTests(unittest.TestCase):
    def test_loads_api_key_from_project_dotenv(self):
        original_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                Path(directory, ".env").write_text(
                    "NL_TERMINAL_API_KEY=test-key\n"
                    "GEMINI_API_KEY=gemini-test-key\n",
                    encoding="utf-8",
                )
                os.chdir(directory)
                with patch.dict(
                    os.environ,
                    {"NL_TERMINAL_POWERSHELL": "powershell"},
                    clear=True,
                ):
                    settings = Settings.from_env()
                    self.assertEqual(settings.api_key, "test-key")
                    self.assertEqual(settings.gemini_api_key, "gemini-test-key")
            finally:
                os.chdir(original_cwd)

    def test_existing_environment_value_overrides_dotenv(self):
        original_cwd = Path.cwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                Path(directory, ".env").write_text(
                    "NL_TERMINAL_API_KEY=file-key\n",
                    encoding="utf-8",
                )
                os.chdir(directory)
                with patch.dict(
                    os.environ,
                    {
                        "NL_TERMINAL_POWERSHELL": "powershell",
                        "NL_TERMINAL_API_KEY": "environment-key",
                    },
                    clear=True,
                ):
                    settings = Settings.from_env()
                    self.assertEqual(settings.api_key, "environment-key")
            finally:
                os.chdir(original_cwd)

    def test_loads_gemini_api_key_and_model_from_environment(self):
        with patch.dict(
            os.environ,
            {
                "NL_TERMINAL_POWERSHELL": "powershell",
                "GEMINI_API_KEY": "gemini-test-key",
                "GEMINI_MODEL": "gemini-test-model",
            },
            clear=True,
        ):
            settings = Settings.from_env()

        self.assertEqual(settings.gemini_api_key, "gemini-test-key")
        self.assertEqual(settings.gemini_model, "gemini-test-model")


if __name__ == "__main__":
    unittest.main()
