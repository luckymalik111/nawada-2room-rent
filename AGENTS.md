# AGENTS.md — kisi bhi AI agent ke liye guide (Gemini CLI, Qwen Code, Ollama, Claude, Codex…)

> Is system ko Claude ne 06-Dec-2026 ko banaya. Iske baad yeh **free AI agents** se chalega/theek hoga.
> Pehle yeh poori file padho. Phir `python run.py doctor` chalao — woh batata hai kya theek hai, kya nahi.

## 1. Yeh system kya karta hai
Ek family ki property — **3 × "2 Room Set" (2nd, 3rd, 4th floor), Nawada Metro Station Gate No. 2 ke paas,
Uttam Nagar, New Delhi-110059** — ko kiraye par dene ke liye 24x7 advertisement + enquiry system.
Malik **Ganeshwar Malik (papa ji)** padhe-likhe nahi hain; isliye sab kuch self-explanatory hai
(website, Hindi awaaz, video, rasta). Beta (owner ka son) ke paas time nahi — system khud chalta hai, alert bhejta hai.
Maksad: mummy-papa ke budhape ka kharcha (rent income). **Sab FREE tools — koi paid service mat jodna.**

| Kaam | Kaise | Kab |
|---|---|---|
| WhatsApp **Status** (papa ji ka account) | Playwright + Edge + WhatsApp Web (`src/rentbot/whatsapp.py`) | roz 09:30 + 19:30 |
| Website (photos, video, rasta, rent, visit form, FAQ, Hindi audio) + `llms.txt` (AI assistants/agents ke liye saaf text: rent, kaun sa floor khaali, contact) | GitHub Pages `docs/` | hamesha live |
| Owner kit (har portal ka copy-paste ad, downloads) | `docs/kit.html` | — |
| Cards, pamphlet (print PDF), QR, videos, Hindi voice | Edge headless render + ffmpeg + edge-tts | `python run.py build` |
| Watchdog (missed status → turant post, bot restart, disk/site check) | `ops.watchdog()` | har 30 min |
| Report (phone par) | `ops.report()` | roz 21:00 |
| Backup (D:, OneDrive, GitHub public + private repo) | `ops.backup()` | roz 23:30 |
| Cloud monitor (PC band ho to bhi alert) | `.github/workflows/cloud.yml` | roz 11:00 IST |
| Telegram bot (owner control + tenant auto-reply) — optional | `src/rentbot/telegram_bot.py` | 24x7 |

## 2. Folder map
```
run.py                         CLI — saare commands (neeche)
config/property.yaml           ⭐ SINGLE SOURCE OF TRUTH: rent, floors, phone, address, links. Facts SIRF yahan badlo.
config/settings.yaml           timings, paths, AI order, watchdog limits
config/whatsapp_selectors.yaml WhatsApp Web ke buttons (WhatsApp design badle to sirf yeh file update karo)
content/captions.yaml          status captions, social posts, portal text, YouTube text, Hindi voice scripts
content/faq.yaml               FAQ (website + bot). Placeholders {phone} {floors_hi} ... core.facts() se bharte hain
media/originals/               ASLI photos/videos — KABHI delete/overwrite mat karna
media/curated.yaml             photo labels (Hindi/English), order, star photos
templates/                     HTML templates: cards, pamphlet, website (site_index.html), kit (site_kit.html)
src/rentbot/core.py            paths, config, facts() (sab placeholders), state/events, notify()/notify_file()
src/rentbot/creatives.py       photo enhance, QR, status cards, posts, pamphlet PDF (Edge headless render)
src/rentbot/video.py           9:16 status videos, voice reel, website videos (ffmpeg + edge-tts)
src/rentbot/site.py            website builder -> docs/ (index, kit, llms.txt, robots, sitemap, status.json)
src/rentbot/whatsapp.py        WhatsApp Web status poster (lock, retries, verify, logout alert, phone-code login)
src/rentbot/ops.py             GitHub, backup, watchdog, report, dashboard, scheduler
src/rentbot/doctor.py          health check
src/rentbot/telegram_bot.py    Telegram bot;  src/rentbot/ai.py  free AI chain (Ollama -> Gemini -> None)
scripts/install_tasks.ps1      Windows Task Scheduler (6 tasks: RentBot-*)
docs/                          WEBSITE (generated) — haath se edit mat karo; templates badlo aur build chalao
build/                         generated cards/videos (gitignored; build se dobara bante hain)
private/                       .env (secrets), logs/, state/, leads — gitignored, KABHI push nahi
.github/                       cloud monitor workflow + script
```

## 3. Commands (PowerShell / terminal, folder `D:\rent_pipeline`)
```
python run.py doctor                    # health check — HAMESHA pehle yeh
python run.py status                    # 7 din ka summary + private/dashboard.html
python run.py build [--no-video]        # sab cards + pamphlet + website dobara (video ~40 min)
python run.py video                     # sirf videos + Hindi audio + website
python run.py wa-check                  # WhatsApp Web logged in hai?
python run.py wa-login --phone          # link via 8-akshar code (papa ji ke phone par daalna) | bina --phone = QR
python run.py wa-post --slot morning --dry-run   # status editor tak jaakar screenshot, POST NAHI karta
python run.py wa-post --slot evening [--force]
python run.py wa-inspect                # WhatsApp ke buttons ki list -> private/logs/wa_inspect.json
python run.py rent 3 14500              # floor 3 ka rent badlo -> sab cards/website rebuild + push + alert
python run.py rented 3   | rented all   # floor kiraye par gaya -> ads se hata do (sab rent = status band)
python run.py available 3               # floor fir khaali
python run.py pause | resume            # saare ads rok / chalu
python run.py watchdog | report | backup
python run.py push "message"            # website/code GitHub par
python run.py install-tasks             # Task Scheduler tasks (dobara chalana safe)
python run.py notify-test "hello"       # phone alert test
python run.py bot                       # Telegram bot (token chahiye)
```

## 4. PAKKE NIYAM (rules) — inhe kabhi mat todna
1. **Sach hi likho.** Koi amenity / rent / doori / niyam apne man se mat banao. Sirf `config/property.yaml` + jo malik ne confirm kiya.
   Abhi UNCONFIRMED (publish mat karna jab tak owner na bole): bijli ka rate/meter, metro se exact paidal minute, ghar ka exact address/gali.
2. **WhatsApp sirf STATUS.** Kisi ko message, bulk/broadcast, group add, contacts scrape — KABHI nahi. Din mein max 2 slot, har slot ≤4 items.
   WhatsApp automation officially allowed nahi — volume kam = account safe.
3. **Secrets kabhi GitHub par nahi.** `private/` aur `.env` gitignored hain. Token/keys kabhi print/log/commit mat karo. Push sirf `python run.py push`.
4. **Website URL mat badlo** (`https://luckymalik111.github.io/nawada-2room-rent/`) — printed pamphlet ke QR isi par jaate hain. Repo ka naam mat badlo.
   Purana Google Drive QR folder (`links.gallery_drive`) bhi delete mat karna — purane print usi par jaate hain.
5. **Hindi text Pillow se mat likho** (Devanagari toot jati hai). Saare cards HTML template + Edge render (`creatives.Renderer`) se bante hain.
6. **Badlav ke baad:** build → `build/status/*.jpg` dekho → `python run.py doctor` → push. WhatsApp code badla? Pehle `--dry-run`.
7. **Free hi rakho.** GitHub (public repo + Pages + Actions), ntfy.sh, Telegram bot, Ollama local, Gemini free key, edge-tts — bas.
8. Commit message ke end mein yeh line rakho (ops.commit_push khud jodta hai): `Co-Authored-By: ...`
9. Kirayedar ki personal info (naam/number) sirf `private/` mein. Public website/repo par kabhi nahi.

## 5. Kuch kharab ho to (troubleshooting)
| Lakshan (symptom) | Kya karo |
|---|---|
| Alert "WhatsApp LOGOUT" | Papa ji ka phone chahiye. `python run.py wa-login --phone` → code phone alert mein aayega → papa ji ke WhatsApp: ⋮ > Linked devices > Link a device > "Link with phone number instead" > code. Ya QR: `python run.py wa-login`. |
| Status fail "button nahi mila" | WhatsApp ne design badla. `python run.py wa-inspect` → `private/logs/wa_inspect.json` + screenshots dekho → `config/whatsapp_selectors.yaml` mein naya selector **list ke shuru** mein jodo → `wa-post --dry-run` se test. |
| Website purani/down | `python run.py push "fix"`; GitHub repo Settings > Pages = main /docs. Cloud monitor email bhi bhejta hai. |
| Rent badla / floor rent ho gaya | `python run.py rent 3 14500` / `python run.py rented 3` (sab apne aap: cards, website, status, push, alert). |
| PC naya / format hua | Python 3.12+, Git, ffmpeg, Edge install → `git clone https://github.com/luckymalik111/nawada-2room-rent D:\rent_pipeline` → `pip install --user pyyaml jinja2 markupsafe pillow qrcode playwright edge-tts` → private repo `rent-pipeline-backup` se state/config copy → `private/.env` dobara banao → `python run.py build` → `wa-login` → `install-tasks` → `doctor`. |
| Task nahi chal rahe | `python run.py install-tasks` ; PC user login hona chahiye (Interactive tasks). |
| Bijli/net gaya tha | Kuch mat karo — watchdog wapas aate hi missed status post kar deta hai. |

## 6. Kaam ka tareeka (agent workflow)
1. `python run.py doctor` padho. 2. Chhota, ek-ek badlav. 3. Build + dekho (images `build/status/`, website `docs/index.html`).
4. `doctor` fir se. 5. `python run.py push "kya badla"`. 6. Owner ko seedhi Hinglish mein batao kya kiya.
Owner se poochhe bina: koi naya public platform/account, koi paid cheez, koi naya fact publish — **mat karo**.
