"""WhatsApp STATUS auto-poster (WhatsApp Web + logged-in Edge profile, via Playwright).

* Papa ji ke WhatsApp par roz status (morning + evening slot), rotating content.
* Sirf STATUS — kisi ko message/bulk/spam KABHI nahi bhejta.
* Har button ke kai selectors (config/whatsapp_selectors.yaml), retry, verify,
  fail par screenshot + phone alert. Logout ho jaye to alert: "QR scan karo".

Note: WhatsApp officially automation support nahi karta. Isliye volume kam rakha hai
(din mein 2 baar, 3-4 items) — normal insaan jaisa. Account ki zimmedari owner ki.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from .core import (BUILD, LOGS, CONFIG, STATE, append_event, captions, curated, facts, fill, get_logger, load_yaml,
                   notify, notify_file, now, prop, read_state, rotate, settings, write_state)

log = get_logger("whatsapp")
SEL = CONFIG / "whatsapp_selectors.yaml"


class WAError(Exception):
    pass


class WABusy(WAError):
    pass


# Ek waqt mein ek hi kaam WhatsApp profile chala sakta hai (scheduled post + watchdog + login takraayein nahi).
LOCK = STATE / "wa.lock"


def lock_busy(max_age_min: int = 45) -> bool:
    try:
        d = json.loads(LOCK.read_text(encoding="utf-8"))
    except Exception:
        return False
    return d.get("pid") != os.getpid() and (time.time() - float(d.get("t", 0))) < max_age_min * 60


def _lock(take: bool) -> None:
    try:
        if take:
            STATE.mkdir(parents=True, exist_ok=True)
            LOCK.write_text(json.dumps({"pid": os.getpid(), "t": time.time()}), encoding="utf-8")
        elif LOCK.exists() and json.loads(LOCK.read_text(encoding="utf-8")).get("pid") == os.getpid():
            LOCK.unlink(missing_ok=True)
    except Exception:
        pass


def selectors() -> dict:
    return load_yaml(SEL)


def kill_profile_edge(profile: str) -> int:
    """Sirf USI profile wale Edge processes band karta hai (user ke baaki Edge windows nahi)."""
    prof = str(Path(profile)).replace("/", "\\").lower()
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
          "Where-Object { $_.CommandLine -and $_.CommandLine.ToLower().Contains('" + prof.replace("'", "''") + "') } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $_.ProcessId }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
        n = len([x for x in r.stdout.split() if x.strip().isdigit()])
        if n:
            log.info("killed %d stale Edge processes on WA profile", n)
            time.sleep(3)
        return n
    except Exception as e:
        log.warning("kill_profile_edge: %s", e)
        return 0


class WhatsAppWeb:
    def __init__(self, headless: bool | None = None):
        st = settings()
        self.profile = st["paths"]["wa_profile"]
        self.headless = st["whatsapp_status"].get("headless", False) if headless is None else headless
        self.sel = selectors()
        self.pw = self.ctx = self.page = None

    # ---------------------------------------------------------- lifecycle
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        if lock_busy():
            raise WABusy("WhatsApp profile abhi doosre kaam mein busy hai")
        _lock(True)
        try:
            kill_profile_edge(self.profile)
            self.pw = sync_playwright().start()
            last = None
            for attempt in range(2):
                try:
                    self.ctx = self.pw.chromium.launch_persistent_context(
                        self.profile, channel="msedge", headless=self.headless,
                        viewport={"width": 1280, "height": 860}, args=["--window-position=40,40", "--disable-notifications"])
                    break
                except Exception as e:  # profile locked etc.
                    last = e
                    kill_profile_edge(self.profile)
            if self.ctx is None:
                raise WAError(f"Edge launch failed: {last}")
            self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
            self.page.set_default_timeout(20000)
            return self
        except Exception:
            self.__exit__()
            raise

    def __exit__(self, *exc):
        try:
            if self.ctx:
                self.ctx.close()
        except Exception:
            pass
        finally:
            try:
                if self.pw:
                    self.pw.stop()
            except Exception:
                pass
            finally:
                self.ctx = self.pw = None
                _lock(False)

    # ---------------------------------------------------------- helpers
    def first(self, key: str, timeout: float = 10.0, visible: bool = True):
        """Selector list mein se jo pehla dikh jaye uska locator."""
        end = time.time() + timeout
        while time.time() < end:
            for s in self.sel.get(key, []):
                try:
                    loc = self.page.locator(s)
                    n = loc.count()
                    for i in range(n - 1, -1, -1) if key == "send_button" else range(n):
                        el = loc.nth(i)
                        if not visible or el.is_visible():
                            return el
                except Exception:
                    continue
            self.page.wait_for_timeout(400)
        return None

    def shot(self, tag: str) -> str:
        p = LOGS / f"wa_{tag}_{now():%Y%m%d_%H%M%S}.png"
        try:
            self.page.screenshot(path=str(p))
        except Exception:
            pass
        return str(p)

    def open(self) -> str:
        """'ready' | 'qr' | 'timeout'"""
        self.page.goto("https://web.whatsapp.com", wait_until="domcontentloaded", timeout=90000)
        end = time.time() + 150
        while time.time() < end:
            if self.first("logged_in", timeout=1.5):
                self.page.wait_for_timeout(2500)
                return "ready"
            if self.first("qr_screen", timeout=1.0):
                return "qr"
        return "timeout"

    def account_name(self) -> str:
        try:
            return self.page.evaluate("""() => {
                const el = document.querySelector('header img[alt], [aria-label="Profile"] img, img[draggable="false"]');
                return el ? (el.getAttribute('alt') || '') : '';
            }""") or ""
        except Exception:
            return ""

    def goto_status(self):
        nav = self.first("status_nav", timeout=15)
        if not nav:
            raise WAError("Status tab button nahi mila")
        nav.click()
        self.page.wait_for_timeout(2500)

    def open_file_picker(self, files: list[str]):
        """Add status (+) -> Photos & videos -> files select."""
        self.goto_status()
        # kuch versions mein menu seedha dikhta hai, kuch mein pehle (+) dabana padta hai
        for step in range(3):
            pv = self.first("photo_video", timeout=2.5)
            if pv:
                with self.page.expect_file_chooser(timeout=20000) as fc:
                    pv.click()
                fc.value.set_files(files)
                return
            add = self.first("add_status", timeout=4)
            if add:
                add.click()
                self.page.wait_for_timeout(1500)
        # fallback: hidden <input type=file accept=image|video>
        inp = self.page.locator('input[type="file"][accept*="image"], input[type="file"][accept*="video"]')
        if inp.count():
            inp.first.set_input_files(files)
            return
        raise WAError("'Photos & videos' option nahi mila")

    def type_caption(self, caption: str) -> bool:
        box = self.first("caption_box", timeout=8)
        if not box:
            return False
        try:
            box.click()
            self.page.keyboard.insert_text(caption)
            return True
        except Exception:
            return False

    def discard(self):
        for _ in range(3):
            self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(800)
            d = self.first("discard_button", timeout=1.5)
            if d:
                d.click()
                self.page.wait_for_timeout(800)

    # ---------------------------------------------------------- public ops
    def post(self, files: list[str], caption: str = "", dry_run: bool = False) -> dict:
        files = [str(Path(f).resolve()) for f in files if Path(f).exists()]
        if not files:
            raise WAError("post karne ko koi file nahi")
        self.open_file_picker(files)
        self.page.wait_for_timeout(4000 + 1500 * len(files))
        if caption:
            self.type_caption(caption)
        send = self.first("send_button", timeout=60)
        if not send:
            raise WAError("Send button nahi mila (wa-inspect chalao)")
        if dry_run:
            path = self.shot("dryrun_editor")
            self.discard()
            return {"ok": True, "dry_run": True, "screenshot": path, "files": len(files)}
        send.click()
        # editor band hone + upload khatam hone ka wait (video bade hote hain)
        has_video = any(f.lower().endswith(".mp4") for f in files)
        deadline = time.time() + (360 if has_video else 180)
        while time.time() < deadline:
            if not self.first("caption_box", timeout=1.0):
                break
        self.page.wait_for_timeout(20000 if has_video else 9000)
        recent = self.first("my_status_recent", timeout=8, visible=False)
        return {"ok": True, "verified": bool(recent), "files": len(files), "screenshot": self.shot("posted")}

    def inspect(self) -> dict:
        """Dry walkthrough: buttons/labels dump (kuch post nahi hota)."""
        info: dict = {"state": self.open()}
        if info["state"] != "ready":
            info["screenshot"] = self.shot("inspect_" + info["state"])
            return info
        info["account_alt"] = self.account_name()

        def dump():
            return self.page.evaluate("""() => Array.from(document.querySelectorAll('[aria-label],[data-icon],[title],[role=button]'))
                .filter(e => e.offsetParent !== null).slice(0, 400)
                .map(e => ({tag: e.tagName, aria: e.getAttribute('aria-label'), icon: e.getAttribute('data-icon'),
                            title: e.getAttribute('title'), role: e.getAttribute('role')}))
                .filter(x => !(x.title && x.title.length > 40))""")
        info["home"] = [x for x in dump() if x["icon"] or (x["aria"] and len(x["aria"]) < 40)][:120]
        try:
            self.goto_status()
            info["status_tab"] = dump()[:200]
            info["status_texts"] = self.page.evaluate("""() => Array.from(document.querySelectorAll('span,div'))
                .filter(e => e.children.length === 0 && e.offsetParent !== null)
                .map(e => e.innerText.trim()).filter(t => /status|photo|video|text|add|स्टेटस|फ़ोटो/i.test(t) && t.length < 40)
                .slice(0, 40)""")
            test = str((BUILD / "status" / "qr.jpg").resolve())
            self.open_file_picker([test])
            self.page.wait_for_timeout(5000)
            info["editor"] = dump()[:200]
            info["send_found"] = bool(self.first("send_button", timeout=10))
            info["caption_found"] = bool(self.first("caption_box", timeout=3))
            info["editor_screenshot"] = self.shot("inspect_editor")
            self.discard()
        except Exception as e:
            info["error"] = str(e)[:300]
            info["screenshot"] = self.shot("inspect_error")
        (LOGS / "wa_inspect.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        return info


# ====================================================================== slot logic
def _pool(dir_: Path, pattern: str) -> list[str]:
    return sorted(str(p) for p in dir_.glob(pattern))


def pick_items(slot: str) -> tuple[list[str], str]:
    """Rotation se aaj ke items chunta hai."""
    st = BUILD / "status"
    cur = curated()
    star = [str(st / f"photo_{k}.jpg") for k, v in cur["photos"].items() if v.get("star") and (st / f"photo_{k}.jpg").exists()]
    allp = [str(st / f"photo_{k}.jpg") for k in cur["gallery_order"] if (st / f"photo_{k}.jpg").exists()]
    heroes = _pool(st, "hero_*.jpg")
    info = [str(st / x) for x in ("floors.jpg", "route.jpg", "qr.jpg") if (st / x).exists()]
    videos = _pool(BUILD / "video", "status_*.mp4")
    n = settings()["whatsapp_status"]["slots"].get(slot, {}).get("items", 4)
    items: list[str] = []
    if slot == "morning":
        items += rotate("wa_hero", heroes, 1)
        items += rotate("wa_star", star, 2)
        items += rotate("wa_video", videos, 1) if videos else rotate("wa_all", allp, 1)
    else:
        items += rotate("wa_info", info, 1)
        items += rotate("wa_all", allp, 1)
        items += rotate("wa_video", videos, 1) if videos else rotate("wa_star", star, 1)
    items = items[:max(1, n)]
    cap = fill(rotate("wa_caption", captions()["status_captions"], 1)[0], facts())
    return items, cap


def post_slot(slot: str = "morning", dry_run: bool = False, force: bool = False) -> dict:
    p, st = prop(), settings()
    if p["listing"]["status"] != "available" and not force:
        log.info("listing status=%s -> status post skip", p["listing"]["status"])
        return {"ok": True, "skipped": "listing not available"}
    if not st["whatsapp_status"].get("enabled", True) and not force:
        return {"ok": True, "skipped": "disabled"}
    today = now().strftime("%Y-%m-%d")
    if not force and not dry_run and str(read_state("wa_status").get(slot, ""))[:10] == today:
        return {"ok": True, "skipped": f"{slot} aaj pehle hi post ho chuka"}
    if lock_busy():
        log.info("WhatsApp busy -> %s skip (doosra kaam chal raha)", slot)
        return {"ok": False, "skipped": "busy"}
    items, cap = pick_items(slot)
    attempts = st["whatsapp_status"].get("max_attempts", 3)
    last_err = ""
    for i in range(1, attempts + 1):
        try:
            with WhatsAppWeb() as wa:
                state = wa.open()
                if state == "qr":
                    shot = wa.shot("logged_out")
                    notify("WhatsApp Web LOGOUT ho gaya hai. Papa ji ke phone se QR scan karna hoga: "
                           "PC par `python run.py wa-login` chalao, phir WhatsApp > Linked devices > Link a device.",
                           "WhatsApp login chahiye", "high")
                    append_event("wa_status", slot=slot, ok=False, error="logged_out", screenshot=shot)
                    return {"ok": False, "error": "logged_out"}
                if state != "ready":
                    raise WAError("WhatsApp Web load nahi hua (internet?)")
                res = wa.post(items, cap, dry_run=dry_run)
            res.update(slot=slot, items=[Path(x).name for x in items], attempt=i)
            if not dry_run:
                s = read_state("wa_status")
                s[slot] = now().isoformat(timespec="seconds")
                s["last_ok"] = s[slot]
                s["count"] = int(s.get("count", 0)) + 1
                write_state("wa_status", s)
            append_event("wa_status", ok=True, dry_run=dry_run, slot=slot, items=res["items"], verified=res.get("verified"))
            log.info("status %s OK: %s", slot, res)
            return res
        except WABusy:
            return {"ok": False, "skipped": "busy"}
        except Exception as e:
            last_err = str(e)[:300]
            log.warning("status %s attempt %d failed: %s", slot, i, last_err)
            time.sleep(20 * i)
    append_event("wa_status", ok=False, slot=slot, error=last_err)
    notify(f"WhatsApp status ({slot}) {attempts} baar fail: {last_err[:150]}. Logs: private/logs", "Status FAIL", "high")
    return {"ok": False, "error": last_err}


def due_slot() -> str | None:
    """Watchdog ke liye: aaj ka koi slot miss hua? (time nikal gaya par post nahi hua)"""
    st = settings()["whatsapp_status"]
    if not st.get("catch_up_if_missed", True):
        return None
    s = read_state("wa_status")
    t = now()
    for slot, cfg in st["slots"].items():
        hh, mm = map(int, cfg["time"].split(":"))
        sched = t.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if (t - sched).total_seconds() < 25 * 60:
            continue  # abhi time nahi hua, ya scheduler ko 25 min ka mauka do
        last = s.get(slot)
        if not last or last[:10] != t.strftime("%Y-%m-%d"):
            return slot
    return None


def login_flow(minutes: int = 10) -> str:
    """QR dikhata hai; papa ji ke phone se scan karo (WhatsApp > Linked devices > Link a device)."""
    with WhatsAppWeb(headless=False) as wa:
        state = wa.open()
        if state == "ready":
            return "already logged in"
        notify("WhatsApp login: PC screen par QR khula hai — 10 minute mein papa ji ke phone se scan karo.", "QR scan karo", "high")
        end = time.time() + minutes * 60
        while time.time() < end:
            if wa.first("logged_in", timeout=3):
                wa.page.wait_for_timeout(8000)
                return "login OK"
        return "timeout"


# ====================================================================== phone-number linking (QR ke bina)
LINK_HELP = ("Papa ji ke phone par: WhatsApp kholo > upar 3 dots (⋮) > Linked devices > Link a device > "
             "neeche 'Link with phone number instead' > yeh 8 akshar ka code daalo. "
             "(Ya phone par aayi notification 'Enter code to link new device' par tap karke code daalo.)")


def _read_link_code(page) -> str | None:
    """Screen par dikh raha 8-akshar ka link code padho (kai tareeke; na mile to None)."""
    try:
        return page.evaluate(r"""() => {
          const a = document.querySelector('[data-link-code]');
          if (a) { const c = (a.getAttribute('data-link-code') || '').replace(/[^A-Za-z0-9]/g, '');
                   if (c.length === 8) return c.toUpperCase(); }
          const singles = Array.from(document.querySelectorAll('span,div')).filter(e =>
              e.children.length === 0 && e.offsetParent !== null && /^[A-Z0-9]$/.test((e.innerText || '').trim()));
          for (const lvl of [1, 2, 3, 4]) {
            const groups = new Map();
            for (const s of singles) {
              let k = s; for (let i = 0; i < lvl && k; i++) k = k.parentElement;
              if (!k) continue;
              if (!groups.has(k)) groups.set(k, []);
              groups.get(k).push(s.innerText.trim());
            }
            for (const arr of groups.values()) if (arr.length === 8) return arr.join('');
          }
          const t = document.body.innerText || '';
          if (!/code/i.test(t)) return null;
          const m = t.match(/\b([A-Z0-9]{4})[\s-]+([A-Z0-9]{4})\b/);
          return m ? m[1] + m[2] : null;
        }""")
    except Exception:
        return None


def login_phone(phone: str | None = None, minutes: int = 12) -> str:
    """WhatsApp Web 'Link with phone number' flow. Code phone alert (ntfy/Telegram) + screen par aata hai;
    papa ji ke phone par code daalna hota hai (LINK_HELP). Code expire ho to naya code apne aap bhejta hai."""
    num = re.sub(r"\D", "", phone or prop()["contact"]["whatsapp"])
    if len(num) == 10:
        num = "91" + num
    with WhatsAppWeb(headless=False) as wa:
        state = wa.open()
        if state == "ready":
            return "already logged in"
        link = wa.first("phone_link", timeout=25)
        if not link:
            raise WAError(f"'Link with phone number' option nahi mila — QR wala tareeka: python run.py wa-login ({wa.shot('nophonelink')})")
        link.click()
        wa.page.wait_for_timeout(2500)
        inp = wa.first("phone_input", timeout=20)
        if not inp:
            raise WAError(f"phone number box nahi mila ({wa.shot('nophoneinput')})")
        inp.click()
        wa.page.keyboard.press("Control+A")
        wa.page.keyboard.press("Backspace")
        wa.page.keyboard.type("+" + num, delay=70)
        wa.page.wait_for_timeout(1000)
        try:
            typed = re.sub(r"\D", "", inp.input_value())
        except Exception:
            typed = num
        if not typed.endswith(num[-10:]):
            wa.page.keyboard.press("Control+A")
            wa.page.keyboard.press("Backspace")
            wa.page.keyboard.type(num[-10:], delay=70)
            wa.page.wait_for_timeout(800)
        nxt = wa.first("next_button", timeout=8)
        (nxt.click() if nxt else wa.page.keyboard.press("Enter"))
        sent = None
        end = time.time() + minutes * 60
        while time.time() < end:
            if wa.first("logged_in", timeout=2):
                wa.page.wait_for_timeout(10000)
                write_state("wa_link", {"linked": now().isoformat(timespec="seconds")})
                append_event("wa_login", ok=True, via="phone_code")
                notify("Papa ji ka WhatsApp PC se link ho gaya ✅ Ab roz status apne aap lagega.", "WhatsApp linked", "high")
                return "login OK"
            code = _read_link_code(wa.page)
            if code and code != sent:
                pretty = code[:4] + "-" + code[4:]
                shot = wa.shot("link_code")
                msg = f"WhatsApp LINK CODE: {pretty}\n{LINK_HELP}"
                print(msg, flush=True)
                write_state("wa_link", {"code": pretty, "ts": now().isoformat(timespec="seconds"), "screenshot": shot})
                notify(msg, "WhatsApp link code", "high")
                notify_file(shot, f"Code: {pretty}", "WhatsApp link code")
                sent = code
            elif not code and not sent and time.time() > end - minutes * 60 + 60:
                notify_file(wa.shot("link_screen"), "Link screen (code padh nahi paya) — photo dekho", "WhatsApp link")
                sent = "screenshot"
            wa.page.wait_for_timeout(2500)
        append_event("wa_login", ok=False, via="phone_code", error="timeout")
        return "timeout"
