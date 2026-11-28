from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    api_key: str | None
    gemini_api_key: str | None
    gemini_model: str
    api_url: str
    model: str
    request_timeout: float
    command_timeout: float
    max_output_chars: int
    powershell: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(Path.cwd() / ".env", override=False)
        powershell = (
            os.getenv("NL_TERMINAL_POWERSHELL")
            or shutil.which("pwsh")
            or shutil.which("powershell")
        )
        if not powershell:
            raise RuntimeError(
                "PowerShell was not found. Install PowerShell or set "
                "NL_TERMINAL_POWERSHELL to its executable."
            )

        return cls(
            api_key=os.getenv("NL_TERMINAL_API_KEY"),
            gemini_api_key=os.getenv("GEMINI_API_KEY"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            api_url=os.getenv(
                "NL_TERMINAL_API_URL",
                "https://api.openai.com/v1/chat/completions",
            ),
            model=os.getenv("NL_TERMINAL_MODEL", "gpt-4o-mini"),
            request_timeout=_positive_float("NL_TERMINAL_REQUEST_TIMEOUT", 30.0),
            command_timeout=_positive_float("NL_TERMINAL_COMMAND_TIMEOUT", 120.0),
            max_output_chars=_positive_int("NL_TERMINAL_MAX_OUTPUT_CHARS", 20_000),
            powershell=str(Path(powershell)),
        )


def _positive_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number.") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive number.")
    return parsed


def _positive_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return parsed
