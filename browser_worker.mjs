// Persistent headless Chrome browser worker for LocalAI `web_browser` tool.
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const localPlaywrightPath = path.join(__dirname, "mcp-playwright", "node_modules", "playwright", "index.js");
const { chromium } = require(fs.existsSync(localPlaywrightPath) ? localPlaywrightPath : "playwright");

let browser = null;
let context = null;
let page = null;

function findChromeExe() {
  const candidates = [
    process.env.CHROME_EXE_PATH,
    `${process.env.ProgramFiles || "C:\\Program Files"}\\Google\\Chrome\\Application\\chrome.exe`,
    `${process.env["ProgramFiles(x86)"] || "C:\\Program Files (x86)"}\\Google\\Chrome\\Application\\chrome.exe`,
    `${process.env.LocalAppData || ""}\\Google\\Chrome\\Application\\chrome.exe`,
  ].filter(Boolean);
  for (const p of candidates) {
    try {
      if (fs.existsSync(p)) return p;
    } catch {}
  }
  return undefined;
}

async function ensurePage(headless = true) {
  if (!browser || !browser.isConnected()) {
    const exe = findChromeExe();
    browser = await chromium.launch({
      headless,
      executablePath: exe,
      channel: exe ? undefined : "chrome",
      args: ["--disable-blink-features=AutomationControlled", "--no-sandbox"],
    });
    context = null;
    page = null;
  }
  if (!context) {
    context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
      locale: "tr-TR",
      userAgent:
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
    });
    page = null;
  }
  if (!page || page.isClosed()) {
    page = await context.newPage();
    page.setDefaultTimeout(15000);
  }
  return page;
}

async function capturePageState(pg, fullPage = false) {
  const url = pg.url();
  let title = "";
  try {
    title = await pg.title();
  } catch {}

  let domInfo = { text: "", links: [], inputs: [], buttons: [], scrollY: 0, scrollH: 0 };
  try {
    domInfo = await pg.evaluate(() => {
      const clean = (s) => String(s || "").replace(/\s+/g, " ").trim();
      const rawText = document.body ? document.body.innerText || "" : "";
      const textLines = rawText
        .split("\n")
        .map((l) => l.trim())
        .filter(Boolean);
      const compactText = textLines.join("\n").slice(0, 5600);

      const links = [];
      for (const a of Array.from(document.querySelectorAll("a[href]"))) {
        const rect = a.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const txt = clean(a.innerText || a.getAttribute("aria-label") || "");
        const href = a.href || "";
        if (!txt || !href || href.startsWith("javascript:")) continue;
        links.push({ text: txt.slice(0, 80), href: href.slice(0, 180) });
        if (links.length >= 18) break;
      }

      const inputs = [];
      for (const el of Array.from(document.querySelectorAll("input, textarea, select"))) {
        const rect = el.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const t = (el.getAttribute("type") || el.tagName).toLowerCase();
        if (t === "hidden") continue;
        const id = el.id ? `#${el.id}` : "";
        const name = el.getAttribute("name") ? `[name="${el.getAttribute("name")}"]` : "";
        const ph = el.getAttribute("placeholder") || el.getAttribute("aria-label") || "";
        inputs.push({
          selector: id || name || el.tagName.toLowerCase(),
          type: t,
          placeholder: clean(ph).slice(0, 60),
        });
        if (inputs.length >= 10) break;
      }

      const buttons = [];
      for (const b of Array.from(document.querySelectorAll("button, [role='button'], input[type='submit']"))) {
        const rect = b.getBoundingClientRect();
        if (rect.width <= 0 || rect.height <= 0) continue;
        const txt = clean(b.innerText || b.value || b.getAttribute("aria-label") || "");
        if (!txt) continue;
        const id = b.id ? `#${b.id}` : "";
        buttons.push({ text: txt.slice(0, 60), selector: id || `button:has-text("${txt.slice(0, 32).replace(/"/g, '\\"')}")` });
        if (buttons.length >= 10) break;
      }

      return {
        text: compactText,
        links,
        inputs,
        buttons,
        scrollY: Math.round(window.scrollY || 0),
        scrollH: Math.round(document.documentElement?.scrollHeight || 0),
      };
    });
  } catch {}

  let screenshotB64 = "";
  try {
    const buf = await pg.screenshot({ type: "jpeg", quality: 74, fullPage: Boolean(fullPage) });
    screenshotB64 = buf.toString("base64");
  } catch {}

  const lowTitle = `${title} ${(domInfo.text || "").slice(0, 600)}`.toLowerCase();
  const hasGate =
    lowTitle.includes("verify you are human") ||
    lowTitle.includes("cf-turnstile") ||
    lowTitle.includes("g-recaptcha") ||
    lowTitle.includes("robot değilim");

  return {
    ok: true,
    url,
    title,
    ...domInfo,
    captcha_gate: hasGate,
    screenshot_b64: screenshotB64,
    mime: "image/jpeg",
  };
}

async function handleAction(req) {
  const action = String(req.action || "open").toLowerCase();
  const args = req.args || {};

  if (action === "close") {
    if (browser) {
      await browser.close().catch(() => {});
      browser = null;
      context = null;
      page = null;
    }
    return { ok: true, closed: true, message: "Tarayıcı oturumu kapatıldı." };
  }

  const pg = await ensurePage(args.headless !== false);

  if (action === "open") {
    let targetUrl = String(args.url || "").trim();
    if (!targetUrl) return { ok: false, error: "URL gerekli." };
    if (!/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(targetUrl)) {
      targetUrl = `https://${targetUrl}`;
    }
    await pg.goto(targetUrl, { waitUntil: "domcontentloaded", timeout: 22000 });
    await pg.waitForLoadState("networkidle", { timeout: 3000 }).catch(() => {});
    await pg.waitForTimeout(450);
    return await capturePageState(pg, Boolean(args.full_page));
  }

  if (action === "search") {
    const q = String(args.query || "").trim();
    if (!q) return { ok: false, error: "Arama sorgusu ('query') boş olamaz." };
    const searchUrl = `https://duckduckgo.com/?q=${encodeURIComponent(q)}&kl=tr-tr`;
    await pg.goto(searchUrl, { waitUntil: "domcontentloaded", timeout: 22000 });
    await pg.waitForLoadState("networkidle", { timeout: 3500 }).catch(() => {});
    await pg.waitForTimeout(700);
    return await capturePageState(pg, false);
  }

  if (action === "click") {
    const selector = String(args.selector || "").trim();
    const txt = String(args.text || "").trim();
    if (typeof args.x === "number" && typeof args.y === "number") {
      await pg.mouse.click(args.x, args.y);
    } else if (selector) {
      await pg.locator(selector).first().click({ timeout: 8000 });
    } else if (txt) {
      await pg.getByText(txt, { exact: false }).first().click({ timeout: 8000 });
    } else {
      return { ok: false, error: "click için selector, text veya (x, y) koordinatı gerekli." };
    }
    await pg.waitForLoadState("networkidle", { timeout: 2500 }).catch(() => {});
    await pg.waitForTimeout(550);
    return await capturePageState(pg, false);
  }

  if (action === "type") {
    const selector = String(args.selector || "").trim();
    const val = String(args.text || "");
    if (selector) {
      const loc = pg.locator(selector).first();
      await loc.click({ timeout: 8000 });
      await loc.fill(val);
    } else {
      await pg.keyboard.type(val);
    }
    if (args.press_enter) {
      await pg.keyboard.press("Enter");
      await pg.waitForLoadState("networkidle", { timeout: 3000 }).catch(() => {});
      await pg.waitForTimeout(700);
    } else {
      await pg.waitForTimeout(250);
    }
    return await capturePageState(pg, false);
  }

  if (action === "scroll") {
    const dir = String(args.direction || "down").toLowerCase();
    const amt = Number(args.amount || 680);
    await pg.evaluate(({ dir, amt }) => {
      if (dir === "top") window.scrollTo(0, 0);
      else if (dir === "bottom") window.scrollTo(0, document.documentElement.scrollHeight);
      else window.scrollBy(0, dir === "up" ? -amt : amt);
    }, { dir, amt });
    await pg.waitForTimeout(350);
    return await capturePageState(pg, false);
  }

  if (action === "back") {
    await pg.goBack({ timeout: 10000 }).catch(() => {});
    await pg.waitForTimeout(400);
    return await capturePageState(pg, false);
  }

  if (action === "eval_js") {
    const script = String(args.script || "").trim();
    if (!script) return { ok: false, error: "script boş olamaz." };
    const evalRes = await pg.evaluate((src) => {
      const fn = new Function(`return (${src})`);
      const out = fn();
      return typeof out === "string" ? out : JSON.stringify(out, null, 2);
    }, script);
    const snap = await capturePageState(pg, false);
    snap.eval_result = String(evalRes ?? "").slice(0, 6000);
    return snap;
  }

  if (action === "snapshot") {
    return await capturePageState(pg, Boolean(args.full_page));
  }

  return { ok: false, error: `Bilinmeyen tarayıcı eylemi: ${action}` };
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", async (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let id = null;
  try {
    const req = JSON.parse(trimmed);
    id = req.id ?? null;
    const res = await handleAction(req);
    process.stdout.write(JSON.stringify({ id, ...res }) + "\n");
  } catch (err) {
    process.stdout.write(
      JSON.stringify({ id, ok: false, error: err && err.message ? err.message : String(err) }) + "\n"
    );
  }
});

rl.on("close", async () => {
  if (browser) await browser.close().catch(() => {});
  process.exit(0);
});
