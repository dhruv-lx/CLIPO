"""
High-performance video processing, framing, cropping, and rendering.
Uses FFmpeg filter chains (single-pass, fast, reliable) instead of per-frame
MoviePy loops — so clips render quickly with color grading, captions, zoom,
and loudness normalization all baked in.

Full video is shown (no cropping → nothing cut off). Blue background padding
for aspect ratio mismatch. Captions burned via MoviePy TextClip post-process.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from .audio import sanitize_filename, ts_to_sec
from .silence import detect_silences, remove_silence_from_clip


# ═══════════════════════════════════════════════════════════════════════════
# FFmpeg-based fast renderer
# ═══════════════════════════════════════════════════════════════════════════


def download_source_video(
    url: str,
    output_dir: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Path:
    """Download MP4 from YouTube or online source with retries, cookies, and client fallbacks."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"__dl_{sanitize_filename(url)}_{os.getpid()}"
    out_path = output_dir / f"{stem}.mp4"

    # Check if project root has cookies.txt for YouTube 403 bypass
    cookies_file = Path(__file__).resolve().parent.parent / "cookies.txt"
    cookie_args = ["--cookies", str(cookies_file)] if cookies_file.exists() else []

    base_args = [
        sys.executable, "-m", "yt_dlp",
        "--no-playlist", "--geo-bypass", "--no-part",
        "--retries", "5", "--fragment-retries", "5",
        "--merge-output-format", "mp4",
        "-o", str(out_path),
    ]

    strategies = [
        ("default mp4", ["-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best", *cookie_args]),
        ("android client", ["-f", "best[height<=1080][ext=mp4]/best[ext=mp4]/best", "--extractor-args", "youtube:player_client=android", *cookie_args]),
        ("ios client 720p", ["-f", "bestvideo[height<=720]+bestaudio/best[height<=720]/best", "--extractor-args", "youtube:player_client=ios", *cookie_args]),
        ("no-cookie fallback", ["-f", "best[height<=720]/best"]),
    ]

    last_err = ""
    for attempt, (label, extra) in enumerate(strategies, 1):
        # Clean stale partial downloads so yt-dlp doesn't hit 403 on byte-range resume
        for old in output_dir.glob(f"{stem}*"):
            try:
                old.unlink()
            except Exception:
                pass
        if progress_callback:
            progress_callback(f"Downloading source video (attempt {attempt}/{len(strategies)}: {label})…")
        res = subprocess.run([*base_args, *extra, url], capture_output=True, text=True, timeout=600)
        if res.returncode == 0:
            if out_path.exists() and out_path.stat().st_size > 10_000:
                return out_path
            matches = [m for m in output_dir.glob(f"{stem}.*") if m.stat().st_size > 10_000]
            if matches:
                return matches[0]
        last_err = (res.stderr or res.stdout or "").strip()[-400:]

    raise RuntimeError(
        f"YouTube video download failed after {len(strategies)} attempts. "
        f"Last error: {last_err or 'unknown yt-dlp error'}"
    )


def _probe_dimensions(path: str) -> tuple[int, int]:
    """Return (width, height) of the first video stream via ffprobe."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
        capture_output=True, text=True,
    )
    if probe.returncode == 0 and probe.stdout.strip():
        parts = probe.stdout.strip().split(",")
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    return 1920, 1080


def _even(n: int) -> int:
    """Ensure integer is strictly even for H.264 encoders."""
    n = int(round(n))
    return n if n % 2 == 0 else n - 1


def _eff_motion_zoom(motion_effect: str, zoom_level: float, clip_category: str) -> tuple[str, float]:
    """Derive effective motion and zoom from AI clip category."""
    if motion_effect != "none":
        return motion_effect, zoom_level
    cl = str(clip_category).lower()
    if any(k in cl for k in ("contrarian", "controversial", "hot take")):
        return "zoom", 1.3
    if any(k in cl for k in ("emotional", "story", "inspiring")):
        return "slow_zoom", 1.12
    if any(k in cl for k in ("fact", "statistic", "mind-blowing")):
        return "none", 1.0
    return "zoom", 1.2


def _eff_color(color_grade: str, clip_category: str) -> str:
    """Derive effective color grade from AI clip category."""
    if color_grade != "none":
        return color_grade
    cl = str(clip_category).lower()
    if any(k in cl for k in ("contrarian", "controversial", "hot take")):
        return "cinematic"
    if any(k in cl for k in ("emotional", "story", "inspiring")):
        return "warm"
    if any(k in cl for k in ("tutorial", "life hack", "actionable")):
        return "clean"
    if any(k in cl for k in ("fact", "statistic", "mind-blowing")):
        return "vibrant"
    return "cinematic"


def _detect_face_layout(video_path: str, start_s: float, duration: float) -> tuple[str, float, float]:
    """Fast 3-frame OpenCV Haar-cascade check.

    Returns (mode, primary_or_left_bias, right_bias):
      - ("solo", center_bias, 0.5) for 0 or 1 face
      - ("split", left_bias, right_bias) when 2 distinct speakers appear left/right
    """
    try:
        import cv2
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if not cascade_path.exists():
            return ("solo", 0.5, 0.5)
        detector = cv2.CascadeClassifier(str(cascade_path))
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return ("solo", 0.5, 0.5)
        centers = []
        dual_votes = []
        sample_times = [
            start_s + min(0.5, duration * 0.15),
            start_s + duration * 0.5,
            start_s + max(0.5, duration * 0.8),
        ]
        for t in sample_times:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            if w <= 0 or h <= 0:
                continue
            small_w = 320
            small_h = max(1, int(h * (small_w / w)))
            gray = cv2.cvtColor(cv2.resize(frame, (small_w, small_h)), cv2.COLOR_BGR2GRAY)
            faces = detector.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=4, minSize=(24, 24))
            if len(faces) > 0:
                sorted_faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
                x0, _, fw0, _ = sorted_faces[0]
                c0 = (x0 + fw0 / 2.0) / float(small_w)
                centers.append(c0)
                if len(sorted_faces) >= 2:
                    x1, _, fw1, _ = sorted_faces[1]
                    c1 = (x1 + fw1 / 2.0) / float(small_w)
                    # Distinct left/right speakers separated by at least 28% frame width
                    if abs(c0 - c1) >= 0.28 and (fw1 * sorted_faces[1][3]) >= 0.25 * (fw0 * sorted_faces[0][3]):
                        dual_votes.append((min(c0, c1), max(c0, c1)))
        cap.release()
        if len(dual_votes) >= 2:
            l_avg = sum(p[0] for p in dual_votes) / len(dual_votes)
            r_avg = sum(p[1] for p in dual_votes) / len(dual_votes)
            return ("split", max(0.15, min(0.45, l_avg)), max(0.55, min(0.85, r_avg)))
        if not centers:
            return ("solo", 0.5, 0.5)
        centers.sort()
        return ("solo", max(0.2, min(0.8, centers[len(centers) // 2])), 0.5)
    except Exception:
        return ("solo", 0.5, 0.5)


def _detect_face_center_bias(video_path: str, start_s: float, duration: float) -> float:
    """Compatibility helper returning speaker horizontal center bias."""
    _, bias, _ = _detect_face_layout(video_path, start_s, duration)
    return bias


def _clean_bad_takes(text: str) -> str:
    """Bad-take killer: remove filler words and consecutive duplicate words."""
    import re
    if not text:
        return ""
    fillers = {"uh", "um", "umm", "erm", "uhh", "ahh", "hmm"}
    words = text.split()
    cleaned = []
    for w in words:
        bare = re.sub(r"[^a-zA-Z0-9']", "", w).lower()
        if bare in fillers:
            continue
        if cleaned and re.sub(r"[^a-zA-Z0-9']", "", cleaned[-1]).lower() == bare and bare:
            continue
        cleaned.append(w)
    return " ".join(cleaned)


def _detect_keep_ranges(
    video_path: str,
    start_s: float,
    duration: float,
    min_silence: float = 0.65,
    noise_db: int = -32,
    keep_tail_sec: float = 2.5,
) -> list[tuple[float, float]]:
    """Use FFmpeg silencedetect to find dead pauses and return keep ranges (relative to 0..duration)."""
    import re
    try:
        # Analyze only up to (duration - keep_tail_sec) so outro buffer is never trimmed
        analyze_dur = max(0.0, duration - keep_tail_sec)
        if analyze_dur < 3.0:
            return []
        res = subprocess.run(
            [
                "ffmpeg", "-ss", f"{start_s:.3f}", "-t", f"{analyze_dur:.3f}",
                "-i", video_path,
                "-af", f"silencedetect=n={noise_db}dB:d={max(0.45, float(min_silence)):.2f}",
                "-f", "null", "-",
            ],
            capture_output=True, text=True, timeout=30,
        )
        log = res.stderr or ""
        starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", log)]
        ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", log)]
        if not starts:
            return []

        silences = []
        for idx, s in enumerate(starts):
            e = ends[idx] if idx < len(ends) else analyze_dur
            # Leave 0.12s breathing margin on each side
            s_pad = s + 0.12
            e_pad = e - 0.12
            if e_pad - s_pad >= 0.45:
                silences.append((s_pad, e_pad))

        if not silences:
            return []

        # Keep at most 6 longest cuts so filter_complex stays fast and compact
        silences.sort(key=lambda p: p[1] - p[0], reverse=True)
        silences = sorted(silences[:6], key=lambda p: p[0])

        total_saved = sum(e - s for s, e in silences)
        if total_saved < 0.5:
            return []

        keep = []
        cursor = 0.0
        for s, e in silences:
            if s > cursor + 0.15:
                keep.append((cursor, s))
            cursor = e
        if cursor < duration - 0.15:
            keep.append((cursor, duration))
        return keep if len(keep) >= 2 else []
    except Exception:
        return []


def cut_clip(
    source_file_or_url: str,
    start: str | float,
    end: str | float,
    output_path: str | Path,
    aspect_ratio: str = "9:16",
    remove_silence: bool = False,
    silence_min_len: float = 0.8,
    silence_thresh: float = 0.02,
    add_progress_bar: bool = False,
    bar_color: tuple[int, int, int] = (255, 59, 48),
    fade_duration: float = 0.4,
    center_bias: float = 0.5,
    progress_callback: Optional[Callable[[str], None]] = None,
    # Editing options from UI
    caption_style: Optional[str] = None,
    burn_captions: bool = False,
    motion_effect: str = "none",
    zoom_level: float = 1.2,
    color_grade: str = "none",
    skin_tone_protect: bool = False,
    film_grain: bool = False,
    audio_enhance: bool = False,
    loudness_norm: bool = True,
    speed_ramp: str = "none",
    codec: str = "H.264",
    stabilize: bool = False,
    # Professional editing features
    branding_path: Optional[str] = None,
    branding_opacity: float = 0.8,
    branding_position: str = "bottom_right",
    sticker_path: Optional[str] = None,
    sticker_x: float = 0.5,
    sticker_y: float = 0.5,
    sticker_scale: float = 0.2,
    sticker_opacity: float = 1.0,
    callout_type: Optional[str] = None,
    callout_x: float = 0.5,
    callout_y: float = 0.5,
    callout_text: str = "",
    end_screen: bool = False,
    end_screen_text: str = "Subscribe!",
    end_screen_duration: float = 5.0,
    vignette: float = 0.0,
    lens_distortion: float = 0.0,
    hsl_hue: float = 0.0,
    hsl_sat: float = 0.0,
    color_lift: float = 0.0,
    color_gain: float = 1.0,
    # Per-clip AI metadata from find_viral_clips
    clip_category: str = "Insight",
    clip_retention_hooks: Optional[list[dict]] = None,
    clip_text: str = "",
    clip_hook: str = "",
    **kwargs,
) -> Path:
    """
    Cut one clip using FFmpeg filters (fast, single-pass, no per-frame loops).

    Shows full video in target aspect ratio with blue background padding
    (no cropping → nothing cut off). Color grading, speed ramp, callouts,
    end screen applied via FFmpeg. Captions burned in via MoviePy TextClip
    overlay as post-process (drawtext crashes on Windows FFmpeg).
    """
    out_file = Path(output_path).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    start_s = ts_to_sec(str(start)) if isinstance(start, str) else float(start)
    end_s = ts_to_sec(str(end)) if isinstance(end, str) else float(end)
    duration = end_s - start_s
    if duration <= 0:
        raise ValueError(f"Invalid duration: start={start} ({start_s}s), end={end} ({end_s}s)")

    source_path = Path(source_file_or_url)
    is_url = not source_path.exists()
    temp_download = None

    try:
        if is_url:
            temp_download = download_source_video(source_file_or_url, out_file.parent, progress_callback)
            input_video_path = str(temp_download)
        else:
            input_video_path = str(source_path)

        if progress_callback:
            progress_callback(f"Extracting {start_s:.1f}s → {end_s:.1f}s…")

        # ── Target resolution ──
        target_w, target_h = 1080, 1920
        if aspect_ratio == "1:1":
            target_w, target_h = 1080, 1080
        elif aspect_ratio == "16:9":
            target_w, target_h = 1920, 1080
        elif aspect_ratio == "4:5":
            target_w, target_h = 1080, 1350
        target_w, target_h = _even(target_w), _even(target_h)

        # ── Apply Studio Preset overrides (if selected in sidebar) ──
        preset_name = str(kwargs.get("preset", "Custom") or "Custom").lower()
        if "crazy" in preset_name:
            if color_grade == "none":
                color_grade = "cinematic"
            if motion_effect == "none":
                motion_effect = "zoom"
                zoom_level = max(zoom_level, 1.15)
            caption_style = caption_style or "kinetic"
            add_progress_bar = True
            burn_captions = True
        elif "clean vlog" in preset_name:
            if color_grade == "none":
                color_grade = "warm"
            caption_style = caption_style or "minimal"
        elif "shorts" in preset_name or "reels" in preset_name:
            if color_grade == "none":
                color_grade = "vibrant"
            caption_style = caption_style or "kinetic"
            add_progress_bar = True
            burn_captions = True

        # ── Read Studio AI Toggle kwargs ──
        face_tracking = bool(kwargs.get("face_tracking", True))
        depth_masking = bool(kwargs.get("depth_masking", False))
        bad_take_killer = bool(kwargs.get("bad_take_killer", True))
        hook_sfx = bool(kwargs.get("hook_sfx", True))
        smooth_zoom = bool(kwargs.get("smooth_zoom", False))
        auto_bgm = bool(kwargs.get("auto_bgm", True))
        auto_keyword_pop = bool(kwargs.get("auto_emoji", True))
        split_screen = bool(kwargs.get("split_screen", True))

        # ── AI-driven motion / color ──
        eff_motion, eff_zoom = _eff_motion_zoom(motion_effect, zoom_level, clip_category)
        eff_color = _eff_color(color_grade, clip_category)

        # ── Fast 3-frame OpenCV Face-Tracking & Multi-Speaker Split-Screen Check (<0.2s) ──
        layout_mode = "solo"
        eff_center_bias = float(center_bias)
        right_speaker_bias = 0.72
        if face_tracking or split_screen:
            det_mode, det_left, det_right = _detect_face_layout(input_video_path, start_s, duration)
            if face_tracking:
                eff_center_bias = det_left
            if split_screen and det_mode == "split" and target_h > target_w:
                layout_mode = "split"
                eff_center_bias = det_left
                right_speaker_bias = det_right

        # ── Fast silencedetect for Smart Jump-Cut (0.12s, preserves final 2.5s outro) ──
        keep_ranges: list[tuple[float, float]] = []
        if remove_silence and duration > 5.5:
            keep_ranges = _detect_keep_ranges(
                input_video_path, start_s, duration,
                min_silence=max(0.55, float(silence_min_len or 0.65)),
                keep_tail_sec=2.5,
            )

        # ── Build real single-pass FFmpeg filter_complex ──
        # Fast 1/4-res blurred video background (no black bars, 16x faster than full-res boxblur)
        import tempfile as _tempfile
        import textwrap as _textwrap

        bw = max(64, _even(target_w // 4))
        bh = max(64, _even(target_h // 4))

        def _ff_escape_path(p: str) -> str:
            return p.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

        def _font_opt() -> str:
            for candidate in (
                "C:/Windows/Fonts/arialbd.ttf",
                "C:/Windows/Fonts/segoeuib.ttf",
                "C:/Windows/Fonts/arial.ttf",
            ):
                if Path(candidate).exists():
                    return f":fontfile='{_ff_escape_path(candidate)}'"
            return ""

        font_opt = _font_opt()

        # Color grading applied to foreground (+ Skin Tone Protect saturation clamp)
        fg_filters = [f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic"]
        if stabilize:
            fg_filters.append("deshake=rx=8:ry=8:edge=mirror")

        if eff_color == "cinematic":
            sat = "1.05" if skin_tone_protect else "1.10"
            rs = "0.025" if skin_tone_protect else "0.04"
            fg_filters.append(f"eq=contrast=1.12:saturation={sat}")
            fg_filters.append(f"colorbalance=rs={rs}:bs=-0.04")
        elif eff_color == "warm":
            sat = "1.00" if skin_tone_protect else "1.04"
            rs = "0.04" if skin_tone_protect else "0.06"
            fg_filters.append(f"eq=contrast=1.06:saturation={sat}")
            fg_filters.append(f"colorbalance=rs={rs}:gs=0.02")
        elif eff_color == "vibrant":
            sat = "1.14" if skin_tone_protect else "1.22"
            fg_filters.append(f"eq=contrast=1.10:saturation={sat}")
        elif eff_color == "film":
            fg_filters.append("eq=contrast=1.08:saturation=0.88")
            fg_filters.append("colorbalance=rs=0.03:bs=0.03")

        if hsl_hue != 0.0 or hsl_sat != 0.0:
            fg_filters.append(f"hue=h={hsl_hue}:s={1.0 + hsl_sat}")
        if color_lift != 0.0:
            fg_filters.append(f"colorbalance=rs={color_lift}:gs={color_lift}:bs={color_lift}")
        if vignette != 0.0:
            fg_filters.append(f"vignette=PI/4*{max(0.1, min(1.0, abs(vignette))):.2f}")
        if lens_distortion != 0.0:
            fg_filters.append(f"lenscorrection=k1={lens_distortion:.3f}:k2=0")
        if film_grain:
            fg_filters.append("noise=alls=6:allf=t")

        # Post-overlay effects (speed ramp, progress bar, captions, callout)
        post_filters = []
        eff_duration = sum(e - s for s, e in keep_ranges) if keep_ranges else duration
        audio_parts = []
        if speed_ramp and speed_ramp not in ("none", "None", ""):
            sr = str(speed_ramp).lower()
            if sr == "slowmo":
                post_filters.append("setpts=2.0*PTS")
                audio_parts.append("atempo=0.5")
                eff_duration = duration * 2.0
            elif sr in ("timelapse", "fast"):
                post_filters.append("setpts=0.5*PTS")
                audio_parts.append("atempo=2.0")
                eff_duration = duration * 0.5
        # Broadcast Studio Voice Chain: rumble cut + adaptive denoise + vocal EQ + de-esser + compressor + limiter
        if audio_enhance:
            audio_parts.append("highpass=f=80")
            audio_parts.append("afftdn=nf=-25")
            audio_parts.append("equalizer=f=180:t=q:w=1.2:g=2.0")
            audio_parts.append("equalizer=f=3200:t=q:w=1.5:g=3.0")
            audio_parts.append("equalizer=f=7500:t=q:w=2.0:g=-1.5")
            audio_parts.append("acompressor=threshold=-20dB:ratio=3:attack=10:release=120:makeup=2.5")
            audio_parts.append("alimiter=limit=0.95")
        if loudness_norm or audio_enhance:
            audio_parts.append("loudnorm=I=-14:LRA=11:TP=-1.5")
        audio_filter = ",".join(audio_parts) if audio_parts else "anull"

        # Subtle fade-in / clean sentence-end blackout + mute outro
        outro_pad = float(kwargs.get("outro_pad", 0.0) or 0.0)
        if outro_pad > 0.4 and eff_duration > outro_pad + 1.0:
            mute_at = max(0.5, eff_duration - outro_pad)
            fade_in_d = min(fade_duration or 0.3, 0.35)
            post_filters.append(f"fade=t=in:st=0:d={fade_in_d:.2f}")
            # Smooth fade to pure black right after the sentence finishes (stays black until clip ends)
            post_filters.append(f"fade=t=out:st={mute_at:.2f}:d=0.50")
            # Mute audio cleanly right at sentence end so next sentence never bleeds in
            audio_parts.append(f"afade=t=out:st={mute_at:.2f}:d=0.15")
            audio_parts.append(f"volume=enable='gte(t,{mute_at + 0.15:.2f})':volume=0")
            audio_filter = ",".join(audio_parts)
        elif fade_duration and fade_duration > 0 and eff_duration > 3.0:
            fade_in_d = min(fade_duration, 0.35)
            fade_out_d = min(0.85, max(0.5, fade_duration))
            post_filters.append(f"fade=t=in:st=0:d={fade_in_d:.2f}")
            post_filters.append(f"fade=t=out:st={max(0.0, eff_duration - fade_out_d):.2f}:d={fade_out_d:.2f}")

        # Burn REAL CapCut-style animated word-highlight captions via libass (.ass)
        temp_text_files: list[Path] = []
        clip_segments = kwargs.get("clip_segments") or []
        caption_text = (clip_hook or (clip_text if clip_text else "")).strip()
        speed_factor = 1.0
        if speed_ramp and speed_ramp not in ("none", "None", ""):
            sr_low = str(speed_ramp).lower()
            if sr_low == "slowmo":
                speed_factor = 2.0
            elif sr_low in ("timelapse", "fast"):
                speed_factor = 0.5

        def _fmt_ass_time(sec: float) -> str:
            sec = max(0.0, sec)
            h = int(sec // 3600)
            m = int((sec % 3600) // 60)
            s = int(sec % 60)
            cs = int(round((sec - int(sec)) * 100))
            if cs >= 100:
                cs = 99
            return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

        def _ass_escape(txt: str) -> str:
            return txt.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ").strip()

        def _build_capcut_ass(segs: list[dict], fallback_text: str, out_ass: Path) -> bool:
            # Build timed word chunks (relative to clip start, accounting for silence cuts!)
            def _map_t(t_rel: float) -> float:
                if not keep_ranges:
                    return t_rel
                acc = 0.0
                for ks, ke in keep_ranges:
                    if t_rel <= ks:
                        return acc
                    if t_rel <= ke:
                        return acc + (t_rel - ks)
                    acc += (ke - ks)
                return acc

            cap_end_limit = max(0.5, eff_duration - outro_pad) if outro_pad > 0.4 else eff_duration
            timed_chunks: list[tuple[float, float, list[dict]]] = []
            if segs:
                for seg in segs:
                    raw_words = seg.get("words") or []
                    # Exact word-level Whisper timestamps path (true CapCut sync!)
                    if raw_words:
                        clean_words = []
                        for rw in raw_words:
                            wt = _ass_escape(str(rw.get("word", "")))
                            if bad_take_killer:
                                wt = _clean_bad_takes(wt)
                            if not wt:
                                continue
                            ws = _map_t(max(0.0, float(rw.get("start", start_s)) - start_s)) * speed_factor
                            if ws >= cap_end_limit:
                                continue
                            we = min(cap_end_limit, _map_t(max(0.0, float(rw.get("end", end_s)) - start_s)) * speed_factor)
                            if we <= ws + 0.03:
                                we = min(cap_end_limit, ws + 0.12)
                            clean_words.append({"word": wt, "start": ws, "end": we})
                        if clean_words:
                            groups = [clean_words[i:i + 3] for i in range(0, len(clean_words), 3)]
                            for grp in groups:
                                timed_chunks.append((grp[0]["start"], grp[-1]["end"], grp))
                            continue

                    # Segment-level fallback path
                    raw_t = _ass_escape(str(seg.get("text", "")))
                    if bad_take_killer:
                        raw_t = _clean_bad_takes(raw_t)
                    if not raw_t:
                        continue
                    s_rel = _map_t(max(0.0, float(seg.get("start", start_s)) - start_s)) * speed_factor
                    if s_rel >= cap_end_limit:
                        continue
                    e_rel = min(cap_end_limit, _map_t(max(0.0, float(seg.get("end", end_s)) - start_s)) * speed_factor)
                    if e_rel <= s_rel + 0.15:
                        continue
                    words = raw_t.split()
                    if not words:
                        continue
                    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
                    g_dur = (e_rel - s_rel) / len(groups)
                    for gi, grp in enumerate(groups):
                        gs = s_rel + gi * g_dur
                        ge = gs + g_dur
                        w_dur = g_dur / max(1, len(grp))
                        timed_chunks.append((gs, ge, [
                            {"word": wd, "start": gs + wi * w_dur, "end": gs + (wi + 1) * w_dur}
                            for wi, wd in enumerate(grp)
                        ]))
            elif fallback_text:
                words = _ass_escape(fallback_text).split()
                if bad_take_killer:
                    words = _clean_bad_takes(" ".join(words)).split()
                if words:
                    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
                    g_dur = max(0.8, cap_end_limit / max(1, len(groups)))
                    for gi, grp in enumerate(groups):
                        gs = gi * g_dur
                        ge = min(cap_end_limit, gs + g_dur)
                        if gs < cap_end_limit:
                            w_dur = (ge - gs) / max(1, len(grp))
                            timed_chunks.append((gs, ge, [
                                {"word": wd, "start": gs + wi * w_dur, "end": gs + (wi + 1) * w_dur}
                                for wi, wd in enumerate(grp)
                            ]))

            if not timed_chunks:
                return False

            style_low = (caption_style or "kinetic").lower()
            if "minimal" in style_low:
                font_name = "Arial"
                font_size = 64 if target_w >= 1000 else 44
                highlight_bgr = "&H00FFFFFF&"  # clean white
                scale_pop = ""
                outline_w = 5
            elif "glow" in style_low or "neon" in style_low:
                font_name = "Arial Black"
                font_size = 76 if target_w >= 1000 else 50
                highlight_bgr = "&H00FFE600&"  # electric cyan (BGR)
                scale_pop = r"\fscx114\fscy114"
                outline_w = 7
            else:
                # Default: Classic CapCut / Hormozi Bold Yellow Pop
                font_name = "Arial Black"
                font_size = 78 if target_w >= 1000 else 52
                highlight_bgr = "&H0015CCFA&"  # #FACC15 in BGR
                scale_pop = r"\fscx115\fscy115"
                outline_w = 7

            # Auto-switch font to Nirmala UI if ANY Devanagari (Hindi) char is present (zero tofu boxes!)
            has_devanagari = any(
                "\u0900" <= ch <= "\u097f"
                for _, _, wlist in timed_chunks
                for wobj in wlist
                for ch in wobj["word"]
            )
            if has_devanagari:
                font_name = "Nirmala UI"
                font_size = min(font_size, 72 if target_w >= 1000 else 48)

            # High-impact keyword accent colors (BGR) — zero tofu boxes on Windows!
            pos_keywords = {"money", "rich", "win", "winner", "success", "growth", "grow", "goal", "goals", "profit", "best", "love", "happy", "peace", "secret", "tip", "hack", "focus", "power", "free", "truth", "life", "mindset", "respect", "energy"}
            neg_keywords = {"stop", "mistake", "mistakes", "never", "fail", "failing", "wrong", "lie", "lies", "problem", "danger", "warning", "toxic", "ego", "hurt", "loss", "lost", "bad", "hate", "fear", "trap", "quit", "ignore", "ignores"}

            margin_v = int(target_h * 0.16) if target_h > target_w else int(target_h * 0.10)
            header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {target_w}
PlayResY: {target_h}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CapCut,{font_name},{font_size},&H00FFFFFF&,&H0015CCFA&,&H00000000&,&H80000000&,-1,0,0,0,100,100,1,0,1,{outline_w},4,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
            import re as _re
            raw_events: list[list] = []
            for gs, ge, words_info in timed_chunks:
                for wi, winfo in enumerate(words_info):
                    ws = float(winfo["start"])
                    we = float(winfo["end"])
                    if we <= ws + 0.02:
                        continue
                    parts = []
                    for j, wobj in enumerate(words_info):
                        raw_w = wobj["word"]
                        w_up = raw_w.upper() if "minimal" not in style_low else raw_w
                        if j == wi and highlight_bgr != "&H00FFFFFF&":
                            col = highlight_bgr
                            pop = scale_pop
                            if auto_keyword_pop:
                                bare = _re.sub(r"[^a-zA-Z]", "", raw_w).lower()
                                if bare in neg_keywords:
                                    col = "&H004444EF&"  # #EF4444 bright red (BGR)
                                    pop = r"\fscx122\fscy122"
                                elif bare in pos_keywords:
                                    col = "&H005EC522&"  # #22C55E vibrant green (BGR)
                                    pop = r"\fscx122\fscy122"
                            parts.append(f"{{\\c{col}{pop}}}{w_up}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                        else:
                            parts.append(w_up)
                    line_txt = " ".join(parts)
                    raw_events.append([ws, we, line_txt])

            # STRICT NON-OVERLAP PASS: guarantees libass NEVER double-stacks two lines!
            raw_events.sort(key=lambda e: (e[0], e[1]))
            events = []
            for k, (ws, we, line_txt) in enumerate(raw_events):
                if k + 1 < len(raw_events):
                    next_ws = raw_events[k + 1][0]
                    # Leave strict gap so rounded ASS centiseconds never collide
                    if we >= next_ws:
                        we = next_ws - 0.01
                if we <= ws + 0.02:
                    continue
                events.append(
                    f"Dialogue: 0,{_fmt_ass_time(ws)},{_fmt_ass_time(we)},CapCut,,0,0,0,,{line_txt}"
                )

            if not events:
                return False
            out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
            return True

        if burn_captions and (clip_segments or caption_text):
            ass_tmp = Path(_tempfile.gettempdir()) / f"clipo_cap_{os.getpid()}_{abs(hash(caption_text)) % 100000}.ass"
            if _build_capcut_ass(clip_segments, caption_text, ass_tmp):
                temp_text_files.append(ass_tmp)
                ass_esc = _ff_escape_path(str(ass_tmp))
                post_filters.append(f"ass='{ass_esc}'")

        # Optional callout label
        if callout_type and callout_text:
            ct_wrapped = "\n".join(_textwrap.wrap(callout_text.strip(), width=24)[:2])
            co_tmp = Path(_tempfile.gettempdir()) / f"clipo_co_{os.getpid()}_{abs(hash(ct_wrapped)) % 100000}.txt"
            co_tmp.write_text(ct_wrapped, encoding="utf-8")
            temp_text_files.append(co_tmp)
            co_esc = _ff_escape_path(str(co_tmp))
            co_x = f"max(20\\,min(w-text_w-20\\,{callout_x:.2f}*w-text_w/2))"
            co_y = f"max(40\\,min(h-text_h-40\\,{callout_y:.2f}*h-text_h/2))"
            post_filters.append(
                f"drawtext=textfile='{co_esc}':expansion=none{font_opt}:"
                f"fontcolor=white:fontsize=42:x={co_x}:y={co_y}:"
                f"box=1:boxcolor=0xEF4444@0.85:boxborderw=14"
            )

        # Optional End Screen CTA overlay (shown during the final seconds)
        if end_screen and end_screen_text and eff_duration > 2.0:
            es_dur = min(float(end_screen_duration or 3.0), max(1.5, eff_duration * 0.3))
            es_start = max(0.0, eff_duration - es_dur)
            es_wrapped = "\n".join(_textwrap.wrap(end_screen_text.strip(), width=22)[:2])
            es_tmp = Path(_tempfile.gettempdir()) / f"clipo_es_{os.getpid()}_{abs(hash(es_wrapped)) % 100000}.txt"
            es_tmp.write_text(es_wrapped, encoding="utf-8")
            temp_text_files.append(es_tmp)
            es_esc = _ff_escape_path(str(es_tmp))
            post_filters.append(
                f"drawbox=x=0:y=0:w={target_w}:h={target_h}:color=black@0.45:t=fill:enable='gte(t,{es_start:.2f})',"
                f"drawtext=textfile='{es_esc}':expansion=none{font_opt}:"
                f"fontcolor=0xFACC15:fontsize={68 if target_w >= 1000 else 44}:"
                f"x=(w-text_w)/2:y=(h-text_h)/2:"
                f"box=1:boxcolor=0x141413@0.88:boxborderw=26:enable='gte(t,{es_start:.2f})'"
            )

        # Optional Hook Boost Headline (top blurred zone, first 2.8s — Depth/Hook Mode)
        if depth_masking and caption_text and eff_duration > 3.5 and target_h > target_w:
            hook_line = (clip_hook or caption_text).strip()
            if bad_take_killer:
                hook_line = _clean_bad_takes(hook_line)
            if hook_line:
                hk_wrapped = "\n".join(_textwrap.wrap(hook_line.upper(), width=24)[:2])
                hk_tmp = Path(_tempfile.gettempdir()) / f"clipo_hk_{os.getpid()}_{abs(hash(hk_wrapped)) % 100000}.txt"
                hk_tmp.write_text(hk_wrapped, encoding="utf-8")
                temp_text_files.append(hk_tmp)
                hk_esc = _ff_escape_path(str(hk_tmp))
                hk_y = int(target_h * 0.11)
                post_filters.append(
                    f"drawtext=textfile='{hk_esc}':expansion=none{font_opt}:"
                    f"fontcolor=0xFACC15:fontsize={52 if target_w >= 1000 else 36}:"
                    f"x=(w-text_w)/2:y={hk_y}:"
                    f"shadowcolor=black@0.9:shadowx=3:shadowy=3:line_spacing=10:"
                    f"enable='between(t,0.1,2.8)'"
                )

        # Optional smooth animated zoom-in/out OR face-tracked punch-in zoom on foreground
        fg_src_w, fg_src_h = _probe_dimensions(input_video_path)
        if layout_mode == "solo":
            if smooth_zoom and eff_duration > 1.5 and eff_motion in ("zoom", "slow_zoom", "dynamic_punch_in", "none"):
                # Gentle breathing Ken-Burns zoom (1.03x <-> 1.11x) centered on speaker
                out_fg_w = target_w
                out_fg_h = max(2, _even(int(target_w * (fg_src_h / max(1, fg_src_w)))))
                if out_fg_h > target_h:
                    out_fg_h = target_h
                    out_fg_w = max(2, _even(int(target_h * (fg_src_w / max(1, fg_src_h)))))
                z_x = f"max(0\\,min(iw-iw/zoom\\,iw*{eff_center_bias:.3f}-iw/zoom/2))"
                fg_filters.append(
                    f"zoompan=z='1.04+0.06*sin(2*PI*on/210)':x='{z_x}':y='ih/2-(ih/zoom/2)':"
                    f"d=1:s={out_fg_w}x{out_fg_h}:fps=30"
                )
            elif eff_motion in ("zoom", "slow_zoom", "dynamic_punch_in") and eff_zoom and eff_zoom > 1.02:
                z = min(1.35, max(1.03, float(eff_zoom)))
                fg_filters.append(f"crop=iw/{z:.3f}:ih/{z:.3f}:(iw-ow)*{eff_center_bias:.3f}:(ih-oh)/2")
                fg_filters.append(f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic")

        # Extra inputs (branding logo, sticker overlay)
        extra_inputs: list[str] = []
        next_input_idx = 1
        branding_idx = None
        sticker_idx = None
        if branding_path and Path(branding_path).exists():
            extra_inputs.extend(["-i", str(branding_path)])
            branding_idx = next_input_idx
            next_input_idx += 1
        if sticker_path and Path(sticker_path).exists():
            extra_inputs.extend(["-i", str(sticker_path)])
            sticker_idx = next_input_idx
            next_input_idx += 1

        # Build complete filter_complex graph (optional silence jump-cut via trim/concat)
        graph_parts: list[str] = []
        if keep_ranges:
            v_labels = []
            a_labels = []
            for ri, (ks, ke) in enumerate(keep_ranges):
                graph_parts.append(f"[0:v]trim={ks:.3f}:{ke:.3f},setpts=PTS-STARTPTS[kv{ri}]")
                graph_parts.append(f"[0:a]atrim={ks:.3f}:{ke:.3f},asetpts=PTS-STARTPTS[ka{ri}]")
                v_labels.append(f"[kv{ri}]")
                a_labels.append(f"[ka{ri}]")
            concat_in = "".join(f"{vl}{al}" for vl, al in zip(v_labels, a_labels))
            graph_parts.append(f"{concat_in}concat=n={len(keep_ranges)}:v=1:a=1[base_v][base_a]")
            v_in_label = "[base_v]"
            a_in_label = "[base_a]"
        else:
            v_in_label = "[0:v]"
            a_in_label = "[0:a]"

        if layout_mode == "split" and target_h > target_w:
            # Multi-speaker 9:16 top/bottom split screen (left speaker top, right speaker bottom)
            half_h = _even(target_h // 2)
            color_tail = fg_filters[1:]  # skip initial scale
            c_chain = ("," + ",".join(color_tail)) if color_tail else ""
            graph_parts.extend([
                f"{v_in_label}split=2[sp_l][sp_r]",
                (
                    f"[sp_l]crop=iw*0.52:ih:max(0\\,min(iw*0.48\\,iw*{eff_center_bias:.3f}-iw*0.26)):0,"
                    f"scale={target_w}:{half_h}:force_original_aspect_ratio=increase:flags=bicubic,"
                    f"crop={target_w}:{half_h}{c_chain}[top_sp]"
                ),
                (
                    f"[sp_r]crop=iw*0.52:ih:max(0\\,min(iw*0.48\\,iw*{right_speaker_bias:.3f}-iw*0.26)):0,"
                    f"scale={target_w}:{half_h}:force_original_aspect_ratio=increase:flags=bicubic,"
                    f"crop={target_w}:{half_h}{c_chain}[bot_sp]"
                ),
                f"[top_sp][bot_sp]vstack=inputs=2,drawbox=x=0:y={half_h - 3}:w={target_w}:h=6:color=0xFACC15:t=fill[comp]",
            ])
        else:
            graph_parts.extend([
                f"{v_in_label}split=2[bg_src][fg_src]",
                (
                    f"[bg_src]scale={bw}:{bh}:force_original_aspect_ratio=increase:flags=bilinear,"
                    f"crop={bw}:{bh},boxblur=10:2,scale={target_w}:{target_h}:flags=bilinear,"
                    f"eq=brightness=-0.12:saturation=1.15[bg]"
                ),
                f"[fg_src]{','.join(fg_filters)}[fg]",
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2[comp]",
            ])

        last_label = "[comp]"

        # Overlay branding logo (if provided)
        if branding_idx is not None:
            logo_w = max(60, _even(int(target_w * 0.14)))
            pos_map = {
                "bottom_right": "W-w-32:H-h-60",
                "bottom_left": "32:H-h-60",
                "top_right": "W-w-32:40",
                "top_left": "32:40",
                "center": "(W-w)/2:(H-h)/2",
            }
            pos_xy = pos_map.get(branding_position, "W-w-32:H-h-60")
            alpha_val = max(0.05, min(1.0, float(branding_opacity)))
            graph_parts.append(
                f"[{branding_idx}:v]scale={logo_w}:-1,format=rgba,colorchannelmixer=aa={alpha_val:.2f}[logo]"
            )
            graph_parts.append(f"{last_label}[logo]overlay={pos_xy}[with_logo]")
            last_label = "[with_logo]"

        # Overlay sticker (if provided)
        if sticker_idx is not None:
            stk_w = max(60, _even(int(target_w * max(0.05, min(0.6, float(sticker_scale))))))
            stk_alpha = max(0.05, min(1.0, float(sticker_opacity)))
            sx = f"max(0\\,min(W-w\\,{float(sticker_x):.2f}*W-w/2))"
            sy = f"max(0\\,min(H-h\\,{float(sticker_y):.2f}*H-h/2))"
            graph_parts.append(
                f"[{sticker_idx}:v]scale={stk_w}:-1,format=rgba,colorchannelmixer=aa={stk_alpha:.2f}[stk]"
            )
            graph_parts.append(f"{last_label}[stk]overlay={sx}:{sy}[with_stk]")
            last_label = "[with_stk]"

        if post_filters:
            graph_parts.append(f"{last_label}{','.join(post_filters)}[styled]")
            last_label = "[styled]"

        # Animated progress bar overlay using valid hex color (0xRRGGBB — NEVER rgb(...))
        if add_progress_bar and eff_duration > 1.0:
            r, g, b = [max(0, min(255, int(c))) for c in bar_color]
            hex_color = f"0x{r:02X}{g:02X}{b:02X}"
            bar_h = max(16, int(target_h * 0.010))
            graph_parts.append(
                f"color=c={hex_color}:s={target_w}x{bar_h}:d={eff_duration:.3f}:r=30[pbar]"
            )
            graph_parts.append(
                f"{last_label}[pbar]overlay=x='-W+(W*t/{eff_duration:.3f})':y=H-{bar_h}:shortest=1[vout]"
            )
            last_label = "[vout]"
        else:
            graph_parts.append(f"{last_label}null[vout]")
            last_label = "[vout]"

        # Audio pipeline (loudnorm + exact 44.1kHz stereo sync + hook SFX + ducked ambient BGM)
        audio_map_args: list[str]
        if keep_ranges or hook_sfx or auto_bgm:
            a_flt = f"{audio_filter},aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo" if audio_filter != "anull" else "aresample=44100,aformat=sample_rates=44100:channel_layouts=stereo"
            graph_parts.append(f"{a_in_label}{a_flt},asetpts=N/SR/TB[a_norm]")
            mix_inputs = ["[a_norm]"]
            if hook_sfx and eff_duration > 1.0:
                graph_parts.append(
                    "sine=frequency=85:duration=0.42:sample_rate=44100,"
                    "aformat=sample_rates=44100:channel_layouts=stereo,"
                    "afade=t=in:st=0:d=0.04,afade=t=out:st=0.10:d=0.32,volume=0.14[sfx]"
                )
                mix_inputs.append("[sfx]")
            if auto_bgm and eff_duration > 1.5:
                bgm_tail_mute = ""
                if outro_pad > 0.4 and eff_duration > outro_pad + 1.0:
                    bm_at = max(0.5, eff_duration - outro_pad)
                    bgm_tail_mute = f",afade=t=out:st={bm_at:.2f}:d=0.20,volume=enable='gte(t,{bm_at + 0.20:.2f})':volume=0"
                # Warm subtle lo-fi ambient pad ducked automatically under speech!
                graph_parts.append(
                    f"aevalsrc='0.018*sin(2*PI*130.8*t)+0.012*sin(2*PI*164.8*t)+0.012*sin(2*PI*196.0*t)':"
                    f"s=44100:c=stereo:d={eff_duration:.3f},afade=t=in:st=0:d=0.6{bgm_tail_mute}[bgm_raw]"
                )
                graph_parts.append("[a_norm]asplit=2[a_mix_main][a_sidechain]")
                mix_inputs[0] = "[a_mix_main]"
                graph_parts.append("[bgm_raw][a_sidechain]sidechaincompress=threshold=0.04:ratio=4:attack=30:release=320[bgm_duck]")
                mix_inputs.append("[bgm_duck]")
            if len(mix_inputs) > 1:
                graph_parts.append(
                    f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=0:normalize=0[aout]"
                )
                audio_map_args = ["-map", "[aout]"]
            else:
                audio_map_args = ["-map", "[a_norm]"]
        else:
            audio_map_args = ["-map", "0:a?", "-af", f"{audio_filter},aresample=44100" if audio_filter != "anull" else "anull"]

        filter_complex = ";".join(graph_parts)

        # ── Single-pass encode with FAST input seeking (-ss before -i) ──
        render_timeout = max(600, int(duration * 15))
        cmd = [
            "ffmpeg", "-y",
            "-threads", "0",
            "-ss", f"{start_s:.3f}",
            "-t", f"{duration:.3f}",
            "-i", input_video_path,
            *extra_inputs,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            *audio_map_args,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(out_file),
        ]

        if progress_callback:
            feat = [f"blur bg", eff_color]
            if keep_ranges:
                feat.append(f"jump-cut ({len(keep_ranges)} parts)")
            if stabilize:
                feat.append("stabilized")
            if skin_tone_protect:
                feat.append("skin-protect")
            if eff_motion in ("zoom", "slow_zoom", "dynamic_punch_in"):
                feat.append("smooth zoom" if smooth_zoom else f"face-zoom {min(1.35, float(eff_zoom)):.2f}x")
            elif smooth_zoom and layout_mode == "solo":
                feat.append("smooth zoom")
            if layout_mode == "split":
                feat.append("split-screen")
            if auto_bgm:
                feat.append("BGM ducked")
            if audio_enhance:
                feat.append("voice denoise")
            if depth_masking:
                feat.append("hook title")
            if hook_sfx:
                feat.append("hook SFX")
            if burn_captions and (clip_segments or caption_text):
                feat.append("CapCut captions" + ("+keywords" if auto_keyword_pop else ""))
            if add_progress_bar:
                feat.append("progress bar")
            if branding_idx is not None:
                feat.append("logo")
            if sticker_idx is not None:
                feat.append("sticker")
            if end_screen and end_screen_text:
                feat.append("end screen")
            progress_callback(f"Encoding ({target_w}x{target_h}: {' + '.join(feat)})…")

        def _run_ffmpeg_step(step_cmd: list[str], step_timeout: int):
            try:
                res = subprocess.run(step_cmd, capture_output=True, text=True, timeout=step_timeout)
                if res.returncode != 0 and out_file.exists():
                    out_file.unlink(missing_ok=True)
                return res
            except subprocess.TimeoutExpired:
                if out_file.exists():
                    out_file.unlink(missing_ok=True)
                return subprocess.CompletedProcess(
                    step_cmd, -1, stdout="", stderr=f"FFmpeg timed out after {step_timeout}s"
                )

        result = _run_ffmpeg_step(cmd, render_timeout)

        # Clean up temp caption/callout text files
        for tf in temp_text_files:
            try:
                if tf.exists():
                    tf.unlink()
            except Exception:
                pass

        if result.returncode != 0:
            err_tail = (result.stderr or "")[-400:].strip()
            if progress_callback:
                progress_callback(f"Primary render failed ({err_tail[:180]}) — trying blur-bg fallback…")
            # Fallback 1: clean blurred background + color grade (no drawtext/progress bar)
            fb_graph = (
                f"[0:v]split=2[bg_src][fg_src];"
                f"[bg_src]scale={bw}:{bh}:force_original_aspect_ratio=increase:flags=bilinear,"
                f"crop={bw}:{bh},boxblur=10:2,scale={target_w}:{target_h}:flags=bilinear,"
                f"eq=brightness=-0.12[bg];"
                f"[fg_src]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2[vout]"
            )
            cmd_fb = [
                "ffmpeg", "-y",
                "-threads", "0",
                "-ss", f"{start_s:.3f}",
                "-t", f"{duration:.3f}",
                "-i", input_video_path,
                "-filter_complex", fb_graph,
                "-map", "[vout]",
                "-map", "0:a?",
                "-af", "anull",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                str(out_file),
            ]
            result = _run_ffmpeg_step(cmd_fb, render_timeout)
            if result.returncode != 0:
                # Fallback 2: ultra-simple scale+pad guaranteed to encode video+audio
                cmd_final = [
                    "ffmpeg", "-y",
                    "-threads", "0",
                    "-ss", f"{start_s:.3f}",
                    "-t", f"{duration:.3f}",
                    "-i", input_video_path,
                    "-vf", f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=0x0F172A",
                    "-map", "0:v",
                    "-map", "0:a?",
                    "-af", "anull",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart",
                    str(out_file),
                ]
                result = _run_ffmpeg_step(cmd_final, render_timeout)
                if result.returncode != 0:
                    raise RuntimeError(f"FFmpeg render failed: {result.stderr[-800:]}")

        # ── Stream verification guard ──
        # Ensure every exported .mp4 actually contains a valid video stream.
        if out_file.exists():
            stream_info = verify_video_stream(str(out_file))
            if not stream_info["ok"]:
                err = stream_info["error"] or "no valid video stream found"
                if progress_callback:
                    progress_callback(f"Render verification failed ({err}) — re-rendering with fallback…")
                out_file.unlink(missing_ok=True)
                fallback_cmd = [
                    "ffmpeg", "-y",
                    "-threads", "0",
                    "-ss", f"{start_s:.3f}",
                    "-t", f"{duration:.3f}",
                    "-i", input_video_path,
                    "-vf", f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=bicubic,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2:color=0x0F172A",
                    "-map", "0:v",
                    "-map", "0:a?",
                    "-af", "anull",
                    "-c:v", "libx264",
                    "-preset", "ultrafast",
                    "-crf", "23",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-movflags", "+faststart",
                    str(out_file),
                ]
                fallback_result = _run_ffmpeg_step(fallback_cmd, render_timeout)
                if fallback_result.returncode == 0:
                    stream_info = verify_video_stream(str(out_file))
                    if stream_info["ok"] and progress_callback:
                        progress_callback("Fallback render verified OK.")
                    else:
                        out_file.unlink(missing_ok=True)
                        raise RuntimeError(f"Rendered file failed verification: {stream_info.get('error')}")
                else:
                    raise RuntimeError(f"Fallback render failed: {fallback_result.stderr[-300:]}")
            elif progress_callback:
                v = stream_info["video"] or {}
                progress_callback(
                    f"Verified OK: {v.get('width')}x{v.get('height')} {v.get('codec_name')} "
                    f"({v.get('nb_frames', '?')} frames)"
                )

        if progress_callback:
            progress_callback(f"Render complete: {out_file.name} ({duration:.1f}s)")

        return out_file

    finally:
        if temp_download and temp_download.exists():
            try:
                temp_download.unlink()
            except Exception:
                pass


# ── Compatibility helpers (kept for API compatibility) ──


def verify_video_stream(path: str | Path) -> dict[str, object]:
    """FFprobe a rendered file and report stream info.

    Returns dict with keys: ok (bool), video (dict or None), audio (dict or None),
    error (str or None).
    """
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "stream=index,codec_type,codec_name,width,height,nb_frames,duration",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True, timeout=30,
        )
        if probe.returncode != 0:
            return {
                "ok": False,
                "error": f"ffprobe failed: {probe.stderr[-300:]}",
                "video": None,
                "audio": None,
            }
        import json as _json
        data = _json.loads(probe.stdout or "{}")
        streams = data.get("streams", [])
        video = None
        audio = None
        for s in streams:
            if s.get("codec_type") == "video":
                video = s
            elif s.get("codec_type") == "audio":
                audio = s
        ok = bool(video) and int(video.get("width", 0) or 0) > 0 and int(video.get("height", 0) or 0) > 0
        return {"ok": ok, "video": video, "audio": audio, "error": None}
    except Exception as e:
        return {"ok": False, "error": str(e), "video": None, "audio": None}


def make_even(n: int) -> int:
    """Ensure integer is strictly even for H.264 encoders."""
    val = int(round(n))
    return val if val % 2 == 0 else val - 1


def crop_to_ratio(clip, target_w: int = 1080, target_h: int = 1920, center_bias: float = 0.5):
    """Intelligently crop video clip to target aspect ratio (MoviePy clip)."""
    target_w = make_even(target_w)
    target_h = make_even(target_h)

    src_w, src_h = clip.w, clip.h
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if abs(src_ratio - target_ratio) < 0.02:
        if src_w % 2 == 0 and src_h % 2 == 0:
            return clip
        new_w, new_h = make_even(src_w), make_even(src_h)
        if (new_w, new_h) != (src_w, src_h):
            return clip.resized(new_size=(new_w, new_h))
        return clip

    if src_ratio > target_ratio:
        crop_w = int(src_h * target_ratio)
        crop_h = src_h
    else:
        crop_w = src_w
        crop_h = int(src_w / target_ratio)

    crop_w = make_even(crop_w)
    crop_h = make_even(crop_h)

    total_slack_x = src_w - crop_w
    x1 = make_even(int(total_slack_x * center_bias))
    y1 = make_even((src_h - crop_h) // 2)

    return (
        clip.cropped(x1=x1, y1=y1, x2=x1 + crop_w, y2=y1 + crop_h)
        .resized(new_size=(target_w, target_h))
    )


def make_progress_bar(duration: float, width: int = 1080, height: int = 6,
                      color_rgb: tuple[int, int, int] = (255, 59, 48)):
    """Generate a dynamic animated bottom progress bar overlay (MoviePy)."""
    color = np.array(color_rgb, dtype=np.uint8)

    def frame_func(t):
        progress = min(t / max(duration, 0.001), 1.0)
        bar_w = int(width * progress)
        frame = np.zeros((height, width, 3), dtype=np.uint8)
        if bar_w > 0:
            frame[:, :bar_w] = color
        return frame

    return VideoClip(frame_func, duration=duration)


def _load_video_clip(video_path: str, start_s: float, end_s: float, progress_callback=None) -> 'VideoFileClip':
    """Robust video loading with ffmpeg transcode fallback."""
    from moviepy import VideoFileClip

    try:
        clip = VideoFileClip(video_path).subclipped(start_s, end_s)
        _ = clip.get_frame(0)
        return clip
    except Exception as e:
        if progress_callback:
            progress_callback(f"MoviePy direct load failed, transcoding with ffmpeg: {e}")

        import tempfile
        temp_dir = Path(tempfile.gettempdir())
        safe_name = f"transcode_{Path(video_path).stem}_{os.getpid()}.mp4"
        transcode_path = temp_dir / safe_name

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-ss", str(start_s),
            "-to", str(end_s),
            "-map", "0:v:0",
            "-map", "0:a:0",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-avoid_negative_ts", "make_zero",
            "-fflags", "+genpts",
            "-map_chapters", "-1",
            "-map_metadata", "-1",
            str(transcode_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0 or not transcode_path.exists():
            raise RuntimeError(f"FFmpeg transcode failed: {result.stderr}")

        clip = VideoFileClip(str(transcode_path))
        original_close = clip.close
        def close_with_cleanup():
            original_close()
            try:
                if transcode_path.exists():
                    transcode_path.unlink()
            except Exception:
                pass
        clip.close = close_with_cleanup

        if progress_callback:
            progress_callback(f"Loaded via ffmpeg transcode: {transcode_path.name}")
        return clip


def apply_editing_pipeline(
    clip,
    caption_style: Optional[str] = None,
    burn_captions: bool = False,
    motion_effect: str = "none",
    zoom_level: float = 1.2,
    color_grade: str = "none",
    skin_tone_protect: bool = False,
    film_grain: bool = False,
    audio_enhance: bool = False,
    loudness_norm: bool = True,
    speed_ramp: str = "none",
    stabilize: bool = False,
    progress_callback: Optional[Callable[[str], None]] = None,
    clip_category: str = "Insight",
    retention_hooks: Optional[list[dict]] = None,
    clip_text: str = "",
    clip_hook: str = "",
):
    """Apply editing effects to a MoviePy clip (kept for API compatibility).

    NOTE: `cut_clip()` now uses the FFmpeg path and does not call this function.
    This helper applies effects in-memory when called directly.
    """
    from moviepy import TextClip, CompositeVideoClip
    from moviepy.audio.fx import AudioNormalize
    import numpy as np

    layers = [clip]

    # Color grade
    eff_color = _eff_color(color_grade, clip_category)
    if progress_callback:
        progress_callback(f"Color grade: {eff_color} (category: {clip_category})")

    if eff_color == "cinematic":
        clip = clip.with_effects([__import__("moviepy").vfx.ColorX(1.15)])
        clip = clip.fx(__import__("moviepy").vfx.LumContrast, lum=0.0, contrast=1.15, saturation=1.1)
    elif eff_color == "warm":
        clip = clip.with_effects([__import__("moviepy").vfx.ColorX(1.05)])
        clip = clip.fx(__import__("moviepy").vfx.LumContrast, lum=0.05, contrast=1.05, saturation=0.95)
    elif eff_color == "clean":
        clip = clip.with_effects([__import__("moviepy").vfx.ColorX(1.0)])
        clip = clip.fx(__import__("moviepy").vfx.LumContrast, lum=0.0, contrast=1.0, saturation=1.0)
    elif eff_color == "vibrant":
        clip = clip.with_effects([__import__("moviepy").vfx.ColorX(1.25)])
        clip = clip.fx(__import__("moviepy").vfx.LumContrast, lum=0.0, contrast=1.1, saturation=1.25)

    if film_grain:
        clip = clip.with_effects([__import__("moviepy").vfx.ColorX(0.98)])

    # Audio
    if loudness_norm or audio_enhance:
        try:
            if clip.audio is not None:
                clip = clip.with_audio(clip.audio.with_effects([AudioNormalize()]))
        except Exception:
            pass

    # Motion
    eff_motion, eff_zoom = _eff_motion_zoom(motion_effect, zoom_level, clip_category)
    duration = clip.duration
    if eff_motion in ("zoom", "slow_zoom", "dynamic_punch_in") and duration > 1.0:
        try:
            start_z, end_z = 1.0, float(eff_zoom)

            def zoom_make_frame(get_frame, t):
                prog = min(t / duration, 1.0)
                smooth = prog * prog * (3 - 2 * prog)
                z = start_z + (end_z - start_z) * smooth
                frame = get_frame(t)
                h, w = frame.shape[:2]
                new_w = max(1, int(w / z))
                new_h = max(1, int(h / z))
                x = max(0, (w - new_w) // 2)
                y = max(0, (h - new_h) // 2)
                cropped = frame[y:y + new_h, x:x + new_w]
                if cropped.shape[:2] != (h, w):
                    import cv2
                    cropped = cv2.resize(cropped, (w, h), interpolation=cv2.INTER_LINEAR)
                return cropped

            clip = clip.fl(zoom_make_frame, apply_to=['video'])
        except Exception:
            pass

    # Captions
    if burn_captions and (clip_text or clip_hook):
        try:
            caption_txt = clip_hook if clip_hook else clip_text[:120]
            txt_clip = (
                TextClip(
                    caption_txt,
                    font_size=48,
                    color="white",
                    stroke_color="black",
                    stroke_width=3,
                    method="caption",
                    size=(int(clip.w * 0.92), None),
                )
                .with_position(("center", "bottom"))
                .with_duration(duration)
            )
            layers.append(txt_clip)
        except Exception:
            pass

    # Speed ramp
    if speed_ramp != "none" and speed_ramp != "None":
        try:
            if speed_ramp == "slowmo":
                clip = clip.with_effects([__import__("moviepy").vfx.SpeedX(0.6)])
            elif speed_ramp == "timelapse":
                clip = clip.with_effects([__import__("moviepy").vfx.SpeedX(1.6)])
        except Exception:
            pass

    if stabilize:
        pass

    if len(layers) > 1:
        return CompositeVideoClip(layers)
    return clip


def reburn_captions_only(
    clip_path: str | Path,
    new_text: str,
    output_path: str | Path,
    caption_style: str = "kinetic",
    auto_emoji: bool = True,
    outro_pad: float = 2.0,
) -> Path:
    """Fast (~3s) caption re-burn on an already rendered clip.

    Covers the old lower-third caption band cleanly so corrected text never
    double-renders on top of previous burned-in captions, then burns fresh
    non-overlapping CapCut-style ASS captions.
    """
    import tempfile as _tempfile
    import re as _re

    src = Path(clip_path).resolve()
    out = Path(output_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Clip not found: {src}")

    tw, th = _probe_dimensions(str(src))
    dur_probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
        capture_output=True, text=True, timeout=30,
    )
    dur = float(dur_probe.stdout.strip()) if dur_probe.returncode == 0 and dur_probe.stdout.strip() else 10.0
    cap_end = max(0.5, dur - max(0.0, float(outro_pad)))

    words = [w.strip() for w in str(new_text).replace("{", "(").replace("}", ")").split() if w.strip()]
    if not words:
        raise ValueError("Caption text is empty.")

    groups = [words[i:i + 3] for i in range(0, len(words), 3)]
    g_dur = cap_end / max(1, len(groups))

    style_low = (caption_style or "kinetic").lower()
    if "minimal" in style_low:
        font_name, font_size, hi_bgr, pop, ow = "Arial", (64 if tw >= 1000 else 44), "&H00FFFFFF&", "", 5
    elif "glow" in style_low or "neon" in style_low:
        font_name, font_size, hi_bgr, pop, ow = "Arial Black", (76 if tw >= 1000 else 50), "&H00FFE600&", r"\fscx114\fscy114", 7
    else:
        font_name, font_size, hi_bgr, pop, ow = "Arial Black", (78 if tw >= 1000 else 52), "&H0015CCFA&", r"\fscx115\fscy115", 7

    if any("\u0900" <= ch <= "\u097f" for ch in str(new_text)):
        font_name = "Nirmala UI"
        font_size = min(font_size, 72 if tw >= 1000 else 48)

    pos_kw = {"money", "rich", "win", "success", "growth", "goal", "best", "love", "happy", "peace", "secret", "tip", "hack", "focus", "power", "truth", "life", "mindset", "respect", "energy"}
    neg_kw = {"stop", "mistake", "never", "fail", "wrong", "lie", "problem", "danger", "warning", "toxic", "ego", "hurt", "loss", "lost", "bad", "hate", "fear", "trap", "quit", "ignore"}

    def _fmt(sec: float) -> str:
        sec = max(0.0, sec)
        h, m, s = int(sec // 3600), int((sec % 3600) // 60), int(sec % 60)
        cs = min(99, int(round((sec - int(sec)) * 100)))
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    margin_v = int(th * 0.16) if th > tw else int(th * 0.10)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {tw}
PlayResY: {th}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CapCut,{font_name},{font_size},&H00FFFFFF&,&H0015CCFA&,&H00000000&,&H80000000&,-1,0,0,0,100,100,1,0,1,{ow},4,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    raw_ev = []
    for gi, grp in enumerate(groups):
        gs = gi * g_dur
        ge = min(cap_end, gs + g_dur)
        wd = (ge - gs) / max(1, len(grp))
        for wi in range(len(grp)):
            ws = gs + wi * wd
            we = ge if wi == len(grp) - 1 else ws + wd
            parts = []
            for j, rw in enumerate(grp):
                wu = rw.upper() if "minimal" not in style_low else rw
                if j == wi and hi_bgr != "&H00FFFFFF&":
                    col, sc = hi_bgr, pop
                    if auto_emoji:
                        bare = _re.sub(r"[^a-zA-Z]", "", rw).lower()
                        if bare in neg_kw:
                            col, sc = "&H004444EF&", r"\fscx122\fscy122"
                        elif bare in pos_kw:
                            col, sc = "&H005EC522&", r"\fscx122\fscy122"
                    parts.append(f"{{\\c{col}{sc}}}{wu}{{\\c&H00FFFFFF&\\fscx100\\fscy100}}")
                else:
                    parts.append(wu)
            raw_ev.append([ws, we, " ".join(parts)])

    events = []
    for k, (ws, we, line) in enumerate(raw_ev):
        if k + 1 < len(raw_ev) and we >= raw_ev[k + 1][0]:
            we = raw_ev[k + 1][0] - 0.01
        if we > ws + 0.02:
            events.append(f"Dialogue: 0,{_fmt(ws)},{_fmt(we)},CapCut,,0,0,0,,{line}")

    ass_tmp = Path(_tempfile.gettempdir()) / f"clipo_editcap_{os.getpid()}.ass"
    ass_tmp.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    ass_esc = str(ass_tmp).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    # Clean dark band covering only old lower-third caption zone before burning new captions
    band_y = int(th * 0.77) if th > tw else int(th * 0.78)
    band_h = int(th * 0.14) if th > tw else int(th * 0.16)
    vf = f"drawbox=x=0:y={band_y}:w={tw}:h={band_h}:color=black@0.85:t=fill,ass='{ass_esc}'"
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-vf", vf,
        "-map", "0:v", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart",
        str(out),
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError(f"Caption re-burn failed: {r.stderr[-400:]}")
        return out
    finally:
        if ass_tmp.exists():
            try:
                ass_tmp.unlink()
            except Exception:
                pass


__all__ = [
    "cut_clip", "download_source_video", "make_even", "crop_to_ratio",
    "make_progress_bar", "_load_video_clip", "apply_editing_pipeline",
    "verify_video_stream", "reburn_captions_only",
]
