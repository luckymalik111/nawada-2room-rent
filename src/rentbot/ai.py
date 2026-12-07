"""Free AI chain for answering tenant questions (bot): local Ollama -> Gemini free API -> None.

Hamesha sirf property facts se jawab — kuch bhi naya (jhootha) nahi banata.
Jawab mein koi aisa ₹ amount aaye jo facts mein nahi hai to reject.
"""
from __future__ import annotations

import json
import re
import urllib.request

from .core import facts, get_logger, load_env, settings

log = get_logger("ai")


def _facts_text() -> str:
    f = facts()
    return (f"Property: 2 Room Set for rent. Location: {f['landmark_en']}, {f['locality_en']}, New Delhi {f['pincode']}.\n"
            f"Rent: {f['floors_en']}. {f['parking_en']}. Deposit: {f['deposit_en']}.\n"
            f"Included: {f['included_en']}. Balcony with green view. Separate bathroom & toilet.\n"
            f"Tenants: {f['tenants_en']}. No brokerage. Available immediately.\n"
            f"Visit: {f['visit_en']}. Phone/WhatsApp: {f['phone']} ({f['owner_en']}). Website (photos, video, route): {f['website']}")


PROMPT = ("You answer questions about ONE rental listing for a tenant, in short simple Hinglish (2-4 lines). "
          "Use ONLY the FACTS. If the answer is not in the facts, say: 'Iske liye call karein: {phone}'. "
          "Never invent prices, rules, distances or amenities.\nFACTS:\n{facts}\n\nTenant question: {q}\nAnswer:")


def _valid(ans: str) -> bool:
    if not ans or len(ans) > 700:
        return False
    allowed = set(re.findall(r"₹\s?[\d,]+", _facts_text()))
    allowed = {a.replace(" ", "") for a in allowed}
    for amt in re.findall(r"₹\s?[\d,]+", ans):
        if amt.replace(" ", "") not in allowed:
            return False
    return True


def _ollama(prompt: str, model: str) -> str:
    body = json.dumps({"model": model, "prompt": prompt + " /no_think", "stream": False,
                       "options": {"temperature": 0.2, "num_predict": 220}}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        txt = json.loads(r.read().decode()).get("response", "")
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()


def _gemini(prompt: str, model: str, key: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 250}}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read().decode())
    return d["candidates"][0]["content"]["parts"][0]["text"].strip()


def answer(question: str) -> str | None:
    cfg = settings().get("ai", {})
    env = load_env()
    prompt = PROMPT.format(phone=facts()["phone"], facts=_facts_text(), q=question[:500])
    for backend in cfg.get("order", ["ollama", "gemini"]):
        try:
            if backend == "ollama":
                ans = _ollama(prompt, cfg.get("ollama_model", "qwen3:4b"))
            elif backend == "gemini" and env.get("GEMINI_API_KEY"):
                ans = _gemini(prompt, cfg.get("gemini_model", "gemini-2.0-flash"), env["GEMINI_API_KEY"])
            else:
                continue
            if _valid(ans):
                return ans
            log.info("%s answer rejected by validator", backend)
        except Exception as e:
            log.info("%s unavailable: %s", backend, str(e)[:120])
    return None
