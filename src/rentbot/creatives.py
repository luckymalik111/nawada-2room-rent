"""Creative factory — photo enhance, QR, status cards, posts, pamphlet, posters.

Rendering: HTML (Jinja2) -> Microsoft Edge headless (Playwright) -> PNG/JPG/PDF.
Edge Hindi (Devanagari) ko perfect render karta hai; Pillow (bina raqm) nahi kar pata.
Output: build/  (regenerable)  +  docs/assets/ (website ke liye chuni hui files)
"""
from __future__ import annotations

import shutil
from pathlib import Path

import qrcode
from jinja2 import Environment, FileSystemLoader
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from .core import (BUILD, DOCS, ORIG_PHOTOS, TEMPLATES, curated, facts, get_logger, inr,
                   available_units, prop, site_url)

log = get_logger("creatives")

PHOTOS = BUILD / "photos"      # enhanced full-size (1600px)
WEB = BUILD / "web"            # 1280px for website / posts
THUMB = BUILD / "thumb"        # 480px
STATUS = BUILD / "status"      # 1080x1920 WhatsApp status cards
POSTS = BUILD / "posts"        # square / landscape posts
PRINT = BUILD / "print"        # A4 PDFs + PNGs
QR = BUILD / "qr"
OVER = BUILD / "overlays"
HTML_TMP = BUILD / "_html"


def _mk(*dirs: Path) -> None:
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ photos
def photo_id(p: Path) -> str:
    return p.name.split("_")[0]


def enhance_photos(force: bool = False) -> dict[str, Path]:
    """Auto-level + halka brightness/colour/sharpness. Imaandaar edit — koi fake staging nahi."""
    _mk(PHOTOS, WEB, THUMB)
    out: dict[str, Path] = {}
    for src in sorted(ORIG_PHOTOS.glob("*.jp*g")):
        pid = photo_id(src)
        dst = PHOTOS / f"{pid}.jpg"
        out[pid] = dst
        if dst.exists() and not force and dst.stat().st_mtime > src.stat().st_mtime:
            continue
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        im = ImageOps.autocontrast(im, cutoff=0.6)
        im = ImageEnhance.Brightness(im).enhance(1.06)
        im = ImageEnhance.Color(im).enhance(1.12)
        im = ImageEnhance.Contrast(im).enhance(1.04)
        im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=3))
        im.thumbnail((1600, 1600), Image.LANCZOS)
        im.save(dst, quality=92, optimize=True, progressive=True)
        w = im.copy(); w.thumbnail((1280, 1280), Image.LANCZOS); w.save(WEB / f"{pid}.jpg", quality=82, optimize=True, progressive=True)
        t = im.copy(); t.thumbnail((480, 480), Image.LANCZOS); t.save(THUMB / f"{pid}.jpg", quality=78, optimize=True)
    # Gate No. 2 close-up (photo 03 ka right hissa: "2 Nawada" board + gate)
    g = PHOTOS / "03.jpg"
    if g.exists():
        im = Image.open(g)
        W, H = im.size
        box = (int(W * 0.50), int(H * 0.12), int(W * 1.00), int(H * 0.70))
        c = im.crop(box).resize((int((box[2] - box[0]) * 1.6), int((box[3] - box[1]) * 1.6)), Image.LANCZOS)
        c = c.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))
        c.save(PHOTOS / "03c.jpg", quality=92)
        w = c.copy(); w.thumbnail((1280, 1280)); w.save(WEB / "03c.jpg", quality=84)
        out["03c"] = PHOTOS / "03c.jpg"
    log.info("photos ready: %d", len(out))
    return out


def is_portrait(path: Path) -> bool:
    with Image.open(path) as im:
        return im.height > im.width


# ------------------------------------------------------------------ QR
def make_qr(url: str, name: str) -> Path:
    _mk(QR)
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=12, border=2)
    q.add_data(url)
    q.make(fit=True)
    out = QR / f"{name}.png"
    q.make_image(fill_color="black", back_color="white").save(out)
    return out


# ------------------------------------------------------------------ renderer
class Renderer:
    """Ek Edge headless browser, kai renders."""

    def __init__(self):
        from playwright.sync_api import sync_playwright
        _mk(HTML_TMP)
        self._pw = sync_playwright().start()
        try:
            self.browser = self._pw.chromium.launch(channel="msedge", headless=True)
        except Exception:
            self.browser = self._pw.chromium.launch(headless=True)  # fallback: bundled chromium
        self.env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=False)
        p = prop()
        self.env.globals.update(inr=inr, p=p, f=facts(p), units=available_units(p))
        self._pages: dict[int, object] = {}

    def page(self, scale: int = 1):
        if scale not in self._pages:
            ctx = self.browser.new_context(device_scale_factor=scale)
            self._pages[scale] = ctx.new_page()
        return self._pages[scale]

    def render(self, template: str, out: Path, W: int, H: int, transparent: bool = False,
               pdf: bool = False, scale: int = 1, **ctx) -> Path:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        html = self.env.get_template(template).render(W=W, H=H, **ctx)
        tmp = HTML_TMP / f"{out.parent.name}_{out.stem}.html"
        tmp.write_text(html, encoding="utf-8")
        pg = self.page(scale)
        pg.set_viewport_size({"width": W, "height": H})
        pg.goto(tmp.as_uri(), wait_until="load")
        pg.evaluate("document.fonts.ready.then(() => true)")
        pg.wait_for_timeout(120)
        if pdf:
            pg.pdf(path=str(out), width="210mm", height="297mm", print_background=True, prefer_css_page_size=True)
        elif out.suffix.lower() in (".jpg", ".jpeg"):
            pg.screenshot(path=str(out), type="jpeg", quality=92)
        else:
            pg.screenshot(path=str(out), omit_background=transparent)
        return out

    def close(self):
        try:
            self.browser.close()
        finally:
            self._pw.stop()


def uri(p: Path) -> str:
    return Path(p).resolve().as_uri()


# ------------------------------------------------------------------ build all
def build_creatives(only: set[str] | None = None) -> dict:
    """only: {"hero","floors","route","qr","photos","posts","print","overlays"} — None = sab."""
    want = (lambda g: only is None or g in only)
    p = prop()
    cur = curated()
    photos = enhance_photos()
    meta = cur["photos"]
    qr_status = make_qr(site_url("status"), "status")
    qr_print = make_qr(site_url("print"), "print")
    qr_post = make_qr(site_url("post"), "post")
    qr_video = make_qr(site_url("video"), "video")
    units = available_units(p)
    made: dict[str, list[str]] = {"status": [], "posts": [], "print": [], "overlays": []}

    r = Renderer()
    try:
        # ---- 1) HERO status cards (3 designs = 3 alag photos)
        for i, pid in enumerate(["21", "17", "24"] if want("hero") else [], 1):
            out = r.render("card_hero.html", STATUS / f"hero_{i}.jpg", 1080, 1920,
                           photo=uri(photos[pid]), photo_label=meta[pid]["hi"], qr=uri(qr_status))
            made["status"].append(out.name)
        # ---- 2) Floor-wise rent card
        if want("floors"):
            r.render("card_floors.html", STATUS / "floors.jpg", 1080, 1920)
            made["status"].append("floors.jpg")
        # ---- 3) Metro / route card
        steps = [
            {"photo": uri(photos["03c"]), "hi": "नवादा मेट्रो स्टेशन — गेट नंबर 2"},
            {"photo": uri(photos["06"]), "hi": "गेट नंबर 2 से बाहर आते ही — बिल्कुल पास"},
            {"photo": uri(photos["04"]), "hi": "यही है बिल्डिंग — हर फ्लोर पर बालकनी"},
        ]
        if want("route"):
            r.render("card_route.html", STATUS / "route.jpg", 1080, 1920, steps=steps, step_h=338, qr=uri(qr_status))
            made["status"].append("route.jpg")
        # ---- 4) QR card
        if want("qr"):
            r.render("card_qr.html", STATUS / "qr.jpg", 1080, 1920, qr=uri(qr_status))
            made["status"].append("qr.jpg")
        # ---- 5) Photo cards (har photo ke liye)
        for pid in (cur["gallery_order"] if want("photos") else []):
            if pid not in photos:
                continue
            pth = photos[pid]
            portrait = is_portrait(pth)
            ph_h = 1040 if portrait else 750
            ph_top = 480 if portrait else 600
            r.render("card_photo.html", STATUS / f"photo_{pid}.jpg", 1080, 1920, photo=uri(pth),
                     label_hi=meta[pid]["hi"], label_en=meta[pid]["en"], qr=uri(qr_status), ph_top=ph_top, ph_h=ph_h)
            made["status"].append(f"photo_{pid}.jpg")

        # ---- 6) Posts / banners
        if want("posts"):
          r.render("banner.html", POSTS / "og.jpg", 1200, 630, photo=uri(photos["21"]), split=38, pad=48, txt_w=560, fs=70)
          r.render("banner.html", POSTS / "youtube_thumb.jpg", 1280, 720, photo=uri(photos["17"]), split=40, pad=56, txt_w=620, fs=84)
          r.render("banner.html", POSTS / "square_1.jpg", 1080, 1080, photo=uri(photos["24"]), split=46, pad=60, txt_w=560, fs=92)
          r.render("banner.html", POSTS / "square_2.jpg", 1080, 1080, photo=uri(photos["21"]), split=46, pad=60, txt_w=560, fs=92)
          r.render("banner.html", POSTS / "square_3.jpg", 1080, 1080, photo=uri(photos["06"]), split=46, pad=60, txt_w=560, fs=92)
          made["posts"] += ["og.jpg", "youtube_thumb.jpg", "square_1.jpg", "square_2.jpg", "square_3.jpg"]

        # ---- 7) Print: pamphlet (rent ke saath + bina rent) + tear-off poster
        pam_photos = [{"src": uri(photos[k]), "hi": meta.get(k, {}).get("hi", "")} for k in ("03c", "24", "21", "17") if k in photos]
        pam_photos[0]["hi"] = "नवादा मेट्रो — गेट नंबर 2"
        for show, tag in (((True, "rent"), (False, "norent")) if want("print") else ()):
            r.render("pamphlet.html", PRINT / f"pamphlet_{tag}.pdf", 794, 1123, pdf=True, photos=pam_photos, qr=uri(qr_print), show_rent=show)
            r.render("pamphlet.html", PRINT / f"pamphlet_{tag}.png", 794, 1123, scale=3, photos=pam_photos, qr=uri(qr_print), show_rent=show)
            made["print"] += [f"pamphlet_{tag}.pdf", f"pamphlet_{tag}.png"]
        if want("print"):
            tear_photos = [{"src": uri(photos[k])} for k in ("03c", "24", "21") if k in photos]
            r.render("poster_tearoff.html", PRINT / "tearoff.pdf", 794, 1123, pdf=True, qr=uri(qr_print), show_rent=True, photos=tear_photos)
            r.render("poster_tearoff.html", PRINT / "tearoff.png", 794, 1123, scale=3, qr=uri(qr_print), show_rent=True, photos=tear_photos)
            made["print"] += ["tearoff.pdf", "tearoff.png"]

        # ---- 8) Video overlays (transparent)
        if want("overlays"):
          r.render("overlay.html", OVER / "top.png", 1080, 1920, transparent=True, part="top", qr=uri(qr_video))
          r.render("overlay.html", OVER / "bottom.png", 1080, 1920, transparent=True, part="bottom", qr=uri(qr_video))
          r.render("overlay.html", OVER / "both.png", 1080, 1920, transparent=True, part="both", qr=uri(qr_video))
          made["overlays"] += ["top.png", "bottom.png", "both.png"]
    finally:
        r.close()

    publish_assets()
    log.info("creatives built: %s", {k: len(v) for k, v in made.items()})
    return made


def publish_assets() -> None:
    """Website (docs/assets) mein zaroori images copy — cloud jobs bhi yahi URLs use karte hain."""
    a = DOCS / "assets"
    for sub in ("img", "thumb", "cards", "print"):
        (a / sub).mkdir(parents=True, exist_ok=True)
    for f in WEB.glob("*.jpg"):
        shutil.copy2(f, a / "img" / f.name)
    for f in THUMB.glob("*.jpg"):
        shutil.copy2(f, a / "thumb" / f.name)
    for f in list(STATUS.glob("hero_*.jpg")) + [STATUS / "floors.jpg", STATUS / "route.jpg", STATUS / "qr.jpg"] + list(POSTS.glob("*.jpg")):
        if f.exists():
            shutil.copy2(f, a / "cards" / f.name)
    for f in PRINT.glob("*.pdf"):
        shutil.copy2(f, a / "print" / f.name)
    for f in PRINT.glob("*.png"):  # print PNG bahut bada hota hai — website ke liye chhota JPG
        im = Image.open(f).convert("RGB")
        im.thumbnail((1400, 1980))
        im.save(a / "print" / (f.stem + ".jpg"), quality=85)
