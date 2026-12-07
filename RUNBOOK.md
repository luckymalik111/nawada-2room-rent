# RUNBOOK — RentBot ko kaise chalayein (Hinglish, aasan bhasha)

**Ek line mein:** PC on + internet = sab apne aap chalta hai. Aapko sirf phone par alert dekhna hai.

## Roz apne aap kya hota hai
| Samay | Kya |
|---|---|
| 09:30 | Papa ji ke WhatsApp par **status** (photo/video + rent + number + website) |
| 19:30 | Doosra status (rent card / rasta / QR / video) |
| har 30 min | Watchdog: status chhoot gaya to turant lagata hai, website/disk/internet check |
| 21:00 | Aapke phone par **daily report** |
| 23:30 | **Backup**: D:\Backups, OneDrive, GitHub (2 repo) |
| 11:00 (cloud) | GitHub check — PC band/WhatsApp band ho to **email** |

## Aapko kya karna hai (bas itna)
- **Roz (2 min):** NoBroker / 99acres / MagicBricks / Housing app kholo → apni listing → **Refresh/Boost (free)** dabao. Report mein yaad dilaya jata hai.
- **Hafte mein ek baar:** Facebook Marketplace / OLX par listing renew; 2-3 local Facebook groups ("Uttam Nagar rent", "Dwarka flats") mein post (text + photos: website ke **Kit** page se copy).
- **Pamphlet:** `docs/assets/print/pamphlet_rent.pdf` print (A4) — metro gate, chai/kiryana dukaan, PG ke bahar. Tear-off (`tearoff.pdf`) neeche se kat ke number le jaate hain.
- **Kirayedar mila:** `python run.py rented 3` (ya Telegram bot par `/rented 3`). Sab floor gaye to ads khud band.

## Alert aaya to kya karein
| Alert | Matlab | Karo |
|---|---|---|
| **WhatsApp login chahiye / LOGOUT** | Papa ji ke phone se link toot gaya | PC par `python run.py wa-login --phone` → phone par 8-akshar code aayega → papa ji ke phone: WhatsApp → ⋮ → **Linked devices → Link a device → "Link with phone number instead"** → code daalo. (Ya `python run.py wa-login` → PC screen ka QR papa ji ke phone se scan.) |
| Status FAIL (3 baar) | WhatsApp ka design badla ya net | Free AI se theek karwao (neeche) — "wa-inspect chalao, selectors update karo" |
| Website DOWN | GitHub Pages issue | `python run.py push "fix"`; 10 min ruk ke dekho |
| Disk kam | D: bhar gaya | `D:\Backups\rent_pipeline` ke purane zip hatao |
| CLOUD ALERT / GitHub email "cloud-monitor failed" | PC band / internet nahi / raat ka backup nahi hua | PC on karo, internet check, `python run.py doctor` |
| 🔥 NAYI LEAD | Kisi ne number bheja | Turant call karo / papa ji ko batao |

## Rent / floor badalna
```
python run.py rent 3 14500        # 3rd floor ab ₹14,500
python run.py rented 2            # 2nd floor kiraye par gaya
python run.py available 2         # 2nd floor fir khaali
python run.py pause               # sab ads roko (jaise ghar mein kaam chal raha)
python run.py resume              # fir chalu
```
Har command ke baad cards + website + status sab apne aap update (5-8 min).

## Kirayedar aane par (zaroori kaam)
1. **ID** lo (Aadhaar + photo). **Delhi Police tenant verification** karo (delhipolice.gov.in → Tenant Registration, ya thane mein) — Delhi mein zaroori hai.
2. **Rent agreement** 11 mahine — e-stamp paper par; namuna: `docs/rent_agreement_template.md`. Dono sign + 2 gawah.
3. **Security** 1 mahine ka rent; rent **UPI/bank** mein lo (record rehta hai). Har mahine ki receipt.
4. `python run.py rented <floor>`.

## Free AI se theek karwana (paid AI ki zaroorat nahi)
PowerShell kholo:
```
cd D:\rent_pipeline
gemini          # (ya: qwen)  — dono free, pehle se installed
```
Phir likho: **"AGENTS.md padho, python run.py doctor chalao, jo ❌ hai use theek karo, har step batao."**
Bina internet: Ollama (qwen3:4b) local chalta hai — bot ke jawab ke liye.

## Phone alerts setup (ek baar)
1. Phone par **ntfy** app (Play Store, free) → **+** → topic: `private/.env` wala `NTFY_TOPIC` (Claude ne chat mein bataya hai) → Subscribe.
2. PC par test: `python run.py notify-test "hello"` → phone par aana chahiye.
3. (Optional) Cloud alert bhi ntfy par: GitHub → repo **nawada-2room-rent → Settings → Secrets and variables → Actions → New secret** → Name `NTFY_TOPIC`, value wahi topic.
4. (Optional) **Telegram bot** (phone se poora control): Telegram mein @BotFather → `/newbot` → token → `private/.env` mein `TELEGRAM_BOT_TOKEN=...` → `python run.py install-tasks` → apne bot ko `/owner` bhejo → `/help`.

## Backup kahan hai
- `D:\Backups\rent_pipeline\` (14 din) • OneDrive `Backups\rent_pipeline` (5, bina secrets)
- GitHub public: `luckymalik111/nawada-2room-rent` (code + website) • private: `luckymalik111/rent-pipeline-backup` (state, leads, config)

## Health check
`python run.py doctor` — ✅/⚠️/❌ + har problem ka ilaaj. Dashboard: `private\dashboard.html` (browser mein kholo).
