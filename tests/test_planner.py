import io
import json
import urllib.error
import unittest
from unittest.mock import patch

from nl_terminal.planner import (
    GeminiPlanner,
    LocalPlanner,
    OpenAICompatiblePlanner,
    PlannerError,
)


class LocalPlannerTests(unittest.TestCase):
    def setUp(self):
        self.planner = LocalPlanner()

    def test_recursively_finds_python_files(self):
        plan = self.planner.plan("Find all Python files recursively", [])
        self.assertIsNotNone(plan)
        self.assertIn("-Recurse", plan.command)
        self.assertIn("*.py", plan.command)

    def test_escapes_folder_name_for_powershell(self):
        plan = self.planner.plan("Create a folder called Bob's files", [])
        self.assertIsNotNone(plan)
        self.assertIn("Bob''s files", plan.command)

    def test_limits_requested_largest_file_count(self):
        plan = self.planner.plan("Show the top 500 largest files here", [])
        self.assertIsNotNone(plan)
        self.assertIn("-First 100", plan.command)

    def test_runs_script_created_earlier(self):
        create = self.planner.plan(
            "Create a Python script that prints Hello World", []
        )
        self.assertIsNotNone(create)
        self.assertEqual(create.created_file, "hello.py")
        self.planner.remember_created_script(create.created_file)

        run = self.planner.plan("Run the script we just created", [])

        self.assertIsNotNone(run)
        self.assertEqual(run.command, "py 'hello.py'")

    def test_returns_none_for_unmatched_request(self):
        self.assertIsNone(self.planner.plan("Explain a poem", []))


class OpenAICompatiblePlannerTests(unittest.TestCase):
    def test_http_error_includes_provider_details(self):
        response_body = (
            b'{"error":{"message":"Quota exceeded","type":"insufficient_quota",'
            b'"code":"insufficient_quota"}}'
        )
        http_error = urllib.error.HTTPError(
            "https://api.example.test",
            429,
            "Too Many Requests",
            None,
            io.BytesIO(response_body),
        )
        planner = OpenAICompatiblePlanner(
            "test-key",
            "https://api.example.test",
            "test-model",
            1,
        )

        with patch("urllib.request.urlopen", side_effect=http_error):
            with self.assertRaises(PlannerError) as raised:
                planner.plan("go to parent folder", [])

        message = str(raised.exception)
        self.assertIn("HTTP 429", message)
        self.assertIn("Quota exceeded", message)
        self.assertIn("insufficient_quota", message)
        self.assertIn("billing", message)


class GeminiPlannerTests(unittest.TestCase):
    def test_sends_gemini_request_and_parses_plan(self):
        response_body = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": '{"command":"Get-Location",'
                                '"explanation":"Show the current directory."}'
                            }
                        ]
                    }
                }
            ]
        }
        planner = GeminiPlanner("test-key", "gemini-test-model", 1)

        with patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.return_value = json.dumps(
                response_body
            ).encode()
            plan = planner.plan(
                "Where am I?",
                [{"role": "assistant", "content": "Previous answer."}],
            )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data)
        self.assertIn(
            "/models/gemini-test-model:generateContent?key=test-key",
            request.full_url,
        )
        self.assertEqual(payload["contents"][0]["role"], "model")
        self.assertEqual(payload["contents"][-1]["parts"][0]["text"], "Where am I?")
        self.assertEqual(plan.command, "Get-Location")
        self.assertEqual(plan.explanation, "Show the current directory.")


if __name__ == "__main__":
    unittest.main()
