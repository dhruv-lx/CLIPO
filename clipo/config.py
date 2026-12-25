"""
Configuration and settings management for Clipo AI.
Reads from environment variables and .env file.
Supports Google Gemini (Free) and Groq Cloud providers.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv

# Automatically load .env if present
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


@dataclass
class Config:
    """Global configuration settings for Clipo."""
    # AI Provider: 'gemini' (Google Gemini Free) or 'groq'
    ai_provider: str = field(default_factory=lambda: os.getenv("AI_PROVIDER", "gemini").lower())

    # Google Gemini API configuration
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"))

    # Groq API configuration
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"))
    
    # Whisper configuration (Local Speech-to-Text - 100% Free)
    whisper_model: str = field(default_factory=lambda: os.getenv("WHISPER_MODEL", "tiny"))
    chunk_minutes: int = 6
    max_retries: int = 2
    
    # Video dimensions
    target_width: int = int(os.getenv("TARGET_WIDTH", 1080))
    target_height: int = int(os.getenv("TARGET_HEIGHT", 1920))
    
    # Visual Layout: 'blur_bg' (blurred background behind 16:9), 'crop' (9:16 center crop), 'original'
    video_layout: str = field(default_factory=lambda: os.getenv("VIDEO_LAYOUT", "blur_bg"))

    # Caption / Subtitle Style: 'hormozi' (Alex Hormozi viral yellow/green highlight), 'neon', 'clean', 'none'
    caption_style: str = field(default_factory=lambda: os.getenv("CAPTION_STYLE", "hormozi"))
    caption_font_size: int = int(os.getenv("CAPTION_FONT_SIZE", 50))
    caption_margin_v: int = int(os.getenv("CAPTION_MARGIN_V", 440))

    # Visual Effects: 'smart_auto' (Gemini AI selects best effect), 'punch_zoom', 'vibrant_contrast', 'cinematic_warm', 'none'
    visual_effect: str = field(default_factory=lambda: os.getenv("VISUAL_EFFECT", "smart_auto"))

    # Video Quality: 'highest' (CRF 18 high-bitrate Lanczos), 'balanced' (CRF 22)
    video_quality: str = field(default_factory=lambda: os.getenv("VIDEO_QUALITY", "highest"))

    # Progress bar overlay
    show_progress_bar: bool = True
    bar_color: tuple[int, int, int] = (255, 59, 48)  # Vibrant accent red/coral
    bar_height: int = 8
    
    # Audio crossfade & quality
    fade_duration: float = 0.3
    audio_sample_rate: int = 44100
    normalize_audio: bool = True
    
    # Silence removal (Jump cuts)
    remove_silence: bool = os.getenv("REMOVE_SILENCE", "true").lower() in ("true", "1", "yes")
    silence_min_len: float = float(os.getenv("SILENCE_MIN_LEN", 0.6))
    silence_thresh: float = float(os.getenv("SILENCE_THRESH", 0.03))
    
    # Target clip duration bounds for AI hook detector (in seconds)
    min_clip_duration: int = 25
    max_clip_duration: int = 60
    
    # Directories
    output_dir: Path = field(default_factory=lambda: ROOT_DIR / "output")
    cache_dir: Path = field(default_factory=lambda: ROOT_DIR / ".cache")
    
    def __post_init__(self):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def has_valid_gemini_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key and key != "your_gemini_api_key_here" and len(key) >= 15)

    @property
    def has_valid_groq_key(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key and key != "your_groq_api_key_here" and key.startswith("gsk_"))

    @property
    def has_active_ai_key(self) -> bool:
        if self.ai_provider == "gemini":
            return self.has_valid_gemini_key or self.has_valid_groq_key
        return self.has_valid_groq_key or self.has_valid_gemini_key

    @property
    def effective_provider(self) -> str:
        if self.ai_provider == "gemini" and self.has_valid_gemini_key:
            return "gemini"
        if self.has_valid_groq_key:
            return "groq"
        if self.has_valid_gemini_key:
            return "gemini"
        return "gemini"


# Default global instance
default_config = Config()
