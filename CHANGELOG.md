# Changelog

All notable JUN changes are recorded here.

## [0.1.0] — Unreleased

### Added

- Initial JUN identity and package foundation.
- Repository structure and startup smoke test.
- Validated JSON/environment configuration with atomic, non-secret settings saving.
- Rotating local logging with credential redaction.
- Application bootstrap and configuration-aware startup checks.
- Standard-library Ollama provider with streaming and model discovery.
- Model discovery, selection, and switching through a provider-independent manager.
- Bounded multi-turn conversation history with a separate system prompt.
- Assistant orchestration with complete-turn history and streaming support.
- Interactive terminal chat through `python -m jun.main --chat`.
- Versioned SQLite schema for memories and conversation history.
- Persistent approved-memory CRUD, search, and credential-like content rejection.
- Separate persistent conversation history with ordered model-context export.
- Harden credential validation for quoted JSON-style fields.
- Permission-controlled path boundaries, destructive confirmation, and command allowlists.
- Safe bounded file creation, reading, search, and confirmed overwrite/delete.
- Allowlisted application launching and validated browser URL opening.
- Local CPU, memory, disk, and process resource snapshots with safe fallbacks.
