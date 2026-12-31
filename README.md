<div align="center">

<img src="web_ui/icons/icon-512.png" alt="LocalAI Studio Logo" width="112" height="112" />

# LocalAI Studio

**Local-first autonomous AI agent studio with Vision, Voice, Integrated IDE, Skydive Desktop Control, MCP & Multi-Provider support.**

[![CI](https://github.com/brkbyrktr/LocalAI/actions/workflows/ci.yml/badge.svg)](https://github.com/brkbyrktr/LocalAI/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/brkbyrktr/LocalAI?color=22c55e)](https://github.com/brkbyrktr/LocalAI/releases)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-555555)](#quick-start)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**English** · [Türkçe](README.tr.md)

[Features](#key-features) · [Architecture](#architecture) · [Quick Start](#quick-start) · [Usage](#usage) · [API](#api-overview) · [Security](#security) · [Contributing](CONTRIBUTING.md)

</div>

---

## Overview

**LocalAI Studio** is a privacy-first, open-source autonomous AI agent workstation designed to run locally on your own hardware via `llama.cpp`, while optionally connecting to cloud LLM providers through encrypted OS-native secret storage.

It combines a **scoped coding agent**, a **browser-based studio UI** (and native Windows desktop shell), an **embedded Monaco + xterm.js IDE**, **Windows desktop automation with procedural skill memory (Skydive)**, a **full-duplex real-time voice pipeline**, **local image/music generation bridges**, **MCP client/server tooling**, and **QR-paired mobile PWA access** — all behind a zero-downtime Blue/Green supervisor.

---

## Key Features

### Autonomous Agent & Scoped Workspace
- **Folder / single-file locking** with optional `--unrestricted` override and per-edit confirmation (`--confirm-edit`).
- **Plan Mode** (`--plan` / `/plan`) with plan approval and revision workflow.
- **Smart context management** (`core/context_manager.py`): real token tracking, automatic context-window lookup, and `/compact` summarization.
- **Project rules & attachments** (`core/rules_skills.py`, `core/attachments.py`): loads `AGENTS.md` / `CLAUDE.md` rules, command permission policies, and text/code/Office/image attachments.
- **Persistent CLI & Web sessions** with live tool streaming and diff previews.

### Integrated IDE Mode
- **Offline-ready editor & terminal** (`web_ui/vendor/`): bundled **Monaco Editor** and **xterm.js** (no external CDN required).
- **Interactive PTY terminal** (`core/ide_terminal.py`): ConPTY via `pywinpty` on Windows and native PTY on macOS/Linux.
- **Git & checkpoints** (`core/ide_git.py`, `core/ide_workspace.py`): status, diff, stage/unstage, commit, blame, gutter indicators, branch switching, AI-generated commit messages, and reversible file checkpoints.
- **LSP & AI editing** (`core/ide_lsp.py`, `core/ide_ai.py`): diagnostics, outline, inline edits, code completion, and `@` mentions.
- **Extensions Marketplace** (`core/ide_extensions.py`, `web_ui/ide/ide_extensions.js`): search & install VS Code-compatible extensions from **Open VSX** or local `.vsix` files with live Monaco theme, snippet, and language activation (Zip-Slip & host-allowlist guarded).

### Skydive Desktop Control & Skill Memory
- **Multi-modal desktop observation** (`core/skydive_engine.py`, `core/desktop_*.py`): fast `mss` screen capture, UI Automation (UIA), OCR (optional native Windows 11 WinRT OCR at 0 VRAM), and annotated element targeting.
- **Hardware safety guard & HUD** (`core/desktop_safety.py`, `core/desktop_hud.py`): emergency stop hooks, pause/resume controls, click-through overlay HUD, and structured audit logging (`core/skydive_audit.py`).
- **Zero-VRAM procedural skill memory** (`core/skydive_skills.py`, `skydive_skills_mcp.py`): SQLite FTS5 store that recalls working multi-step recipes and mistake→correction lessons across sessions (also exposed as a standalone stdio MCP server).

### Real-Time Voice Pipeline
- **Full-duplex voice chat** (`/ws/voice`) and live dictation (`/ws/dictate`).
- **STT / TTS / VAD** (`core/voice_*.py`): `faster-whisper` speech recognition, `edge-tts` with offline OS fallback (e.g., macOS `say` / system TTS), adaptive VAD with barge-in, and `<80 ms` reflex acknowledgments.

### Multi-Provider & Local Model Hub
- **Built-in Model Hub** (`core/model_hub.py`, `core/hardware_profiler.py`): profiles your RAM/GPU/VRAM, estimates model fit, groups sharded GGUF files with `mmproj` vision projectors, performs resumable Hugging Face downloads, and auto-updates `models-preset.ini`.
- **Automatic `llama.cpp` installer** (`core/runtime_manager.py`): detects and fetches matching official `ggml-org/llama.cpp` release binaries for your platform/backend.
- **Unified cloud & local providers** (`core/providers/`): local `llama-server`, OpenRouter (including OAuth flow), Anthropic (Claude), OpenAI (GPT), Google Gemini, Groq, and custom OpenAI-compatible endpoints.

### Local Media Generation Bridges
- **Image generation & editing** (`image_gen.py`): ComfyUI bridge supporting text-to-image, reference-image editing, and custom checkpoints/diffusion models.
- **Music generation** (`music_gen.py`, `core/audiocpp_engine.py`, `core/music_cover.py`): ACE-Step 1.5 and pure C++ `audio.cpp` (MiniMax Music 3 GGUF) bridges with idle auto-stop and VRAM handoff.

### MCP (Model Context Protocol)
- **Full MCP client** (`mcp_manager.py`): supports `stdio`, `SSE`, and `Streamable HTTP` MCP servers configured via UI or `mcp_servers.json` (see `mcp_servers.example.json`).
- **Built-in MCP server** (`skydive_skills_mcp.py`): exposes LocalAI's SQLite FTS5 Skydive Skills memory to any compatible MCP client.

### Mobile Connect & PWA
- **Companion Android & iOS app:** Maintained in a separate repository — **[brkbyrktr/LocalAI-Mobile](https://github.com/brkbyrktr/LocalAI-Mobile)** (download the latest `LocalAIStudio-arm64.apk` from **[Mobile Releases](https://github.com/brkbyrktr/LocalAI-Mobile/releases/latest)**).
- **Installable PWA** (`web_ui/manifest.webmanifest`) served straight from the studio.
- **Offline SVG QR pairing** (`core/mobile_connect.py` via `segno`) with random bearer-token auth when LAN mode is enabled, plus APK/IPA discovery (place the APK at `mobile/LocalAIStudio-arm64.apk`) and optional USB ADB install helpers.

### Zero-Downtime Self-Upgrade (Blue/Green Supervisor)
- `supervisor.py` runs Blue/Green worker slots behind the public studio port (`8787`), paired with `self_dev.py` for isolated `.self_dev/staging` validation and snapshot rollback.

---

## Architecture

```mermaid
flowchart TD
    User["User (Browser / Native Desktop / CLI / Mobile PWA)"] --> Sup["Blue/Green Supervisor (:8787)"]
    Sup --> Web["web_agent.py (Starlette + WebSockets)"]
    User --> CLI["local_agent.py (CLI Agent)"]
    Web --> Core["core/ Subsystems"]
    CLI --> Core

    Core --> Prov["Providers Registry (llama-server / Cloud APIs)"]
    Core --> Hub["Model Hub & Hardware Profiler"]
    Core --> IDE["IDE Mode (Monaco / xterm.js / Git / LSP)"]
    Core --> Skydive["Skydive Engine (Vision / UIA / OCR / Safety Guard)"]
    Core --> Voice["Voice Pipeline (faster-whisper / edge-tts / VAD)"]
    Core --> Media["Media Bridges (ComfyUI / ACE-Step / audio.cpp)"]
    Core --> MCP["MCP Manager (stdio / SSE / Streamable HTTP)"]
    Skydive --> Skills["SQLite FTS5 Skill Memory (skydive_skills_mcp.py)"]
```

---

## Quick Start

### Prerequisites
- **Python 3.12+** (tested on 3.12 and 3.13)
- **Node.js 18+** (optional, required only for Playwright / `npx` MCP servers and `browser_worker.mjs`)
- **Hardware:** Works with CPU-only systems, Apple Silicon, or NVIDIA/AMD GPUs. For local 7B–35B MoE GGUF models, 16–32 GB RAM and an 8 GB+ VRAM GPU are recommended.

### 1. Clone & Install

```bash
git clone https://github.com/brkbyrktr/LocalAI.git
cd LocalAI

python -m venv .venv
```

Activate the virtual environment and install dependencies:

- **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements.txt
  ```
- **macOS / Linux:**
  ```bash
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

> **Optional extras:**
> - **Windows 11 native fast OCR (0 VRAM):** `pip install winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Globalization winrt-Windows.Graphics.Imaging winrt-Windows.Media.Ocr winrt-Windows.Storage winrt-Windows.Storage.Streams`
> - **NVIDIA CUDA 12 for `faster-whisper`:** `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`

### 2. Optional Configuration Templates

Local runtime state and secrets are gitignored. Copy any example templates you want to customize:

```bash
cp security_config.example.json security_config.json
cp mcp_servers.example.json mcp_servers.json
cp models-preset.example.ini models-preset.ini
```

### 3. Download Local Models (or Connect a Cloud Provider)

- Use the built-in **Model Hub** inside the Web UI to install `llama.cpp` and download GGUF models with hardware-fit checks.
- Examples of curated recommendations built into `core/model_hub.py`:
  - [`unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF`](https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF) — MoE coding & agent workflows
  - [`bartowski/Qwen2.5-Coder-7B-Instruct-GGUF`](https://huggingface.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF) — fast 7B coding model for 8 GB VRAM
  - [`unsloth/Qwen2.5-VL-7B-Instruct-GGUF`](https://huggingface.co/unsloth/Qwen2.5-VL-7B-Instruct-GGUF) — compact vision-language model
  - [`unsloth/gemma-3-12b-it-GGUF`](https://huggingface.co/unsloth/gemma-3-12b-it-GGUF) — multilingual + vision model
  - [`bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF`](https://huggingface.co/bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF) — reasoning & debugging
  - [`bartowski/Llama-3.2-3B-Instruct-GGUF`](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF) — lightweight CPU-friendly model
- Or configure OpenRouter / Anthropic / OpenAI / Gemini / Groq API keys directly from **Settings → Providers** (stored encrypted in your OS keyring / DPAPI / `0600` file).

### 4. Launch LocalAI Studio

| Mode | Windows | macOS / Linux |
|------|---------|---------------|
| **Web Studio (Recommended)** | `.\agent-ui.bat` | `./start-unix.sh` (or double-click `start-mac.command`) |
| **Native Desktop Shell (WebView2 + Tray)** | `.\agent-desktop.bat` | Falls back to browser web UI |
| **CLI Agent** | `.\agent.bat "path\to\project"` | `python local_agent.py /path/to/project` |

The studio opens at `http://127.0.0.1:8787` (local `llama-server` OpenAI-compatible API defaults to `http://127.0.0.1:8080/v1`).

> **Tip:** Both the Windows launchers (`agent-ui.bat`, `agent-desktop.bat`, `agent.bat` via `setup-venv.bat`) and the Unix launchers (`start-unix.sh`, `start-mac.command`) automatically create `.venv` and install `requirements.txt` on first run if you skip step 1.

---

## Usage

### CLI Flags (`local_agent.py`)

```bash
# Scope agent to a project folder with shell and ADB tools enabled
python local_agent.py /path/to/project --shell --adb

# Start in Plan Mode without confirmation prompts
python local_agent.py /path/to/project --shell --plan --yolo

# One-shot prompt execution
python local_agent.py /path/to/project --prompt "Summarize the architecture of this repo"

# Available flags:
#   --fast, --qwen4, --plan, --no-think, --shell, --adb, --no-adb,
#   --yolo, --unrestricted, --confirm-edit, --mcp-config, --with-mcp,
#   --no-mcp, --prompt
```

### Interactive Slash Commands

| Command | Description |
|---------|-------------|
| `/smart` | Switch to the primary smart/vision model preset |
| `/fast` | Switch to the fast 9B preset (`qwythos-9b-v2`) |
| `/qwen4` | Switch to the `qwen4-35b-heretic` preset |
| `/think` | Toggle reasoning / thinking mode |
| `/plan` | Toggle Plan Mode |
| `/yolo` | Toggle automatic approval for shell/ADB actions |
| `/screen` | Capture the current screen and send it to the model |
| `/mcp` | Inspect or connect MCP servers (`/mcp status`, `/mcp connect <name>`) |
| `/clear` | Clear conversation history |

### Running Tests

```bash
pytest -v
```

---

## API Overview

LocalAI Studio exposes REST and WebSocket endpoints on port `8787` (grouped by subsystem):

- **Core & State:** `/api/ping`, `/api/state`, `/api/config`, `/api/telemetry`, `/api/hardware`, `/api/security`, `/api/wake`, `/api/sleep`, `/api/stop`, `/api/compact`
- **Conversations & Plans:** `/api/conversations/*`, `/api/plan/approve`, `/api/plan/revise`, `/api/plan/reject`, `/api/upload`, `/api/screen`
- **Providers & Model Hub:** `/api/providers/*`, `/api/auth/openrouter/*`, `/api/hub/*`, `/api/runtime/*`
- **IDE Mode:** `/api/ide/tree`, `/api/ide/file`, `/api/ide/search`, `/api/ide/git/*`, `/api/ide/lsp/*`, `/api/ide/terminals/*`, `/api/ide/checkpoints/*`, `/api/ide/ai/*`
- **Skydive & Skills:** `/api/skydive/status`, `/api/skydive/audit`, `/api/skydive/pause`, `/api/skydive/stop`, `/api/skydive/skills/*`
- **Voice, Media & Mobile:** `/api/voice/*`, `/api/media/*`, `/api/music/cover`, `/api/mobile/*`, `/mobile/pair`, `/api/mcp/*`
- **WebSockets:** `/ws/agent`, `/ws/voice`, `/ws/dictate`, `/ws/ide`, `/ws/lsp`, `/ws/terminal`

---

## Repository Structure

```text
LocalAI/
├── local_agent.py          # Autonomous CLI agent & tool runtime
├── web_agent.py            # Starlette HTTP/WebSocket studio backend
├── supervisor.py           # Zero-downtime Blue/Green reverse proxy
├── desktop_app.py          # Native Windows WebView2 shell, tray & hotkey
├── self_dev.py             # Isolated staging sandbox & snapshot rollback
├── mcp_manager.py          # stdio / SSE / Streamable HTTP MCP client
├── skydive_skills_mcp.py   # Standalone MCP server for Skydive Skill Memory
├── image_gen.py            # ComfyUI local image generation bridge
├── music_gen.py            # ACE-Step 1.5 local music generation bridge
├── browser_worker.mjs      # Persistent Playwright/Chrome browser worker
├── core/                   # Modular subsystems (IDE, Skydive, Voice, Hub, Providers, Security)
├── web_ui/                 # Studio frontend, IDE UI & vendored Monaco/xterm.js assets
├── config/                 # Default IDE, voice & provider configuration JSONs
├── tests/                  # Automated pytest suite (17 test modules)
├── assets/                 # Desktop icons
└── .github/                # CI workflow, issue templates & PR template
```

---

## Security

- **Localhost-first by default:** Binds to `127.0.0.1` (`lan_enabled: false`).
- **Authenticated LAN access:** Mobile pairing uses a random URL-safe bearer token stored only in your local gitignored `security_config.json`.
- **Encrypted API keys:** Stored via OS keyring, Windows DPAPI, or `0600` POSIX fallback (`core/secret_store.py`).
- **No private data in Git:** Conversations, models, databases, tokens, and runtime caches are excluded via `.gitignore`.

Please report vulnerabilities privately — see [SECURITY.md](SECURITY.md).

---

## Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our [Code of Conduct](CODE_OF_CONDUCT.md) before opening a pull request.

## License

Released under the [MIT License](LICENSE). © 2026 Burak Bayraktar.
