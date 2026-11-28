import tempfile
import unittest
from pathlib import Path

from nl_terminal.executor import PowerShellExecutor


class ExecutorTests(unittest.TestCase):
    def test_cd_updates_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "child"
            destination.mkdir()
            executor = PowerShellExecutor("powershell", Path(directory), 1, 100)

            result = executor.execute("cd child")

            self.assertEqual(result.returncode, 0)
            self.assertEqual(executor.cwd, destination.resolve())

    def test_cd_rejects_missing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            executor = PowerShellExecutor("powershell", Path(directory), 1, 100)

            result = executor.execute("cd missing")

            self.assertEqual(result.returncode, 1)
            self.assertIn("Directory does not exist", result.output)


if __name__ == "__main__":
    unittest.main()
