from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from . import __version__
from .config import Settings
from .executor import PowerShellExecutor
from .planner import (
    GeminiPlanner,
    LocalPlanner,
    OpenAICompatiblePlanner,
    Plan,
    PlannerError,
)


class TerminalApp:
    def __init__(self, settings: Settings, ai_enabled: bool = True) -> None:
        self.settings = settings
        self.local_planner = LocalPlanner()
        if not ai_enabled:
            self.ai_planner = None
        elif settings.gemini_api_key:
            self.ai_planner = GeminiPlanner(
                settings.gemini_api_key,
                settings.gemini_model,
                settings.request_timeout,
            )
        elif settings.api_key:
            self.ai_planner = OpenAICompatiblePlanner(
                settings.api_key,
                settings.api_url,
                settings.model,
                settings.request_timeout,
            )
        else:
            self.ai_planner = None
        self.executor = PowerShellExecutor(
            settings.powershell,
            Path.cwd(),
            settings.command_timeout,
            settings.max_output_chars,
        )
        self.history: list[dict[str, str]] = []

    def handle(self, request: str) -> bool:
        stripped = request.strip()
        if not stripped:
            return True
        if stripped.lower() in {"exit", "quit"}:
            return False
        if stripped.lower() == ":pwd":
            print(self.executor.cwd)
            return True

        try:
            plan = self.local_planner.plan(stripped, self.history)
            if plan is None and self.ai_planner is not None:
                plan = self.ai_planner.plan(stripped, self.history)
            elif plan is None:
                print(
                    "I couldn't match that request locally. Configure "
                    "GEMINI_API_KEY or NL_TERMINAL_API_KEY to enable AI planning."
                )
                return True
        except PlannerError as exc:
            print(f"Planning error: {exc}", file=sys.stderr)
            return True

        if not plan.command:
            print(plan.explanation)
            return True

        print(f"\n{plan.explanation}\n")
        print(f"PowerShell: {plan.command}")
        if _is_high_impact(plan.command):
            print("Warning: this command may make significant or irreversible changes.")
            confirmation = input("Type 'yes' to approve this command: ").strip().lower()
            if confirmation != "yes":
                print("Cancelled.")
                self._remember(stripped, plan, "Cancelled by user.")
                return True
        elif input("Run this command? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Cancelled.")
            self._remember(stripped, plan, "Cancelled by user.")
            return True

        try:
            result = self.executor.execute(plan.command)
        except RuntimeError as exc:
            print(f"Execution error: {exc}", file=sys.stderr)
            self._remember(stripped, plan, str(exc))
            return True
        if result.output:
            print(result.output)
        print(f"[exit code: {result.returncode}]")
        if result.returncode == 0 and plan.created_file:
            self.local_planner.remember_created_script(plan.created_file)
        self._remember(stripped, plan, result.output)
        return True

    def _remember(self, request: str, plan: Plan, result: str) -> None:
        if self.ai_planner is None:
            return
        self.history.extend(
            [
                {"role": "user", "content": request},
                {
                    "role": "assistant",
                    "content": (
                        f"Planned PowerShell: {plan.command}\n"
                        f"Explanation: {plan.explanation}\n"
                        f"Result: {result[:2_000]}"
                    ),
                },
            ]
        )
        self.history = self.history[-12:]


def _is_high_impact(command: str) -> bool:
    return bool(
        re.search(
            r"\b(Remove-Item|Clear-Disk|Format-Volume|Stop-Computer|"
            r"Restart-Computer|diskpart|format\s+[a-z]:|rmdir\s+/s)\b",
            command,
            re.IGNORECASE,
        )
    )


def _format_prompt(cwd: Path, ai_enabled: bool, color: bool) -> str:
    mode = "AI" if ai_enabled else "LOCAL"
    if color:
        color_code = "96" if ai_enabled else "93"
        mode = f"\033[{color_code}m[{mode}]\033[0m"
    else:
        mode = f"[{mode}]"
    return f"\n{mode} [{cwd}] > "


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nl-terminal",
        description="Use natural language to plan and run Windows PowerShell commands.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="use built-in request patterns only; do not call an AI service",
    )
    args = parser.parse_args(argv)

    try:
        settings = Settings.from_env()
    except (RuntimeError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    app = TerminalApp(settings, ai_enabled=not args.no_ai)
    if app.ai_planner is None and not args.no_ai:
        print("AI planning is off (no supported API key is set).")
    print("NL Terminal — enter a request, :pwd for the current directory, or exit.")
    color_prompt = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    while True:
        try:
            request = input(
                _format_prompt(app.executor.cwd, app.ai_planner is not None, color_prompt)
            )
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not app.handle(request):
            return 0
