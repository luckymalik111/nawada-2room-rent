# 🏠 2 Room Set for Rent — Nawada Metro Gate 2, Uttam Nagar (RentBot)

**Website:** https://luckymalik111.github.io/nawada-2room-rent/ · **Call/WhatsApp:** 7683033323 (Ganeshwar Malik)

| Floor | Rent | Extra |
|---|---|---|
| 2nd | ₹15,000/month | Refrigerator |
| 3rd | ₹14,000/month | Cooler |
| 4th | ₹13,000/month | — |

Semi-furnished (2 single beds, almirah, 2 ceiling fans, 9 LED lights, modular kitchen) · 2 car parking slots · Security: 1 month rent · No brokerage · Families & working professionals.

---

## Yeh repo kya hai
Ek **free, 24x7 rent advertisement system** — ek baar setup, phir khud chalta hai:

```
config/property.yaml  (rent, floors, phone — ek hi jagah)
        │
        ▼  python run.py build
 ┌──────────────┬───────────────┬──────────────┬─────────────────┐
 │ Status cards │ Videos + Hindi│ Pamphlet PDF │ Website (docs/) │
 │ + QR codes   │ voice (free)  │ + tear-off   │ GitHub Pages    │
 └──────┬───────┴──────┬────────┴──────┬───────┴────────┬────────┘
        ▼              ▼               ▼                ▼
 WhatsApp Status   Website video   Print & paste    Google / portals / QR
 09:30 + 19:30     + "Sunein"       (QR -> site)     (kit.html copy-paste)
        │
 Watchdog (30 min) · Report 21:00 · Backup 23:30 · Cloud monitor 11:00 · Phone alerts (ntfy / Telegram)
```

- **Kirayedar ke liye:** website par photos, video, metro se rasta, rent, FAQ, Hindi audio, visit booking (WhatsApp).
- **Owner ke liye:** phone alerts, daily report, Telegram control, ek command se rent/floor update.
- **Free AI agents** (Gemini CLI / Qwen Code / Ollama) ke liye guide: [AGENTS.md](AGENTS.md). Hinglish manual: [RUNBOOK.md](RUNBOOK.md).

Quick start: `python run.py doctor` → `python run.py build` → `python run.py wa-login --phone` → `python run.py install-tasks`.
