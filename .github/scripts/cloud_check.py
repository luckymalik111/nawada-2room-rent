"""Cloud check (GitHub Actions, sirf Python standard library).

PC band ho jaye / internet chala jaye / WhatsApp logout ho jaye — tab bhi yeh cloud se pakad leta hai:
  * website khulti hai aur usme phone number hai?
  * docs/heartbeat.json (PC raat 23:30 backup ke saath bhejta hai) 30 ghante se purana to nahi?
  * aakhri WhatsApp status 30 ghante se purana to nahi? (listing 'available' ho tab)
Problem -> exit 1 (GitHub email) + ntfy push (agar NTFY_TOPIC secret ho).
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def age_h(iso):
    if not iso:
        return None
    try:
        t = dt.datetime.fromisoformat(iso)
        if t.tzinfo is None:
            t = t.replace(tzinfo=IST)
        return (dt.datetime.now(IST) - t).total_seconds() / 3600
    except Exception:
        return None


prop = (ROOT / "config" / "property.yaml").read_text(encoding="utf-8")
site = re.search(r'website:\s*"?([^"\s#]+)', prop).group(1)
phone = re.search(r'\bphone:\s*"?(\d{10})', prop).group(1)
problems = []

try:
    req = urllib.request.Request(site, headers={"User-Agent": "rentbot-cloud-monitor"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    if phone not in html:
        problems.append("Website khul rahi hai par phone number nahi dikh raha")
except Exception as e:
    problems.append(f"Website DOWN ({site}): {e}")

status = "available"
try:
    status = json.loads((ROOT / "docs" / "status.json").read_text(encoding="utf-8")).get("status", "available")
except Exception:
    pass

hb_file = ROOT / "docs" / "heartbeat.json"
if hb_file.exists():
    hb = json.loads(hb_file.read_text(encoding="utf-8"))
    a = age_h(hb.get("ts"))
    if a is None or a > 30:
        problems.append(f"PC se {a or 0:.0f} ghante se backup/heartbeat nahi aaya — PC band, internet nahi, ya task ruk gaya. PC par: python run.py doctor")
    w = age_h(hb.get("wa_last_ok"))
    if status == "available" and (w is None or w > 30):
        problems.append("WhatsApp status 30+ ghante se nahi laga (logout?). PC par: python run.py doctor  /  python run.py wa-login --phone")
else:
    problems.append("docs/heartbeat.json nahi mila — PC ka pehla backup abhi tak nahi hua (python run.py backup)")

report = (f"Listing: {status}\nSite: {site}\n" + ("\n".join("❌ " + p for p in problems) if problems else "✅ Sab theek"))
print(report)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
        fh.write("### RentBot cloud monitor\n\n```\n" + report + "\n```\n")

topic = os.environ.get("NTFY_TOPIC", "").strip()
if problems and topic:
    try:
        msg = " | ".join(problems).encode("utf-8")
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg, method="POST",
                               headers={"Title": "RentBot CLOUD ALERT", "Priority": "high", "Tags": "warning"}), timeout=20).read()
    except Exception as e:
        print("ntfy failed:", e)

sys.exit(1 if problems else 0)
