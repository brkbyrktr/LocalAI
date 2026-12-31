# Contributing to LocalAI Studio

Thank you for your interest in contributing to **LocalAI Studio**!

## Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/brkbyrktr/LocalAI.git
   cd LocalAI
   ```
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .\.venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate

   pip install -r requirements.txt
   ```
3. Optional: copy example configuration templates as needed:
   - `security_config.example.json` → `security_config.json`
   - `mcp_servers.example.json` → `mcp_servers.json`
   - `models-preset.example.ini` → `models-preset.ini`

## Code Quality & Testing

Before opening a pull request, run the full checks:

```bash
# Run the test suite
pytest -v

# Check JavaScript syntax (if modifying web_ui/ or browser_worker.mjs)
node --check browser_worker.mjs
node --check web_ui/app.js
```

### Guidelines

- **Cross-platform awareness:** Keep Windows-only imports (`pywin32`, `winrt`, `uiautomation`, `pywebview`, `pywinpty`) guarded behind `sys.platform == "win32"` or lazy imports inside functions, and use `core.paths` instead of hardcoded absolute paths.
- **Line endings:** `.gitattributes` enforces LF line endings for `*.sh`, `*.command`, and source files; CRLF for `*.bat` / `*.cmd` / `*.vbs` / `*.ps1`.
- **No secrets or local state:** Never commit `security_config.json`, `mcp_servers.json`, `ui_state.json`, `config/secrets.*.json`, `*.db`, `conversations/`, `models/`, or runtime caches.
- **Keep PRs focused:** Use clear commit messages (e.g., `feat:`, `fix:`, `docs:`, `chore:`) and explain any behavior changes.

## Pull Request Process

1. Create a feature branch from `main`: `git checkout -b feat/your-feature`
2. Implement your change and add or update unit tests under `tests/`.
3. Verify `pytest` passes and push your branch.
4. Open a pull request describing your change and test results.
