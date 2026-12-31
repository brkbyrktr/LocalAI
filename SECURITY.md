# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in **LocalAI Studio**, **please do not open a public GitHub issue**.

Instead, report it privately via **GitHub Security Advisories**:
https://github.com/brkbyrktr/LocalAI/security/advisories/new

Please include:
- A description of the vulnerability and its potential impact.
- Minimal steps to reproduce (with sensitive tokens or local paths redacted).
- Affected OS, Python version, and configuration (e.g., localhost-only vs. LAN mode).

## Security Design Notes

- **Localhost-first:** By default, the web server binds to `127.0.0.1` (`lan_enabled: false`).
- **LAN Pairing Token:** When LAN access is enabled for mobile pairing, `lan_require_token` enforces a random URL-safe bearer token stored only in your local gitignored `security_config.json`.
- **Encrypted Secret Storage:** Provider API keys are stored via the OS keyring, Windows DPAPI (`CryptProtectData`), or a `0600` POSIX fallback file — never in tracked config files.
- **Workspace Scoping:** Agent file operations are scoped to the selected file or folder unless `--unrestricted` is explicitly enabled.
- **Skydive Desktop Safety Guard:** Hardware emergency stop hooks, pause/resume controls, and audit logging protect desktop automation workflows.

## Rotating Local Secrets

If you accidentally expose a `lan_token` or API key locally:
1. Delete or update `lan_token` in `security_config.json` (leave it empty with `lan_enabled: true` and `lan_require_token: true` to regenerate automatically on next run).
2. Revoke and rotate any affected cloud provider API keys in their respective dashboards.
