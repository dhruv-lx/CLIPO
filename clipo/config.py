"""
Configuration and settings management for Clipo AI.
Reads from environment variables and .env file.
"""

import os
import json
import time
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv, dotenv_values
from typing import Optional, List, Dict, Any

ROOT_DIR = Path(__file__).resolve().parent.parent

# Load .env file directly to bypass agy-byom gateway interception
_env_values = dotenv_values(ROOT_DIR / ".env")
# Also load into os.environ for other libs that need it
load_dotenv(ROOT_DIR / ".env", override=True)


def _get_env(key: str, default: str = "") -> str:
    """Get env var from .env file directly (bypasses gateway interception)."""
    return _env_values.get(key, os.getenv(key, default))


def _save_env(key: str, value: str) -> None:
    """Save/update a key in .env file."""
    env_path = ROOT_DIR / ".env"
    lines = []
    if env_path.exists():
        lines = [l for l in env_path.read_text(encoding="utf-8").splitlines() if not l.startswith(f"{key}=")]
    lines.insert(0, f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    # Also update in-memory cache
    _env_values[key] = value
    os.environ[key] = value


def _remove_env(key: str) -> None:
    """Remove a key from .env file and in-memory env caches."""
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        lines = [l for l in env_path.read_text(encoding="utf-8").splitlines() if not l.startswith(f"{key}=")]
        content = "\n".join(lines)
        env_path.write_text((content + "\n") if content else "", encoding="utf-8")
    _env_values.pop(key, None)
    os.environ.pop(key, None)


@dataclass
class Config:
    """Global configuration settings for Clipo."""

    # Gemini API configuration (default provider)
    gemini_api_key: str = field(default_factory=lambda: _get_env("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: _get_env("GEMINI_MODEL", ""))  # Empty = auto-fetch

    # AI Provider selection: 'gemini' (default)
    ai_provider: str = field(default_factory=lambda: _get_env("AI_PROVIDER", "gemini"))

    # Whisper configuration
    whisper_model: str = field(default_factory=lambda: _get_env("WHISPER_MODEL", "base"))
    chunk_minutes: int = 5
    max_retries: int = 3

    # Video dimensions
    target_width: int = int(_get_env("TARGET_WIDTH", "1080"))
    target_height: int = int(_get_env("TARGET_HEIGHT", "1920"))

    # Progress bar overlay
    show_progress_bar: bool = True
    bar_color: tuple = (255, 59, 48)
    bar_height: int = 6

    # Audio crossfade & quality
    fade_duration: float = 0.4
    audio_sample_rate: int = 44100

    # Silence removal (Jump cuts)
    remove_silence: bool = _get_env("REMOVE_SILENCE", "true").lower() in ("true", "1", "yes")
    silence_min_len: float = float(_get_env("SILENCE_MIN_LEN", "0.55"))
    silence_thresh: float = float(_get_env("SILENCE_THRESH", "0.03"))

    # Target clip duration bounds for AI hook detector (in seconds)
    min_clip_duration: int = 30
    max_clip_duration: int = 60
    max_clips: int = 10

    # Directories
    output_dir: Path = field(default_factory=lambda: ROOT_DIR / "output")
    cache_dir: Path = field(default_factory=lambda: ROOT_DIR / ".cache")

    def __post_init__(self):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def has_valid_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key != "your_gemini_api_key_here")

    @property
    def has_valid_groq_key(self) -> bool:
        return False  # Groq removed

    def save_gemini_key(self, api_key: str) -> None:
        """Save Gemini API key to .env and update config."""
        self.gemini_api_key = api_key
        _save_env("GEMINI_API_KEY", api_key)
        # Clear model so it gets re-fetched
        self.gemini_model = ""
        _save_env("GEMINI_MODEL", "")

    def revoke_gemini_key(self) -> None:
        """Revoke and clear the Gemini API key from .env, memory, and model cache."""
        self.gemini_api_key = ""
        # Write empty value so _get_env does not fall back to a parent shell env var
        _save_env("GEMINI_API_KEY", "")
        os.environ.pop("GEMINI_API_KEY", None)
        self.gemini_model = ""
        _remove_env("GEMINI_MODEL")
        if MODEL_CACHE_FILE.exists():
            try:
                MODEL_CACHE_FILE.unlink()
            except OSError:
                pass

    def save_gemini_model(self, model: str) -> None:
        """Save selected Gemini model to .env and update config."""
        self.gemini_model = model
        _save_env("GEMINI_MODEL", model)


# Model cache file
MODEL_CACHE_FILE = ROOT_DIR / ".cache" / "models.json"


def fetch_available_models(api_key: str, force_refresh: bool = False) -> Dict[str, Any]:
    """
    Fetch available Gemini models from the ListModels endpoint.
    Returns dict with 'models' (list of model names supporting generateContent),
    'error' (if any), 'http_status', 'cached' (bool).
    Caches results to avoid repeated API calls.
    """
    # Check cache first
    if not force_refresh and MODEL_CACHE_FILE.exists():
        try:
            cache_age = time.time() - MODEL_CACHE_FILE.stat().st_mtime
            if cache_age < 3600:  # 1 hour cache
                cached = json.loads(MODEL_CACHE_FILE.read_text(encoding="utf-8"))
                cached["cached"] = True
                return cached
        except Exception:
            pass

    from google import genai
    client = genai.Client(api_key=api_key)
    
    # First, try list() to see what API we're actually talking to
    models = []
    list_error = None
    try:
        response = client.models.list()
        for m in response:
            if hasattr(m, 'supported_generation_methods') and 'generateContent' in m.supported_generation_methods:
                models.append(m.name)
            elif hasattr(m, 'name'):
                models.append(m.name)
    except Exception as e:
        list_error = str(e)
    
    # Determine key type based on actual API behavior
    if models:
        # list() worked - direct Google API (AI Studio or Vertex with project)
        key_type = "direct_api"
        is_gateway = False
    elif list_error and "405" in list_error:
        # list() returned 405 METHOD_NOT_ALLOWED - this is agy-byom gateway
        key_type = "agy_byom_gateway"
        is_gateway = True
        # Use known working models for the gateway
        models = [
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-3.1-flash",
            "gemini-flash",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-pro-latest",
        ]
    else:
        # list() failed for other reasons - use prefix to guess
        if api_key.startswith("AIzaSy"):
            key_type = "google_ai_studio"
            models = [
                "gemini-1.5-flash",
                "gemini-1.5-flash-latest",
                "gemini-1.5-pro",
                "gemini-1.5-pro-latest",
            ]
        elif api_key.startswith("AQ.") or api_key.startswith("ya29."):
            key_type = "vertex_ai"
            models = [
                "publishers/google/models/gemini-1.5-flash",
                "publishers/google/models/gemini-1.5-flash-001",
                "publishers/google/models/gemini-1.5-pro",
                "publishers/google/models/gemini-1.5-pro-001",
            ]
        elif api_key.startswith("agy-byom"):
            key_type = "agy_byom"
            models = [
                "gemini-3.8-flash",
                "gemini-3.7-flash",
                "gemini-3.6-flash",
                "gemini-3.5-flash",
                "gemini-3.1-flash",
                "gemini-flash",
                "gemini-2.5-flash",
                "gemini-2.5-pro",
                "gemini-pro-latest",
            ]
        else:
            key_type = "unknown"
            models = [
                "gemini-1.5-flash",
                "gemini-1.5-pro",
            ]
        is_gateway = False
    
    result = {
        "models": models,
        "error": None,
        "http_status": 200,
        "cached": False,
        "key_type": key_type,
        "fallback": not models or list_error is not None
    }
    
    # Save cache
    try:
        MODEL_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        MODEL_CACHE_FILE.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    
    return result


def select_best_model(models: List[str]) -> Optional[str]:
    """
    Select the best model from fetched list.
    Prefers latest non-deprecated flash models.
    """
    if not models:
        return None
    
    # Priority order for model selection
    # 1. Latest flash models (gemini-*-flash, not preview/experimental)
    # 2. Latest pro models
    # 3. Any flash model
    # 4. Any pro model
    # 5. First available
    
    # Filter for flash models (not preview/experimental)
    flash_models = [m for m in models if 'flash' in m.lower() and 'preview' not in m.lower() and 'experimental' not in m.lower()]
    if flash_models:
        # For gateway models, prefer ones with version numbers (3.8 > 3.7 > 3.6 etc)
        # Sort by extracting version numbers
        def version_key(m):
            import re
            # Match patterns like gemini-3.8-flash, gemini-3.8, etc
            match = re.search(r'(\d+)\.(\d+)', m)
            if match:
                return (int(match.group(1)), int(match.group(2)))
            return (0, 0)
        flash_models.sort(key=version_key)
        return flash_models[-1]  # Latest
    
    pro_models = [m for m in models if 'pro' in m.lower() and 'preview' not in m.lower() and 'experimental' not in m.lower()]
    if pro_models:
        pro_models.sort(key=lambda x: x.lower())
        return pro_models[-1]
    
    # Any flash
    any_flash = [m for m in models if 'flash' in m.lower()]
    if any_flash:
        return any_flash[-1]
    
    # Any pro
    any_pro = [m for m in models if 'pro' in m.lower()]
    if any_pro:
        return any_pro[-1]
    
    # Fallback to first
    return models[0]


# Default global instance
default_config = Config()