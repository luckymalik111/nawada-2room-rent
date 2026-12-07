"""RentBot CLI — 2 Room Set (Nawada Metro) 24x7 advertisement system.

Roz ka kaam Windows Task Scheduler apne aap chalata hai. Haath se chalana ho to:

  python run.py doctor                 # sab theek hai? (dependencies, login, tasks)
  python run.py build                  # photos/cards/pamphlet/video/website sab dobara banao
  python run.py wa-check               # WhatsApp Web logged in hai?
  python run.py wa-login [--phone]     # WhatsApp link karo (QR ya phone-number code)
  python run.py wa-post --slot morning [--dry-run]
  python run.py rent 3 14500           # 3rd floor ka rent badlo (sab jagah update)
  python run.py rented 3 | all         # floor kiraye par chala gaya -> uske ads band
  python run.py available 3 | all      # floor fir khaali
  python run.py pause | resume         # saare ads rok/chalu
  python run.py wa-on | wa-off         # WhatsApp auto-status chalu/band
  python run.py watchdog | report | backup | status
  python run.py github-setup | push "message" | install-tasks | notify-test "hello"
  python run.py bot                    # Telegram control bot (daemon)
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
try:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
except Exception:
    pass

from rentbot import core  # noqa: E402

PROP = core.CONFIG / "property.yaml"


# ------------------------------------------------------------ property.yaml edits (comments safe)
def _edit_unit(floor: int, key: str, value: str) -> bool:
    lines = PROP.read_text(encoding="utf-8").splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if re.match(rf"\s*-\s*floor:\s*{floor}\s*$", l)), None)
    if start is None:
        return False
    for j in range(start + 1, len(lines)):
        if re.match(r"\s*-\s*floor:", lines[j]) or re.match(r"^\S", lines[j]):
            break
        m = re.match(rf"(\s*{key}:\s*)(\S+)(.*)", lines[j].rstrip("\n"))
        if m:
            lines[j] = f"{m.group(1)}{value}{m.group(3)}\n"
            PROP.write_text("".join(lines), encoding="utf-8")
            return True
    return False


def _set_listing_status(status: str) -> None:
    core.save_yaml_text_replace(PROP, r"^(\s*status:\s*)\w+", rf"\g<1>{status}")


def _floors(arg: str) -> list[int]:
    if arg == "all":
        return [u["floor"] for u in core.prop()["units"]]
    return [int(x) for x in arg.split(",")]


def rebuild(quick: bool = False) -> None:
    from rentbot import creatives, site
    creatives.build_creatives(only=None if not quick else {"hero", "floors", "photos", "posts", "print", "qr", "route"})
    site.build_site()


def cmd_rented(arg: str, available: bool) -> str:
    for fl in _floors(arg):
        _edit_unit(fl, "available", "true" if available else "false")
    units = core.prop()["units"]
    if not any(u.get("available", True) for u in units):
        _set_listing_status("rented")
    elif available or core.prop()["listing"]["status"] == "rented":
        _set_listing_status("available")
    rebuild()
    from rentbot import ops
    res = ops.commit_push(f"Floors {arg} -> {'available' if available else 'rented'}")
    msg = f"Floor {arg} {'KHAALI' if available else 'RENTED'} mark. Khaali: {core.facts()['available_floors_en']}. Website: {res}"
    core.append_event("listing_change", floors=arg, available=available)
    core.notify(msg, "Listing update")
    return msg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="RentBot — 24x7 rent ads")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor"); sub.add_parser("status"); sub.add_parser("wa-check"); sub.add_parser("wa-inspect")
    b = sub.add_parser("build"); b.add_argument("--only", default=""); b.add_argument("--no-video", action="store_true")
    wl = sub.add_parser("wa-login"); wl.add_argument("--phone", action="store_true")
    wp = sub.add_parser("wa-post"); wp.add_argument("--slot", default="morning"); wp.add_argument("--dry-run", action="store_true"); wp.add_argument("--force", action="store_true")
    r = sub.add_parser("rent"); r.add_argument("floor", type=int); r.add_argument("amount", type=int)
    rd = sub.add_parser("rented"); rd.add_argument("floors")
    av = sub.add_parser("available"); av.add_argument("floors")
    sub.add_parser("pause"); sub.add_parser("resume"); sub.add_parser("wa-on"); sub.add_parser("wa-off")
    for c in ("watchdog", "report", "backup", "github-setup", "install-tasks", "bot", "video"):
        sub.add_parser(c)
    pu = sub.add_parser("push"); pu.add_argument("message", nargs="?", default="Update")
    nt = sub.add_parser("notify-test"); nt.add_argument("text", nargs="?", default="RentBot test ✅")
    a = ap.parse_args(argv)
    log = core.get_logger("cli")
    log.info("cmd: %s", " ".join(sys.argv[1:]))

    if a.cmd == "doctor":
        from rentbot.doctor import doctor
        print(doctor())
    elif a.cmd == "build":
        from rentbot import creatives, site
        only = set(x for x in a.only.split(",") if x) or None
        creatives.build_creatives(only=only)
        if not a.no_video and (only is None or "video" in only):
            from rentbot import video
            video.build_videos()
        print(site.build_site())
    elif a.cmd == "video":
        from rentbot import site, video
        print(video.build_videos()); print(site.build_site())
    elif a.cmd == "wa-check":
        from rentbot.whatsapp import WhatsAppWeb
        with WhatsAppWeb() as wa:
            print("WhatsApp Web:", wa.open())
    elif a.cmd == "wa-inspect":
        from rentbot.whatsapp import WhatsAppWeb
        with WhatsAppWeb() as wa:
            info = wa.inspect()
        print({k: info.get(k) for k in ("state", "send_found", "caption_found", "error")}, "-> private/logs/wa_inspect.json")
    elif a.cmd == "wa-login":
        from rentbot import whatsapp
        print(whatsapp.login_phone() if a.phone else whatsapp.login_flow())
    elif a.cmd == "wa-post":
        from rentbot import whatsapp
        res = whatsapp.post_slot(a.slot, dry_run=a.dry_run, force=a.force)
        print(res)
        return 0 if res.get("ok") else 1
    elif a.cmd == "rent":
        ok = _edit_unit(a.floor, "rent", str(a.amount))
        print("rent updated" if ok else "floor nahi mila")
        if ok:
            rebuild()
            from rentbot import ops
            print(ops.commit_push(f"Rent floor {a.floor} -> {a.amount}"))
            core.notify(f"Floor {a.floor} ka rent ab {core.inr(a.amount)} — sab ads/website update.", "Rent update")
    elif a.cmd in ("rented", "available"):
        print(cmd_rented(a.floors, available=(a.cmd == "available")))
    elif a.cmd in ("pause", "resume"):
        _set_listing_status("paused" if a.cmd == "pause" else "available")
        core.notify(f"Ads {'ROKE gaye (pause)' if a.cmd == 'pause' else 'fir CHALU'}", "Listing")
        print("listing:", core.prop()["listing"]["status"])
    elif a.cmd in ("wa-on", "wa-off"):
        on = a.cmd == "wa-on"
        core.save_yaml_text_replace(core.CONFIG / "settings.yaml", r"(whatsapp_status:\s*\n\s*enabled:\s*)\w+.*",
                                    r"\g<1>" + ("true" if on else "false   # band; chalu: python run.py wa-on"))
        core.notify(f"WhatsApp auto-status {'CHALU' if on else 'BAND'}", "WhatsApp")
        print("whatsapp_status.enabled =", core.settings()["whatsapp_status"]["enabled"])
    elif a.cmd == "watchdog":
        from rentbot import ops
        print(ops.watchdog())
    elif a.cmd == "report":
        from rentbot import ops
        print(ops.report())
    elif a.cmd == "backup":
        from rentbot import ops
        print(ops.backup())
    elif a.cmd == "status":
        from rentbot import ops
        s = ops.summary(24 * 7); s.pop("lead_list", None); print(s); print("dashboard:", ops.write_dashboard())
    elif a.cmd == "github-setup":
        from rentbot import ops
        print(ops.github_setup())
    elif a.cmd == "push":
        from rentbot import ops
        print(ops.commit_push(a.message))
    elif a.cmd == "install-tasks":
        from rentbot import ops
        print(ops.install_tasks())
    elif a.cmd == "notify-test":
        print("sent via:", core.notify(a.text, "RentBot test") or "none (private/.env mein NTFY_TOPIC / TELEGRAM_* daalo)")
    elif a.cmd == "bot":
        from rentbot import telegram_bot
        telegram_bot.run_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
