"""Videos + audio (free: ffmpeg + edge-tts Hindi neural voice).

build/video/status_*.mp4  — WhatsApp status ke liye (9:16, <60s, <16MB)
docs/assets/video/*.mp4   — website ke liye chhote (720p)
build/audio/info_hi.mp3   — poori jaankari Hindi voice mein (papa ji forward karein; website 'Sunein' button)
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

from .core import BUILD, DOCS, ORIG_VIDEOS, captions, facts, fill, get_logger

log = get_logger("video")
VID = BUILD / "video"
AUD = BUILD / "audio"
OVER = BUILD / "overlays"
ST = BUILD / "status"
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]


def ff(args: list[str], timeout: int = 1800) -> None:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"] + args, capture_output=True, text=True,
                       timeout=timeout, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-500:]}")


def duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # no console window under pythonw
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def tts(text: str, out: Path, voice: str = "hi-IN-SwaraNeural", rate: str = "-4%") -> Path:
    """Microsoft Edge ki free neural Hindi awaaz. Fail ho to doosri awaaz try."""
    import edge_tts
    out.parent.mkdir(parents=True, exist_ok=True)
    last = None
    for v in (voice, "hi-IN-MadhurNeural"):
        try:
            async def go():
                await edge_tts.Communicate(text, v, rate=rate).save(str(out))
            asyncio.run(go())
            if out.exists() and out.stat().st_size > 2000:
                return out
        except Exception as e:
            last = e
    raise RuntimeError(f"TTS failed: {last}")


def vertical(src: Path, out: Path, start: float = 0, length: float | None = None, overlay: Path | None = None) -> Path:
    """16:9 video -> 9:16 (blur background + beech mein video + upar/neeche text overlay)."""
    overlay = overlay or (OVER / "both.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    fc = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:4,eq=brightness=-0.15[bg];"
          "[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2+10[v1];[v1][1:v]overlay=0:0,format=yuv420p[v]")
    args = ["-ss", str(start)] + (["-t", str(length)] if length else []) + ["-i", str(src), "-i", str(overlay),
            "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", "-r", "30"] + X264 + \
           ["-crf", "26", "-maxrate", "2200k", "-bufsize", "4400k", "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-shortest", str(out)]
    ff(args)
    return out


def slideshow(frames: list[Path], audio: Path, out: Path) -> Path:
    """Status cards ki slides + Hindi voice-over = reel."""
    d = min(duration(audio) + 0.8, 57.0)  # WhatsApp status: max 60s
    seg = max(2.5, d / max(1, len(frames)))
    tmp = VID / "_seg"
    tmp.mkdir(parents=True, exist_ok=True)
    lst = []
    for i, fr in enumerate(frames):
        s = tmp / f"s{i:02d}.mp4"
        ff(["-loop", "1", "-t", f"{seg:.2f}", "-i", str(fr), "-vf",
            f"scale=1080:1920,format=yuv420p,fade=t=in:st=0:d=0.3,fade=t=out:st={seg - 0.3:.2f}:d=0.3",
            "-r", "30", "-tune", "stillimage", "-crf", "24"] + X264 + [str(s)])
        lst.append(f"file '{s.as_posix()}'")
    (tmp / "list.txt").write_text("\n".join(lst), encoding="utf-8")
    silent = tmp / "slides.mp4"
    ff(["-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(silent)])
    ff(["-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
        "-shortest", str(out)])
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def web_copy(src: Path, name: str) -> None:
    """Website ke liye 720p chhota version + poster image."""
    vd = DOCS / "assets" / "video"
    vd.mkdir(parents=True, exist_ok=True)
    ff(["-i", str(src), "-vf", "scale=720:1280", "-r", "30"] + X264 + ["-crf", "30", "-c:a", "aac", "-b:a", "80k", str(vd / f"{name}.mp4")])
    ff(["-ss", "2.5", "-i", str(src), "-frames:v", "1", "-vf", "scale=540:960", "-q:v", "4", str(vd / f"{name}.jpg")])


def build_videos(force: bool = False) -> dict:
    VID.mkdir(parents=True, exist_ok=True)
    out: dict = {}
    f = facts()
    c = captions()
    # 1) Hindi audio: info voice note + reel voice-over
    info = tts(fill(c["voice"]["info"], f), AUD / "info_hi.mp3")
    reel_audio = tts(fill(c["voice"]["reel"], f), AUD / "reel_hi.mp3", rate="+4%")  # status limit 60s -> ~55s
    ad = DOCS / "assets" / "audio"
    ad.mkdir(parents=True, exist_ok=True)
    shutil.copy2(info, ad / "info_hi.mp3")
    out["audio"] = [info.name, reel_audio.name]
    # 2) vertical walkthroughs (status: <60s each)
    v1, v2 = ORIG_VIDEOS / "90_video1.mp4", ORIG_VIDEOS / "93_video2_full.mp4"
    jobs = []
    if v1.exists():
        jobs.append((v1, VID / "status_walk1.mp4", 0, 58))
    if v2.exists():
        d2 = duration(v2)
        half = d2 / 2
        jobs += [(v2, VID / "status_walk2a.mp4", 0, min(half, 58)), (v2, VID / "status_walk2b.mp4", half, min(d2 - half, 58))]
    for src, dst, st_, ln in jobs:
        if force or not dst.exists():
            vertical(src, dst, st_, ln)
            log.info("video %s %.1fs %.1fMB", dst.name, duration(dst), dst.stat().st_size / 1e6)
    out["walk"] = [j[1].name for j in jobs]
    # 3) voice reel from status cards
    order = ["route.jpg", "photo_04.jpg", "photo_21.jpg", "photo_23.jpg", "photo_14.jpg", "photo_24.jpg", "photo_25.jpg",
             "photo_19.jpg", "photo_17.jpg", "photo_11.jpg", "floors.jpg", "hero_1.jpg"]
    frames = [ST / x for x in order if (ST / x).exists()]
    reel = VID / "status_reel.mp4"
    if frames and (force or not reel.exists() or reel.stat().st_mtime < reel_audio.stat().st_mtime):
        slideshow(frames, reel_audio, reel)
        log.info("reel %.1fs %.1fMB", duration(reel), reel.stat().st_size / 1e6)
    out["reel"] = reel.name if reel.exists() else None
    # 4) website copies
    if reel.exists():
        web_copy(reel, "reel")
    if (VID / "status_walk1.mp4").exists():
        web_copy(VID / "status_walk1.mp4", "tour1")
    if v2.exists():
        full = VID / "walk2_full.mp4"
        if force or not full.exists():
            vertical(v2, full)
        web_copy(full, "tour2")
    log.info("videos built: %s", out)
    return out
