"""Core: paths, config, derived facts (placeholders), state, logging, notifications.

Har module isi se facts leta hai, taaki rent/floor/number sirf
config/property.yaml mein badalna pade.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import logging.handlers
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
CONTENT = ROOT / "content"
TEMPLATES = ROOT / "templates"
MEDIA = ROOT / "media"
ORIG_PHOTOS = MEDIA / "originals" / "photos"
ORIG_VIDEOS = MEDIA / "originals" / "videos"
BUILD = ROOT / "build"            # generated creatives (regenerable, git-ignored)
DOCS = ROOT / "docs"              # GitHub Pages website (committed)
PRIVATE = ROOT / "private"        # secrets, logs, state, leads (git-ignored)
LOGS = PRIVATE / "logs"
STATE = PRIVATE / "state"

for _d in (BUILD, LOGS, STATE):
    _d.mkdir(parents=True, exist_ok=True)

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def now() -> dt.datetime:
    return dt.datetime.now(IST)


# ---------------------------------------------------------------- logging
_LOGGERS: dict[str, logging.Logger] = {}


def get_logger(name: str = "rentbot") -> logging.Logger:
    if name in _LOGGERS:
        return _LOGGERS[name]
    lg = logging.getLogger(f"rentbot.{name}")
    lg.setLevel(logging.INFO)
    if not lg.handlers:
        fmt = logging.Formatter("%(asctime)s [%(name)s] %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
        fh = logging.handlers.RotatingFileHandler(LOGS / "rentbot.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        fh.setFormatter(fmt)
        lg.addHandler(fh)
        if sys.stdout is not None:
            try:
                sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
            except Exception:
                pass
            sh = logging.StreamHandler(sys.stdout)
            sh.setFormatter(fmt)
            lg.addHandler(sh)
    _LOGGERS[name] = lg
    return lg


# ---------------------------------------------------------------- config
def load_yaml(p: Path) -> dict:
    return yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}


def save_yaml_text_replace(p: Path, pattern: str, repl: str, count: int = 1) -> bool:
    """Comment-preserving edit of a YAML file via regex (used by bot /rent etc.)."""
    txt = Path(p).read_text(encoding="utf-8")
    new, n = re.subn(pattern, repl, txt, count=count, flags=re.M)
    if n:
        Path(p).write_text(new, encoding="utf-8")
    return bool(n)


def prop() -> dict:
    return load_yaml(CONFIG / "property.yaml")


def settings() -> dict:
    return load_yaml(CONFIG / "settings.yaml")


def curated() -> dict:
    return load_yaml(MEDIA / "curated.yaml")


def captions() -> dict:
    return load_yaml(CONTENT / "captions.yaml")


def load_env() -> dict:
    """private/.env (KEY=VALUE) + real environment variables (GitHub Actions secrets)."""
    env: dict[str, str] = {}
    f = PRIVATE / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in os.environ.items():
        if k.startswith(("TELEGRAM_", "NTFY_", "GEMINI_", "FB_", "IG_", "GROQ_", "OPENROUTER_")) and v:
            env[k] = v
    return env


# ---------------------------------------------------------------- number helpers
def inr(n: int | float) -> str:
    """15000 -> ₹15,000 ; 125000 -> ₹1,25,000 (Indian grouping)."""
    s = str(int(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return "₹" + s


_HI_0_99 = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
    "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
    "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरेपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
    "इकसठ बासठ तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
    "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी "
    "अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे"
).split()
assert len(_HI_0_99) == 100


def hindi_words(n: int) -> str:
    """14500 -> 'चौदह हज़ार पाँच सौ' (TTS ke liye)."""
    n = int(n)
    if n < 100:
        return _HI_0_99[n]
    parts = []
    if n >= 100000:
        parts.append(f"{_HI_0_99[n // 100000]} लाख")
        n %= 100000
    if n >= 1000:
        parts.append(f"{_HI_0_99[n // 1000]} हज़ार")
        n %= 1000
    if n >= 100:
        parts.append(f"{_HI_0_99[n // 100]} सौ")
        n %= 100
    if n:
        parts.append(_HI_0_99[n])
    return " ".join(parts)


def phone_spoken_hi(phone: str) -> str:
    d = [c for c in phone if c.isdigit()][-10:]
    groups = ["".join(d[0:4]), "".join(d[4:7]), "".join(d[7:10])]
    return ", ".join(" ".join(_HI_0_99[int(c)] for c in g) for g in groups)


# ---------------------------------------------------------------- facts / placeholders
_HINGLISH_EXTRA = {"Refrigerator": "fridge", "Cooler": "cooler", "AC": "AC", "Geyser": "geyser"}


class SafeDict(dict):
    def __missing__(self, key):  # unknown placeholder stays visible instead of crashing
        return "{" + key + "}"


def available_units(p: dict | None = None) -> list[dict]:
    p = p or prop()
    return [u for u in p.get("units", []) if u.get("available", True)]


def site_url(src: str = "", p: dict | None = None) -> str:
    p = p or prop()
    base = p["links"]["website"].rstrip("/") + "/"
    return base + (f"?src={urllib.parse.quote(src)}" if src else "")


def wa_link(src: str = "", p: dict | None = None) -> str:
    p = p or prop()
    tag = f" [{src}]" if src else ""
    msg = (f"Namaste, maine aapka 2 Room Set (Nawada Metro Gate 2) ka ad dekha{tag}. "
           f"Kya flat abhi available hai? Main dekhne aana chahta/chahti hoon.")
    return f"https://wa.me/{p['contact']['whatsapp']}?text={urllib.parse.quote(msg)}"


def facts(p: dict | None = None) -> SafeDict:
    """Saare placeholders: {phone}, {floors_hi}, {rent_min_en}, {website} ..."""
    p = p or prop()
    units = available_units(p)
    rents = [u["rent"] for u in units] or [u["rent"] for u in p.get("units", [])]
    t, loc, c = p["terms"], p["location"], p["contact"]
    park = t["parking"]

    def extras(u, lang):
        ex = u.get(f"extras_{lang}") or []
        if lang == "hinglish":
            ex = [_HINGLISH_EXTRA.get(e, e.lower()) for e in (u.get("extras_en") or [])]
        if not ex:
            return ""
        joiner = {"hi": " सहित", "en": "", "hinglish": " ke saath"}[lang]
        if lang == "en":
            return f" (with {', '.join(e.lower() for e in ex)})"
        return f" ({', '.join(ex)}{joiner})"

    def floors(lang, sep=" • "):
        out = []
        for u in units:
            lbl = u["label_hi"] if lang == "hi" else u["label_en"]
            per = {"hi": "/महीना", "en": "/month", "hinglish": "/mahina"}[lang]
            out.append(f"{lbl} {inr(u['rent'])}{per}{extras(u, lang)}")
        return sep.join(out)

    spoken = []
    for u in units:
        ex = u.get("extras_hi") or []
        tail = f", {' और '.join(ex)} के साथ" if ex else ""
        spoken.append(f"{u['label_hi']} का किराया {hindi_words(u['rent'])} रुपये महीना{tail}।")

    labels_en = [u["label_en"].replace(" Floor", "") for u in units]
    if len(labels_en) > 1:
        avail_en = ", ".join(labels_en[:-1]) + " & " + labels_en[-1] + " floor"
    else:
        avail_en = (labels_en[0] + " floor") if labels_en else "No floor"

    f = SafeDict(
        phone=c["phone"],
        phone_spaced=f"{c['phone'][:5]} {c['phone'][5:]}",
        phone_spoken_hi=phone_spoken_hi(c["phone"]),
        whatsapp=c["whatsapp"],
        owner_en=f"{c['name_en']} ({c['role_en']})",
        owner_hi=f"{c['name_hi']} ({c['role_hi']})",
        owner_hinglish=f"{c['name_en']} ji ({c['role_en'].lower()})",
        visit_en=c["visit_hours_en"],
        visit_hi=c["visit_hours_hi"],
        visit_hinglish="Roz subah 10 se shaam 7 baje tak (aane se pehle call karein)",
        locality_en=loc["locality_en"],
        locality_hi=loc["locality_hi"],
        landmark_en=loc["landmark_en"],
        landmark_hi=loc["landmark_hi"],
        landmark_hinglish="Nawada Metro Gate No. 2 ke paas, Uttam Nagar",
        pincode=loc["pincode"],
        n_units=len(units),
        available_floors_en=avail_en,
        rent_min_en=inr(min(rents)),
        rent_max_en=inr(max(rents)),
        rent_min_hi=f"{inr(min(rents))}/महीना",
        rent_min_hinglish=f"{inr(min(rents))}/mahina",
        floors_en=floors("en"),
        floors_hi=floors("hi"),
        floors_hinglish=floors("hinglish"),
        floors_list_en="\n".join("• " + x for x in floors("en", "\n").split("\n")),
        floors_list_hi="\n".join("• " + x for x in floors("hi", "\n").split("\n")),
        floors_list_hinglish="\n".join("• " + x for x in floors("hinglish", "\n").split("\n")),
        floors_spoken_hi=" ".join(spoken),
        parking_en=f"{park['type_en']} {inr(park['rent'])}/month extra ({park['slots']} slots)",
        parking_hi=f"{park['type_hi']} {inr(park['rent'])}/महीना अलग से ({park['slots']} स्लॉट)",
        parking_hinglish=f"Car parking {inr(park['rent'])}/mahina extra ({park['slots']} slot)",
        deposit_en=t["deposit_en"],
        deposit_hi=t["deposit_hi"],
        deposit_hinglish=f"{t['deposit_months']} mahine ka kiraya",
        tenants_en=t["tenants_en"].lower(),
        tenants_hi=t["tenants_hi"],
        tenants_hinglish="Family aur working log",
        furnishing_en=t["furnishing_en"],
        furnishing_hi=t["furnishing_hi"],
        included_en=", ".join(p["included_en"][:4]) + ", modular kitchen",
        included_hi=", ".join(p["included_hi"][:4]) + ", मॉड्यूलर किचन",
        included_hinglish="2 single bed, 1 almirah, 2 pankhe, 9 LED light, modular kitchen",
        website=site_url("", p),
        website_short=site_url("", p).replace("https://", "").rstrip("/"),
        drive=p["links"].get("gallery_drive", ""),
    )
    return f


def fill(text: str, f: SafeDict | None = None) -> str:
    return text.format_map(f or facts())


# ---------------------------------------------------------------- state
def state_path(name: str) -> Path:
    return STATE / f"{name}.json"


def read_state(name: str, default=None):
    p = state_path(name)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {} if default is None else default


def write_state(name: str, data) -> None:
    p = state_path(name)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(p)


def rotate(stream: str, pool: list, k: int = 1) -> list:
    """Har call par pool mein aage badhta hai (cyclic) — roz naya content."""
    if not pool:
        return []
    st = read_state("rotation")
    i = int(st.get(stream, 0))
    out = [pool[(i + j) % len(pool)] for j in range(min(k, len(pool)))]
    st[stream] = (i + k) % len(pool)
    write_state("rotation", st)
    return out


def append_event(kind: str, **data) -> None:
    """private/logs/events.jsonl — dashboard/report isi se bante hain."""
    rec = {"ts": now().isoformat(timespec="seconds"), "kind": kind, **data}
    with open(LOGS / "events.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_events(since_hours: float = 24) -> list[dict]:
    f = LOGS / "events.jsonl"
    if not f.exists():
        return []
    cutoff = now() - dt.timedelta(hours=since_hours)
    out = []
    for line in f.read_text(encoding="utf-8").splitlines()[-5000:]:
        try:
            r = json.loads(line)
            if dt.datetime.fromisoformat(r["ts"]) >= cutoff:
                out.append(r)
        except Exception:
            continue
    return out


# ---------------------------------------------------------------- notifications
def notify(text: str, title: str = "RentBot", priority: str = "default") -> list[str]:
    """Phone par alert: ntfy.sh (free, bina account) aur/ya Telegram. Kabhi crash nahi karta."""
    env = load_env()
    sent: list[str] = []
    log = get_logger("notify")
    topic = env.get("NTFY_TOPIC")
    if topic:
        try:
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}", data=text.encode("utf-8"), method="POST",
                headers={"Title": title.encode("ascii", "ignore").decode() or "RentBot",
                         "Priority": priority, "Tags": "house"})
            urllib.request.urlopen(req, timeout=15).read()
            sent.append("ntfy")
        except Exception as e:
            log.warning("ntfy failed: %s", e)
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_OWNER_CHAT_ID")
    if tok and chat:
        try:
            data = urllib.parse.urlencode({"chat_id": chat, "text": f"🏠 {title}\n{text}"}).encode()
            urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=15).read()
            sent.append("telegram")
        except Exception as e:
            log.warning("telegram notify failed: %s", e)
    log.info("notify[%s] %s: %s", ",".join(sent) or "none", title, text[:200])
    return sent


def notify_file(path, text: str = "", title: str = "RentBot", priority: str = "high") -> list[str]:
    """Photo/screenshot phone par: ntfy attachment + Telegram photo. Kabhi crash nahi karta."""
    p = Path(path)
    sent: list[str] = []
    if not p.exists():
        return sent
    env = load_env()
    log = get_logger("notify")
    data = p.read_bytes()
    topic = env.get("NTFY_TOPIC")
    if topic:
        try:
            msg = " ".join(text.encode("ascii", "ignore").decode().split())[:1500] or p.name
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=data, method="PUT",
                                         headers={"Filename": p.name, "Message": msg, "Priority": priority, "Tags": "house",
                                                  "Title": title.encode("ascii", "ignore").decode() or "RentBot"})
            urllib.request.urlopen(req, timeout=60).read()
            sent.append("ntfy")
        except Exception as e:
            log.warning("ntfy file failed: %s", e)
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_OWNER_CHAT_ID")
    if tok and chat:
        try:
            b = "----rentbot" + os.urandom(8).hex()
            body = b""
            for k, v in (("chat_id", str(chat)), ("caption", f"🏠 {title}\n{text}"[:1000])):
                body += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            body += (f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="{p.name}"\r\n'
                     f"Content-Type: image/png\r\n\r\n").encode() + data + f"\r\n--{b}--\r\n".encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body,
                                         headers={"Content-Type": f"multipart/form-data; boundary={b}"})
            urllib.request.urlopen(req, timeout=60).read()
            sent.append("telegram")
        except Exception as e:
            log.warning("telegram photo failed: %s", e)
    log.info("notify_file[%s] %s", ",".join(sent) or "none", p.name)
    return sent
