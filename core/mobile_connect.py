"""Offline SVG QR generator, APK/IPA discovery, Android & iOS pairing/PWA install page, and USB ADB auto-installer."""

from __future__ import annotations

import html
import io
import json
import subprocess
import urllib.parse
from pathlib import Path
from typing import Any

from core import paths as core_paths

MOBILE_PACKAGE_ID = "com.localai.studio"


def find_apk_path(app_root: Path | None = None) -> Path | None:
    root = app_root or core_paths.APP_ROOT
    candidates = [
        root / "mobile" / "LocalAIStudio-arm64.apk",
        root / "mobile" / "LocalAIMobile" / "android" / "app" / "build" / "outputs" / "apk" / "release" / "app-release.apk",
        root / "mobile" / "LocalAIStudio.apk",
    ]
    for p in candidates:
        if p.is_file() and p.stat().st_size > 100_000:
            return p
    return None


def find_ipa_path(app_root: Path | None = None) -> Path | None:
    root = app_root or core_paths.APP_ROOT
    candidates = [
        root / "mobile" / "LocalAIStudio.ipa",
        root / "mobile" / "LocalAIMobile" / "ios" / "build" / "LocalAIStudio.ipa",
        root / "mobile" / "LocalAIMobile" / "build" / "LocalAIStudio.ipa",
    ]
    for p in candidates:
        if p.is_file() and p.stat().st_size > 100_000:
            return p
    return None


def detect_mobile_os(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if any(tok in ua for tok in ("iphone", "ipad", "ipod")):
        return "ios"
    return "android"


def build_mobile_urls(primary_url: str, *, token: str = "") -> dict[str, str]:
    base = str(primary_url or "http://127.0.0.1:8787").rstrip("/")
    qs = f"?token={urllib.parse.quote(token)}" if token else ""
    ios_qs = f"?os=ios&token={urllib.parse.quote(token)}" if token else "?os=ios"
    deep_qs = f"url={urllib.parse.quote(base, safe='')}"
    if token:
        deep_qs += f"&token={urllib.parse.quote(token, safe='')}"
    return {
        "base_url": base,
        "pair_url": f"{base}/mobile/pair{qs}",
        "ios_pair_url": f"{base}/mobile/pair{ios_qs}",
        "apk_url": f"{base}/api/mobile/apk{qs}",
        "ipa_url": f"{base}/api/mobile/ipa{qs}",
        "web_url": f"{base}/{qs}",
        "deep_link_url": f"localai://pair?{deep_qs}",
    }


def render_qr_svg(url: str, *, scale: int = 7) -> str:
    """Render crisp, high-contrast scalable SVG QR code offline using pure-Python segno."""
    import segno

    qr = segno.make(url, error="m", micro=False)
    buf = io.BytesIO()
    qr.save(buf, kind="svg", omitsize=True, border=4, dark="#090c14", light="#ffffff", xmldecl=False)
    return buf.getvalue().decode("utf-8")


def render_mobile_pair_html(
    *,
    base_url: str,
    token: str = "",
    apk_available: bool = False,
    apk_name: str = "LocalAIStudio-arm64.apk",
    apk_size_mb: float = 0.0,
    ipa_available: bool = False,
    ipa_name: str = "LocalAIStudio.ipa",
    ipa_size_mb: float = 0.0,
    preferred_os: str = "",
) -> str:
    esc_base = html.escape(base_url, quote=True)
    esc_tok = html.escape(token, quote=True)
    esc_name = html.escape(apk_name, quote=True)
    esc_ipa_name = html.escape(ipa_name, quote=True)
    qs = f"?token={urllib.parse.quote(token)}" if token else ""
    apk_href = f"/api/mobile/apk{qs}"
    ipa_href = f"/api/mobile/ipa{qs}"
    web_href = f"/{qs}" if token else "/"
    deep_link_url = build_mobile_urls(base_url, token=token)["deep_link_url"]
    intent_url = (
        f"intent://main#Intent;"
        f"package={MOBILE_PACKAGE_ID};"
        f"action=android.intent.action.MAIN;"
        f"category=android.intent.category.LAUNCHER;"
        f"end"
    )
    init_os = preferred_os.lower() if preferred_os.lower() in ("android", "ios") else "android"
    explicit_os = preferred_os.lower() in ("android", "ios")
    size_label = f"{apk_size_mb:.1f} MB" if apk_size_mb > 0 else "APK"
    ipa_size_label = f"{ipa_size_mb:.1f} MB" if ipa_size_mb > 0 else "IPA"

    android_auto_block = (
        f"""
        <div class="auto-box" id="autoBox">
          <div class="auto-row">
            <span class="pulse-dot"></span>
            <span id="autoText">Uygulama kurulu değilse <strong>{esc_name} ({size_label})</strong> <span id="cdNum">2</span> sn içinde otomatik indirilecek...</span>
          </div>
          <button type="button" class="mini-btn" id="cancelAutoBtn">İptal</button>
        </div>
        <a class="btn primary" id="dlApkBtn" href="{html.escape(apk_href, quote=True)}" download="{html.escape(apk_name, quote=True)}">
          Android APK İndir ({size_label})
        </a>
        """
        if apk_available
        else '<div class="warn-box">Bu bilgisayarda henüz derlenmiş Android APK dosyası bulunamadı. Tarayıcıdan hemen kullanabilirsiniz.</div>'
    )

    ios_ipa_block = (
        f"""
        <a class="btn secondary-accent" id="dlIpaBtn" href="{html.escape(ipa_href, quote=True)}" download="{html.escape(ipa_name, quote=True)}">
          iOS IPA İndir ({esc_ipa_name} · {ipa_size_label})
        </a>
        <div class="sub-note">İmzalı IPA dosyasını AltStore, Sideloadly veya TestFlight / MDM ile iPhone/iPad&apos;e yükleyebilirsiniz.</div>
        """
        if ipa_available
        else (
            '<div class="ios-info-box">'
            '<strong>Anında Tam Ekran iOS Kullanımı (Ücretsiz PWA)</strong>'
            '<span>Apple iOS doğrudan APK kurulumuna izin vermez; aşağıdaki düğmeyle Safari&apos;de açıp '
            '<strong>Ana Ekrana Ekle</strong> seçeneğiyle tam ekran uygulama gibi kullanabilirsiniz. '
            '(Yerel <code>.ipa</code> için <code>mobile/LocalAIMobile/eas.json</code> ile EAS Build veya Mac Xcode kullanılabilir.)</span>'
            '</div>'
        )
    )

    tok_block = (
        f"""
        <div class="info-row">
          <div>
            <div class="lbl">Eşleştirme Token&apos;ı</div>
            <div class="val" id="tokVal">{esc_tok}</div>
          </div>
          <button type="button" class="mini-btn" data-copy="{esc_tok}">Kopyala</button>
        </div>
        """
        if token
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
<meta name="theme-color" content="#090a0f" />
<meta name="apple-mobile-web-app-capable" content="yes" />
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
<meta name="apple-mobile-web-app-title" content="LocalAI Studio" />
<link rel="manifest" href="/manifest.webmanifest" />
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png" />
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%237b96ff' stroke-width='2'%3E%3Cpath d='M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9L12 3z'/%3E%3Ccircle cx='12' cy='12' r='2.8' fill='%237b96ff' stroke='none'/%3E%3C/svg%3E" />
<title>LocalAI Studio — Android &amp; iOS Bağlantı</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    min-height: 100dvh; background: radial-gradient(ellipse at top, #131b35 0%, #090a0f 62%, #05060b 100%);
    color: #eef2ff; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    display: flex; align-items: center; justify-content: center; padding: 18px;
  }}
  .card {{
    width: 100%; max-width: 440px; padding: 22px 19px; border-radius: 22px;
    background: rgba(15, 19, 32, 0.90); border: 1px solid rgba(123, 150, 255, 0.25);
    box-shadow: 0 24px 64px rgba(0,0,0,0.55); display: flex; flex-direction: column; gap: 13px;
  }}
  .brand {{ display: flex; align-items: center; gap: 12px; }}
  .logo {{
    width: 46px; height: 46px; border-radius: 14px; display: flex; align-items: center; justify-content: center;
    background: rgba(123, 150, 255, 0.14); border: 1px solid rgba(123, 150, 255, 0.35); color: #7b96ff; flex-shrink: 0;
  }}
  h1 {{ font-size: 19px; font-weight: 700; letter-spacing: -0.02em; }}
  .sub {{ font-size: 12.5px; color: #94a3b8; margin-top: 2px; }}
  .os-tabs {{
    display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 3px;
    border-radius: 12px; background: rgba(0, 0, 0, 0.34); border: 1px solid rgba(255,255,255,0.08);
  }}
  .os-tab {{
    height: 36px; border: none; border-radius: 9px; background: transparent;
    color: #94a3b8; font-size: 13px; font-weight: 600; cursor: pointer;
    transition: background 0.16s, color 0.16s;
  }}
  .os-tab.active {{
    background: rgba(123, 150, 255, 0.2); color: #eef2ff;
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.12);
  }}
  .os-pane {{ display: flex; flex-direction: column; gap: 11px; }}
  .os-pane[hidden] {{ display: none; }}
  .auto-box {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 11px 12px; border-radius: 13px; font-size: 12.5px; color: #cffafe;
    background: rgba(34, 211, 238, 0.09); border: 1px solid rgba(34, 211, 238, 0.28);
  }}
  .auto-row {{ display: flex; align-items: center; gap: 8px; line-height: 1.38; }}
  .pulse-dot {{ width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: #22d3ee; box-shadow: 0 0 10px #22d3ee; }}
  .warn-box {{
    padding: 10px 12px; border-radius: 12px; font-size: 12.5px; color: #fde68a;
    background: rgba(251, 191, 36, 0.1); border: 1px solid rgba(251, 191, 36, 0.3);
  }}
  .ios-info-box {{
    display: flex; flex-direction: column; gap: 5px;
    padding: 11px 12px; border-radius: 13px; font-size: 12px; line-height: 1.45; color: #dbeafe;
    background: rgba(123, 150, 255, 0.1); border: 1px solid rgba(123, 150, 255, 0.3);
  }}
  .ios-info-box code {{
    font-family: ui-monospace, Consolas, monospace; font-size: 11px;
    background: rgba(0,0,0,0.28); padding: 1px 4px; border-radius: 4px;
  }}
  .sub-note {{ font-size: 11.5px; color: #94a3b8; line-height: 1.4; }}
  .btn {{
    display: flex; align-items: center; justify-content: center; height: 46px; border-radius: 13px;
    font-size: 14px; font-weight: 600; text-decoration: none; cursor: pointer; border: none;
  }}
  .btn.primary {{ background: linear-gradient(135deg, #7b96ff, #22d3ee); color: #060912; }}
  .btn.secondary-accent {{ background: rgba(123, 150, 255, 0.2); color: #e0e7ff; border: 1px solid rgba(123, 150, 255, 0.44); }}
  .btn.open {{ background: rgba(74, 222, 128, 0.16); color: #86efac; border: 1px solid rgba(74, 222, 128, 0.4); }}
  .btn.ghost {{ background: rgba(255,255,255,0.06); color: #e2e8f0; border: 1px solid rgba(255,255,255,0.12); }}
  .info-row {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 11px 12px; border-radius: 12px; background: rgba(0,0,0,0.28); border: 1px solid rgba(255,255,255,0.09);
  }}
  .lbl {{ font-size: 11px; color: #8590a8; text-transform: uppercase; letter-spacing: 0.05em; }}
  .val {{ font-family: ui-monospace, Consolas, monospace; font-size: 12.5px; color: #f8fafc; word-break: break-all; margin-top: 2px; }}
  .mini-btn {{
    padding: 6px 10px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.16);
    background: rgba(255,255,255,0.06); color: #e2e8f0; font-size: 12px; flex-shrink: 0; cursor: pointer;
  }}
  .steps {{
    font-size: 12px; color: #94a3b8; line-height: 1.55; padding-left: 17px;
  }}
  .steps strong {{ color: #e2e8f0; }}
</style>
</head>
<body>
  <div class="card">
    <div class="brand">
      <div class="logo">
        <svg aria-hidden="true" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9L12 3z" />
          <circle cx="12" cy="12" r="2.8" fill="currentColor" stroke="none" />
        </svg>
      </div>
      <div>
        <h1>LocalAI Studio Mobil</h1>
        <div class="sub">Android ve iOS (iPhone / iPad) için hızlı eşleştirme</div>
      </div>
    </div>

    <div class="os-tabs" role="tablist" aria-label="Platform seçimi">
      <button type="button" class="os-tab{' active' if init_os == 'android' else ''}" data-os="android" role="tab" aria-selected="{'true' if init_os == 'android' else 'false'}">Android</button>
      <button type="button" class="os-tab{' active' if init_os == 'ios' else ''}" data-os="ios" role="tab" aria-selected="{'true' if init_os == 'ios' else 'false'}">iOS (iPhone / iPad)</button>
    </div>

    <div class="os-pane" id="paneAndroid"{' hidden' if init_os != 'android' else ''}>
      {android_auto_block}
      <a class="btn open" id="pairDeepLinkBtn" href="{html.escape(deep_link_url, quote=True)}">Uygulamada Eşleştir &amp; Aç</a>
      <a class="btn ghost" id="openAppBtn" href="{html.escape(intent_url, quote=True)}">Kurulu Uygulamayı Aç</a>
      <a class="btn ghost" href="{html.escape(web_href, quote=True)}">Kurmadan Tarayıcıda Aç</a>
      <ol class="steps">
        <li>Uygulama kurulu değilse indirilen <strong>{html.escape(apk_name)}</strong> dosyasına dokunup <strong>Yükle</strong>&apos;yi seçin.</li>
        <li>İlk kurulumda Android sorarsa <em>“Bilinmeyen uygulamalara izin ver”</em> seçeneğini açın.</li>
        <li>Uygulamayı açtığınızda bu ağdaki PC otomatik bulunur ve uyandırılır.</li>
      </ol>
    </div>

    <div class="os-pane" id="paneIos"{' hidden' if init_os != 'ios' else ''}>
      <a class="btn primary" id="iosOpenPwaBtn" href="{html.escape(web_href, quote=True)}">iPhone / iPad&apos;de Uygulamayı Aç (PWA)</a>
      {ios_ipa_block}
      <a class="btn open" id="iosDeepLinkBtn" href="{html.escape(deep_link_url, quote=True)}">Kurulu iOS Uygulamasında Aç</a>
      <ol class="steps">
        <li>Yukarıdaki düğmeyle <strong>Safari</strong>&apos;de açın (Chrome/uygulama içi tarayıcı yerine Safari önerilir).</li>
        <li>Ekranın altındaki <strong>Paylaş (↑)</strong> simgesine dokunun.</li>
        <li><strong>“Ana Ekrana Ekle”</strong> seçeneğine dokunup onaylayın — LocalAI Studio tam ekran uygulama olarak ana ekrana eklenir.</li>
      </ol>
    </div>

    <div class="info-row">
      <div>
        <div class="lbl">PC Sunucu Adresi</div>
        <div class="val">{esc_base}</div>
      </div>
      <button type="button" class="mini-btn" data-copy="{esc_base}">Kopyala</button>
    </div>
    {tok_block}
  </div>
<script>
  function copyText(txt, btn) {{
    navigator.clipboard?.writeText(txt).catch(() => {{}});
    if (btn) {{ const old = btn.textContent; btn.textContent = "✓"; setTimeout(() => btn.textContent = old, 1200); }}
  }}
  document.querySelectorAll("[data-copy]").forEach((btn) => {{
    btn.addEventListener("click", () => copyText(btn.getAttribute("data-copy") || "", btn));
  }});

  const apkAvailable = {"true" if apk_available else "false"};
  const apkHref = {json.dumps(apk_href)};
  const explicitOs = {"true" if explicit_os else "false"};
  let currentOs = {json.dumps(init_os)};
  let cancelled = false;
  let cdTimer = null;

  const cdEl = document.getElementById("cdNum");
  const autoText = document.getElementById("autoText");
  const cancelBtn = document.getElementById("cancelAutoBtn");

  function stopAutoDownload(reason) {{
    cancelled = true;
    if (cdTimer) {{ clearInterval(cdTimer); cdTimer = null; }}
    if (reason && autoText) autoText.textContent = reason;
    if (reason && cancelBtn) cancelBtn.style.display = "none";
  }}

  function setOs(os) {{
    currentOs = os === "ios" ? "ios" : "android";
    document.querySelectorAll(".os-tab").forEach((t) => {{
      const active = t.getAttribute("data-os") === currentOs;
      t.classList.toggle("active", active);
      t.setAttribute("aria-selected", active ? "true" : "false");
    }});
    document.getElementById("paneAndroid").hidden = currentOs !== "android";
    document.getElementById("paneIos").hidden = currentOs !== "ios";
    if (currentOs !== "android") {{
      stopAutoDownload("");
    }}
  }}

  document.querySelectorAll(".os-tab").forEach((t) => {{
    t.addEventListener("click", () => setOs(t.getAttribute("data-os")));
  }});

  if (!explicitOs) {{
    const isIpadDesktop = navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
    const isIosUa = /iPad|iPhone|iPod/i.test(navigator.userAgent || "") || isIpadDesktop;
    if (isIosUa) setOs("ios");
  }}

  if (cancelBtn) {{
    cancelBtn.onclick = () => stopAutoDownload("Otomatik indirme iptal edildi. İsterseniz aşağıdaki düğmeden indirebilirsiniz.");
  }}
  document.getElementById("pairDeepLinkBtn")?.addEventListener("click", () => stopAutoDownload(""));
  document.getElementById("openAppBtn")?.addEventListener("click", () => stopAutoDownload(""));
  document.getElementById("iosOpenPwaBtn")?.addEventListener("click", () => stopAutoDownload(""));
  document.getElementById("iosDeepLinkBtn")?.addEventListener("click", () => stopAutoDownload(""));

  if (apkAvailable && currentOs === "android") {{
    let left = 2;
    cdTimer = setInterval(() => {{
      if (cancelled || currentOs !== "android") {{ stopAutoDownload(""); return; }}
      left -= 1;
      if (cdEl) cdEl.textContent = String(Math.max(0, left));
      if (left <= 0) {{
        stopAutoDownload("APK indirmesi başlatıldı — indirilen dosyaya dokunarak yükleyebilirsiniz.");
        const a = document.createElement("a");
        a.href = apkHref;
        a.download = {json.dumps(apk_name)};
        document.body.appendChild(a);
        a.click();
        a.remove();
      }}
    }}, 950);
  }}
</script>
</body>
</html>"""


def adb_install_and_launch(adb_exe: Path, apk_path: Path, *, serial: str = "", port: int = 8787) -> dict[str, Any]:
    """Install APK directly onto a USB-connected Android phone, set reverse tunnel, and launch app."""
    base = [str(adb_exe)] + (["-s", serial] if serial else [])
    try:
        subprocess.run(
            [*base, "reverse", f"tcp:{port}", f"tcp:{port}"],
            capture_output=True, text=True, timeout=8, creationflags=core_paths.NO_WINDOW_FLAG,
        )
        proc = subprocess.run(
            [*base, "install", "-r", str(apk_path)],
            capture_output=True, text=True, timeout=120, creationflags=core_paths.NO_WINDOW_FLAG,
        )
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        if proc.returncode != 0 or "Success" not in out:
            return {"ok": False, "error": out or f"adb install başarısız (kod {proc.returncode})"}
        subprocess.run(
            [*base, "shell", "monkey", "-p", MOBILE_PACKAGE_ID, "-c", "android.intent.category.LAUNCHER", "1"],
            capture_output=True, text=True, timeout=10, creationflags=core_paths.NO_WINDOW_FLAG,
        )
        return {"ok": True, "message": f"{apk_path.name} telefona kuruldu ve uygulama başlatıldı!"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
