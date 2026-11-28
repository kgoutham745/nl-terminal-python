from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExecutionResult:
    returncode: int
    output: str
    truncated: bool = False


class PowerShellExecutor:
    def __init__(
        self,
        executable: str,
        cwd: Path,
        timeout: float,
        max_output_chars: int,
    ) -> None:
        self.executable = executable
        self.cwd = cwd.resolve()
        self.timeout = timeout
        self.max_output_chars = max_output_chars

    def execute(self, command: str) -> ExecutionResult:
        destination = self._directory_change(command)
        if destination is not None:
            if not destination.is_dir():
                return ExecutionResult(1, f"Directory does not exist: {destination}")
            self.cwd = destination.resolve()
            return ExecutionResult(0, f"Working directory: {self.cwd}")

        try:
            script = (
                "$ErrorActionPreference = 'Stop'\n"
                f"{command}\n"
                "if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE }"
            )
            completed = subprocess.run(
                [
                    self.executable,
                    "-NoLogo",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    script,
                ],
                cwd=self.cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            output = _decode_output(exc.stdout) + _decode_output(exc.stderr)
            return ExecutionResult(
                124,
                f"Command timed out after {self.timeout:g} seconds.\n{output}".strip(),
            )
        except OSError as exc:
            raise RuntimeError(f"Could not start PowerShell: {exc}") from exc

        output = "\n".join(
            part for part in (completed.stdout.rstrip(), completed.stderr.rstrip()) if part
        )
        truncated = len(output) > self.max_output_chars
        if truncated:
            output = (
                output[: self.max_output_chars]
                + "\n... output truncated at "
                + f"{self.max_output_chars} characters."
            )
        return ExecutionResult(completed.returncode, output, truncated)

    def _directory_change(self, command: str) -> Path | None:
        match = re.fullmatch(
            r"\s*(?:cd|Set-Location)\s+(.+?)\s*",
            command,
            re.IGNORECASE,
        )
        if not match:
            return None
        raw_path = match.group(1).strip()
        if len(raw_path) >= 2 and raw_path[0] == raw_path[-1] and raw_path[0] in "\"'":
            raw_path = raw_path[1:-1]
        raw_path = raw_path.replace("''", "'")
        path = Path(raw_path)
        return path if path.is_absolute() else self.cwd / path


def _decode_output(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""
