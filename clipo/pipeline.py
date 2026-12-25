"""
Autonomous End-to-End Viral Video Clipping Pipeline.
Combines:
  1. Audio Extraction & 1080p/4K Video Downloading
  2. Whisper Speech-to-Text with word-level timestamps
  3. Google Gemini (Free) / Groq AI viral hook & effect intelligence
  4. Alex Hormozi animated captions, cinematic blurred background framing & FFmpeg rendering
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .config import Config, default_config
from .audio import download_audio, transcribe_audio, save_srt, sanitize_filename
from .ai import find_viral_clips
from .video import cut_clip, download_source_video


@dataclass
class ClipPipelineResult:
    source: str
    transcript_srt: Optional[Path] = None
    clip_data_json: Optional[Path] = None
    clips: list[dict] = field(default_factory=list)
    rendered_files: list[Path] = field(default_factory=list)


def run_pipeline(
    source: str,
    config: Optional[Config] = None,
    render_videos: bool = True,
    progress_callback: Optional[Callable[[str, float], None]] = None,
) -> ClipPipelineResult:
    """
    Run full autonomous viral clipping workflow.
    `progress_callback` receives (status_message, percent_progress 0.0 to 1.0).
    """
    cfg = config or default_config
    result = ClipPipelineResult(source=source)

    def notify(msg: str, pct: float):
        if progress_callback:
            progress_callback(msg, pct)
        else:
            print(f"[{int(pct*100)}%] {msg}")

    # Step 1: Download or extract audio (0% - 15%)
    notify("Extracting audio from source…", 0.05)
    audio_path = download_audio(
        source=source,
        output_dir=cfg.cache_dir,
        progress_callback=lambda m: notify(m, 0.10),
    )

    try:
        # Step 2: Transcribe audio with Whisper (15% - 40%)
        notify(f"Transcribing audio with Whisper ({cfg.whisper_model}) + word timestamps…", 0.15)
        segments = transcribe_audio(
            audio_path=audio_path,
            model_name=cfg.whisper_model,
            gemini_api_key=cfg.gemini_api_key,
            progress_callback=lambda m: notify(m, 0.25),
        )

        if not segments:
            raise RuntimeError("Transcription produced 0 segments. Check audio source.")

        # Save SRT subtitle
        srt_path = cfg.output_dir / f"transcript_{sanitize_filename(source)}.srt"
        save_srt(segments, srt_path)
        result.transcript_srt = srt_path
        notify(f"Saved subtitle transcript: {srt_path.name}", 0.40)

        # Step 3: AI Viral Hook & Effect Detection via Gemini or Groq (40% - 60%)
        active_provider = cfg.effective_provider
        active_key = cfg.gemini_api_key if active_provider == "gemini" else cfg.groq_api_key
        active_model = cfg.gemini_model if active_provider == "gemini" else cfg.groq_model

        if not active_key:
            raise ValueError(
                f"Missing API key for {active_provider.upper()}! "
                "Please configure your free Gemini or Groq API key in Settings."
            )

        notify(f"Analyzing transcript with {active_provider.upper()} AI for viral hooks & effects…", 0.45)

        clips = find_viral_clips(
            segments=segments,
            provider=active_provider,
            api_key=active_key,
            model=active_model,
            chunk_minutes=cfg.chunk_minutes,
            min_duration=cfg.min_clip_duration,
            max_duration=cfg.max_clip_duration,
            progress_callback=lambda m: notify(m, 0.52),
        )

        result.clips = clips
        json_path = cfg.output_dir / f"clips_{sanitize_filename(source)}.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({
                "source": source,
                "provider": active_provider,
                "model": active_model,
                "clips": clips
            }, f, indent=2, ensure_ascii=False)
        result.clip_data_json = json_path
        notify(f"Discovered {len(clips)} viral hook(s) with AI recommended effects!", 0.60)

        # Step 4: Video Cutting, Animated Hormozi Captions & Rendering (60% - 100%)
        if render_videos and clips:
            total_clips = len(clips)
            
            # Pre-download full video once if URL to avoid downloading repeatedly per clip
            cached_source = source
            is_url = not Path(source).exists()
            temp_dl = None
            if is_url:
                notify("Pre-downloading master high-resolution video stream…", 0.62)
                temp_dl = download_source_video(
                    url=source,
                    output_dir=cfg.cache_dir,
                    quality=cfg.video_quality,
                    progress_callback=lambda m: notify(m, 0.64)
                )
                cached_source = str(temp_dl)

            try:
                for idx, clip in enumerate(clips, 1):
                    pct_start = 0.65 + (0.33 * ((idx - 1) / total_clips))
                    clip_title = clip.get("title", f"Clip_{idx}")
                    out_name = f"clip_{idx:02d}_{sanitize_filename(clip_title)[:25]}.mp4"
                    out_path = cfg.output_dir / out_name

                    # Use AI recommended effect if set to smart_auto
                    effect_to_use = (
                        clip.get("recommended_effect", "punch_zoom")
                        if cfg.visual_effect == "smart_auto"
                        else cfg.visual_effect
                    )

                    notify(
                        f"Rendering clip {idx}/{total_clips}: {clip_title} (Effect: {effect_to_use})…",
                        pct_start
                    )

                    try:
                        rendered = cut_clip(
                            source_file_or_url=cached_source,
                            start=clip["start"],
                            end=clip["end"],
                            output_path=out_path,
                            aspect_ratio="9:16",
                            layout=cfg.video_layout,
                            visual_effect=effect_to_use,
                            caption_style=cfg.caption_style,
                            font_size=cfg.caption_font_size,
                            margin_v=cfg.caption_margin_v,
                            segments=segments,
                            highlight_keywords=clip.get("caption_highlight_keywords", []),
                            add_progress_bar=cfg.show_progress_bar,
                            bar_color_hex="FF3B30",
                            quality=cfg.video_quality,
                            progress_callback=lambda m: notify(f"[{idx}/{total_clips}] {m}", pct_start),
                        )
                        result.rendered_files.append(rendered)
                        clip["rendered_path"] = str(rendered)
                    except Exception as clip_err:
                        notify(f"⚠️ Clip {idx} skipped: {clip_err}", pct_start)

                # Update JSON with rendered paths
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump({
                        "source": source,
                        "provider": active_provider,
                        "model": active_model,
                        "clips": clips
                    }, f, indent=2, ensure_ascii=False)

            finally:
                if temp_dl and temp_dl.exists():
                    try:
                        temp_dl.unlink()
                    except Exception:
                        pass

        notify("✨ Pipeline complete! All viral clips are rendered and ready.", 1.0)
        return result

    finally:
        # Cleanup temp audio
        if audio_path.exists():
            try:
                audio_path.unlink()
            except Exception:
                pass
