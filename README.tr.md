<div align="center">

<img src="web_ui/icons/icon-512.png" alt="LocalAI Studio Logo" width="112" height="112" />

# LocalAI Studio

**Görsel algılamalı (Vision), canlı sesli, entegre IDE'li, Skydive masaüstü kontrollü, MCP ve çoklu sağlayıcı destekli yerel öncelikli otonom AI ajan stüdyosu.**

[![CI](https://github.com/brkbyrktr/LocalAI/actions/workflows/ci.yml/badge.svg)](https://github.com/brkbyrktr/LocalAI/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/brkbyrktr/LocalAI?color=22c55e)](https://github.com/brkbyrktr/LocalAI/releases)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-555555)](#hızlı-başlangıç)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[English](README.md) · **Türkçe**

[Özellikler](#temel-özellikler) · [Mimari](#mimari) · [Hızlı Başlangıç](#hızlı-başlangıç) · [Kullanım](#kullanım) · [API](#api-özeti) · [Güvenlik](#güvenlik) · [Katkıda Bulunma](CONTRIBUTING.md)

</div>

---

## Proje Hakkında

**LocalAI Studio**, verilerinizi kendi makinenizde tutarak `llama.cpp` üzerinden yerel modeller çalıştırmanızı sağlayan; isteğe bağlı olarak bulut sağlayıcılarına şifreli işletim sistemi anahtar deposuyla bağlanan açık kaynaklı, otonom bir yapay zeka ajan çalışma ortamıdır.

Tek bir çatı altında **kapsam kilitli kodlama ajanı**, **web stüdyosu ve yerel Windows masaüstü kabuğu**, **gömülü Monaco + xterm.js IDE**, **Skydive masaüstü otomasyonu ve prosedürel beceri belleği**, **çift yönlü canlı ses hattı**, **yerel görsel/müzik üretim köprüleri**, **MCP istemci/sunucu altyapısı** ve **QR eşleştirmeli mobil PWA erişimi** sunar.

---

## Temel Özellikler

### Otonom Ajan & Kapsam Kilitli Çalışma Alanı
- **Klasör / tek dosya kilidi**, isteğe bağlı `--unrestricted` modu ve düzenleme bazlı onay (`--confirm-edit`).
- **Plan Modu** (`--plan` / `/plan`): plan onaylama, reddetme ve revize etme akışı.
- **Akıllı bağlam yönetimi** (`core/context_manager.py`): gerçek token takibi, otomatik bağlam penceresi tespiti ve `/compact` özetleme.
- **Proje kuralları ve ekler** (`core/rules_skills.py`, `core/attachments.py`): `AGENTS.md` / `CLAUDE.md` kuralları, komut izin politikaları ve metin/kod/Office/görsel dosya ekleri.
- **Kalıcı CLI & Web oturumları**, canlı araç akışı ve diff önizlemeleri.

### Entegre IDE Modu
- **Çevrimdışı hazır editör ve terminal** (`web_ui/vendor/`): gömülü **Monaco Editor** ve **xterm.js** (dış CDN gerektirmez).
- **Etkileşimli PTY terminal** (`core/ide_terminal.py`): Windows'ta `pywinpty` (ConPTY), macOS/Linux'ta yerel PTY.
- **Git ve kontrol noktaları** (`core/ide_git.py`, `core/ide_workspace.py`): status, diff, stage/unstage, commit, blame, gutter göstergeleri, dal değiştirme, AI commit mesajı ve geri alınabilir checkpoint'ler.
- **LSP & AI düzenleme** (`core/ide_lsp.py`, `core/ide_ai.py`): tanılama, sembol özeti (outline), satır içi düzenleme, kod tamamlama ve `@` bahsetmeleri.
- **Eklenti Mağazası (Open VSX & `.vsix`)** (`core/ide_extensions.py`, `web_ui/ide/ide_extensions.js`): **Open VSX** veya yerel `.vsix` dosyalarından eklenti arama/kurma; Monaco içinde canlı tema, snippet ve dil etkinleştirme (Zip-Slip ve alan adı doğrulama korumalı).

### Skydive Masaüstü Kontrolü & Beceri Belleği
- **Çok modlu ekran algılama** (`core/skydive_engine.py`, `core/desktop_*.py`): hızlı `mss` ekran yakalama, UI Automation (UIA), OCR (Windows 11'de isteğe bağlı 0 VRAM WinRT OCR) ve işaretli öğe hedefleme.
- **Donanım güvenlik koruması ve HUD** (`core/desktop_safety.py`, `core/desktop_hud.py`): acil durdurma kancaları, duraklat/devam et kontrolleri, tıklamayı geçiren HUD ve denetim günlüğü (`core/skydive_audit.py`).
- **0 VRAM prosedürel beceri belleği** (`core/skydive_skills.py`, `skydive_skills_mcp.py`): çalışan çok adımlı tarifleri ve hata→düzeltme derslerini oturumlar arasında hatırlayan SQLite FTS5 veritabanı (bağımsız stdio MCP sunucusu olarak da sunulur).

### Gerçek Zamanlı Ses Hattı
- **Çift yönlü canlı sesli sohbet** (`/ws/voice`) ve anlık dikte (`/ws/dictate`).
- **STT / TTS / VAD** (`core/voice_*.py`): `faster-whisper` konuşma tanıma, çevrimdışı işletim sistemi yedeği bulunan `edge-tts`, söz kesme (barge-in) destekli adaptif VAD ve `<80 ms` refleks onayları.

### Çoklu Sağlayıcı & Yerel Model Hub
- **Dahili Model Hub** (`core/model_hub.py`, `core/hardware_profiler.py`): RAM/GPU/VRAM profilleme, model uyumluluk tahmini, parçalı GGUF ve `mmproj` eşleştirme, kaldığı yerden devam eden Hugging Face indirmeleri ve otomatik `models-preset.ini` güncelleme.
- **Otomatik `llama.cpp` kurulumu** (`core/runtime_manager.py`): platformunuza uygun resmi `ggml-org/llama.cpp` sürümünü otomatik bulup kurar.
- **Birleşik yerel ve bulut sağlayıcılar** (`core/providers/`): yerel `llama-server`, OpenRouter (OAuth dahil), Anthropic (Claude), OpenAI (GPT), Google Gemini, Groq ve OpenAI uyumlu özel uç noktalar.

### Yerel Medya Üretim Köprüleri
- **Görsel üretimi ve düzenleme** (`image_gen.py`): ComfyUI köprüsü (metinden görsele, referans görselle düzenleme, özel checkpoint/diffusion desteği).
- **Müzik üretimi** (`music_gen.py`, `core/audiocpp_engine.py`, `core/music_cover.py`): boşta otomatik kapanma ve VRAM devri özellikli ACE-Step 1.5 ve saf C++ `audio.cpp` (MiniMax Music 3 GGUF) köprüleri.

### MCP (Model Context Protocol)
- **Tam MCP istemcisi** (`mcp_manager.py`): `stdio`, `SSE` ve `Streamable HTTP` sunucularını arayüzden veya `mcp_servers.json` üzerinden yönetir (`mcp_servers.example.json` şablonuna bakın).
- **Dahili MCP sunucusu** (`skydive_skills_mcp.py`): SQLite FTS5 Skydive Skills belleğini diğer MCP istemcilerine açar.

### Mobil Bağlantı & PWA
- **Android & iOS eşlikçi uygulaması:** Ayrı repoda yönetilir — **[brkbyrktr/LocalAI-Mobile](https://github.com/brkbyrktr/LocalAI-Mobile)** (güncel `LocalAIStudio-arm64.apk` dosyasını **[Mobil Releases](https://github.com/brkbyrktr/LocalAI-Mobile/releases/latest)** sayfasından indirebilirsiniz).
- **Kurulabilir PWA** (`web_ui/manifest.webmanifest`).
- **Çevrimdışı SVG QR eşleştirme** (`core/mobile_connect.py` / `segno`), LAN modunda rastgele bearer token doğrulaması, APK/IPA algılama (APK'yı `mobile/LocalAIStudio-arm64.apk` konumuna koyabilirsiniz) ve isteğe bağlı USB ADB kurulum yardımcıları.

### Sıfır Kesinti Güncelleme (Blue/Green Supervisor)
- `supervisor.py`, genel `8787` portunun arkasında Blue/Green worker yuvaları çalıştırır; `self_dev.py` ise `.self_dev/staging` alanında izole test ve anlık geri alma (rollback) desteği sağlar.

---

## Mimari

```mermaid
flowchart TD
    User["Kullanıcı (Tarayıcı / Masaüstü / CLI / Mobil PWA)"] --> Sup["Blue/Green Supervisor (:8787)"]
    Sup --> Web["web_agent.py (Starlette + WebSockets)"]
    User --> CLI["local_agent.py (CLI Ajan)"]
    Web --> Core["core/ Alt Sistemleri"]
    CLI --> Core

    Core --> Prov["Sağlayıcı Kaydı (llama-server / Bulut API)"]
    Core --> Hub["Model Hub & Donanım Profilleyici"]
    Core --> IDE["IDE Modu (Monaco / xterm.js / Git / LSP)"]
    Core --> Skydive["Skydive Motoru (Vision / UIA / OCR / Güvenlik)"]
    Core --> Voice["Ses Hattı (faster-whisper / edge-tts / VAD)"]
    Core --> Media["Medya Köprüleri (ComfyUI / ACE-Step / audio.cpp)"]
    Core --> MCP["MCP Yöneticisi (stdio / SSE / Streamable HTTP)"]
    Skydive --> Skills["SQLite FTS5 Beceri Belleği (skydive_skills_mcp.py)"]
```

---

## Hızlı Başlangıç

### Gereksinimler
- **Python 3.12+** (3.12 ve 3.13 üzerinde test edildi)
- **Node.js 18+** (isteğe bağlı; yalnızca Playwright / `npx` MCP sunucuları ve `browser_worker.mjs` için)
- **Donanım:** Sadece CPU, Apple Silicon veya NVIDIA/AMD GPU ile çalışır. Yerel 7B–35B MoE GGUF modelleri için 16–32 GB RAM ve 8 GB+ VRAM önerilir.

### 1. Klonlayın ve Kurun

```bash
git clone https://github.com/brkbyrktr/LocalAI.git
cd LocalAI

python -m venv .venv
```

Sanal ortamı etkinleştirip bağımlılıkları kurun:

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

> **İsteğe bağlı paketler:**
> - **Windows 11 yerel hızlı OCR (0 VRAM):** `pip install winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Globalization winrt-Windows.Graphics.Imaging winrt-Windows.Media.Ocr winrt-Windows.Storage winrt-Windows.Storage.Streams`
> - **`faster-whisper` için NVIDIA CUDA 12:** `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`

### 2. İsteğe Bağlı Yapılandırma Şablonları

Yerel durum ve gizli ayar dosyaları `.gitignore` içindedir. İhtiyacınıza göre şablonları kopyalayabilirsiniz:

```bash
cp security_config.example.json security_config.json
cp mcp_servers.example.json mcp_servers.json
cp models-preset.example.ini models-preset.ini
```

### 3. Yerel Modelleri İndirin (veya Bulut Sağlayıcı Bağlayın)

- Web arayüzündeki **Model Hub** ile `llama.cpp` kurulumunu yapabilir ve donanım uyumluluğunu görerek GGUF modeller indirebilirsiniz.
- `core/model_hub.py` içindeki önerilen örnek modeller:
  - [`unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF`](https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF) — MoE kodlama ve ajanlık
  - [`bartowski/Qwen2.5-Coder-7B-Instruct-GGUF`](https://huggingface.co/bartowski/Qwen2.5-Coder-7B-Instruct-GGUF) — 8 GB VRAM için hızlı 7B kod modeli
  - [`unsloth/Qwen2.5-VL-7B-Instruct-GGUF`](https://huggingface.co/unsloth/Qwen2.5-VL-7B-Instruct-GGUF) — kompakt görsel-dil modeli
  - [`unsloth/gemma-3-12b-it-GGUF`](https://huggingface.co/unsloth/gemma-3-12b-it-GGUF) — Türkçe dahil güçlü çok dilli + Vision model
  - [`bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF`](https://huggingface.co/bartowski/DeepSeek-R1-Distill-Qwen-14B-GGUF) — adım adım muhakeme ve hata ayıklama
  - [`bartowski/Llama-3.2-3B-Instruct-GGUF`](https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF) — düşük donanımda akıcı çalışan hafif model
- Veya **Ayarlar → Sağlayıcılar** ekranından OpenRouter / Anthropic / OpenAI / Gemini / Groq API anahtarlarınızı şifreli olarak kaydedebilirsiniz.

### 4. LocalAI Studio'yu Başlatın

| Mod | Windows | macOS / Linux |
|-----|---------|---------------|
| **Web Stüdyosu (Önerilen)** | `.\agent-ui.bat` | `./start-unix.sh` (veya `start-mac.command`) |
| **Yerel Masaüstü Kabuğu (WebView2 + Tray)** | `.\agent-desktop.bat` | Web arayüzüne yönlendirir |
| **CLI Ajanı** | `.\agent.bat "C:\yol\proje"` | `python local_agent.py /yol/proje` |

Stüdyo `http://127.0.0.1:8787` adresinde açılır (`llama-server` OpenAI uyumlu API varsayılanı: `http://127.0.0.1:8080/v1`).

> **İpucu:** Hem Windows başlatıcıları (`agent-ui.bat`, `agent-desktop.bat`, `agent.bat` → `setup-venv.bat`) hem de Unix başlatıcıları (`start-unix.sh`, `start-mac.command`), 1. adımı atlasanız bile ilk çalıştırmada `.venv` ortamını otomatik oluşturup `requirements.txt` bağımlılıklarını kurar.

---

## Kullanım

### CLI Parametreleri (`local_agent.py`)

```bash
# Shell ve ADB araçlarıyla klasör kapsamlı ajan başlat
python local_agent.py /yol/proje --shell --adb

# Plan Modu + onaysız otonom çalıştırma
python local_agent.py /yol/proje --shell --plan --yolo

# Tek seferlik görev çalıştır ve çık
python local_agent.py /yol/proje --prompt "Bu reponun mimarisini özetle"
```

### Sohbet İçi Slash Komutları

| Komut | Açıklama |
|-------|----------|
| `/smart` | Ana akıllı/Vision model presetine geç |
| `/fast` | Hızlı 9B presetine geç (`qwythos-9b-v2`) |
| `/qwen4` | `qwen4-35b-heretic` presetine geç |
| `/think` | Düşünme modunu aç / kapat |
| `/plan` | Plan Modunu aç / kapat |
| `/yolo` | Shell/ADB onaylarını aç / kapat |
| `/screen` | Anlık ekran görüntüsünü modele gönder |
| `/mcp` | MCP sunucu durumunu gör veya bağlan (`/mcp status`, `/mcp connect <ad>`) |
| `/clear` | Sohbet geçmişini temizle |

### Testleri Çalıştırma

```bash
pytest -v
```

---

## API Özeti

LocalAI Studio, `8787` portunda alt sistemlere ayrılmış REST ve WebSocket uç noktaları sunar:

- **Çekirdek & Durum:** `/api/ping`, `/api/state`, `/api/config`, `/api/telemetry`, `/api/hardware`, `/api/security`, `/api/wake`, `/api/sleep`, `/api/stop`, `/api/compact`
- **Sohbetler & Planlar:** `/api/conversations/*`, `/api/plan/approve`, `/api/plan/revise`, `/api/plan/reject`, `/api/upload`, `/api/screen`
- **Sağlayıcılar & Model Hub:** `/api/providers/*`, `/api/auth/openrouter/*`, `/api/hub/*`, `/api/runtime/*`
- **IDE Modu:** `/api/ide/tree`, `/api/ide/file`, `/api/ide/search`, `/api/ide/git/*`, `/api/ide/lsp/*`, `/api/ide/terminals/*`, `/api/ide/checkpoints/*`, `/api/ide/ai/*`
- **Skydive & Beceriler:** `/api/skydive/status`, `/api/skydive/audit`, `/api/skydive/pause`, `/api/skydive/stop`, `/api/skydive/skills/*`
- **Ses, Medya & Mobil:** `/api/voice/*`, `/api/media/*`, `/api/music/cover`, `/api/mobile/*`, `/mobile/pair`, `/api/mcp/*`
- **WebSocket Kanalları:** `/ws/agent`, `/ws/voice`, `/ws/dictate`, `/ws/ide`, `/ws/lsp`, `/ws/terminal`

---

## Güvenlik

- **Varsayılan olarak sadece localhost:** Sunucu `127.0.0.1` üzerinde başlar (`lan_enabled: false`).
- **Korumalı LAN erişimi:** Mobil eşleştirme, yerel `.gitignore` içindeki `security_config.json` dosyasında saklanan rastgele bearer token kullanır.
- **Şifreli anahtar saklama:** Sağlayıcı API anahtarları işletim sistemi keyring, Windows DPAPI veya `0600` POSIX dosyasında tutulur (`core/secret_store.py`).
- **Özel veriler Git'e girmez:** Sohbet geçmişi, modeller, veritabanları, token'lar ve çalışma önbellekleri `.gitignore` ile hariç tutulur.

Güvenlik açıklarını herkese açık issue açmak yerine özel olarak bildirin — bkz. [SECURITY.md](SECURITY.md).

---

## Katkıda Bulunma

Katkılarınızı bekliyoruz! Pull request açmadan önce [CONTRIBUTING.md](CONTRIBUTING.md) ve [Davranış Kuralları](CODE_OF_CONDUCT.md) belgelerini inceleyin.

## Lisans

[MIT License](LICENSE) ile lisanslanmıştır. © 2026 Burak Bayraktar.
