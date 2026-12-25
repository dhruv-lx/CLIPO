"""
AI-powered viral hook and clip detection using Google Gemini (default).
Identifies high-impact talking points, hooks, and punchlines for TikTok, Reels & Shorts.
"""

import json
import re
import time
from typing import Callable, Optional, List

try:
    from google import genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

from .audio import build_chunk_text, ts_to_sec, normalise_ts, sec_to_ts
from .config import default_config, fetch_available_models, select_best_model


GEMINI_SYSTEM_PROMPT = """You are an elite short-form content strategist and viral video editor with deep expertise in TikTok, Instagram Reels, and YouTube Shorts algorithms.
Your job is to analyze long-form video transcripts and pinpoint the HIGHEST-RETENTION, most VIRAL standalone clips that have 90%+ probability of going viral.

CRITICAL REQUIREMENTS for every clip:
1. Duration MUST be between {min_duration} and {max_duration} seconds (STRICTLY ENFORCED).
2. TARGET COUNT: Return up to {target_clips} DISTINCT, non-overlapping clips evenly spread across the ENTIRE transcript (beginning, middle, and end). Do NOT return only 1 clip when the transcript has enough content for more — extract at least {min_target_clips} clips whenever the transcript is longer than 2 minutes.
3. Self-contained: Each clip must have a STRONG OPENING HOOK (0-3 seconds), deliver HIGH VALUE (3-15 seconds), and end cleanly on a complete thought/CTA/cliffhanger.
4. Content Types to prioritize:
   - "Contrarian/Hot Take"
   - "Actionable Tutorial / Life Hack"
   - "Emotional / Inspiring Story"
   - "Mind-Blowing Fact/Statistic"
   - "Controversial Opinion"
   - "Insider Secret/Reveal"
   - "Practical Advice / Tip"
   - "Relatable Mistake / Warning"

RETENTION CURVE ANALYSIS:
- 0-3s (HOOK): Stop the scroll with pattern interrupt, bold claim, question, or curiosity gap.
- 3-15s (VALUE): Deliver on the hook's promise.
- 15-30s (DEEPENING): Add context, proof, or personal story.
- 30-End (RETENTION/REPLAY): End with open loop, question, or strong takeaway.

SCORING RUBRIC (virality_score 70-99):
- 90-99: Exceptional viral potential
- 80-89: Strong engaging clip
- 70-79: Good solid standalone clip

Return ONLY a valid JSON array with compact objects (keep fields concise — no long essays, no markdown, no preface, no reasoning, no trailing text).
Example:
[
  {{
    "start": "00:01:15",
    "end": "00:01:55",
    "title": "Why 99% Fail At Coding",
    "hook": "The biggest lie in tech is that you need math.",
    "virality_score": 94,
    "category": "Contrarian"
  }}
]

TRANSCRIPT TO ANALYZE:
{transcript}
"""


def parse_clips_json(text: str) -> list[dict]:
    """Parse JSON array from raw model text output (robust to thinking/prose/extra data)."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned, flags=re.MULTILINE)

    data = None
    # 1. Direct parse (clean JSON)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # 2. Prefer fenced ```json ... ``` blocks (take the last valid one)
    if data is None:
        blocks = re.findall(r"```(?:json)?\s*(\[\s*\{.*?\}\s*\])\s*```", text, flags=re.DOTALL | re.IGNORECASE)
        for block in reversed(blocks):
            try:
                data = json.loads(block)
                break
            except json.JSONDecodeError:
                continue

    # 3. Scan with raw_decode from the last valid '[' array (handles thinking text + Extra data)
    if data is None:
        decoder = json.JSONDecoder()
        candidates = [m.start() for m in re.finditer(r"\[", cleaned)]
        for idx in reversed(candidates):
            try:
                obj, _ = decoder.raw_decode(cleaned[idx:])
                if isinstance(obj, list) and any(isinstance(x, dict) and ("start" in x or "title" in x) for x in obj):
                    data = obj
                    break
            except json.JSONDecodeError:
                continue

    # 4. Salvage complete clip objects from a TRUNCATED JSON array (missing closing ']')
    if data is None:
        decoder = json.JSONDecoder()
        salvaged = []
        pos = 0
        while True:
            idx = cleaned.find("{", pos)
            if idx == -1:
                break
            try:
                obj, end_idx = decoder.raw_decode(cleaned[idx:])
                if isinstance(obj, dict) and "start" in obj and "end" in obj:
                    salvaged.append(obj)
                    pos = idx + max(1, end_idx)
                    continue
            except json.JSONDecodeError:
                pass
            pos = idx + 1
        if salvaged:
            data = salvaged

    if data is None:
        raise ValueError(f"Could not parse JSON from model output: {cleaned[:150]}...")

    if not isinstance(data, list):
        if isinstance(data, dict) and "clips" in data:
            data = data["clips"]
        else:
            raise ValueError("Expected JSON array of clips from AI model.")

    formatted_clips = []
    for item in data:
        if not isinstance(item, dict):
            continue
        # Skip sub-objects (e.g. retention_hooks) that lack real clip start/end
        if "start" not in item or "end" not in item:
            continue
        start_str = normalise_ts(str(item.get("start", "00:00:00")))
        end_str = normalise_ts(str(item.get("end", "00:00:30")))

        start_s = ts_to_sec(start_str)
        end_s = ts_to_sec(end_str)
        if end_s <= start_s:
            end_s = start_s + 30.0
            end_str = sec_to_ts(end_s)

        title = str(item.get("title", "")).strip() or str(item.get("hook", "")).strip()[:48] or "Viral Clip"
        formatted_clips.append({
            "start": start_str,
            "end": end_str,
            "title": title,
            "hook": str(item.get("hook", "")).strip(),
            "virality_score": int(item.get("virality_score", 88)),
            "category": str(item.get("category", "Insight")).strip(),
            "summary": str(item.get("summary", "")).strip(),
            "platform_tips": str(item.get("platform_tips", "")).strip(),
            "retention_hooks": item.get("retention_hooks", []),
            "text": "",
        })

    return formatted_clips


def call_gemini_chunk(
    segments: list[dict],
    api_key: str,
    model: str = "",
    min_duration: int = 30,
    max_duration: int = 60,
    target_clips: int = 5,
    max_retries: int = 3,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[dict]:
    """Call Google Gemini API on a transcript chunk with dynamic model selection."""
    if not GEMINI_AVAILABLE:
        raise ImportError(
            "google-genai is not installed. Install it with: pip install google-genai"
        )

    transcript_text = build_chunk_text(segments)
    chunk_dur = 0.0
    if segments:
        chunk_dur = max(0.0, ts_to_sec(segments[-1]["end"]) - ts_to_sec(segments[0]["start"]))
    eff_target = max(1, int(target_clips))
    min_target = max(1, min(eff_target, int(chunk_dur // max(25, max_duration)))) if chunk_dur >= 90 else 1

    prompt = GEMINI_SYSTEM_PROMPT.format(
        min_duration=min_duration,
        max_duration=max_duration,
        target_clips=eff_target,
        min_target_clips=min_target,
        transcript=transcript_text,
    )

    client = genai.Client(api_key=api_key)
    
    # Build ordered fallback queue: primary model first, then other available models
    model_queue: list[str] = []
    if model:
        model_queue.append(model)
    try:
        models_result = fetch_available_models(api_key)
        fetched = models_result.get("models") or []
        if not model_queue and fetched:
            best = select_best_model(fetched)
            if best:
                model_queue.append(best)
        for m in fetched:
            if m and m not in model_queue:
                model_queue.append(m)
    except Exception:
        pass
    if not model_queue:
        raise RuntimeError("No suitable Gemini models found from API")

    # Try up to max(max_retries, 4) distinct models so a thinking-only model rotates immediately
    max_attempts = max(max_retries, min(4, len(model_queue)))
    last_error = None
    for attempt in range(1, max_attempts + 1):
        current_model = model_queue[min(attempt - 1, len(model_queue) - 1)]
        try:
            if progress_callback:
                progress_callback(f"Trying model: {current_model} (attempt {attempt}/{max_attempts})")
            
            gen_cfg = {
                "temperature": 0.25,
                "max_output_tokens": 8192,
                "response_mime_type": "application/json",
            }
            try:
                response = client.models.generate_content(
                    model=current_model,
                    contents=prompt,
                    config=gen_cfg,
                )
            except Exception as cfg_err:
                if "response_mime_type" in str(cfg_err).lower() or "mime" in str(cfg_err).lower():
                    gen_cfg.pop("response_mime_type", None)
                    response = client.models.generate_content(
                        model=current_model,
                        contents=prompt,
                        config=gen_cfg,
                    )
                else:
                    raise
            raw_reply = response.text or ""
            clips_out = parse_clips_json(raw_reply)
            if progress_callback:
                progress_callback(f"✓ Model {current_model} succeeded ({len(clips_out)} clip(s))")
            return clips_out
        except Exception as e:
            last_error = e
            error_msg = str(e)
            next_idx = attempt
            if next_idx < len(model_queue):
                next_model = model_queue[next_idx]
                if progress_callback:
                    progress_callback(f"✗ {current_model} failed ({error_msg[:80]}) — switching to {next_model}…")
            else:
                if progress_callback:
                    progress_callback(f"✗ {current_model} failed: {error_msg[:120]}")
            if attempt < max_attempts:
                time.sleep(1)
    
    # All attempts failed
    raise RuntimeError(f"All Gemini models failed after {max_attempts} attempts. Last error: {last_error}")


def merge_overlapping_clips(clips: list[dict], threshold_sec: float = 3.0) -> list[dict]:
    """Deduplicate clips that are nearly identical (start within threshold_sec or >80% overlap)."""
    unique: list[dict] = []
    for candidate in clips:
        cand_start = ts_to_sec(candidate["start"])
        cand_end = ts_to_sec(candidate["end"])
        duplicate = False
        for existing in unique:
            ex_start = ts_to_sec(existing["start"])
            ex_end = ts_to_sec(existing["end"])
            # Only merge if nearly identical: start within threshold OR >80% time overlap
            overlap = max(0.0, min(cand_end, ex_end) - max(cand_start, ex_start))
            shorter = min(cand_end - cand_start, ex_end - ex_start)
            overlap_frac = overlap / shorter if shorter > 0 else 0.0
            same_start = abs(cand_start - ex_start) < threshold_sec
            if same_start or overlap_frac > 0.8:
                duplicate = True
                if candidate.get("virality_score", 0) > existing.get("virality_score", 0):
                    existing.update(candidate)
                break
        if not duplicate:
            unique.append(candidate)
    return unique


def snap_to_sentence_boundary(clips: list[dict], segments: list[dict]) -> list[dict]:
    """Snap clip start/end times to nearest sentence boundary from Whisper transcript."""
    if not segments:
        return clips

    # Build list of sentence end times (where text ends with . ? ! or segment gap > 0.5s)
    sentence_ends: list[float] = []
    for i, seg in enumerate(segments):
        text = seg.get("text", "").strip()
        end = ts_to_sec(seg["end"])
        # Sentence end if text ends with sentence-ending punctuation
        if text and text[-1] in (".", "?", "!", "।"):
            sentence_ends.append(end)
        # Also treat segment gap > 0.6s as a natural break
        if i + 1 < len(segments):
            next_start = ts_to_sec(segments[i + 1]["start"])
            if next_start - end > 0.6:
                sentence_ends.append(end)

    # Also add all segment boundaries as candidate snap points
    all_boundaries: list[float] = []
    for seg in segments:
        all_boundaries.append(ts_to_sec(seg["start"]))
        all_boundaries.append(ts_to_sec(seg["end"]))

    max_video_end = max((ts_to_sec(s["end"]) for s in segments), default=0.0)
    tail_pad = 2.5  # 2-3s natural pause after sentence finishes before blackout/fade-out

    snapped = []
    for clip in clips:
        c_start = ts_to_sec(clip["start"])
        c_end = ts_to_sec(clip["end"])

        # Snap start to nearest boundary within 1.5s (don't move too far)
        best_start = c_start
        best_start_dist = float("inf")
        for b in all_boundaries:
            d = abs(b - c_start)
            if d <= 1.5 and d < best_start_dist:
                best_start = b
                best_start_dist = d

        # Snap end FORWARD to the first sentence end (never cut mid-sentence!)
        # Look up to 6s forward first; if none, check nearest sentence end within 2.5s.
        best_end = c_end
        forward_sentence_ends = [b for b in sentence_ends if c_end - 0.5 <= b <= c_end + 6.0]
        if forward_sentence_ends:
            best_end = min(forward_sentence_ends)
        else:
            best_end_dist = float("inf")
            for b in sentence_ends:
                d = abs(b - c_end)
                if d <= 2.5 and d < best_end_dist:
                    best_end = b
                    best_end_dist = d
            if best_end == c_end:  # fallback: next segment boundary forward
                fwd_all = [b for b in all_boundaries if c_end <= b <= c_end + 4.0]
                if fwd_all:
                    best_end = min(fwd_all)

        # Ensure valid duration
        if best_end <= best_start:
            best_end = best_start + 15.0

        # Add 2.5s natural buffer AFTER sentence completes (capped to video end)
        padded_end = best_end + tail_pad
        if max_video_end > 0:
            padded_end = min(padded_end, max_video_end)

        clip["start"] = sec_to_ts(best_start)
        clip["end"] = sec_to_ts(padded_end)
        clip["outro_pad"] = round(max(0.0, padded_end - best_end), 2)
        snapped.append(clip)

    return snapped


def rank_clips_by_viral_potential(clips: list[dict], max_clips: int = 10) -> list[dict]:
    """Rank clips by virality score and apply diversity filtering."""
    clips_sorted = sorted(clips, key=lambda c: c.get("virality_score", 0), reverse=True)
    selected = []
    for clip in clips_sorted:
        if len(selected) >= max_clips:
            break
        category = clip.get("category", "Insight")
        cat_count = sum(1 for c in selected if c.get("category") == category)
        if cat_count < 2 or len(selected) < 3:
            selected.append(clip)
    if len(selected) < max_clips:
        for clip in clips_sorted:
            if clip not in selected and len(selected) < max_clips:
                selected.append(clip)
    selected.sort(key=lambda c: ts_to_sec(c["start"]))
    return selected


def find_viral_clips(
    segments: list[dict],
    api_key: str,
    provider: str = "gemini",
    model: str = "",
    gemini_api_key: Optional[str] = None,
    gemini_model: Optional[str] = None,
    chunk_minutes: int = 5,
    min_duration: int = 30,
    max_duration: int = 60,
    max_clips: int = 10,
    progress_callback: Optional[Callable[[str], None]] = None,
) -> list[dict]:
    """
    Scan full transcript, chunk into context windows, evaluate with Gemini AI,
    and return ranked list of viral clips.
    """
    if not gemini_api_key:
        raise ValueError("Gemini API Key is required for AI viral hook detection.")
    if not GEMINI_AVAILABLE:
        raise ImportError(
            "google-genai is not installed. Install it with: pip install google-genai"
        )

    effective_model = gemini_model or model or ""

    chunk_seconds = chunk_minutes * 60
    from .audio import chunk_segments
    chunks = chunk_segments(segments, chunk_seconds)

    if progress_callback:
        progress_callback(
            f"Divided video into {len(chunks)} chunk(s). "
            f"Evaluating viral hooks with Gemini AI..."
        )

    import math
    target_per_chunk = max(3, min(6, math.ceil(max(1, max_clips) / max(1, len(chunks)))))

    all_clips: list[dict] = []
    chunk_errors: list[str] = []
    for i, chunk in enumerate(chunks, 1):
        if progress_callback:
            progress_callback(f"Analyzing chunk {i}/{len(chunks)} with Gemini AI (target {target_per_chunk} clips)...")
        try:
            clips = call_gemini_chunk(
                segments=chunk,
                api_key=gemini_api_key,
                model=effective_model,
                min_duration=min_duration,
                max_duration=max_duration,
                target_clips=target_per_chunk,
                progress_callback=progress_callback,
            )
            if clips:
                all_clips = merge_overlapping_clips(all_clips + clips)
        except Exception as chunk_err:
            chunk_errors.append(f"Chunk {i}: {chunk_err}")
            if progress_callback:
                progress_callback(f"⚠️ Chunk {i}/{len(chunks)} skipped ({str(chunk_err)[:120]}) — keeping other chunks…")
            continue

    if not all_clips and chunk_errors:
        raise RuntimeError(f"All Gemini chunks failed: {'; '.join(chunk_errors)}")

    all_clips = rank_clips_by_viral_potential(all_clips, max_clips=max_clips)

    # Snap clip boundaries to sentence endings so clips don't cut mid-sentence
    all_clips = snap_to_sentence_boundary(all_clips, segments)

    for clip in all_clips:
        c_start = ts_to_sec(clip["start"])
        c_end = ts_to_sec(clip["end"])
        spoken_tokens = []
        clip_segs = []
        for s in segments:
            if s["start"] < c_end and s["end"] > c_start:
                spoken_tokens.append(s["text"].strip())
                clip_segs.append({
                    "start": float(s["start"]),
                    "end": float(s["end"]),
                    "text": s["text"].strip(),
                    "words": s.get("words", []),
                })
        if spoken_tokens:
            clip["text"] = " ".join(spoken_tokens)
        clip["segments"] = clip_segs

    return all_clips