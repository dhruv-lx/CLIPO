"""
get_timestamps.py — scan video audio, find viral clips via Gemini / Groq AI, save to clip_data.json
Reads API key securely from .env.
"""

import os
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

import clipo
from clipo.config import default_config


def main():
    url = input("Video URL or file path: ").strip()
    if not url:
        print("No URL or file provided.")
        sys.exit(1)

    provider = default_config.effective_provider
    api_key = default_config.gemini_api_key if provider == "gemini" else default_config.groq_api_key
    model = default_config.gemini_model if provider == "gemini" else default_config.groq_model

    if not api_key or "your_" in api_key:
        print(f"Error: Please set {provider.upper()}_API_KEY in your .env file or environment.")
        sys.exit(1)

    print(f"🎙️ Extracting audio and transcribing from: {url}…")
    cache_dir = ROOT_DIR / ".cache"
    cache_dir.mkdir(exist_ok=True)

    audio_path = clipo.download_audio(url, output_dir=cache_dir)
    try:
        segments = clipo.transcribe_audio(audio_path, model_name=default_config.whisper_model)
        print(f"Transcribed {len(segments)} spoken segments.")

        srt_path = ROOT_DIR / "examples" / "full_transcript.srt"
        clipo.save_srt(segments, srt_path)
        print(f"Saved transcript to {srt_path}")

        print(f"🤖 Evaluating viral hooks with {provider.upper()} ({model})…")
        clips = clipo.find_viral_clips(
            segments=segments,
            provider=provider,
            api_key=api_key,
            model=model,
        )

        data = {"url": url, "provider": provider, "model": model, "clips": clips}
        json_path = ROOT_DIR / "examples" / "clip_data.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        print(f"\n✨ Successfully found {len(clips)} viral clip(s) and saved to {json_path}!")
        for i, c in enumerate(clips, 1):
            print(f"  [{i}] {c.get('title')} ({c['start']} -> {c['end']}) - Score: {c.get('virality_score', 'N/A')}/100")
            print(f"      Hook: \"{c.get('hook', '')}\"")
            print(f"      Effect: {c.get('recommended_effect', 'punch_zoom')} | Mood: {c.get('visual_mood', 'Viral')}")

    finally:
        if audio_path.exists():
            try:
                audio_path.unlink()
            except Exception:
                pass


if __name__ == "__main__":
    main()
