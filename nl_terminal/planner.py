from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote, urlencode


@dataclass(frozen=True)
class Plan:
    command: str
    explanation: str
    created_file: str | None = None


class PlannerError(RuntimeError):
    """Raised when an AI service cannot provide a valid command plan."""


class Planner(Protocol):
    def plan(self, request: str, history: list[dict[str, str]]) -> Plan | None: ...


_SYSTEM_PROMPT = (
    "Translate the user's request into one PowerShell command for "
    "their current Windows directory. Never claim a command ran. "
    "Use prior conversation only to resolve references. Return only "
    'JSON with string fields "command" and "explanation". If the '
    "request cannot be translated safely or lacks essential details, "
    "return an empty command and ask one concise clarification in "
    '"explanation". Do not use markdown fences.'
)


class LocalPlanner:
    """Handles common, predictable requests without sending data to a service."""

    def __init__(self) -> None:
        self.last_created_script: str | None = None

    def plan(self, request: str, history: list[dict[str, str]]) -> Plan | None:
        text = request.strip()
        lowered = text.lower()

        if (
            self.last_created_script
            and re.search(r"\b(run|execute)\b.*\b(script|file)\b", lowered)
            and re.search(r"\b(just created|created|that|it)\b", lowered)
        ):
            script = _powershell_literal(self.last_created_script)
            return Plan(
                f"py '{script}'",
                f"Run the Python script {self.last_created_script!r} created earlier.",
            )

        if re.search(r"\bcreate\b.*\bpython script\b.*\bhello world\b", lowered):
            named = re.search(r"\b(?:called|named)\s+([^\s]+)", text, re.IGNORECASE)
            filename = named.group(1).strip("\"'") if named else "hello.py"
            if not filename.lower().endswith(".py"):
                filename += ".py"
            escaped_filename = _powershell_literal(filename)
            return Plan(
                f"Set-Content -Path '{escaped_filename}' "
                "-Value 'print(\"Hello World\")' -Encoding utf8",
                f"Create {filename!r} with a Python Hello World program.",
                created_file=filename,
            )

        if re.search(
            r"\b(show|list)\b(?:\s+me)?\s+(?:(?:all|the)\s+)?"
            r"(files|contents|items)\b",
            lowered,
        ):
            return Plan(
                "Get-ChildItem -Force",
                "List files and folders, including hidden items, in the current directory.",
            )

        if re.search(r"\b(find|search|list)\b.*\bpython files?\b", lowered):
            return Plan(
                "Get-ChildItem -Path . -Filter '*.py' -Recurse -File",
                "Find Python files recursively from the current directory.",
            )

        folder = re.search(
            r"\bcreate (?:a )?(?:new )?folder (?:called|named) (.+?)\s*$",
            text,
            re.IGNORECASE,
        )
        if folder:
            name = _powershell_literal(folder.group(1).strip().strip("\"'"))
            return Plan(
                f"New-Item -ItemType Directory -Path '{name}' -Force",
                f"Create the folder {folder.group(1).strip()!r} in the current directory.",
            )

        if re.search(r"\b(where|find|locate)\b.*\bpython\b", lowered):
            return Plan(
                "if (Get-Command py -ErrorAction SilentlyContinue) { py -0p } "
                "else { Get-Command python -ErrorAction SilentlyContinue | "
                "Select-Object -ExpandProperty Source }",
                "Show installed Python paths using the Windows launcher or PATH.",
            )

        if re.search(r"\b(largest|biggest)\b.*\bfiles?\b", lowered):
            count = re.search(r"\b(?:top|first)\s+(\d+)\b", lowered)
            limit = max(1, min(int(count.group(1)), 100)) if count else 10
            return Plan(
                "Get-ChildItem -Path . -File -Recurse -ErrorAction SilentlyContinue | "
                f"Sort-Object Length -Descending | Select-Object -First {limit} "
                "Name, Length, FullName",
                f"List up to {limit} largest files under the current directory.",
            )

        search = re.search(
            r"\bfind\b.*?\b(?:word|text|string)\s+(.+?)\s+in\b.*?"
            r"\b(rust|python|javascript|typescript|c\+\+|c#)\b.*?\bfiles?\b",
            text,
            re.IGNORECASE,
        )
        if search:
            pattern = _powershell_literal(search.group(1).strip().strip("\"'"))
            extension = {
                "rust": "*.rs",
                "python": "*.py",
                "javascript": "*.js",
                "typescript": "*.ts",
                "c++": "*.cpp",
                "c#": "*.cs",
            }[search.group(2).lower()]
            return Plan(
                f"Get-ChildItem -Path . -Filter '{extension}' -Recurse -File | "
                f"Select-String -SimpleMatch -Pattern '{pattern}'",
                f"Search {extension} files recursively for {search.group(1).strip()!r}.",
            )

        return None

    def remember_created_script(self, filename: str) -> None:
        self.last_created_script = filename


class OpenAICompatiblePlanner:
    def __init__(
        self,
        api_key: str,
        api_url: str,
        model: str,
        timeout: float,
    ) -> None:
        self._api_key = api_key
        self._api_url = api_url
        self._model = model
        self._timeout = timeout

    def plan(self, request: str, history: list[dict[str, str]]) -> Plan:
        messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            *history[-12:],
            {"role": "user", "content": request},
        ]
        payload = json.dumps(
            {"model": self._model, "messages": messages, "temperature": 0}
        ).encode("utf-8")
        http_request = urllib.request.Request(
            self._api_url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        body = _post_json(http_request, self._timeout)
        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise PlannerError(
                "AI service response did not contain valid command JSON."
            ) from exc
        return _parse_plan_content(content)


class GeminiPlanner:
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def plan(self, request: str, history: list[dict[str, str]]) -> Plan:
        contents = [
            {
                "role": "model" if message["role"] == "assistant" else "user",
                "parts": [{"text": message["content"]}],
            }
            for message in history[-12:]
        ]
        contents.append({"role": "user", "parts": [{"text": request}]})
        payload = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
                "contents": contents,
                "generationConfig": {
                    "temperature": 0,
                    "responseMimeType": "application/json",
                },
            }
        ).encode("utf-8")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{quote(self._model, safe='')}:generateContent?"
            f"{urlencode({'key': self._api_key})}"
        )
        http_request = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        body = _post_json(http_request, self._timeout)
        try:
            parts = body["candidates"][0]["content"]["parts"]
            content = "".join(part["text"] for part in parts if "text" in part)
        except (KeyError, IndexError, TypeError) as exc:
            raise PlannerError(
                "AI service response did not contain valid command JSON."
            ) from exc
        return _parse_plan_content(content)


def _post_json(
    http_request: urllib.request.Request, timeout: float
) -> dict[str, object]:
    try:
        with urllib.request.urlopen(http_request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            error_body = json.loads(exc.read(16_384).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            error_body = {}
        finally:
            exc.close()

        error = error_body.get("error") if isinstance(error_body, dict) else None
        details = []
        if isinstance(error, dict):
            message = error.get("message")
            error_type = error.get("type")
            error_code = error.get("code")
            if isinstance(message, str) and message:
                details.append(message[:500])
            if isinstance(error_type, str) and error_type:
                details.append(f"type: {error_type[:100]}")
            if isinstance(error_code, str) and error_code:
                details.append(f"code: {error_code[:100]}")

        detail_text = f" ({'; '.join(details)})" if details else ""
        hint = (
            " Check API usage, billing, and rate limits."
            if exc.code == 429
            else ""
        )
        raise PlannerError(
            f"AI request failed: HTTP {exc.code}{detail_text}.{hint}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise PlannerError(f"AI request failed: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PlannerError("AI service returned an invalid response.") from exc

    if not isinstance(body, dict):
        raise PlannerError("AI service returned an invalid response.")
    return body


def _parse_plan_content(content: object) -> Plan:
        try:
            result = json.loads(content)
            command = result["command"]
            explanation = result["explanation"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise PlannerError(
                "AI service response did not contain valid command JSON."
            ) from exc
        if not isinstance(command, str) or not isinstance(explanation, str):
            raise PlannerError("AI service returned invalid command or explanation types.")
        return Plan(command.strip(), explanation.strip())


def _powershell_literal(value: str) -> str:
    return value.replace("'", "''")
