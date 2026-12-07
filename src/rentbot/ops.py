"""Operations: GitHub (repo/pages/push), backups, watchdog (self-heal), daily report, scheduler.

Sab free: GitHub (public repo + Pages + Actions), OneDrive (5 GB free), local D: drive.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from .core import (DOCS, LOGS, PRIVATE, ROOT, STATE, append_event, facts, get_logger, load_env, notify, now,
                   prop, read_events, read_state, settings, write_state)

log = get_logger("ops")
CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


# ================================================================== git / GitHub
def run(cmd: list[str], cwd: Path | str = ROOT, check: bool = True, timeout: int = 600, inp: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ, GCM_INTERACTIVE="never", GIT_TERMINAL_PROMPT="0")
    r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, input=inp, env=env,
                       encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:3])} failed: {(r.stderr or r.stdout)[-400:]}")
    return r


def _gh_token() -> str:
    """Git Credential Manager mein pehle se saved GitHub login (kabhi print/log nahi hota)."""
    r = run(["git", "credential", "fill"], inp="protocol=https\nhost=github.com\n\n", check=False, timeout=60)
    for line in r.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    env = load_env()
    return env.get("GITHUB_TOKEN", "")


def gh_api(method: str, path: str, data: dict | None = None) -> tuple[int, dict]:
    tok = _gh_token()
    if not tok:
        raise RuntimeError("GitHub login nahi mila (git credential manager / GITHUB_TOKEN)")
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "rentbot"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode() or "{}"
            return r.status, json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"message": body[:300]}


def github_setup() -> dict:
    """Public site repo + Pages (docs/) + private backup repo. Baar-baar chalana safe hai."""
    st = settings()["cloud"]
    owner, name = st["repo"].split("/")
    out: dict = {}
    code, me = gh_api("GET", "/user")
    if code != 200:
        raise RuntimeError(f"GitHub auth fail ({code}): {me.get('message')}")
    out["login"] = me["login"]
    email = f"{me['id']}+{me['login']}@users.noreply.github.com"
    # 1) public repo
    code, r = gh_api("GET", f"/repos/{owner}/{name}")
    if code == 404:
        code, r = gh_api("POST", "/user/repos", {
            "name": name, "private": False, "has_issues": False, "has_wiki": False, "has_projects": False,
            "description": "2 Room Set for Rent near Nawada Metro Gate 2, Uttam Nagar, Delhi — website + 24x7 ad automation",
            "homepage": prop()["links"]["website"]})
        out["repo_created"] = code in (200, 201)
    out["repo"] = r.get("html_url")
    # 2) local git init + push
    if not (ROOT / ".git").exists():
        run(["git", "init", "-b", "main"])
    run(["git", "config", "user.name", me["login"]])
    run(["git", "config", "user.email", email])
    remotes = run(["git", "remote"], check=False).stdout.split()
    url = f"https://github.com/{owner}/{name}.git"
    if "origin" not in remotes:
        run(["git", "remote", "add", "origin", url])
    commit_push("Initial: 24x7 rent ad pipeline + website")
    # 3) GitHub Pages from main:/docs
    code, r = gh_api("GET", f"/repos/{owner}/{name}/pages")
    if code == 404:
        code, r = gh_api("POST", f"/repos/{owner}/{name}/pages", {"source": {"branch": "main", "path": "/docs"}})
    out["pages"] = r.get("html_url") or r.get("message")
    # 4) private backup repo
    b_owner, b_name = st["backup_repo"].split("/")
    code, r = gh_api("GET", f"/repos/{b_owner}/{b_name}")
    if code == 404:
        code, r = gh_api("POST", "/user/repos", {"name": b_name, "private": True, "auto_init": True,
                                                  "description": "Private backup: rent pipeline state/leads/logs (no secrets)"})
    out["backup_repo"] = r.get("html_url") or r.get("message")
    write_state("github", out)
    return out


def commit_push(msg: str, paths: list[str] | None = None) -> str:
    if not (ROOT / ".git").exists():
        return "no git"
    run(["git", "add", "-A"] + (paths or []))
    if not run(["git", "status", "--porcelain"], check=False).stdout.strip():
        r = "nothing to commit"
    else:
        run(["git", "commit", "-q", "-m", f"{msg}\n\n{CO_AUTHOR}"])
        r = "committed"
    p = run(["git", "push", "-u", "origin", "main"], check=False, timeout=900)
    if p.returncode != 0:
        log.warning("git push failed: %s", (p.stderr or p.stdout)[-300:])
        return r + ", push FAILED"
    return r + ", pushed"


# ================================================================== backups
def _zip_dir(src: Path, dst: Path, exclude: tuple[str, ...]) -> int:
    n = 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in src.rglob("*"):
            rel = p.relative_to(src).as_posix()
            if p.is_dir() or any(rel.startswith(e) or f"/{e}" in f"/{rel}" for e in exclude):
                continue
            try:
                z.write(p, rel)
                n += 1
            except Exception:
                continue
    return n


def _prune(folder: Path, pattern: str, keep: int) -> None:
    files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in files[keep:]:
        f.unlink(missing_ok=True)


def backup() -> dict:
    st = settings()["paths"]
    stamp = now().strftime("%Y%m%d_%H%M")
    out: dict = {}
    # 1) local full backup (secrets included — sirf is PC par)
    loc = Path(st["local_backup_dir"]); loc.mkdir(parents=True, exist_ok=True)
    z = loc / f"rent_pipeline_{stamp}.zip"
    out["local_files"] = _zip_dir(ROOT, z, (".git/", "build/", "private/logs/wa_", "__pycache__", "private/_backup_repo/"))
    _prune(loc, "rent_pipeline_*.zip", 14)
    out["local"] = str(z)
    # 2) OneDrive (cloud) — bina secrets
    od = Path(st["onedrive_backup_dir"])
    try:
        od.mkdir(parents=True, exist_ok=True)
        z2 = od / f"rent_pipeline_{stamp}.zip"
        _zip_dir(ROOT, z2, (".git/", "build/", "private/.env", "private/logs/wa_", "__pycache__", "private/_backup_repo/",
                            "media/originals/videos/"))
        _prune(od, "rent_pipeline_*.zip", 5)
        out["onedrive"] = str(z2)
    except Exception as e:
        out["onedrive"] = f"fail: {e}"
    # 3) GitHub: public repo (code/site/content) + private backup repo (state/leads/logs)
    hb = {"ts": now().isoformat(timespec="seconds"), "host": os.environ.get("COMPUTERNAME", "pc"),
          "wa_last_ok": read_state("wa_status").get("last_ok")}
    (DOCS / "heartbeat.json").write_text(json.dumps(hb, indent=1), encoding="utf-8")
    try:
        out["github"] = commit_push(f"Daily backup {stamp}")
    except Exception as e:
        out["github"] = f"fail: {e}"
    out["private_repo"] = private_repo_backup(stamp)
    append_event("backup", **{k: str(v)[:120] for k, v in out.items()})
    log.info("backup: %s", out)
    return out


def private_repo_backup(stamp: str) -> str:
    repo = settings()["cloud"]["backup_repo"]
    d = PRIVATE / "_backup_repo"
    try:
        if not (d / ".git").exists():
            d.mkdir(parents=True, exist_ok=True)
            r = run(["git", "clone", f"https://github.com/{repo}.git", str(d)], cwd=PRIVATE, check=False)
            if r.returncode != 0:
                return "clone failed (repo bana? python run.py github-setup)"
        for sub in ("state", "leads"):
            src = PRIVATE / sub
            if src.exists():
                shutil.copytree(src, d / sub, dirs_exist_ok=True)
        ev = LOGS / "events.jsonl"
        if ev.exists():
            (d / "logs").mkdir(exist_ok=True)
            shutil.copy2(ev, d / "logs" / "events.jsonl")
        for f in ("config/property.yaml", "config/settings.yaml"):
            (d / "config").mkdir(exist_ok=True)
            shutil.copy2(ROOT / f, d / f)
        run(["git", "config", "user.name", "rentbot"], cwd=d, check=False)
        run(["git", "config", "user.email", "rentbot@users.noreply.github.com"], cwd=d, check=False)
        run(["git", "add", "-A"], cwd=d)
        if run(["git", "status", "--porcelain"], cwd=d, check=False).stdout.strip():
            run(["git", "commit", "-q", "-m", f"backup {stamp}"], cwd=d)
        p = run(["git", "push"], cwd=d, check=False)
        return "pushed" if p.returncode == 0 else f"push failed: {(p.stderr or '')[-120:]}"
    except Exception as e:
        return f"fail: {e}"


# ================================================================== health / watchdog
def _http_ok(url: str, timeout: int = 20) -> bool:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "rentbot-health"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


def _bot_alive() -> bool:
    hb = read_state("bot").get("heartbeat")
    if not hb:
        return False
    return (now() - dt.datetime.fromisoformat(hb)).total_seconds() < 600


def start_bot_detached() -> None:
    py = settings()["paths"]["pythonw"]
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([py, str(ROOT / "run.py"), "bot"], cwd=str(ROOT), creationflags=flags, close_fds=True)


def watchdog() -> dict:
    """Har 30 min: internet, missed status -> turant post, bot zinda?, disk, website."""
    from . import whatsapp
    out: dict = {"ts": now().isoformat(timespec="seconds")}
    out["internet"] = _http_ok("https://www.google.com/generate_204") or _http_ok("https://api.github.com")
    free = shutil.disk_usage(str(ROOT)).free / 1e9
    out["disk_free_gb"] = round(free, 1)
    if free < settings()["watchdog"]["min_free_disk_gb"]:
        notify(f"D: drive par sirf {free:.1f} GB bacha hai — purane backups hatao.", "Disk kam", "high")
    env = load_env()
    tg = settings()["telegram"].get("enabled") and env.get("TELEGRAM_BOT_TOKEN")
    if tg and not _bot_alive():
        start_bot_detached()
        out["bot"] = "restarted"
        append_event("selfheal", what="bot restarted")
    else:
        out["bot"] = "alive" if tg else "not configured"
    if out["internet"]:
        slot = whatsapp.due_slot()
        if slot and prop()["listing"]["status"] == "available" and settings()["whatsapp_status"].get("enabled", True):
            last_fail = read_state("wa_status").get("catchup_try_" + slot)
            if last_fail != now().strftime("%Y-%m-%d %H"):  # ghante mein ek hi koshish
                s = read_state("wa_status"); s["catchup_try_" + slot] = now().strftime("%Y-%m-%d %H"); write_state("wa_status", s)
                out["catch_up"] = slot
                res = whatsapp.post_slot(slot)
                out["catch_up_ok"] = res.get("ok")
                if not res.get("skipped"):
                    append_event("selfheal", what=f"missed status {slot} posted", ok=res.get("ok"))
        hc = read_state("health")
        if hc.get("site_checked", "")[:10] != now().strftime("%Y-%m-%d"):
            out["site_ok"] = _http_ok(prop()["links"]["website"])
            hc["site_checked"] = now().isoformat(timespec="seconds"); hc["site_ok"] = out["site_ok"]
            write_state("health", hc)
            if not out["site_ok"]:
                notify("Website nahi khul rahi — GitHub Pages check karo.", "Website DOWN", "high")
    h = read_state("health"); h.update(out); write_state("health", h)
    write_dashboard()
    log.info("watchdog: %s", out)
    return out


# ================================================================== report / dashboard
def summary(hours: float = 24) -> dict:
    ev = read_events(hours)
    wa_ok = [e for e in ev if e["kind"] == "wa_status" and e.get("ok") and not e.get("dry_run")]
    wa_fail = [e for e in ev if e["kind"] == "wa_status" and not e.get("ok")]
    leads = [e for e in ev if e["kind"] in ("lead", "visit")]
    heal = [e for e in ev if e["kind"] == "selfheal"]
    return {"wa_ok": len(wa_ok), "wa_fail": len(wa_fail), "leads": len(leads), "selfheal": len(heal),
            "last_wa": read_state("wa_status").get("last_ok"), "health": read_state("health"),
            "listing": prop()["listing"]["status"], "lead_list": leads[-10:]}


def report() -> str:
    s = summary(24)
    f = facts()
    h = s["health"]
    lines = [
        f"📊 Aaj ki report ({now():%d %b})",
        f"• WhatsApp status: {s['wa_ok']} baar post ✅" + (f", {s['wa_fail']} fail ❌" if s["wa_fail"] else ""),
        f"• Nayi enquiry/visit: {s['leads']}",
        f"• Website: {'✅ chal rahi' if h.get('site_ok', True) else '❌ down'} — {f['website']}",
        f"• Bot: {h.get('bot', '-')} • Disk: {h.get('disk_free_gb', '?')} GB free",
        f"• Listing: {s['listing']} • Khaali floors: {f['available_floors_en']}",
        "",
        "⏰ Kal subah 2 minute: NoBroker / 99acres / MagicBricks / Housing app kholo → apni listing → 'Refresh' dabao.",
    ]
    for ld in s["lead_list"]:
        lines.append(f"👤 {ld.get('name', '')} {ld.get('phone', '')} — {ld.get('note', '')}")
    txt = "\n".join(lines)
    notify(txt, "Daily report")
    append_event("report", wa_ok=s["wa_ok"], leads=s["leads"])
    return txt


def write_dashboard() -> Path:
    s = summary(24 * 7)
    h = s["health"]
    ev = read_events(24 * 3)[-60:]
    rows = "".join(f"<tr><td>{e['ts'][5:16]}</td><td>{e['kind']}</td><td>{'✅' if e.get('ok', True) else '❌'}</td>"
                   f"<td>{json.dumps({k: v for k, v in e.items() if k not in ('ts', 'kind', 'ok')}, ensure_ascii=False)[:160]}</td></tr>"
                   for e in reversed(ev))
    html = f"""<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="300"><title>RentBot dashboard</title>
<style>body{{font-family:Segoe UI,Nirmala UI,Arial;margin:16px;background:#f6f6f6}}.k{{display:inline-block;background:#fff;border-radius:12px;padding:12px 16px;margin:4px;box-shadow:0 2px 8px #0001}}
.k b{{display:block;font-size:26px}}table{{border-collapse:collapse;background:#fff;width:100%;font-size:13px}}td{{border-bottom:1px solid #eee;padding:4px 6px}}</style>
<h2>🏠 RentBot — 7 din ka haal (updated {now():%d %b %H:%M})</h2>
<div class="k">WhatsApp status ✅<b>{s['wa_ok']}</b></div><div class="k">Status fail ❌<b>{s['wa_fail']}</b></div>
<div class="k">Enquiries<b>{s['leads']}</b></div><div class="k">Self-heal<b>{s['selfheal']}</b></div>
<div class="k">Last status<b style="font-size:16px">{s['last_wa'] or '-'}</b></div><div class="k">Internet<b>{'✅' if h.get('internet') else '❌'}</b></div>
<div class="k">Bot<b style="font-size:16px">{h.get('bot', '-')}</b></div><div class="k">Disk free<b>{h.get('disk_free_gb', '?')} GB</b></div>
<h3>Recent events</h3><table>{rows}</table>"""
    p = PRIVATE / "dashboard.html"
    p.write_text(html, encoding="utf-8")
    return p


# ================================================================== scheduler
def install_tasks() -> str:
    ps1 = ROOT / "scripts" / "install_tasks.ps1"
    r = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-Root", str(ROOT),
             "-Py", settings()["paths"]["pythonw"]], check=False, timeout=180)
    return (r.stdout + r.stderr).strip()[-1500:]
