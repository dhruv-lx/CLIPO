"""
Unit tests for Clipo AI package.
Tests timestamp math, filename sanitization, JSON parsing, ASS subtitle generation,
filter graph synthesis, and configuration management.
"""

import pytest
from pathlib import Path
from clipo.audio import ts_to_sec, sec_to_ts, normalise_ts, sanitize_filename
from clipo.ai import parse_clips_json, merge_overlapping_clips
from clipo.config import Config
from clipo.effects import generate_ass_subtitles, build_ffmpeg_filter_complex, format_ass_time


def test_timestamp_conversions():
    assert ts_to_sec("00:01:30") == 90.0
    assert ts_to_sec("01:30") == 90.0
    assert ts_to_sec("45") == 45.0
    assert sec_to_ts(90.0) == "00:01:30"
    assert normalise_ts("1:30") == "00:01:30"


def test_sanitize_filename():
    sanitized = sanitize_filename("https://youtube.com/watch?v=123")
    assert "watch_v_123" in sanitized
    assert sanitize_filename("AI <Life> & *Tricks*") == "AI _Life_ _ _Tricks"


def test_parse_clips_json_with_effects_and_keywords():
    raw_json = """
    ```json
    [
      {
        "start": "00:00:10",
        "end": "00:00:45",
        "title": "Insane AI Feature",
        "hook": "Wait until you see this",
        "virality_score": 96,
        "category": "Contrarian",
        "summary": "High curiosity and controversial hook.",
        "recommended_effect": "punch_zoom",
        "visual_mood": "High-Energy Hook",
        "caption_highlight_keywords": ["INSANE", "FEATURE", "AI"]
      }
    ]
    ```
    """
    clips = parse_clips_json(raw_json)
    assert len(clips) == 1
    assert clips[0]["title"] == "Insane AI Feature"
    assert clips[0]["virality_score"] == 96
    assert clips[0]["start"] == "00:00:10"
    assert clips[0]["recommended_effect"] == "punch_zoom"
    assert clips[0]["visual_mood"] == "High-Energy Hook"
    assert "INSANE" in clips[0]["caption_highlight_keywords"]


def test_merge_overlapping_clips():
    clips = [
        {"start": "00:01:00", "end": "00:01:35", "title": "Clip A", "virality_score": 85},
        {"start": "00:01:02", "end": "00:01:40", "title": "Clip B", "virality_score": 92},
        {"start": "00:05:00", "end": "00:05:40", "title": "Clip C", "virality_score": 88},
    ]
    merged = merge_overlapping_clips(clips, threshold_sec=5.0)
    assert len(merged) == 2
    assert merged[0]["title"] == "Clip B"
    assert merged[0]["virality_score"] == 92


def test_config_gemini_and_defaults():
    cfg = Config()
    assert cfg.target_width == 1080
    assert cfg.target_height == 1920
    assert cfg.ai_provider in ("gemini", "groq")
    assert cfg.video_layout == "blur_bg"
    assert cfg.caption_style == "hormozi"
    assert cfg.visual_effect == "smart_auto"


def test_format_ass_time():
    assert format_ass_time(0.0) == "0:00:00.00"
    assert format_ass_time(65.25) == "0:01:05.25"
    assert format_ass_time(3600.0) == "1:00:00.00"


def test_generate_ass_subtitles(tmp_path):
    segments = [
        {
            "start": 10.0,
            "end": 15.0,
            "text": "This is a life changing discovery",
            "words": [
                {"word": "This", "start": 10.0, "end": 10.5},
                {"word": "is", "start": 10.5, "end": 11.0},
                {"word": "a", "start": 11.0, "end": 11.3},
                {"word": "life", "start": 11.3, "end": 12.0},
                {"word": "changing", "start": 12.0, "end": 13.0},
                {"word": "discovery", "start": 13.0, "end": 14.5},
            ]
        }
    ]
    out_ass = tmp_path / "test_subs.ass"
    generate_ass_subtitles(
        segments=segments,
        clip_start_sec=10.0,
        clip_end_sec=15.0,
        output_ass_path=out_ass,
        style="hormozi",
        highlight_keywords=["DISCOVERY", "LIFE"]
    )
    assert out_ass.exists()
    content = out_ass.read_text(encoding="utf-8")
    assert "[Script Info]" in content
    assert "PlayResX: 1080" in content
    assert "ViralMain" in content
    assert "Dialogue:" in content


def test_build_ffmpeg_filter_complex():
    filter_str, last_stage = build_ffmpeg_filter_complex(
        input_video_w=1920,
        input_video_h=1080,
        clip_duration=30.0,
        layout="blur_bg",
        visual_effect="punch_zoom",
        show_progress_bar=True,
    )
    assert "boxblur" in filter_str
    assert "crop" in filter_str
    assert "drawbox" in filter_str
    assert last_stage == "[v_final]"
