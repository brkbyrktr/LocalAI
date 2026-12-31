"""Unified Skydive Desktop Control Engine combining MSS Vision, UIA, OCR, SendInput, Safety Guard, Audit Log, and Click-Through HUD."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from core import (
    desktop_apps as da,
    desktop_control as dc,
    desktop_hud as dh,
    desktop_ocr as do,
    desktop_safety as ds,
    desktop_system as dsys,
    desktop_uia as du,
    desktop_vision as dv,
    skydive_audit as sa,
)

ConfirmCallback = Callable[[str, dict[str, Any]], bool]


@dataclass
class ActionResult:
    ok: bool
    message: str
    images: list[tuple[str, str]] = field(default_factory=list)
    outcome: str = "ok"
    redacted: bool = False


class SkydiveEngine:
    """Thread-safe coordinator executing low-latency observed desktop actions with hardware safety overrides."""

    def __init__(self) -> None:
        self.vision = dv.DesktopVision(max_dim=1280, jpeg_quality=80)
        self.safety = ds.SkydiveSafetyGuard(
            on_emergency_stop=lambda reason: self.stop(reason, trigger_external=True),
            on_pause_change=self._on_pause_changed,
        )
        self.controller = dc.DesktopController(
            mark_synthetic_cb=self.safety.mark_synthetic_move,
            begin_move_cb=self.safety.begin_synthetic_move,
            end_move_cb=self.safety.end_synthetic_move,
        )
        self.hud = dh.SkydiveHUD(
            on_pause_toggle=self.toggle_pause,
            on_stop=lambda: self.stop("HUD Durdur butonu", trigger_external=True),
        )
        self._external_stop_hooks: list[Callable[[], None]] = []
        self._state_listeners: list[Callable[[dict[str, Any]], None]] = []
        self._external_stop_fired = False
        self._lock = threading.Lock()
        self._elements_by_id: dict[int, dict[str, Any]] = {}
        self._last_frame: dv.CaptureFrame | None = None
        self._last_window_title: str = ""
        self._status_text: str = "Hazır"

        self._handlers: dict[str, Callable[[dict[str, Any], ConfirmCallback | None], ActionResult]] = {
            "desktop_open": self._handle_open,
            "desktop_system": self._handle_system,
            "desktop_shell": self._handle_shell,
            "desktop_observe": self._handle_observe,
            "desktop_window": self._handle_window,
            "desktop_annotate": self._handle_annotate,
            "desktop_click": self._handle_click,
            "desktop_type": self._handle_type,
            "desktop_hotkey": self._handle_hotkey,
            "desktop_scroll": self._handle_scroll,
            "desktop_drag": self._handle_drag,
            "desktop_batch": self._handle_batch,
        }

    # --- Hook & listener lifecycle (leak-free add/remove) ---

    def add_external_stop_hook(self, fn: Callable[[], None]) -> None:
        with self._lock:
            if fn not in self._external_stop_hooks:
                self._external_stop_hooks.append(fn)

    def remove_external_stop_hook(self, fn: Callable[[], None]) -> None:
        with self._lock:
            self._external_stop_hooks = [h for h in self._external_stop_hooks if h is not fn]

    def set_external_stop_hook(self, fn: Callable[[], None]) -> None:
        """Backward-compatible alias for add_external_stop_hook."""
        self.add_external_stop_hook(fn)

    def add_state_listener(self, fn: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            if fn not in self._state_listeners:
                self._state_listeners.append(fn)

    def remove_state_listener(self, fn: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._state_listeners = [ls for ls in self._state_listeners if ls is not fn]

    def _emit_state(self) -> None:
        cfg = ds.load_skydive_config()
        snap = {
            "active": self.safety.active,
            "paused": self.safety.paused,
            "stopped": self.safety.stopped,
            "reason": self.safety.stop_reason,
            "status_text": self._status_text,
            "auto_hide_window": bool(cfg.get("auto_hide_window", True)),
        }
        with self._lock:
            listeners = list(self._state_listeners)
        for fn in listeners:
            try:
                fn(dict(snap))
            except Exception:
                pass

    def _on_pause_changed(self, paused: bool, reason: str) -> None:
        self._status_text = reason or ("Duraklatıldı" if paused else "Devam ediyor...")
        self.hud.update_status(self._status_text, paused=paused)
        self._emit_state()

    def reset_for_new_turn(self) -> None:
        with self._lock:
            self.safety.stopped = False
            self.safety.paused = False
            self.safety.stop_reason = ""
            self._external_stop_fired = False

    def status(self) -> dict[str, Any]:
        return {
            "active": self.safety.active,
            "paused": self.safety.paused,
            "stopped": self.safety.stopped,
            "reason": self.safety.stop_reason,
            "status_text": self._status_text,
            "config": ds.load_skydive_config(),
            "monitors": self.vision.list_monitors(),
        }

    def start(self, label: str = "Skydive aktif") -> None:
        cfg = ds.load_skydive_config()
        with self._lock:
            self._external_stop_fired = False
        self._status_text = label
        self.safety.start()
        if cfg.get("show_annotations", True):
            self.hud.show(label, paused=False, monitor_index=int(cfg.get("default_monitor", 1)))
        self._emit_state()

    def stop(self, reason: str = "Durduruldu", *, trigger_external: bool = False) -> None:
        self.safety.stop(reason)
        self._status_text = reason
        self.hud.clear_annotations()
        self.hud.hide()
        self._emit_state()
        if trigger_external:
            with self._lock:
                if self._external_stop_fired:
                    return
                self._external_stop_fired = True
                hooks = list(self._external_stop_hooks)
            for fn in hooks:
                try:
                    threading.Thread(target=fn, daemon=True, name="skydive-ext-stop").start()
                except Exception:
                    pass

    def pause(self, reason: str = "Kullanıcı tarafından duraklatıldı") -> bool:
        if not self.safety.active or self.safety.stopped:
            return False
        self.safety.pause(reason, notify=True)
        return True

    def resume(self) -> bool:
        if not self.safety.active or self.safety.stopped or not self.safety.paused:
            return False
        self.safety.resume(notify=True)
        return True

    def toggle_pause(self) -> bool:
        if not self.safety.active or self.safety.stopped:
            return False
        if self.safety.paused:
            self.safety.resume(notify=True)
            return False
        self.safety.pause("Kullanıcı tarafından duraklatıldı", notify=True)
        return True

    def _update_hud(self, text: str) -> None:
        self._status_text = text
        self.hud.update_status(text, paused=self.safety.paused)

    # --- Unified safety checks ---

    def _wait_if_paused_or_stopped(self) -> tuple[bool, str]:
        reason = self.safety.check_reason()
        if not reason:
            return True, ""
        if self.safety.paused and not self.safety.stopped:
            self._update_hud(reason)
            if not self.safety.wait_if_paused(timeout_sec=120.0):
                return False, self.safety.stop_reason or "Skydive durduruldu."
            return True, ""
        return False, reason

    def _check_safety(
        self,
        action_desc: str,
        *,
        element: dict[str, Any] | None = None,
        confirm_cb: ConfirmCallback | None = None,
        check_blocked: bool = True,
        check_sensitive: bool = True,
    ) -> tuple[bool, str, str]:
        """Return (allowed, error_msg, outcome_tag)."""
        ok_state, state_err = self._wait_if_paused_or_stopped()
        if not ok_state:
            return False, state_err, "stopped"

        fg = du.get_foreground_info()
        wtitle = fg.get("title", "")
        cfg = ds.load_skydive_config()
        if check_blocked and ds.is_blocked_window(wtitle, cfg.get("blocked_apps")):
            return False, f"Gizlilik koruması: '{wtitle}' uygulamasında Skydive engellendi.", "blocked"

        if check_sensitive and cfg.get("confirm_sensitive", True):
            sens = ds.classify_sensitive_action(action_desc, window_title=wtitle, element=element)
            if sens:
                if confirm_cb is not None:
                    self._update_hud(f"Onay bekleniyor: {sens}")
                    ok = confirm_cb(
                        f"Skydive hassas işlem onayı: {sens}",
                        {"kind": "skydive", "action": action_desc, "window": wtitle},
                    )
                    if not ok:
                        return False, f"Kullanıcı hassas işlemi reddetti ({sens}).", "denied"
                else:
                    return False, f"Hassas işlem onay gerektiriyor: {sens}", "denied"
        return True, "", "ok"

    # --- Coordinate resolution ---

    def _resolve_coords(
        self,
        args: dict[str, Any],
        *,
        eid_key: str = "element_id",
        x_key: str = "x",
        y_key: str = "y",
    ) -> tuple[int | None, int | None, dict[str, Any] | None, str]:
        eid_raw = args.get(eid_key)
        if eid_raw is not None and str(eid_raw).strip() != "":
            try:
                eid = int(eid_raw)
            except (TypeError, ValueError):
                return None, None, None, f"Geçersiz {eid_key}: {eid_raw}"
            with self._lock:
                el = self._elements_by_id.get(eid)
            if el is None:
                return None, None, None, f"[{eid}] numaralı öğe önbellekte yok; önce desktop_observe çağır."
            return int(el["cx"]), int(el["cy"]), el, ""
        x = args.get(x_key)
        y = args.get(y_key)
        if x is None or y is None:
            return None, None, None, f"Koordinat için {eid_key} veya ({x_key}, {y_key}) belirtilmelidir."
        try:
            fx, fy = float(x), float(y)
        except (TypeError, ValueError):
            return None, None, None, f"Geçersiz koordinat değeri: ({x}, {y})"
        coord_space = str(args.get("coord_space") or "physical").lower()
        with self._lock:
            last_frame = self._last_frame
        if coord_space == "scaled" and last_frame is not None:
            px, py = last_frame.to_physical(fx, fy)
            return px, py, None, ""
        return int(round(fx)), int(round(fy)), None, ""

    # --- Observation ---

    def observe(
        self,
        *,
        monitor_index: int | None = None,
        include_uia: bool = True,
        include_image: bool = True,
        include_ocr: bool = False,
    ) -> tuple[str, list[tuple[str, str]]]:
        t0 = time.perf_counter()
        cfg = ds.load_skydive_config()
        eff_mon = int(monitor_index or cfg.get("default_monitor", 1))
        fg = du.get_foreground_info()
        wtitle = fg.get("title", "")
        if ds.is_blocked_window(wtitle, cfg.get("blocked_apps")):
            return f"Gizlilik koruması: '{wtitle}' korumalı bir uygulama olduğu için ekran yakalanmadı.", []

        self._update_hud(f"Gözlemleniyor: {wtitle[:28] or 'Masaüstü'}")
        elements: list[dict[str, Any]] = []
        if include_uia:
            mon_rect = None
            mons = self.vision.list_monitors()
            for m in mons:
                if m["index"] == eff_mon:
                    mon_rect = (m["left"], m["top"], m["left"] + m["width"], m["top"] + m["height"])
                    break
            # Always clone so OCR additions below NEVER mutate desktop_uia's shared TTL cache
            elements = [dict(el) for el in du.extract_ui_elements(max_elements=110, max_depth=8, monitor_rect=mon_rect)]

        wins = du.list_windows(max_items=12)
        win_lines = ", ".join(f"{'[AKTİF]' if w['foreground'] else ''}{w['title'][:36]}" for w in wins[:8])

        need_ocr = include_ocr or (len(elements) < 6)
        frame: dv.CaptureFrame | None = None
        if include_image or need_ocr:
            frame = self.vision.capture(
                monitor_index=eff_mon,
                som_elements=(elements if (include_image and elements) else None),
                return_raw_bytes=need_ocr,
            )
            with self._lock:
                self._last_frame = frame

        if need_ocr and frame is not None:
            ocr_source_bytes = frame.raw_image_bytes or frame.image_bytes
            sx = frame.orig_width / max(1, frame.raw_width or frame.scaled_width)
            sy = frame.orig_height / max(1, frame.raw_height or frame.scaled_height)
            ocr_items = do.ocr_image_bytes(
                ocr_source_bytes,
                orig_left=frame.orig_left,
                orig_top=frame.orig_top,
                scale_x=sx,
                scale_y=sy,
                max_items=40,
            )
            next_id = max((int(el.get("id") or 0) for el in elements), default=0) + 1
            for o in ocr_items:
                o["id"] = next_id
                elements.append(o)
                next_id += 1

        with self._lock:
            self._elements_by_id = {int(el["id"]): el for el in elements if el.get("id") is not None}
            self._last_window_title = wtitle

        if not include_image:
            obs_ms = (time.perf_counter() - t0) * 1000.0
            ocr_tag = "+OCR" if need_ocr else ""
            summary = (
                f"UIA-First{ocr_tag} Gözlem ({obs_ms:.0f}ms, 0 VRAM)\n"
                f"Aktif Pencere: {wtitle or '(yok)'}\n"
                f"Açık Pencereler: {win_lines}\n"
                f"Etkileşimli Öğeler & Ekran Metinleri ([id] ile tıkla/yaz):\n"
                f"{du.format_elements_table(elements)}"
            )
            return summary, []

        assert frame is not None
        summary = (
            f"Ekran: {frame.scaled_width}×{frame.scaled_height} (fiziksel {frame.orig_width}×{frame.orig_height} @ {frame.capture_ms:.0f}ms)\n"
            f"Aktif Pencere: {wtitle or '(yok)'}\n"
            f"Açık Pencereler: {win_lines}\n"
            f"Etkileşimli Öğeler (element_id ile tıkla veya fiziksel x,y kullan):\n"
            f"{du.format_elements_table(elements)}"
        )
        return summary, [(frame.mime, frame.b64)]

    # --- Tool handlers ---

    def _handle_open(self, args: dict[str, Any], _confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        target = str(args.get("target") or "").strip()
        kind = str(args.get("kind") or "auto").strip().lower()
        prev_fg = du.get_foreground_info().get("hwnd", 0)
        self._update_hud(f"Açılıyor: {target[:28]}")
        res = da.open_target(target, kind=kind)
        if not res.get("ok"):
            return ActionResult(False, str(res.get("error") or f"Açılamadı: {target}"), outcome="error")
        changed = du.wait_for_foreground_change(int(prev_fg or 0), timeout_sec=1.1)
        after_fg = du.get_foreground_info().get("title", "")
        return ActionResult(
            True,
            f"{res.get('message')} | Aktif Pencere: {after_fg or '(yok)'} (değişti: {'Evet' if changed else 'Bekleniyor'})",
        )

    def _handle_system(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        act = str(args.get("action") or "info").strip().lower()
        val = args.get("value")
        target = str(args.get("target") or "").strip()
        if act == "info":
            info = dsys.get_system_info()
            return ActionResult(True, "\n".join(f"- {k}: {v}" for k, v in info.items()))
        if act in ("volume_mute", "volume_up", "volume_down", "volume_set"):
            sub = act.split("_", 1)[1]
            ok, msg = dsys.volume_control(sub, int(val or 0))
            return ActionResult(ok, msg, outcome="ok" if ok else "error")
        if act == "brightness":
            ok, msg = dsys.set_brightness(int(val if val is not None else 70))
            return ActionResult(ok, msg, outcome="ok" if ok else "error")
        if act == "clipboard_get":
            ok_s, msg_s, out_s = self._check_safety("Pano okuma", check_sensitive=False, confirm_cb=confirm_cb)
            if not ok_s:
                return ActionResult(False, msg_s, outcome=out_s)
            txt = dsys.clipboard_get()
            return ActionResult(True, txt[:2000] if txt else "(Pano boş)", redacted=False)
        if act == "clipboard_set":
            ok, msg = dsys.clipboard_set(target or str(val or ""))
            return ActionResult(ok, msg, outcome="ok" if ok else "error")
        if act == "find_files":
            hits = dsys.find_user_files(target, limit=20)
            return ActionResult(True, "\n".join(hits) if hits else f"'{target}' ile eşleşen dosya bulunamadı.")
        if act == "list_apps":
            hits = da.search_installed_apps(target, limit=25)
            return ActionResult(True, "\n".join(f"- {a['name']}" for a in hits) if hits else "Uygulama bulunamadı.")
        if act == "list_processes":
            rows = dsys.list_processes(target, limit=20)
            return ActionResult(True, "\n".join(f"- {r['name']} (PID {r['pid']}, {r['ram_mb']} MB)" for r in rows))
        if act == "kill_process":
            ok_s, msg_s, out_s = self._check_safety(f"Süreç kapat: {target}", check_blocked=False, confirm_cb=confirm_cb)
            if not ok_s:
                return ActionResult(False, msg_s, outcome=out_s)
            ok, msg = dsys.kill_process(target)
            return ActionResult(ok, msg, outcome="ok" if ok else "error")
        if act in ("lock", "sleep"):
            if act == "sleep":
                ok_s, msg_s, out_s = self._check_safety("Bilgisayarı uykuya al", check_blocked=False, confirm_cb=confirm_cb)
                if not ok_s:
                    return ActionResult(False, msg_s, outcome=out_s)
            ok, msg = dsys.power_action(act)
            return ActionResult(ok, msg, outcome="ok" if ok else "error")
        return ActionResult(False, f"Bilinmeyen sistem eylemi: {act}", outcome="error")

    def _handle_shell(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        cmd = str(args.get("command") or "").strip()
        if dsys.is_mutating_shell_command(cmd):
            if confirm_cb is None:
                return ActionResult(False, "Sistem değiştiren/onaysız komut kullanıcı onayı gerektirir.", outcome="denied")
            ok_c = confirm_cb(f"Skydive sistem komutu onayı:\n{cmd}", {"kind": "skydive_shell", "command": cmd})
            if not ok_c:
                return ActionResult(False, "Kullanıcı komutu reddetti.", outcome="denied")
        self._update_hud(f"Komut: {cmd[:28]}")
        ok, out = dsys.run_desktop_shell(cmd, timeout=20.0)
        return ActionResult(ok, out, outcome="ok" if ok else "error")

    def _handle_observe(self, args: dict[str, Any], _confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        mon_raw = args.get("monitor_index")
        txt, imgs = self.observe(
            monitor_index=int(mon_raw) if mon_raw is not None else None,
            include_uia=bool(args.get("include_uia", True)),
            include_image=bool(args.get("include_image", False)),
            include_ocr=bool(args.get("include_ocr", False)),
        )
        blocked = txt.startswith("Gizlilik koruması:")
        return ActionResult(not blocked, txt, imgs, outcome="blocked" if blocked else "ok")

    def _handle_window(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        act = str(args.get("action") or "list").strip().lower()
        target = str(args.get("target") or "").strip()
        if act == "close":
            ok_s, msg_s, out_s = self._check_safety(f"Pencere kapat: {target}", check_blocked=False, confirm_cb=confirm_cb)
            if not ok_s:
                return ActionResult(False, msg_s, outcome=out_s)
        prev_fg = du.get_foreground_info().get("hwnd", 0)
        self._update_hud(f"Pencere ({act}): {target[:26]}")
        ok, msg = du.window_command(act, target)
        if ok and act in ("focus", "launch"):
            du.wait_for_foreground_change(int(prev_fg or 0), timeout_sec=0.85 if act == "launch" else 0.4)
        return ActionResult(ok, msg, outcome="ok" if ok else "error")

    def _handle_annotate(self, args: dict[str, Any], _confirm_cb: ConfirmCallback | None) -> ActionResult:
        ok_p, err_p = self._wait_if_paused_or_stopped()
        if not ok_p:
            return ActionResult(False, err_p, outcome="stopped")
        act = str(args.get("kind") or "ring").strip().lower()
        if act == "clear":
            self.hud.clear_annotations()
            return ActionResult(True, "Ekran çizimleri temizlendi.")
        self.hud.show_annotation(
            act,
            x=int(args.get("x") or 0),
            y=int(args.get("y") or 0),
            x1=int(args.get("x1") or 0),
            y1=int(args.get("y1") or 0),
            x2=int(args.get("x2") or 200),
            y2=int(args.get("y2") or 120),
            radius=int(args.get("radius") or 24),
            label=str(args.get("label") or ""),
            color=str(args.get("color") or "#38bdf8"),
        )
        return ActionResult(True, f"Ekranda çizildi: {act}")

    def _handle_click(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        px, py, el, err = self._resolve_coords(args)
        if err or px is None or py is None:
            return ActionResult(False, err or "Koordinat hatası.", outcome="error")
        btn = str(args.get("button") or "left")
        clicks = int(args.get("clicks") or 1)
        ok_s, msg_s, out_s = self._check_safety(f"Tıkla {btn} ({px},{py})", element=el, confirm_cb=confirm_cb)
        if not ok_s:
            return ActionResult(False, msg_s, outcome=out_s)
        if ds.load_skydive_config().get("show_annotations", True):
            self.hud.show_annotation("ring", x=px, y=py, radius=20, color="#38bdf8")
        self._update_hud(f"Tıklanıyor: {el['name'][:24] if el and el.get('name') else f'{px},{py}'}")
        msg = self.controller.click(px, py, button=btn, clicks=clicks)
        return ActionResult(True, msg, redacted=bool(el and el.get("is_password")))

    def _handle_type(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        txt = str(args.get("text") or "")
        el: dict[str, Any] | None = None
        if args.get("element_id") is not None or (args.get("x") is not None and args.get("y") is not None):
            px, py, el, err = self._resolve_coords(args)
            if err or px is None or py is None:
                return ActionResult(False, err or "Koordinat hatası.", outcome="error")
            ok_s, msg_s, out_s = self._check_safety(f"Yaz ({len(txt)} krk): {txt[:40]}", element=el, confirm_cb=confirm_cb)
            if not ok_s:
                return ActionResult(False, msg_s, outcome=out_s, redacted=bool(el and el.get("is_password")))
            self.controller.click(px, py, button="left", clicks=1)
            time.sleep(0.02)
        else:
            ok_s, msg_s, out_s = self._check_safety(f"Yaz ({len(txt)} krk): {txt[:40]}", confirm_cb=confirm_cb)
            if not ok_s:
                return ActionResult(False, msg_s, outcome=out_s)
        self._update_hud(f"Yazılıyor ({len(txt)} krk)...")
        msg = self.controller.type_unicode(
            txt,
            clear_first=bool(args.get("clear_first", False)),
            press_enter=bool(args.get("press_enter", False)),
        )
        return ActionResult(True, msg, redacted=bool(el and el.get("is_password")))

    def _handle_hotkey(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        keys = str(args.get("keys") or "").strip()
        ok_s, msg_s, out_s = self._check_safety(f"Kısayol: {keys}", confirm_cb=confirm_cb)
        if not ok_s:
            return ActionResult(False, msg_s, outcome=out_s)
        self._update_hud(f"Kısayol: {keys}")
        return ActionResult(True, self.controller.hotkey(keys))

    def _handle_scroll(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        delta = int(args.get("amount") or -4)
        x: int | None = None
        y: int | None = None
        if args.get("element_id") is not None or (args.get("x") is not None and args.get("y") is not None):
            px, py, _el, err = self._resolve_coords(args)
            if err or px is None or py is None:
                return ActionResult(False, err or "Koordinat hatası.", outcome="error")
            x, y = px, py
        ok_s, msg_s, out_s = self._check_safety(f"Kaydır {delta}", confirm_cb=confirm_cb)
        if not ok_s:
            return ActionResult(False, msg_s, outcome=out_s)
        return ActionResult(True, self.controller.scroll(delta, x=x, y=y))

    def _handle_drag(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        x1, y1, _e1, err1 = self._resolve_coords(args, eid_key="from_element_id", x_key="x1", y_key="y1")
        if err1 or x1 is None or y1 is None:
            return ActionResult(False, err1 or "Başlangıç koordinat hatası.", outcome="error")
        x2, y2, _e2, err2 = self._resolve_coords(args, eid_key="to_element_id", x_key="x2", y_key="y2")
        if err2 or x2 is None or y2 is None:
            return ActionResult(False, err2 or "Hedef koordinat hatası.", outcome="error")
        ok_s, msg_s, out_s = self._check_safety(f"Sürükle ({x1},{y1})->({x2},{y2})", confirm_cb=confirm_cb)
        if not ok_s:
            return ActionResult(False, msg_s, outcome=out_s)
        return ActionResult(True, self.controller.drag(x1, y1, x2, y2))

    def _handle_batch(self, args: dict[str, Any], confirm_cb: ConfirmCallback | None) -> ActionResult:
        actions = args.get("actions") or []
        if not isinstance(actions, list) or not actions:
            return ActionResult(False, "desktop_batch için en az 1 eylem gerekir.", outcome="error")
        truncated_note = ""
        if len(actions) > 12:
            truncated_note = f"\n[Uyarı: Batch sınırı 12 olduğu için kalan {len(actions) - 12} eylem çalıştırılmadı.]"

        def _run_one(item: dict[str, Any]) -> tuple[bool, str]:
            t = str(item.get("type") or "").strip().lower()
            if t == "wait":
                time.sleep(min(4.0, max(0.05, float(item.get("seconds") or 0.4))))
                return True, f"Beklendi ({item.get('seconds', 0.4)}s)"
            if t == "wait_change":
                chg = self.vision.wait_for_change(timeout_sec=min(4.0, float(item.get("timeout") or 1.6)))
                return True, "Ekran değişti" if chg else "Ekran değişmedi"
            tool_map = {
                "open": "desktop_open",
                "system": "desktop_system",
                "shell": "desktop_shell",
                "click": "desktop_click",
                "type": "desktop_type",
                "hotkey": "desktop_hotkey",
                "scroll": "desktop_scroll",
                "drag": "desktop_drag",
                "window": "desktop_window",
                "annotate": "desktop_annotate",
            }
            tn = tool_map.get(t)
            if not tn:
                return False, f"Bilinmeyen batch eylemi: {t}"
            ok_i, msg_i, _ = self.execute_action(tn, item, confirm_cb=confirm_cb)
            return ok_i, msg_i

        ok_all, logs = dc.execute_batch_actions(actions, executor_fn=_run_one, should_stop_fn=self.safety.check_reason)
        return ActionResult(ok_all, "\n".join(logs) + truncated_note, outcome="ok" if ok_all else "error")

    # --- Public entry point ---

    def execute_action(
        self,
        name: str,
        args: dict[str, Any],
        *,
        confirm_cb: ConfirmCallback | None = None,
    ) -> tuple[bool, str, list[tuple[str, str]]]:
        t0 = time.perf_counter()
        # CRITICAL: Never auto-restart after user clicked Durdur / Esc×2!
        if self.safety.stopped:
            msg = f"Durduruldu: {self.safety.stop_reason or 'Kullanıcı durdurdu'}"
            sa.log_action(name, window=self._last_window_title, outcome="stopped", detail=msg, duration_ms=0.0)
            return False, msg, []
        if not self.safety.active:
            self.start("Skydive çalışıyor")

        handler = self._handlers.get(name)
        if handler is None:
            msg = f"Bilinmeyen Skydive aracı: {name}"
            sa.log_action(name, window=self._last_window_title, outcome="error", detail=msg)
            return False, msg, []

        try:
            res = handler(args, confirm_cb)
        except Exception as exc:
            res = ActionResult(False, f"Skydive yürütme hatası ({name}): {exc}", outcome="error")

        dt_ms = (time.perf_counter() - t0) * 1000.0
        fg_title = du.get_foreground_info().get("title", "") if name != "desktop_observe" else self._last_window_title
        sa.log_action(
            name,
            window=fg_title,
            outcome=res.outcome,
            detail=res.message,
            duration_ms=dt_ms,
            redacted=res.redacted,
        )
        return res.ok, res.message, res.images


SKYDIVE = SkydiveEngine()
