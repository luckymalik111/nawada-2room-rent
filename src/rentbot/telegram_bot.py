"""Telegram bot — owner ka MOBILE CONTROL PANEL + kirayedaron ke liye 24x7 auto-reply.

Setup (2 minute, free): Telegram mein @BotFather -> /newbot -> token milega ->
private/.env mein  TELEGRAM_BOT_TOKEN=...  daalo -> `python run.py bot` -> apne phone se
bot ko  /owner  bhejo (pehla /owner bhejne wala owner ban jata hai, .env mein save).

Owner commands: /status /post /pause /resume /rented 3 /available 3 /rent 3 14500
                /report /leads /backup /site /help
Kirayedar: kuch bhi puchhe -> FAQ / free AI se jawab + photos + website + number; phone
number bheje to lead ban kar owner ko turant alert.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from .core import (CONTENT, PRIVATE, ROOT, append_event, facts, fill, get_logger, load_env, load_yaml, now, prop,
                   read_events, read_state, write_state)

log = get_logger("bot")
API = "https://api.telegram.org/bot{tok}/{method}"


def tg(method: str, tok: str, **params):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items()}).encode()
    with urllib.request.urlopen(API.format(tok=tok, method=method), data=data, timeout=70) as r:
        return json.loads(r.read().decode())


def _save_owner(chat_id: int) -> None:
    f = PRIVATE / ".env"
    txt = f.read_text(encoding="utf-8") if f.exists() else ""
    if "TELEGRAM_OWNER_CHAT_ID=" in txt:
        txt = re.sub(r"TELEGRAM_OWNER_CHAT_ID=.*", f"TELEGRAM_OWNER_CHAT_ID={chat_id}", txt)
    else:
        txt += f"\nTELEGRAM_OWNER_CHAT_ID={chat_id}\n"
    f.write_text(txt, encoding="utf-8")


def _run_cli(args: list[str], tok: str, chat: int, label: str) -> None:
    """Lambe kaam (rebuild/post) background thread mein; khatam hone par owner ko reply."""
    def work():
        try:
            r = subprocess.run([sys.executable, str(ROOT / "run.py")] + args, cwd=str(ROOT), capture_output=True, text=True,
                               timeout=3600, encoding="utf-8", errors="replace",
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
            tail = (r.stdout or r.stderr).strip().splitlines()[-3:]
            tg("sendMessage", tok, chat_id=chat, text=f"{'✅' if r.returncode == 0 else '❌'} {label}\n" + "\n".join(tail)[:900])
        except Exception as e:
            tg("sendMessage", tok, chat_id=chat, text=f"❌ {label}: {e}")
    threading.Thread(target=work, daemon=True).start()


def faq_answer(text: str) -> str | None:
    t = text.lower()
    f = facts()
    for q in load_yaml(CONTENT / "faq.yaml"):
        if any(k.lower() in t for k in q.get("keys", [])):
            return fill(q["a_hi"], f) + "\n" + fill(q["a_en"], f)
    return None


def tenant_reply(text: str) -> str:
    f = facts()
    ans = faq_answer(text)
    if not ans:
        from . import ai
        ans = ai.answer(text)
    intro = ans or fill("🏠 2 Room Set kiraye par — {landmark_hinglish}.\n{floors_hinglish}\n{parking_hinglish} • Security: {deposit_hinglish}", f)
    return (f"{intro}\n\n📸 Photos/video/rasta: {f['website']}?src=telegram\n📞 Call/WhatsApp: {f['phone']}\n"
            f"✍️ Visit ke liye apna naam + mobile number yahin bhej dein — hum call karenge.")


def handle_owner(cmd: str, args: list[str], tok: str, chat: int) -> str:
    from . import ops
    if cmd in ("/start", "/help"):
        return ("🏠 RentBot control\n/status — sab theek?\n/post [morning|evening] — abhi WhatsApp status\n/pause /resume — ads rok/chalu\n"
                "/rented 3 | all — floor rent ho gaya\n/available 3 — floor fir khaali\n/rent 3 14500 — rent badlo\n"
                "/report — aaj ki report\n/leads — enquiries\n/backup — abhi backup\n/site — links")
    if cmd == "/status":
        s = ops.summary(24)
        h = s["health"]
        return (f"Listing: {s['listing']} • Khaali: {facts()['available_floors_en']}\nLast WhatsApp status: {s['last_wa'] or '—'}\n"
                f"24h: status ✅{s['wa_ok']} ❌{s['wa_fail']} • enquiries {s['leads']}\nInternet {'✅' if h.get('internet') else '❌'} • "
                f"disk {h.get('disk_free_gb', '?')} GB • watchdog {str(h.get('ts', '—'))[11:16]}")
    if cmd == "/post":
        slot = args[0] if args else "morning"
        _run_cli(["wa-post", "--slot", slot, "--force"], tok, chat, f"WhatsApp status ({slot})")
        return "⏳ Status post ho raha hai (2-5 min)…"
    if cmd in ("/pause", "/resume"):
        _run_cli([cmd[1:]], tok, chat, cmd)
        return "⏳ …"
    if cmd in ("/rented", "/available") and args:
        _run_cli([cmd[1:], args[0]], tok, chat, f"{cmd} {args[0]} (cards+website rebuild ~5-8 min)")
        return "⏳ Update ho raha hai — sab cards + website dobara banenge…"
    if cmd == "/rent" and len(args) == 2 and args[0].isdigit() and args[1].isdigit():
        _run_cli(["rent", args[0], args[1]], tok, chat, f"Rent floor {args[0]} -> {args[1]}")
        return "⏳ Rent update ho raha hai…"
    if cmd == "/report":
        return ops.report()
    if cmd == "/leads":
        ls = [e for e in read_events(24 * 14) if e["kind"] in ("lead", "visit")][-10:]
        return "\n".join(f"{e['ts'][5:16]} {e.get('name', '')} {e.get('phone', '')} {e.get('note', '')[:60]}" for e in ls) or "Abhi koi lead nahi."
    if cmd == "/backup":
        _run_cli(["backup"], tok, chat, "Backup")
        return "⏳ Backup chal raha hai…"
    if cmd == "/site":
        f = facts()
        return f"🌐 {f['website']}\n🧰 Kit: {f['website']}kit.html\n📁 Drive: {f['drive']}"
    return "Samajh nahi aaya. /help"


def run_forever() -> None:
    env = load_env()
    tok = env.get("TELEGRAM_BOT_TOKEN")
    if not tok:
        log.error("TELEGRAM_BOT_TOKEN nahi hai (private/.env). Bot band.")
        return
    owner = env.get("TELEGRAM_OWNER_CHAT_ID")
    st = read_state("bot")
    offset = int(st.get("offset", 0))
    log.info("bot started (owner=%s)", bool(owner))
    while True:
        st["heartbeat"] = now().isoformat(timespec="seconds")
        write_state("bot", st)
        try:
            res = tg("getUpdates", tok, offset=offset, timeout=50, allowed_updates=["message"])
        except Exception as e:
            log.warning("getUpdates: %s", str(e)[:150])
            time.sleep(15)
            continue
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            st["offset"] = offset
            msg = upd.get("message") or {}
            chat = (msg.get("chat") or {}).get("id")
            text = (msg.get("text") or "").strip()
            if not chat or not text:
                continue
            try:
                if text.startswith("/owner") and not owner:
                    owner = str(chat)
                    _save_owner(chat)
                    tg("sendMessage", tok, chat_id=chat, text="✅ Aap owner ban gaye. /help dekhein.")
                    continue
                if owner and str(chat) == str(owner) and text.startswith("/"):
                    parts = text.split()
                    reply = handle_owner(parts[0].split("@")[0].lower(), parts[1:], tok, chat)
                    tg("sendMessage", tok, chat_id=chat, text=reply[:4000])
                    continue
                # ---- tenant / public
                frm = msg.get("from") or {}
                name = " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x)
                phone = re.search(r"(?:\+?91[\s-]?)?([6-9]\d{9})", text.replace(" ", ""))
                tg("sendMessage", tok, chat_id=chat, text=tenant_reply(text), disable_web_page_preview=False)
                kind = "lead" if phone else "enquiry"
                append_event(kind, ok=True, name=name, phone=phone.group(1) if phone else "", note=text[:200], via="telegram")
                if owner:
                    tg("sendMessage", tok, chat_id=owner,
                       text=f"{'🔥 NAYI LEAD' if phone else '💬 Enquiry'} (Telegram)\n👤 {name}\n📞 {phone.group(1) if phone else '-'}\n💬 {text[:300]}")
            except Exception as e:
                log.warning("handle: %s", str(e)[:200])
        write_state("bot", st)
