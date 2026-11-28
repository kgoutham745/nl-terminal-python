import unittest
from unittest.mock import patch

from nl_terminal.cli import TerminalApp
from nl_terminal.config import Settings


class TerminalAppTests(unittest.TestCase):
    def test_prefers_gemini_when_its_api_key_is_configured(self):
        settings = Settings(
            api_key="openai-key",
            gemini_api_key="gemini-key",
            gemini_model="gemini-test-model",
            api_url="https://api.example.test",
            model="openai-test-model",
            request_timeout=1,
            command_timeout=1,
            max_output_chars=100,
            powershell="powershell",
        )

        with (
            patch("nl_terminal.cli.GeminiPlanner") as gemini_planner,
            patch("nl_terminal.cli.OpenAICompatiblePlanner") as openai_planner,
            patch("nl_terminal.cli.PowerShellExecutor"),
        ):
            TerminalApp(settings)

        gemini_planner.assert_called_once_with("gemini-key", "gemini-test-model", 1)
        openai_planner.assert_not_called()


if __name__ == "__main__":
    unittest.main()
