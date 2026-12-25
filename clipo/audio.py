"""
Audio extraction, download, and Whisper transcription engine.
Supports both faster-whisper (GPU/CPU optimized) and openai-whisper with seamless fallback.
"""

import os
import re
import sys
import subprocess
from pathlib import Path
from typing import Callable, Optional


def sanitize_filename(name: str) -> str:
    """Sanitize arbitrary strings for safe use as filenames."""
    cleaned = re.sub(r'https?://(?:www\.)?', '', name)
    cleaned = re.sub(r'[\\/*?:"<>|&=]', '_', cleaned)
    return cleaned[:80].strip("._ ")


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

        # Try multiple yt-dlp strategies for robustness against YouTube bot detection
        attempts = [
            # Attempt 1: Python module with m4a-specific format
            [
                sys.executable, "-m", "yt_dlp",
                "-f", "bestaudio[ext=m4a]/bestaudio",
                "--extract-audio",
                "--audio-format", audio_format,
                "-o", str(out_path),
                "--no-playlist", "--quiet", "--no-warnings",
                "--geo-bypass", "--no-check-certificate",
                source,
            ],
            # Attempt 2: Python module with any best audio
            [
                sys.executable, "-m", "yt_dlp",
                "-f", "bestaudio/best",
                "--extract-audio",
                "--audio-format", audio_format,
                "-o", str(out_path),
                "--no-playlist", "--quiet", "--no-warnings",
                "--geo-bypass", "--no-check-certificate",
                source,
            ],
            # Attempt 3: Direct yt-dlp binary
            [
                "yt-dlp", "-f", "bestaudio/best", "-x",
                "--audio-format", audio_format,
                "-o", str(out_path),
                "--no-playlist", "--quiet", "--no-warnings",
                "--geo-bypass", "--no-check-certificate",
                source,
            ],
        ]

        last_error = None
        for attempt_idx, cmd in enumerate(attempts, 1):
            if progress_callback:
                progress_callback(f"Downloading audio (attempt {attempt_idx}/3)…")
            res = subprocess.run(cmd, capture_output=True, text=True)
            if res.returncode == 0:
                break
            last_error = res.stderr[-500:] if res.stderr else f"Exit code {res.returncode}"
        else:
            # All attempts failed
            if not out_path.exists():
                matches = list(target_dir.glob(f"__audio_{sanitize_filename(source)}_{os.getpid()}.*"))
                if matches:
                    return matches[0]
                raise RuntimeError(
                    f"YouTube audio download failed after 3 attempts. Last error: {last_error}\n"
                    f"Tip: Try 'pip install -U yt-dlp' or use a local video file instead."
                )

        if not out_path.exists():
            # Sometimes yt-dlp adjusts extension, search matching prefix
            matches = list(target_dir.glob(f"__audio_{sanitize_filename(source)}_{os.getpid()}.*"))
            if matches:
                return matches[0]
            raise FileNotFoundError(f"Failed to find downloaded audio at {out_path}")
        return out_path
    else:
        # Local video file -> extract mono audio with ffmpeg directly
        out_path = target_dir / f"__audio_{source_path.stem}_{os.getpid()}.{audio_format}"
        cmd = [
            "ffmpeg", "-y", "-i", str(source_path),
            "-vn", "-acodec", "aac", "-ar", "16000", "-ac", "1",
            str(out_path)
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return out_path


def transcribe_audio(
    audio_path: Path,
    model_name: str = "base",
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[dict]:
    """
    Transcribe audio file into timestamped segments:
    [{"start": float, "end": float, "text": str}, ...]

    Tries faster-whisper first for 4x speedup, then falls back to openai-whisper.
    """
    audio_str = str(audio_path)
    if progress_callback:
        progress_callback(f"Transcribing audio with Whisper ({model_name})…")

    segments = []

    # Hinglish / bilingual code-switching prompt: keep BOTH Hindi and English in crisp Roman script
    hinglish_prompt = (
        "Yeh video Hinglish mein hai jisme Hindi aur English dono mix hain. "
        "Please transcribe every Hindi and English word accurately using ONLY natural Roman English script "
        "(example: 'agar aapko lagta hai ki success easy hai, to yeh mistake mat karo'). "
        "Do not use Devanagari script."
    )

    def _has_rtl_or_indic(segs: list[dict]) -> bool:
        """Detect Urdu/Arabic (\\u0600-\\u06FF) or Devanagari (\\u0900-\\u097F) script."""
        for sg in segs:
            for ch in str(sg.get("text", "")):
                if ("\u0600" <= ch <= "\u06ff") or ("\u0900" <= ch <= "\u097f"):
                    return True
        return False

    # 1. Try faster-whisper (with exact word-level timestamps)
    try:
        from faster_whisper import WhisperModel
        # Use CPU with int8 quantization for broad compatibility and blazing speed
        fw_model = WhisperModel(model_name, device="auto", compute_type="int8")

        def _run_fw(lang=None, task="transcribe", prompt=hinglish_prompt):
            raw_segments, info = fw_model.transcribe(
                audio_str,
                language=lang,
                beam_size=5,
                word_timestamps=True,
                task=task,
                initial_prompt=prompt,
                condition_on_previous_text=False,
            )
            out = []
            for s in raw_segments:
                words_list = []
                if getattr(s, "words", None):
                    for w in s.words:
                        wt = str(getattr(w, "word", "")).strip()
                        if wt:
                            words_list.append({
                                "word": wt,
                                "start": float(w.start),
                                "end": float(w.end),
                            })
                out.append({
                    "start": float(s.start),
                    "end": float(s.end),
                    "text": s.text.strip(),
                    "words": words_list,
                })
            return out, info

        segments, info = _run_fw()
        # Prevent Urdu/Arabic RTL script or broken Devanagari matras on Windows libass!
        if segments and _has_rtl_or_indic(segments):
            det_lang = getattr(info, "language", None)
            if progress_callback:
                progress_callback(f"Detected non-Latin script ({det_lang or 'ur/hi'}) — re-transcribing cleanly to Latin text…")
            use_lang = "hi" if det_lang in ("ur", "hi", "ar", "fa", None) else det_lang
            segments, _ = _run_fw(lang=use_lang, task="translate", prompt=None)
        return segments
    except Exception:
        pass

    # 2. Fallback to standard openai-whisper (with fast 30s language check!)
    try:
        import whisper
        w_model = whisper.load_model(model_name)

        # Fast 30s language detection: if Hindi/Urdu/Arabic, skip slow Pass 1 and go straight to clean Latin!
        fast_lang = None
        fast_task = "transcribe"
        fast_prompt = hinglish_prompt
        try:
            audio_arr = whisper.load_audio(audio_str)
            mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(audio_arr)).to(w_model.device)
            _, probs = w_model.detect_language(mel)
            top_lang = max(probs, key=probs.get)
            if top_lang in ("hi", "ur", "ar", "fa"):
                fast_lang = "hi" if top_lang in ("hi", "ur") else top_lang
                fast_task = "translate"
                fast_prompt = None
                if progress_callback:
                    progress_callback(f"Detected {top_lang} speech — using fast clean Latin pass…")
        except Exception:
            pass

        def _run_ow(lang=None, task="transcribe", prompt=hinglish_prompt):
            kwargs_ow = {"verbose": False, "word_timestamps": True, "task": task, "condition_on_previous_text": False}
            if lang:
                kwargs_ow["language"] = lang
            if prompt:
                kwargs_ow["initial_prompt"] = prompt
            try:
                result = w_model.transcribe(audio_str, **kwargs_ow)
            except Exception:
                result = w_model.transcribe(audio_str, verbose=False, task=task)
            out = []
            for s in result.get("segments", []):
                words_list = []
                for w in s.get("words", []) or []:
                    wt = str(w.get("word", "")).strip()
                    if wt and "start" in w and "end" in w:
                        words_list.append({
                            "word": wt,
                            "start": float(w["start"]),
                            "end": float(w["end"]),
                        })
                out.append({
                    "start": float(s["start"]),
                    "end": float(s["end"]),
                    "text": s["text"].strip(),
                    "words": words_list,
                })
            return out, result.get("language")

        segments, det_lang = _run_ow(lang=fast_lang, task=fast_task, prompt=fast_prompt)
        if segments and _has_rtl_or_indic(segments):
            if progress_callback:
                progress_callback(f"Detected non-Latin script ({det_lang or 'ur/hi'}) — re-transcribing cleanly to Latin text…")
            use_lang = "hi" if det_lang in ("ur", "hi", "ar", "fa", None) else det_lang
            segments, _ = _run_ow(lang=use_lang, task="translate", prompt=None)
        return segments
    except Exception as e:
        raise RuntimeError(f"Whisper transcription failed: {e}")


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

