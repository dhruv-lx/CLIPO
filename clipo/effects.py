"""
Advanced Visual Effects, Color Grading, Layout Framing & Viral Captions Engine.
Provides Alex Hormozi style animated subtitles, cinematic blurred backgrounds,
punch zooms, and professional color grading via hardware-accelerated FFmpeg.
"""

import os
import re
from pathlib import Path
from typing import Optional


def format_ass_time(seconds: float) -> str:
    """Format seconds into ASS subtitle timestamp format: H:MM:SS.cs (centiseconds)."""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass_subtitles(
    segments: list[dict],
    clip_start_sec: float,
    clip_end_sec: float,
    output_ass_path: Path,
    style: str = "hormozi",
    highlight_keywords: Optional[list[str]] = None,
    font_size: int = 54,
    margin_v: int = 520,
) -> Path:
    """
    Generate Advanced SubStation Alpha (.ass) subtitle file with flicker-free,
    continuous word-level highlight for the exact clip range.

    Styles:
      - 'hormozi': Viral bold uppercase font with vibrant yellow/green word highlight and heavy 8px black stroke.
      - 'neon': Cyberpunk Neon Cyan font with glowing magenta outline.
      - 'clean': Crisp white bold font with elegant drop shadow.
    """
    output_ass_path = Path(output_ass_path).resolve()
    output_ass_path.parent.mkdir(parents=True, exist_ok=True)

    keywords = set([k.lower().strip() for k in (highlight_keywords or []) if k.strip()])

    # ASS Header & Styles definition (1080x1920 Canvas)
    if style == "neon":
        primary_color = "&H00FFFF00"
        highlight_color = "&H0000FFFF"  # Yellow
        outline_color = "&H00800080"
        back_color = "&H80000000"
        font_name = "Arial Black"
        f_size = font_size or 50
        outline_width = 7.0
        shadow_dist = 4.0
        m_v = margin_v or 500
    elif style == "clean":
        primary_color = "&H00FFFFFF"
        highlight_color = "&H0000E5FF"  # Soft gold
        outline_color = "&H00101010"
        back_color = "&H60000000"
        font_name = "Arial Black"
        f_size = font_size or 48
        outline_width = 6.0
        shadow_dist = 3.0
        m_v = margin_v or 500
    else:  # 'hormozi' signature viral style
        primary_color = "&H00FFFFFF"
        highlight_color = "&H0000F5FF"  # Bright Yellow in BGR hex: Blue=00, Green=F5, Red=FF
        accent_color = "&H0000FF7F"     # Spring Green
        outline_color = "&H00000000"    # Solid Black Heavy Outline
        back_color = "&HB0000000"       # Deep drop shadow
        font_name = "Arial Black"
        f_size = font_size or 54        # Large, punchy, high-impact font
        outline_width = 8.0             # 8px solid outline so it pops on any background
        shadow_dist = 4.5
        m_v = margin_v or 520           # Positioned perfectly in the lower-third sweet spot

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ViralMain,{font_name},{f_size},{primary_color},&H000000FF,{outline_color},{back_color},-1,0,0,0,100,100,1.2,0,1,{outline_width},{shadow_dist},2,60,60,{m_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []

    # Filter segments within clip duration
    all_words = []
    for s in segments:
        s_start = float(s["start"])
        s_end = float(s["end"])
        if s_end <= clip_start_sec or s_start >= clip_end_sec:
            continue

        words = s.get("words", [])
        if not words:
            raw = s.get("text", "").split()
            dur = max(0.1, s_end - s_start)
            w_dur = dur / max(len(raw), 1)
            for i, w in enumerate(raw):
                w_s = s_start + i * w_dur
                words.append({"word": w, "start": w_s, "end": w_s + w_dur})

        for w in words:
            w_s = float(w["start"])
            w_e = float(w["end"])
            rel_s = max(0.0, w_s - clip_start_sec)
            rel_e = max(rel_s + 0.1, w_e - clip_start_sec)
            clip_dur = clip_end_sec - clip_start_sec
            if rel_s < clip_dur:
                all_words.append({
                    "word": str(w["word"]).strip(),
                    "start": rel_s,
                    "end": min(rel_e, clip_dur)
                })

    # Group words into punchy 2-word bursts (Hormozi style)
    CHUNK_SIZE = 2
    chunks = []
    for i in range(0, len(all_words), CHUNK_SIZE):
        chunks.append(all_words[i:i + CHUNK_SIZE])

    # Build continuous, flicker-free subtitle intervals
    for c_idx, chunk in enumerate(chunks):
        if not chunk:
            continue

        # Determine start of next chunk so there are zero flickers between words
        next_chunk_start = chunks[c_idx + 1][0]["start"] if c_idx + 1 < len(chunks) else chunk[-1]["end"] + 0.4
        chunk_overall_end = max(chunk[-1]["end"], min(next_chunk_start, chunk[-1]["end"] + 0.5))

        for active_idx, target_word in enumerate(chunk):
            sub_start = target_word["start"]
            # Active word stays highlighted until next word starts (or until chunk ends)
            if active_idx + 1 < len(chunk):
                sub_end = max(sub_start + 0.15, chunk[active_idx + 1]["start"])
            else:
                sub_end = chunk_overall_end

            if sub_end <= sub_start:
                sub_end = sub_start + 0.3

            t_start_str = format_ass_time(sub_start)
            t_end_str = format_ass_time(sub_end)

            line_parts = []
            for j, w in enumerate(chunk):
                raw_w = w["word"].upper()
                clean_w = re.sub(r'[^A-Z0-9]', '', raw_w.upper())
                is_keyword = clean_w.lower() in keywords

                if j == active_idx:
                    # Highlight active spoken word with slight scale pop
                    hl_col = accent_color if is_keyword and style == "hormozi" else highlight_color
                    line_parts.append(f"{{\\c{hl_col}\\fscx112\\fscy112}}{raw_w}{{\\rViralMain}}")
                elif is_keyword:
                    # Accent keyword in phrase
                    line_parts.append(f"{{\\c{highlight_color}}}{raw_w}{{\\rViralMain}}")
                else:
                    line_parts.append(raw_w)

            full_line = " ".join(line_parts)
            events.append(f"Dialogue: 0,{t_start_str},{t_end_str},ViralMain,,0,0,0,,{full_line}")

    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write(ass_header)
        f.write("\n".join(events) + "\n")

    return output_ass_path


def build_ffmpeg_filter_complex(
    input_video_w: int,
    input_video_h: int,
    clip_duration: float,
    layout: str = "blur_bg",
    visual_effect: str = "smart_auto",
    ass_subtitle_path: Optional[Path] = None,
    show_progress_bar: bool = True,
    bar_color_hex: str = "FF3B30",
    bar_height: int = 10,
) -> tuple[str, str]:
    """
    Build an ultra-optimized, high-performance FFmpeg filter_complex string.
    Includes 15x faster downscaled blur background rendering.
    """
    filters = []

    # 1. LAYOUT FRAMING (Target 1080x1920)
    if layout == "crop":
        filters.append(
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[v_framed]"
        )
    elif layout == "original":
        filters.append(
            "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black[v_framed]"
        )
    else:  # "blur_bg" (Ultra-Fast 15x Downscaled Blurred Background)
        filters.append(
            "[0:v]split=2[v_bg_in][v_fg_in];"
            "[v_bg_in]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=8:2,scale=1080:1920,eq=brightness=-0.16:saturation=1.1[v_bg];"
            "[v_fg_in]scale=1080:1920:force_original_aspect_ratio=decrease[v_fg];"
            "[v_bg][v_fg]overlay=(W-w)/2:(H-h)/2[v_framed]"
        )

    last_stage = "[v_framed]"

    # 2. DYNAMIC HOOK ZOOM (Punch zoom first 1.8s to grab scroll retention)
    if visual_effect in ("punch_zoom", "hook_zoom", "smart_auto"):
        zoom_filter = (
            f"{last_stage}crop=w='iw/if(lte(t,1.6),1.10-0.10*(t/1.6),1.0)':"
            f"h='ih/if(lte(t,1.6),1.10-0.10*(t/1.6),1.0)':"
            f"x='(iw-ow)/2':y='(ih-oh)/2',scale=1080:1920[v_zoomed]"
        )
        filters.append(zoom_filter)
        last_stage = "[v_zoomed]"

    # 3. COLOR GRADING / VISUAL ENHANCEMENT
    if visual_effect in ("vibrant_contrast", "smart_auto"):
        color_filter = (
            f"{last_stage}eq=contrast=1.12:saturation=1.20:brightness=0.01,"
            f"unsharp=5:5:0.6:5:5:0.0[v_colored]"
        )
        filters.append(color_filter)
        last_stage = "[v_colored]"
    elif visual_effect == "cinematic_warm":
        color_filter = (
            f"{last_stage}colorbalance=rs=0.06:gs=0.02:bs=-0.06,"
            f"eq=contrast=1.10:saturation=1.05[v_colored]"
        )
        filters.append(color_filter)
        last_stage = "[v_colored]"

    # 4. BURN-IN SUBTITLES (Using FFmpeg ASS filter with safe path escaping)
    if ass_subtitle_path and Path(ass_subtitle_path).exists():
        safe_ass_path = str(Path(ass_subtitle_path).resolve()).replace("\\", "/")
        # Escape colons and single quotes for ffmpeg filter arguments
        safe_ass_path = safe_ass_path.replace(":", "\\:").replace("'", "'\\''")
        sub_filter = f"{last_stage}ass='{safe_ass_path}'[v_sub]"
        filters.append(sub_filter)
        last_stage = "[v_sub]"

    # 5. DYNAMIC ANIMATED PROGRESS BAR
    if show_progress_bar and clip_duration > 2.0:
        bar_col = f"0x{bar_color_hex}@0.95" if not bar_color_hex.startswith("0x") else bar_color_hex
        bar_filter = (
            f"{last_stage}drawbox=x=0:y=ih-{bar_height}:"
            f"w='min(iw, iw*(t/{clip_duration:.2f}))':h={bar_height}:color={bar_col}:t=fill[v_final]"
        )
        filters.append(bar_filter)
        last_stage = "[v_final]"

    final_filter_str = ";\n".join(filters)
    return final_filter_str, last_stage
