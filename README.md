# NL Terminal

NL Terminal is a Windows-first command-line application that turns natural-language
requests into PowerShell commands and runs them after you review and approve them.
It requires Python 3.10 or later, PowerShell (`pwsh` or Windows PowerShell), and
the `python-dotenv` package (installed with the project).

## Run

From this directory, install the runtime dependencies and start the app:

```powershell
python -m pip install -r requirements.txt
python -m nl_terminal
```

Or install the package in editable mode to get the `nl-terminal` command:

```powershell
python -m pip install -e .
nl-terminal
```

Built-in local patterns handle common requests such as listing files, finding
Python files, creating a folder, finding Python on `PATH`, listing large files,
and searching common source-file types. These requests do not need an API key.
For other requests and follow-ups, configure either Gemini or an OpenAI-compatible
chat-completions service. For Gemini, add this to `.env`:

```dotenv
GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-2.5-flash
```

Or, for an OpenAI-compatible service, use:

Create a `.env` file in the project directory (next to `pyproject.toml`):

```dotenv
NL_TERMINAL_API_KEY=your-api-key
NL_TERMINAL_MODEL=gpt-4o-mini
```

Then start the app as usual:

```powershell
python -m nl_terminal
```

The input prompt displays a colored `[AI]` or `[LOCAL]` indicator. Color is
disabled when output is redirected or the `NO_COLOR` environment variable is set.

The application loads `.env` without replacing environment variables already
set in PowerShell. Set `NL_TERMINAL_API_URL` there too if your service uses a
different chat-completions URL.
When both API keys are set, Gemini is used. `--no-ai` disables remote planning.
Optional settings:

| Variable | Default | Description |
| --- | --- | --- |
| `GEMINI_API_KEY` | unset | Gemini API key; takes precedence when set |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model name |
| `NL_TERMINAL_POWERSHELL` | detected `pwsh` or `powershell` | PowerShell executable |
| `NL_TERMINAL_API_URL` | OpenAI chat-completions URL | AI endpoint |
| `NL_TERMINAL_MODEL` | `gpt-4o-mini` | AI model name |
| `NL_TERMINAL_REQUEST_TIMEOUT` | `30` | AI request timeout, seconds |
| `NL_TERMINAL_COMMAND_TIMEOUT` | `120` | Command timeout, seconds |
| `NL_TERMINAL_MAX_OUTPUT_CHARS` | `20000` | Maximum displayed output |

Type `:pwd` to print the current directory, `cd <path>` to change it, or `exit` to
quit. The directory is retained between commands in the current session.

## Safety and privacy

Every generated command is displayed and requires explicit approval before it
runs. Some commands that appear to cause high-impact changes require typing
`yes`. Review commands carefully; this confirmation is a safeguard, not a
complete security boundary. PowerShell commands run with the current user's
permissions and can access anything that user can access.

When AI planning is enabled, natural-language requests and a short conversation
history are sent to the configured endpoint. Do not send secrets or sensitive
data unless that endpoint is approved for them. The app does not intentionally
persist conversation history.

## Tests

```powershell
python -m unittest discover -s tests -v
```
