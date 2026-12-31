# Changelog

All notable changes to **LocalAI Studio** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.1] - 2026-12-31

### Added
- Added `setup-venv.bat` so Windows launchers (`agent-ui.bat`, `agent-desktop.bat`, `agent.bat`) automatically detect Python 3.12+, create `.venv`, and install `requirements.txt` on fresh clones/ZIP downloads.
- Added friendly missing-binary / missing-model checks in `start-agent-router.bat`, `start-fast-agent.bat`, and `start-smart-agent.bat`.

### Fixed
- Fixed `The system cannot find the path specified` error when running `agent-ui.bat` on a fresh GitHub clone without a pre-existing `.venv`.
- Added `pythonpath = ["."]` to `pyproject.toml`, switched CI to `python -m pytest`, ensured `LOGS_DIR` exists in `music_gen.py`, and made test suite portable across Ubuntu and Windows CI.

## [1.0.0] - 2026-12-31

### Added
- **Autonomous Agent Core:** Scoped workspace CLI agent (`local_agent.py`) with Plan Mode, context window resolution & `/compact` summarization, project rules (`AGENTS.md`/`CLAUDE.md`), file attachments, and diff approvals.
- **Web Studio & Native Windows Desktop Shell:** Browser studio UI (`web_agent.py`) with zero-downtime Blue/Green supervisor (`supervisor.py`), isolated `.self_dev/staging` self-upgrade engine (`self_dev.py`), and Windows WebView2 tray shell (`desktop_app.py`).
- **Integrated IDE Mode:** Offline-bundled Monaco Editor & xterm.js, ConPTY/POSIX PTY terminals, Git integration with AI commit messages & blame/gutter views, LSP support, checkpoints, and AI inline edits.
- **Skydive Desktop Control & Skill Memory:** MSS vision, UIA, OCR, safety guard & emergency stop hooks, click-through HUD, audit logging, and SQLite FTS5 procedural skill memory (`skydive_skills_mcp.py`).
- **Real-Time Voice Pipeline:** Full-duplex voice WebSocket (`/ws/voice`), live dictation (`/ws/dictate`), `faster-whisper` STT, `edge-tts` with offline OS fallback, adaptive VAD with barge-in, and `<80 ms` reflex acknowledgments.
- **Multi-Provider Registry & Model Hub:** Local `llama-server` discovery, OpenRouter (OAuth), Anthropic, OpenAI, Gemini, Groq/custom OpenAI-compatible adapters, hardware profiling, resumable Hugging Face GGUF downloads, and encrypted OS-native secret storage.
- **Local Media Bridges:** ComfyUI image generation/editing bridge (`image_gen.py`), ACE-Step 1.5 music bridge (`music_gen.py`), and `audio.cpp` MiniMax Music 3 GGUF bridge (`core/audiocpp_engine.py`).
- **MCP & Mobile Connect:** `stdio`/`SSE`/`Streamable HTTP` MCP client (`mcp_manager.py`), installable PWA, offline SVG QR pairing (`segno`), and LAN bearer-token security middleware.
- **Repository & CI Infrastructure:** Bilingual docs (`README.md` / `README.tr.md`), GitHub Actions CI across Ubuntu & Windows (Python 3.12), issue/PR templates, `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `pyproject.toml`, `.gitattributes`, and `.example` config templates.
- **Tests:** 17 automated `pytest` modules covering agent core, attachments, audio.cpp, context/rules, cross-platform behavior, IDE, media models, mobile connect, model hub, music cover, providers, security/paths, Skydive engine/skills, and voice pipeline.

### Fixed
- Removed hardcoded machine-specific paths from `browser_worker.mjs`, `PreToolUse.ps1.template`, `LocalAI-AutoWake.vbs`, `start-fast-agent.bat`, `start-smart-agent.bat`, `Modelfile.qwythos`, and runtime messages/docstrings.
- Added missing runtime dependencies (`segno`, `watchdog`, `pywinpty` on Windows) to `requirements.txt`.
- Enforced LF line endings for `start-unix.sh` and `start-mac.command` via `.gitattributes` to fix `test_unix_launchers_have_lf_line_endings`.
