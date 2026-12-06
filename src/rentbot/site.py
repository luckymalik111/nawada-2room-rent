"""Static website builder -> docs/ (GitHub Pages, free hosting, Google par index hota hai).

docs/index.html  — kirayedar ke liye: rent, photos, video, metro se rasta, visit booking, FAQ
docs/kit.html    — owner ke liye: har portal ka copy-paste ad + downloads (noindex)
"""
from __future__ import annotations

import json
import shutil
import urllib.parse
import zipfile

from jinja2 import Environment, FileSystemLoader

from .core import (BUILD, CONTENT, DOCS, TEMPLATES, available_units, captions, curated, facts, fill,
                   get_logger, inr, load_env, load_yaml, now, prop, site_url, wa_link)
from .creatives import make_qr

log = get_logger("site")


def _jsonld(p: dict, f) -> str:
    units = available_units(p)
    data = {
        "@context": "https://schema.org",
        "@type": "Apartment",
        "name": "2 Room Set for Rent near Nawada Metro Gate 2, Uttam Nagar",
        "description": f"{f['floors_en']}. Semi-furnished. {f['parking_en']}. No brokerage.",
        "numberOfRooms": 2,
        "address": {"@type": "PostalAddress", "streetAddress": p["location"]["landmark_en"],
                    "addressLocality": p["location"]["locality_en"], "addressRegion": "Delhi",
                    "postalCode": p["location"]["pincode"], "addressCountry": "IN"},
        "image": [f"{f['website']}assets/img/{k}.jpg" for k in ("21", "24", "17", "06")],
        "url": f["website"],
        "telephone": "+91" + p["contact"]["phone"],
        "offers": [{"@type": "Offer", "name": u["label_en"], "price": u["rent"], "priceCurrency": "INR",
                    "availability": "https://schema.org/InStock",
                    "priceSpecification": {"@type": "UnitPriceSpecification", "price": u["rent"],
                                           "priceCurrency": "INR", "unitText": "MONTH"}} for u in units],
    }
    return json.dumps(data, ensure_ascii=False)


def build_site() -> dict:
    p = prop()
    f = facts(p)
    cur = curated()
    meta = cur["photos"]
    c = captions()
    env = load_env()
    DOCS.mkdir(parents=True, exist_ok=True)
    a = DOCS / "assets"
    (a / "img").mkdir(parents=True, exist_ok=True)

    have = {x.stem for x in (a / "img").glob("*.jpg")}
    gallery = [{"id": k, **meta[k]} for k in cur["gallery_order"] if k in have and k in meta]
    hero = [g for g in gallery if meta[g["id"]].get("star")][:8]
    route_ids = ["03c", "06", "04", "09"]
    route_caps = {"03c": ("नवादा मेट्रो स्टेशन — गेट नंबर 2", "Nawada Metro — Gate No. 2"),
                  "06": ("गेट नंबर 2 से बाहर आते ही — बिल्कुल पास", "Just outside Gate No. 2"),
                  "04": ("यही है बिल्डिंग — हर फ्लोर पर बालकनी", "The building"),
                  "09": ("बिल्डिंग का गेट", "Building entrance")}
    route = [{"id": k, "hi": route_caps[k][0], "en": route_caps[k][1]} for k in route_ids if k in have]

    vids = []
    vdir = a / "video"
    if vdir.exists():
        for mp4 in sorted(vdir.glob("*.mp4")):
            poster = mp4.with_suffix(".jpg").name
            vids.append({"file": mp4.name, "poster": poster})
    audio = "info_hi.mp3" if (a / "audio" / "info_hi.mp3").exists() else ""

    faq = []
    for q in load_yaml(CONTENT / "faq.yaml"):
        faq.append({k: (fill(v, f) if isinstance(v, str) else v) for k, v in q.items()})

    pin = p["location"].get("maps_pin_url") or ""
    map_q = urllib.parse.quote(p["location"]["map_query"])
    maps_link = pin or f"https://www.google.com/maps/search/?api=1&query={map_q}"
    make_qr(site_url("share"), "site")
    shutil.copy2(BUILD / "qr" / "site.png", a / "qr_site.png")
    share_text = urllib.parse.quote(fill("🏠 2 Room Set kiraye par — Nawada Metro Gate 2, Uttam Nagar. {floors_hinglish}. "
                                         "Photos/video: {website}?src=share  📞 {phone}", f))

    jenv = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=True)
    jenv.globals.update(inr=inr, fill=lambda s: fill(s, f))
    ctx = dict(p=p, f=f, c=c, units=available_units(p), gallery=gallery, hero_photos=hero or gallery[:6], route=route,
               videos=vids, audio=audio, faq=faq, maps_link=maps_link, map_q=map_q, wa=wa_link("website", p),
               jsonld=_jsonld(p, f), updated=now().strftime("%d %b %Y"), share_text=share_text,
               ntfy_topic=env.get("NTFY_TOPIC", ""),
               social=[fill(x, f) for lang in ("hinglish", "hi", "en") for x in c["social_posts"].get(lang, [])])
    from markupsafe import Markup
    ctx["jsonld"] = Markup(ctx["jsonld"])
    (DOCS / "index.html").write_text(jenv.get_template("site_index.html").render(**ctx), encoding="utf-8")
    (DOCS / "kit.html").write_text(jenv.get_template("site_kit.html").render(**ctx), encoding="utf-8")

    # SEO + hosting extras
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /kit.html\nSitemap: {f['website']}sitemap.xml\n", encoding="utf-8")
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f'<url><loc>{f["website"]}</loc><lastmod>{now():%Y-%m-%d}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url></urlset>\n',
        encoding="utf-8")
    (DOCS / "404.html").write_text(f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url={f["website"]}">'
                                   f'<a href="{f["website"]}">2 Room Set — Nawada Metro</a>', encoding="utf-8")
    # photos.zip (website size photos)
    z = a / "photos.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_STORED) as zf:
        for g in gallery:
            zf.write(a / "img" / f"{g['id']}.jpg", f"2room_nawada_{g['id']}.jpg")
    # status JSON (cloud jobs + monitoring)
    (DOCS / "status.json").write_text(json.dumps({
        "status": p["listing"]["status"], "updated": now().isoformat(timespec="seconds"),
        "units": [{"floor": u["floor"], "rent": u["rent"], "available": u.get("available", True)} for u in p["units"]],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("site built: %d photos, %d videos, audio=%s", len(gallery), len(vids), bool(audio))
    return {"photos": len(gallery), "videos": len(vids), "audio": bool(audio)}
