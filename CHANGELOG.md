# Changelog

All notable changes to **LocalAI Studio** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.5] - 2026-12-31

### Fixed
- **Supervisor startup timeout with multiple MCP servers:** `AgentSession.__init__()` no longer blocks HTTP port binding on synchronous sequential MCP connections (`web_agent.py`, `mcp_manager.py`). Configured servers are registered immediately (`register_configs()`), then connected concurrently in the background (`connect_servers_parallel()` via `ThreadPoolExecutor`) with `cancel_check` and `RLock` thread safety. Tool lists and system prompts refresh live as servers finish connecting and broadcast `state_sync` to the UI.
- **Passive mode / wake race safety & speed:** `wake_from_passive()` now reconnects suspended MCP servers in parallel, and `enter_passive_mode()` increments `_mcp_gen` and preserves in-flight `_booting_mcp_names` so background connections cancel cleanly on sleep.
- **Supervisor diagnostics & cleanup:** Raised initial worker health timeout in `supervisor.py` from `25.0s` to `45.0s`, appended `worker_{slot}.log` tail to timeout errors, and increased `_kill_pid_tree()` timeout to `10.0s` for deep `npx`/`uvx` child process trees.

### Tests
- Added `test_mcp_register_and_parallel_connect` in `tests/test_agent_fixes.py`.

## [1.0.4] - 2026-12-31

### Changed
- **Executive Obsidian UI Redesign:** Upgraded `web_ui/styles.css`, `web_ui/ide/ide.css`, `web_ui/ide/ide_editor.js`, `web_ui/splash.html`, and `web_ui/index.html` to a cohesive deep-obsidian (`#05070d` / `#080b12` / `#0d111c`) and royal indigo-to-violet (`#3C43DD` → `#5e6ff8` → `#6C35B2`) design system with a calm architectural hairline grid, high-contrast display typography (`text-wrap: balance`, 100% offline-first font stack), icon-badged left-aligned starter cards, refined composer dock & primary gradient CTAs, balanced modal spacing, and synchronized IDE & startup splash theming.
- **PowerShell-First Agent Guidance:** Updated `run_command` / `run_python` tool descriptions, system prompts, and recovery messages in `local_agent.py` and `core/skydive_skills.py` so the agent prefers fast single-line PowerShell commands over writing Python scripts when Python isn't genuinely needed (`076a5d4`).
- **Cache-busting:** Bumped `?v=20261231_obsidian1` across `web_ui/index.html`, `web_ui/app.js`, and `web_ui/ide/ide_shell.js`.

### Fixed
- **Missing `.modal-card` / `.modal-head` styles:** Styled Skydive Skills modal container and header to match the obsidian modal sheet system.
- **Starter card text alignment & IDE dock scaling:** Fixed UA `<button>` centering inside `.starter` cards (`text-align: left`), added compact hero/card sizing inside the IDE right AI dock, increased IDE status bar height to `26px`, and added proper spacing inside Settings menu rows.

## [1.0.3] - 2026-12-31

### Added
- **IDE Extensions Marketplace (Open VSX & `.vsix`):** New Extensions panel (`core/ide_extensions.py`, `web_ui/ide/ide_extensions.js`, Activity Bar icon) supporting live Open VSX search, one-click install, local `.vsix` upload, enable/disable toggle, uninstall, Zip-Slip & allowlist security checks, and live Monaco activation of VS Code color themes (with `include` merging & JSONC support), snippets, and language registrations. Extension themes also appear dynamically in IDE Settings and Command Palette.

### Fixed
- **Windows ConPTY / PowerShell terminal:** Fixed `pywinpty` 3.x `FileNotFoundError` caused by passing a quoted command string instead of an unquoted argv list (`[exe, "-NoLogo"]`) in `core/ide_terminal.py` — restoring full native ConPTY support for PowerShell 7, Windows PowerShell, Command Prompt, Git Bash, and Python.
- **Terminal UX & safety:** Added VS Code-style `Ctrl+C` (copy on selection / SIGINT otherwise) & `Ctrl+V` paste, resize sync on WebSocket open, disconnect/error notices, safe container-size fit guards, ConPTY fallback logging, `PYTHONUTF8=1`, and HTML escaping.
- **IDE visual & functional bugs:** Hid empty Monaco editor backdrop behind the welcome screen, fixed `closeDiff()` losing context-menu AI actions & git gutter refresh, fixed clipped Outline header (`min-height: 34px`), guarded `ide_ai_bridge.js` inline-edit SSE response parsing, HTML-escaped Git panel attributes/subjects, deduplicated consecutive `appendNotice()` banners (`LAN ayarı kaydedildi`), and eliminated duplicate no-model error text in `web_agent.py`.
- **Cache-busting:** Bumped `?v=20261231_ext1` across `index.html`, `app.js`, and `ide_shell.js`.

## [1.0.2] - 2026-12-31

### Fixed
- **Clean fresh-install model list:** Removed hardcoded phantom local models (`qwen3.6-35b-a3b-heretic`, `qwen4-35b-heretic`, `qwythos-9b-v2`) when no local GGUF models or live `llama-server` models exist; also auto-lists models served directly by a running router.
- **No unauthenticated cloud clutter:** Disabled `groq` and `openrouter` by default in `config/providers.json`, cleared hardcoded `voice_model` in `config/voice.json`, and hid key-requiring cloud providers from the dropdown until connected with an API key / OAuth session.
- **Actionable no-model UX:** Replaced raw `Connection error.` responses with clear Turkish guidance pointing to **Yerel İndir** (Model Hub) or **Bulut / API**, updated empty dropdown copy and button label (`Model seç…`), and made the vision warning and `/smart` / `/fast` / `/qwen4` shortcuts check installed models.
- **Original logo:** Replaced Expo placeholder PNG icons in `web_ui/icons/` with the original LocalAI Studio hexagon mark (`logo.svg`, `icon-512.png`, `icon-192.png`, `apple-touch-icon.png`) and fixed alpha-compositing glow rendering in `desktop_assets.py` / `assets/localai_studio.ico`.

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
