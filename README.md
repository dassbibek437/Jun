# JUN (जुन)

**Your Personal Intelligence, Always There.**

JUN is a free, open-source, local-first personal AI assistant designed for Windows 11. It uses CPU-compatible local models, persistent local memory, and permission-controlled tools. No paid API or subscription is required.

> **Development status:** foundation only. The AI, voice, desktop, automation, research, document, and reminder features are being implemented in independently tested parts. This checkout has not yet been validated on Windows 11.

## Repository

- Application package: `jun/`
- Tests: `tests/`
- Progress and verified task history: `DEVELOPMENT_PROGRESS.md`
- Installation guide: `INSTALLATION_GUIDE.md` (coming with the delivery part)

## Run the foundation tests

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .[dev]
pytest
```

The core package currently has no mandatory third-party runtime dependencies. Optional features declare their own extra dependencies in `pyproject.toml`; see the installation guide as it is added.

## Configuration

Copy `config/settings.example.json` to `config/settings.json` and edit the local values, or use environment variables such as `JUN_MODEL`, `JUN_OLLAMA_HOST`, and `JUN_ALLOWED_ROOTS`. Environment values override the JSON file. The settings file is ignored by Git and cannot contain credential-like fields.

```powershell
$env:JUN_MODEL = "qwen2.5:1.5b"
$env:JUN_OLLAMA_HOST = "http://127.0.0.1:11434"
```

## Local AI provider

`jun.ai.providers.OllamaProvider` uses Ollama's `/api/chat` and `/api/tags` endpoints. It supports single and streaming text responses and does not require a paid API. The default model is `qwen2.5:1.5b`; install and start Ollama separately before using a conversation.

`jun.ai.model_manager.ModelManager` discovers installed models and switches the active model without opening multiple inference sessions. Use `select_model(name, require_available=True)` to reject names that are not installed.

`jun.core.conversation.ConversationManager` stores multi-turn user/assistant history, keeps a separate system prompt, and trims old turns to a configurable context limit.

`jun.core.assistant.Assistant` combines the model manager and conversation manager. `respond()` returns a complete response; `stream_response()` yields response chunks. A failed or empty model response does not add a partial turn to history.

## Local memory schema

`jun.memory.database.MemoryDatabase` initializes a versioned SQLite database for long-term memories and separate conversation history. It uses transactions, foreign keys, and WAL mode; personal data stays in the configured local data directory.

`jun.memory.memory_manager.MemoryManager` provides approved-memory create, update, list, search, and delete operations. It rejects obvious password, token, and credential content before storing it. Deletion controls should be exposed with confirmation in the UI.

`jun.memory.conversation_store.ConversationStore` persists ordered conversation turns separately from approved memories and can return them as model messages. It also rejects obvious credential content.

## Automation safety

`jun.automation.permissions.PermissionManager` confines file paths to configured roots, follows symlinks when checking boundaries, requires an affirmative callback for destructive actions, and validates commands against an explicit executable allowlist without invoking a shell.

`jun.automation.file_manager.FileManager` provides bounded UTF-8 reading, folder/document creation, filename search, and confirmation-gated overwrite/delete. Writes use atomic replacement; it does not provide a shell.

`jun.automation.application_launcher.ApplicationLauncher` launches only configured application aliases with `shell=False` and opens validated HTTP(S) URLs. Unknown aliases, shell operators, and unsafe URL schemes are rejected.

`jun.automation.system_monitor.SystemMonitor` reports real CPU, memory, disk, and optional top-process snapshots. `psutil` is used when installed; standard-library fallbacks report unavailable metrics as `None` instead of fabricating values.

## Terminal conversation

Start a real streaming conversation with `python -m jun.main --chat` after installing Ollama and the configured model. Type `exit` to quit or `/clear` to reset context. This uses the same assistant core as the desktop interface will use.

## Startup check

Run `python -m jun.main --check` (or `jun --check` after installation) to validate local configuration and initialize the application context without loading an AI model.

## Logging

`jun.core.logging.configure_logging()` configures JUN's logger with optional rotating local files. Log messages redact common password, token, API-key, and authorization values before they are written.

## Privacy and safety

JUN is designed to keep conversations and memory on the local machine. It does not store passwords or authentication tokens in conversational memory. Destructive file operations and unrestricted shell execution are intentionally not part of the foundation.

## License

MIT — see [LICENSE](LICENSE).
