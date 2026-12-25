"""
Audio extraction, download, and Whisper transcription engine.
Supports word-level timestamps for viral animated subtitles (Hormozi style).
Patched for PyAV 14+/19+ and Windows Application Control (AppLocker/Device Guard) safe execution.
Includes Google Gemini Multimodal Audio Transcription fallback.
"""

import os
import re
import sys
import json
import subprocess
from pathlib import Path
from typing import Callable, Optional

# Fix PyAV 14.x/19.x metadata_errors compatibility with faster-whisper
try:
    import av
    if hasattr(av, "open"):
        _orig_av_open = av.open
        def _safe_av_open(*args, **kwargs):
            kwargs.pop("metadata_errors", None)
            return _orig_av_open(*args, **kwargs)
        av.open = _safe_av_open
except Exception:
    pass


def sanitize_filename(name: str) -> str:
    """Sanitize arbitrary strings for safe use as filenames without quotes or illegal characters."""
    cleaned = re.sub(r'https?://(?:www\.)?', '', name)
    cleaned = re.sub(r'[\'"`\\/*?:"<>|&=#%@+^~()\[\]]', '_', cleaned)
    return cleaned[:60].strip("._ ")


def ts_to_sec(ts: str) -> float:
    """Convert 'HH:MM:SS' or 'MM:SS' or seconds string to float seconds."""
    parts = [float(p) for p in str(ts).strip().split(":")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]


def sec_to_ts(seconds: float, include_ms: bool = False) -> str:
    """Format seconds into HH:MM:SS or HH:MM:SS,mmm string."""
    seconds = max(0.0, float(seconds))
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    if include_ms:
        ms = int((seconds - int(seconds)) * 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    return f"{h:02d}:{m:02d}:{s:02d}"


def normalise_ts(ts: str) -> str:
    """Ensure timestamp string is always formatted as HH:MM:SS."""
    return sec_to_ts(ts_to_sec(ts))


def download_audio(
    source: str,
    output_dir: Optional[Path] = None,
    audio_format: str = "m4a",
    progress_callback: Optional[Callable[[str], None]] = None,
) -> Path:
    """
    Download audio stream from YouTube URL or extract audio from local video file.
    Returns path to the downloaded/extracted audio file.
    """
    if progress_callback:
        progress_callback("Extracting audio from source…")

    target_dir = Path(output_dir) if output_dir else Path.cwd()
    target_dir.mkdir(parents=True, exist_ok=True)

    source_path = Path(source)
    is_url = not source_path.exists()

    if is_url:
        out_name = f"__audio_{sanitize_filename(source)}_{os.getpid()}.{audio_format}"
        out_path = target_dir / out_name

        cmd = [
            sys.executable, "-m", "yt_dlp",
            "-f", "bestaudio[ext=m4a]/bestaudio/best",
            "--extract-audio",
            "--audio-format", audio_format,
            "-o", str(out_path),
            "--no-playlist",
            "--quiet",
            "--no-warnings",
            source,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            subprocess.run(["yt-dlp", "-f", "bestaudio/best", "-x", "-o", str(out_path), source], check=True)

        if not out_path.exists():
            matches = list(target_dir.glob(f"__audio_{sanitize_filename(source)}_{os.getpid()}.*"))
            if matches:
                return matches[0]
            raise FileNotFoundError(f"Failed to find downloaded audio at {out_path}")
        return out_path
    else:
        out_path = target_dir / f"__audio_{source_path.stem}_{os.getpid()}.{audio_format}"
        cmd = [
            "ffmpeg", "-y", "-i", str(source_path),
            "-vn", "-acodec", "aac", "-ar", "16000", "-ac", "1",
            str(out_path)
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return out_path


def _interpolate_words(text: str, start: float, end: float) -> list[dict]:
    """Helper to synthesize word-level timestamps when model provides only segment boundaries."""
    raw_words = text.strip().split()
    if not raw_words:
        return []
    dur = max(0.1, end - start)
    w_dur = dur / len(raw_words)
    result = []
    for i, w in enumerate(raw_words):
        w_start = start + (i * w_dur)
        w_end = w_start + w_dur
        result.append({
            "word": w,
            "start": round(w_start, 2),
            "end": round(w_end, 2)
        })
    return result


def transcribe_with_gemini(
    audio_path: Path,
    api_key: str,
    model: str = "gemini-2.5-flash",
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[dict]:
    """Transcribe audio using Google Gemini Multimodal Audio (100% Free Cloud Fallback)."""
    if not api_key:
        return []
    try:
        if progress_callback:
            progress_callback(f"Transcribing audio with Google Gemini Free AI ({model})…")

        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        uploaded = client.files.upload(file=str(audio_path))

        prompt = """Listen carefully to this audio and generate a full transcription.
Return a valid JSON array of segments with start (in seconds), end (in seconds), and text.
Keep each segment under 6 seconds for optimal short-form pacing.
Example format:
[
  {"start": 0.0, "end": 3.8, "text": "Welcome to today's episode."}
]
"""
        response = client.models.generate_content(
            model=model,
            contents=[uploaded, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )

        raw = (response.text or "").strip()
        data = json.loads(raw)
        if isinstance(data, dict) and "segments" in data:
            data = data["segments"]

        segments = []
        for item in data:
            s_val = float(item.get("start", 0.0))
            e_val = float(item.get("end", s_val + 2.5))
            txt = str(item.get("text", "")).strip()
            if txt:
                segments.append({
                    "start": s_val,
                    "end": e_val,
                    "text": txt,
                    "words": _interpolate_words(txt, s_val, e_val),
                })
        return segments
    except Exception as ex:
        if progress_callback:
            progress_callback(f"Gemini transcription notice: {ex}")
        return []


def transcribe_audio(
    audio_path: Path,
    model_name: str = "base",
    gemini_api_key: Optional[str] = None,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[dict]:
    """
    Transcribe audio file into timestamped segments with word-level timestamps:
    [
        {
            "start": float,
            "end": float,
            "text": str,
            "words": [{"word": str, "start": float, "end": float}, ...]
        },
        ...
    ]
    Priority:
      1. Local faster-whisper (CPU int8, zero torch DLL dependency, avoids AppLocker WinError 4551)
      2. Google Gemini Multimodal Audio (Cloud 100% Free fallback)
      3. openai-whisper (if torch is permitted)
    """
    audio_str = str(audio_path)
    if progress_callback:
        progress_callback(f"Transcribing audio with Whisper ({model_name})…")

    segments = []

    # 1. Try faster-whisper on CPU (Safe from PyTorch DLL blocking)
    try:
        from faster_whisper import WhisperModel
        fw_model = WhisperModel(model_name, device="cpu", compute_type="int8")
        raw_segments, info = fw_model.transcribe(audio_str, beam_size=5, word_timestamps=True)
        for s in raw_segments:
            seg_words = []
            if hasattr(s, "words") and s.words:
                for w in s.words:
                    seg_words.append({
                        "word": w.word.strip(),
                        "start": round(float(w.start), 2),
                        "end": round(float(w.end), 2)
                    })
            if not seg_words:
                seg_words = _interpolate_words(s.text, float(s.start), float(s.end))

            segments.append({
                "start": float(s.start),
                "end": float(s.end),
                "text": s.text.strip(),
                "words": seg_words
            })
        if segments:
            return segments
    except Exception as e_fw:
        if progress_callback:
            progress_callback(f"faster-whisper CPU note: {e_fw}. Trying fallbacks…")

    # 2. Try Gemini Multimodal Transcription if key available
    if gemini_api_key:
        gem_segments = transcribe_with_gemini(
            audio_path=audio_path,
            api_key=gemini_api_key,
            progress_callback=progress_callback,
        )
        if gem_segments:
            return gem_segments

    # 3. Fallback to standard openai-whisper (guarded against WinError 4551 AppLocker block)
    try:
        import whisper
        w_model = whisper.load_model(model_name)
        result = w_model.transcribe(audio_str, word_timestamps=True, verbose=False)
        for s in result.get("segments", []):
            seg_words = []
            if "words" in s and s["words"]:
                for w in s["words"]:
                    seg_words.append({
                        "word": w.get("word", "").strip(),
                        "start": round(float(w.get("start", s["start"])), 2),
                        "end": round(float(w.get("end", s["end"])), 2)
                    })
            if not seg_words:
                seg_words = _interpolate_words(s.get("text", ""), float(s["start"]), float(s["end"]))

            segments.append({
                "start": float(s["start"]),
                "end": float(s["end"]),
                "text": s["text"].strip(),
                "words": seg_words
            })
        if segments:
            return segments
    except Exception as e_w:
        # If both faster-whisper and torch failed, and no Gemini key yet, raise informative guidance
        raise RuntimeError(
            f"Local Whisper speech-to-text was blocked by Windows Device Guard / PyTorch policy: {e_w}\n"
            f"Solution: Please provide your free Google Gemini API Key in 'Studio Settings' tab, "
            f"and Clipo AI will transcribe the audio for 100% free with zero DLL dependency!"
        )

    return segments


def chunk_segments(segments: list[dict], chunk_seconds: float = 300.0) -> list[list[dict]]:
    """Group segments into time chunks (e.g. 5 minutes) to fit LLM token contexts."""
    chunks = []
    current: list[dict] = []
    chunk_start = 0.0

    for seg in segments:
        if seg["end"] - chunk_start > chunk_seconds and current:
            chunks.append(current)
            current = []
            chunk_start = seg["start"]
        current.append(seg)

    if current:
        chunks.append(current)
    return chunks


def build_chunk_text(segments: list[dict]) -> str:
    """Format segments into lines with timestamps for the LLM prompt."""
    lines = []
    for seg in segments:
        lines.append(f"[{sec_to_ts(seg['start'])}] {seg['text']}")
    return "\n".join(lines)


def save_srt(segments: list[dict], path: Path):
    """Export segments as standard SRT subtitle file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(segments, 1):
            s_ts = sec_to_ts(seg["start"], include_ms=True)
            e_ts = sec_to_ts(seg["end"], include_ms=True)
            text = seg["text"].strip()
            f.write(f"{i}\n{s_ts} --> {e_ts}\n{text}\n\n")
