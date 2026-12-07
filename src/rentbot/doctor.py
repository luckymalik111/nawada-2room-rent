"""`python run.py doctor` — poore system ki health check (1-2 min, kuch badalta nahi).

Har line:  ✅ theek  |  ⚠️ dhyan do  |  ❌ thik karo  — aur neeche "→" ke saath kya karna hai.
Koi bhi free AI agent (Gemini CLI / Qwen Code / Ollama) ise chala kar system samajh sakta hai.
"""
from __future__ import annotations

import datetime as dt
import importlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from .core import BUILD, DOCS, LOGS, PRIVATE, ROOT, facts, load_env, now, prop, read_events, read_state, settings

PKGS = {"yaml": "pyyaml", "jinja2": "jinja2", "markupsafe": "markupsafe", "PIL": "pillow", "qrcode": "qrcode",
        "playwright": "playwright", "edge_tts": "edge-tts"}
TASKS = ["RentBot-Status-Morning", "RentBot-Status-Evening", "RentBot-Watchdog", "RentBot-Report", "RentBot-Backup", "RentBot-Bot"]


def _run(cmd: list[str], timeout: int = 60) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace",
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
        return (r.stdout or "") + (r.stderr or "")
    except Exception as e:
        return f"ERR {e}"


def _probe(p: Path) -> tuple[float, float]:
    out = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)])
    try:
        d = float(out.strip().splitlines()[0])
    except Exception:
        d = 0.0
    return d, p.stat().st_size / 1e6


def _ago(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        return (now() - dt.datetime.fromisoformat(iso)).total_seconds() / 3600
    except Exception:
        return None


def doctor() -> str:
    rows: list[str] = []
    bad = warn = 0

    def add(ok, name: str, detail: str = "", fix: str = "") -> None:
        nonlocal bad, warn
        icon = "✅" if ok is True else ("⚠️" if ok is None else "❌")
        bad += ok is False
        warn += ok is None
        rows.append(f"{icon} {name}: {detail}" + (f"\n      → {fix}" if fix and ok is not True else ""))

    # ---------------------------------------------------------------- software
    add(sys.version_info >= (3, 10), "Python", sys.version.split()[0])
    missing = []
    for mod, pkg in PKGS.items():
        try:
            importlib.import_module(mod)
        except Exception:
            missing.append(pkg)
    add(not missing, "Python packages", "sab installed" if not missing else "missing: " + ", ".join(missing),
        f"python -m pip install --user {' '.join(missing)}")
    for tool in ("git", "ffmpeg", "ffprobe"):
        add(bool(shutil.which(tool)) if tool == "git" else (True if shutil.which(tool) else None), tool,
            "mila" if shutil.which(tool) else "nahi mila", f"winget install {'Git.Git' if tool == 'git' else 'Gyan.FFmpeg'}")
    edge = any(Path(x).exists() for x in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                                          r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"))
    add(edge, "Microsoft Edge", "installed" if edge else "nahi mila", "Edge install karo (WhatsApp Web isi se chalta hai)")

    # ---------------------------------------------------------------- listing facts
    try:
        p = prop()
        f = facts(p)
        add(True, "Listing", f"{p['listing']['status']} • khaali: {f['available_floors_en'] or '—'} • {f['floors_en']}")
        add(len(re.sub(r'\D', '', p['contact']['phone'])) == 10, "Contact", f"{f['owner_en']} {f['phone']}")
    except Exception as e:
        add(False, "config/property.yaml", str(e)[:120], "YAML ki galti theek karo (indentation / quotes)")
        return "\n".join(rows)

    # ---------------------------------------------------------------- creatives
    st = BUILD / "status"
    cards = len(list(st.glob("*.jpg"))) if st.exists() else 0
    add(cards >= 10, "Status cards", f"{cards} images", "python run.py build --no-video")
    vids = sorted((BUILD / "video").glob("status_*.mp4")) if (BUILD / "video").exists() else []
    if vids:
        badv = []
        for v in vids:
            d, mb = _probe(v)
            if d > 58.5 or mb > 16 or d == 0:
                badv.append(f"{v.name} ({d:.0f}s, {mb:.1f}MB)")
        add(not badv, "Status videos", f"{len(vids)} videos" + (f"; limit se bahar: {', '.join(badv)}" if badv else " (sab <60s, <16MB)"),
            "python run.py video")
    else:
        add(None, "Status videos", "abhi nahi bane", "python run.py video")
    pam = [x for x in ("pamphlet_rent.pdf", "pamphlet_norent.pdf", "tearoff.pdf") if (DOCS / "assets" / "print" / x).exists()]
    add(len(pam) == 3 or None, "Print pamphlets", ", ".join(pam) or "nahi mile", "python run.py build --no-video")

    # ---------------------------------------------------------------- website
    url = f["website"]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "rentbot-doctor"})
        with urllib.request.urlopen(req, timeout=20) as r:
            html = r.read().decode("utf-8", "ignore")
        live_ok = p["contact"]["phone"] in html
        add(live_ok or None, "Website LIVE", url + ("" if live_ok else " (khulti hai par number nahi mila — purani copy?)"),
            'python run.py push "update"')
    except Exception as e:
        add(False, "Website LIVE", f"{url} nahi khuli: {str(e)[:80]}", "internet / GitHub Pages settings check karo")

    # ---------------------------------------------------------------- git / GitHub
    if (ROOT / ".git").exists():
        dirty = [x for x in _run(["git", "-C", str(ROOT), "status", "--porcelain"]).splitlines() if x.strip()]
        last = _run(["git", "-C", str(ROOT), "log", "-1", "--format=%cd", "--date=format:%d %b %H:%M"]).strip()
        add(True if len(dirty) < 30 else None, "GitHub repo", f"last push: {last}; {len(dirty)} files bina push ke",
            'python run.py push "update"')
    else:
        add(False, "GitHub repo", ".git nahi hai", "python run.py github-setup")

    # ---------------------------------------------------------------- alerts
    env = load_env()
    chans = [n for n, k in (("ntfy", "NTFY_TOPIC"), ("telegram", "TELEGRAM_OWNER_CHAT_ID")) if env.get(k)]
    add(bool(chans), "Phone alerts", ", ".join(chans) or "koi channel set nahi",
        "private/.env mein NTFY_TOPIC=... daalo, phone par ntfy app mein wahi topic subscribe karo; phir: python run.py notify-test")
    if env.get("TELEGRAM_BOT_TOKEN"):
        hb = _ago(read_state("bot").get("heartbeat"))
        add(hb is not None and hb < 0.25, "Telegram bot", f"last heartbeat {hb:.1f}h pehle" if hb is not None else "kabhi nahi chala",
            "python run.py bot  (ya Task Scheduler: RentBot-Bot)")
    else:
        add(None, "Telegram bot", "token nahi (optional)", "Telegram @BotFather -> /newbot -> token private/.env mein TELEGRAM_BOT_TOKEN=...")

    # ---------------------------------------------------------------- WhatsApp
    wa = read_state("wa_status")
    last_ok = wa.get("last_ok")
    evs = [e for e in read_events(24 * 3) if e["kind"] == "wa_status" and not e.get("dry_run")]
    last_ev = evs[-1] if evs else {}
    if last_ev.get("error") == "logged_out":
        add(False, "WhatsApp Web", "LOGGED OUT", "python run.py wa-login --phone  (ya QR: python run.py wa-login) — papa ji ka phone chahiye")
    else:
        h = _ago(last_ok)
        add(True if (h is not None and h < 15) else None, "WhatsApp status",
            f"last post {last_ok}" if last_ok else "abhi tak koi post nahi", "python run.py wa-check ; python run.py wa-post --slot morning")
    prof = Path(settings()["paths"]["wa_profile"])
    add(prof.exists() or None, "WhatsApp Edge profile", str(prof), "python run.py wa-login")

    # ---------------------------------------------------------------- scheduler
    ps = ("Get-ScheduledTask -TaskName 'RentBot-*' -ErrorAction SilentlyContinue | ForEach-Object { "
          "$i = $_ | Get-ScheduledTaskInfo; '{0}|{1}|{2:dd MMM HH:mm}|{3}|{4:dd MMM HH:mm}' -f "
          "$_.TaskName, $_.State, $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime }")
    out = _run(["powershell", "-NoProfile", "-Command", ps])
    found = {ln.split("|")[0]: ln.split("|") for ln in out.splitlines() if ln.startswith("RentBot-")}
    miss = [t for t in TASKS if t not in found]
    add(not miss, "Task Scheduler", f"{len(found)}/{len(TASKS)} tasks" + (f"; missing: {', '.join(miss)}" if miss else ""),
        "python run.py install-tasks")
    for name, parts in sorted(found.items()):
        state, last_run, res, nxt = (parts + ["", "", "", ""])[1:5]
        never = last_run.startswith("30 Nov") or last_run.startswith("01 Jan")
        ok = state in ("Ready", "Running") and (never or res in ("0", "267009", "267011", "1"))
        add(True if ok else None, f"  {name}", f"{state}; last {'—' if never else last_run} (code {res}); next {nxt}")

    # ---------------------------------------------------------------- PC power / disk
    pc = _run(["powercfg", "/query", "SCHEME_CURRENT", "SUB_SLEEP", "STANDBYIDLE"])
    m = re.search(r"Current AC Power Setting Index:\s*0x([0-9a-fA-F]+)", pc)
    if m:
        secs = int(m.group(1), 16)
        add(True if secs == 0 else None, "PC sleep (charger par)", "kabhi nahi" if secs == 0 else f"{secs // 60} min baad so jata hai",
            "PC so gaya to status late lagega (jagne par turant lag jata hai). 24x7 ke liye: Settings > Power > 'Never' (charger par)")
    free = shutil.disk_usage(str(ROOT)).free / 1e9
    add(free >= settings()["watchdog"]["min_free_disk_gb"], "Disk (D:)", f"{free:.1f} GB free", r"D:\Backups ke purane zip hatao")
    h = read_state("health")
    wd = _ago(h.get("ts"))
    add(True if (wd is not None and wd < 1.5) else None, "Watchdog", f"last run {wd:.1f}h pehle" if wd is not None else "abhi tak nahi chala",
        "python run.py install-tasks")
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3).read()
        add(True, "Free AI (Ollama)", "chal raha hai")
    except Exception:
        add(None, "Free AI (Ollama)", "band (optional — bot FAQ se jawab dega)", "Ollama app chalu karo")

    leads = [e for e in read_events(24 * 7) if e["kind"] in ("lead", "visit", "enquiry")]
    rows.append(f"\n📈 7 din: {len(leads)} enquiries • dashboard: {PRIVATE / 'dashboard.html'} • logs: {LOGS}")
    verdict = "SAB THEEK ✅" if not bad and not warn else (f"{bad} cheez thik karni hai ❌" if bad else f"{warn} cheezon par dhyan do ⚠️")
    rows.insert(0, f"🩺 RentBot doctor — {now():%d %b %Y %H:%M} — {verdict}\n")
    return "\n".join(rows)


if __name__ == "__main__":
    print(doctor())
