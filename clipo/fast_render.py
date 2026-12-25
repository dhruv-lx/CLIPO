"""Fast FFmpeg-based clip renderer (single-pass, no Python per-frame loops)."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional

from .audio import sanitize_filename, ts_to_sec


def download_source_video(
    url: str,
    output_dir: Path,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Path:
    """Download high-resolution MP4 from YouTube/online source."""
    if progress_callback:
        progress_callback("Downloading source video…")
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"__dl_{sanitize_filename(url)}_{os.getpid()}.mp4"
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "-o", str(out_path),
        "--merge-output-format", "mp4",
        "--no-playlist", "--quiet", "--no-warnings",
        url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        subprocess.run(
            ["yt-dlp", "-f", "bestvideo+bestaudio/best", "-o", str(out_path),
             "--merge-output-format", "mp4", url],
            check=True,
        )
    if not out_path.exists():
        matches = list(output_dir.glob(f"__dl_{sanitize_filename(url)}_{os.getpid()}.*"))
        if matches:
            return matches[0]
        raise FileNotFoundError(f"Failed to find downloaded video at {out_path}")
    return out_path


def _probe_dimensions(path: str) -> tuple[int, int]:
    """Return (width, height) of first video stream via ffprobe."""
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
    """Make number even for H.264."""
    n = int(round(n))
    return n if n % 2 == 0 else n - 1


def cut_clip_ffmpeg(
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
    clip_category: str = "Insight",
    clip_retention_hooks: Optional[list[dict]] = None,
    clip_text: str = "",
    clip_hook: str = "",
    **kwargs,
) -> Path:
    """Render one clip with FFmpeg filters (fast, reliable, no MoviePy).

    Applies: crop-to-ratio, scale, color grade, optional zoom (zoompan),
    burned-in captions (drawtext), audio loudness normalization.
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

        # ── Source dims ──
        src_w, src_h = _probe_dimensions(input_video_path)
        src_ratio = src_w / src_h
        tgt_ratio = target_w / target_h

        # ── Crop math (center bias) ──
        if src_ratio > tgt_ratio:
            crop_w = int(src_h * tgt_ratio)
            crop_h = src_h
            x = int((src_w - crop_w) * center_bias)
            y = 0
        else:
            crop_w = src_w
            crop_h = int(src_w / tgt_ratio)
            x = 0
            y = int((src_h - crop_h) * center_bias)
        crop_w, crop_h = _even(crop_w), _even(crop_h)
        x, y = _even(x), _even(y)

        # ── Determine effective motion / color from AI category ──
        eff_motion, eff_zoom = motion_effect, zoom_level
        if eff_motion == "none" and clip_category:
            cl = str(clip_category).lower()
            if any(k in cl for k in ("contrarian", "controversial", "hot take")):
                eff_motion, eff_zoom = "zoom", 1.3
            elif any(k in cl for k in ("emotional", "story", "inspiring")):
                eff_motion, eff_zoom = "slow_zoom", 1.12
            elif any(k in cl for k in ("fact", "statistic", "mind-blowing")):
                eff_motion, eff_zoom = "none", 1.0
            else:
                eff_motion, eff_zoom = "zoom", 1.2

        eff_color = color_grade
        if eff_color == "none" and clip_category:
            cl = str(clip_category).lower()
            if any(k in cl for k in ("contrarian", "controversial", "hot take")):
                eff_color = "cinematic"
            elif any(k in cl for k in ("emotional", "story", "inspiring")):
                eff_color = "warm"
            elif any(k in cl for k in ("tutorial", "life hack", "actionable")):
                eff_color = "clean"
            elif any(k in cl for k in ("fact", "statistic", "mind-blowing")):
                eff_color = "vibrant"
            else:
                eff_color = "cinematic"

        # ── Build filter chain ──
        filters = [f"crop={crop_w}:{crop_h}:{x}:{y}"]
        filters.append(f"scale={target_w}:{target_h}:flags=bicubic")

        # Color grade
        if eff_color == "cinematic":
            filters.append("eq=contrast=1.15:saturation=1.10,colorbalance=rs=0.05:bs=-0.05")
        elif eff_color == "warm":
            filters.append("eq=contrast=1.05:saturation=0.95,colorbalance=rs=0.08:gs=0.02")
        elif eff_color == "clean":
            filters.append("eq=contrast=1.0:saturation=1.0")
        elif eff_color == "vibrant":
            filters.append("eq=contrast=1.1:saturation=1.25,colorbalance=rs=0.02:gs=-0.02")
        else:
            filters.append("eq=contrast=1.0:saturation=1.0")

        if film_grain:
            filters.append("noise=alls=8:allf=t")

        # Zoom via zoompan (only when motion enabled and duration > 1)
        if eff_motion in ("zoom", "slow_zoom", "dynamic_punch_in") and duration > 1.0:
            # zoompan operates on frames; we use a linear zoom from 1.0 to eff_zoom
            # d = number of frames; use fps=30 and zoompan d=duration*30
            fps_zoom = 30
            frames = int(duration * fps_zoom)
            filters.append(
                f"zoompan=z='min(zoom+{eff_zoom - 1.0:.4f}, {eff_zoom})':"
                f"d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"s={target_w}x{target_h}:fps={fps_zoom}"
            )

        # Captions via drawtext (fast)
        caption_text = clip_hook or (clip_text[:100] if clip_text else "")
        if burn_captions and caption_text:
            # Escape for drawtext
            safe = (
                caption_text.replace("\\", "\\\\")
                .replace("'", "\\\\'")
                .replace(":", "\\\\:")
                .replace("[", "\\\\[")
                .replace("]", "\\\\]")
            )
            filters.append(
                f"drawtext=text='{safe}':fontcolor=white:fontsize=44:"
                f"fontfile='Arial.ttf':x=(w-text_w)/2:y=(h-text_h*1.35):"
                f"shadowcolor=black:shadowx=2:shadowy=2:enable='between(t,0,{duration:.3f})'"
            )

        # Optional bottom progress bar overlay
        if add_progress_bar and duration > 2.0:
            # Simple static bar at bottom
            r, g, b = bar_color
            filters.append(
                f"drawbox=x=0:y={target_h - 6}:w={int(target_w * min(duration / max(duration, 0.001), 1.0))}:h=6:"
                f"color=rgb({r},{g},{b}):t=fill"
            )

        filter_complex = ",".join(filters)

        # ── Audio filter ──
        audio_filter = "loudnorm=I=-14:LRA=11:TP=-1.5" if (loudness_norm or audio_enhance) else "anull"

        # ── Run FFmpeg ──
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start_s),
            "-to", str(end_s),
            "-i", input_video_path,
            "-vf", filter_complex,
            "-af", audio_filter,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(out_file),
        ]

        if progress_callback:
            progress_callback(f"Encoding via FFmpeg ({target_w}x{target_h}, ultrafast)…")

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode != 0:
            if progress_callback:
                progress_callback("Complex filters failed — trying simple render…")
            # Fallback: simple crop+scale, no zoom/grade
            cmd_simple = [
                "ffmpeg", "-y",
                "-ss", str(start_s),
                "-to", str(end_s),
                "-i", input_video_path,
                "-vf", f"crop={crop_w}:{crop_h}:{x}:{y},scale={target_w}:{target_h}:flags=bicubic",
                "-af", audio_filter,
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart",
                str(out_file),
            ]
            result = subprocess.run(cmd_simple, capture_output=True, text=True, timeout=300)
            if result.returncode != 0:
                raise RuntimeError(f"FFmpeg render failed: {result.stderr[-800:]}")

        if progress_callback:
            progress_callback(f"Render complete: {out_file.name} ({duration:.1f}s)")

        return out_file

    finally:
        if temp_download and temp_download.exists():
            try:
                temp_download.unlink()
            except Exception:
                pass