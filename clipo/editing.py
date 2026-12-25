"""
Clipo AI — Video Editing Module
Core classes and presets for captions, motion, color grading, audio, and export.
"""

from dataclasses import dataclass, field
from typing import Optional, List
from enum import Enum
from pathlib import Path


# ════════════════════════════════════════════════════════════════════════════
# ENUMS
# ════════════════════════════════════════════════════════════════════════════

class CaptionAnimation(str, Enum):
    NONE = "none"
    POP = "pop"
    FADE = "fade"
    SLIDE = "slide"
    BOUNCE = "bounce"
    KARAOKE = "karaoke"


class CaptionPosition(str, Enum):
    CENTER = "center"
    BOTTOM = "bottom"
    TOP = "top"


class MotionEffectType(str, Enum):
    NONE = "none"
    ZOOM = "zoom"
    PAN = "pan"
    KEN_BURNS = "ken_burns"
    PULSE = "pulse"


class SpeedRampType(str, Enum):
    NONE = "none"
    SLOWMO = "slowmo"
    TIMELAPSE = "timelapse"
    RAMP = "ramp"


class EasingType(str, Enum):
    LINEAR = "linear"
    EASE_IN = "ease_in"
    EASE_OUT = "ease_out"
    EASE_IN_OUT = "ease_in_out"


class CalloutType(str, Enum):
    ARROW = "arrow"
    CIRCLE = "circle"
    LABEL = "label"


class EndScreenType(str, Enum):
    SUBSCRIBE = "subscribe"
    NEXT_VIDEO = "next_video"
    LINK = "link"


class CodecType(str, Enum):
    H264 = "H264"
    H265 = "H265"
    VP9 = "VP9"


# ════════════════════════════════════════════════════════════════════════════
# CONFIG CLASSES
# ════════════════════════════════════════════════════════════════════════════


@dataclass
class CaptionStyle:
    font_family: str = "Arial"
    font_size: int = 48
    font_color: str = "white"
    outline_color: str = "black"
    outline_width: int = 3
    animation: CaptionAnimation = CaptionAnimation.POP
    position: CaptionPosition = CaptionPosition.BOTTOM
    highlight_color: str = "yellow"
    highlight_current_word: bool = True


@dataclass
class BrandingConfig:
    logo_path: Optional[str] = None
    logo_position: str = "bottom_right"
    logo_opacity: float = 0.8
    channel_name: Optional[str] = None
    channel_name_position: str = "bottom_left"
    channel_name_font_size: int = 24
    channel_name_color: tuple = (255, 255, 255)


@dataclass
class MotionEffectConfig:
    effect: MotionEffectType = MotionEffectType.ZOOM
    intensity: float = 0.5
    zoom_factor: float = 1.2
    pan_distance: float = 0.1
    duration: float = 3.0


@dataclass
class SpeedRampConfig:
    type: SpeedRampType = SpeedRampType.NONE
    slowmo_factor: float = 0.5
    slowmo_duration: float = 2.0
    ramp_start: float = 0.0
    ramp_end: float = 1.0


@dataclass
class AutoReframeConfig:
    enabled: bool = True
    target_aspect: str = "9:16"
    center_bias: float = 0.5


@dataclass
class AudioEnhancementConfig:
    normalize: bool = True
    target_lufs: float = -14.0
    noise_reduction: bool = False
    de_esser: bool = False
    compressor: bool = True
    limiter: bool = True


@dataclass
class ColorGradeConfig:
    preset: str = "none"
    intensity: float = 1.0
    brightness: float = 0.0
    contrast: float = 0.0
    saturation: float = 0.0
    vignette: float = 0.0


@dataclass
class StickerConfig:
    image_path: Optional[str] = None
    x: float = 0.5
    y: float = 0.5
    scale: float = 0.2
    opacity: float = 1.0
    rotation: float = 0.0


@dataclass
class TransitionConfig:
    type: str = "none"
    duration: float = 0.5


# ════════════════════════════════════════════════════════════════════════════
# ADVANCED FEATURE CLASSES
# ════════════════════════════════════════════════════════════════════════════


@dataclass
class ChapterCardConfig:
    enabled: bool = False
    title: str = "Chapter 1"
    duration: float = 3.0
    start_time: float = 0.0


@dataclass
class CalloutConfig:
    enabled: bool = False
    callout_type: CalloutType = CalloutType.ARROW
    x: float = 0.5
    y: float = 0.5
    text: str = ""
    duration: float = 3.0


@dataclass
class EndScreenConfig:
    enabled: bool = False
    text: str = "Subscribe!"
    duration: float = 5.0
    end_screen_type: EndScreenType = EndScreenType.SUBSCRIBE


@dataclass
class ColorGradeConfigExtended:
    preset: str = "none"
    intensity: float = 1.0
    hsl_enabled: bool = False
    hsl_hue_shift: float = 0.0
    hsl_sat_shift: float = 0.0
    skin_tone_protection: bool = False
    film_grain: bool = False
    film_grain_type: str = "fine"
    film_grain_strength: float = 0.3
    halation: bool = False
    lift_r: float = 0.0
    gain_r: float = 1.0
    vignette: float = 0.0


@dataclass
class AudioEQBand:
    freq: float = 1000.0
    gain: float = 0.0
    q: float = 1.0


@dataclass
class AudioConfigExtended:
    normalize: bool = True
    target_lufs: float = -14.0
    noise_reduction: bool = False
    de_esser: bool = False
    compressor: bool = True
    limiter: bool = True
    eq_bands: Optional[List[AudioEQBand]] = None
    reverb_enabled: bool = False
    reverb_wet: float = 0.3
    sfx_enabled: bool = False
    sfx_volume: float = 0.5
    ambience_enabled: bool = False
    ambience_volume: float = 0.2
    ducking: bool = False


@dataclass
class HookConfig:
    enabled: bool = False
    duration: float = 10.0
    slowmo_at_hook: bool = False


@dataclass
class BRollConfig:
    enabled: bool = False
    overlay_path: Optional[str] = None
    opacity: float = 0.7
    position: str = "center"


@dataclass
class CutConfig:
    j_cut: bool = False
    l_cut: bool = False


@dataclass
class LightLeakConfig:
    enabled: bool = False
    leak_type: str = "warm_flash"
    duration: float = 1.0


@dataclass
class PiPConfig:
    enabled: bool = False
    pip_path: Optional[str] = None
    scale: float = 0.25


@dataclass
class MaskTrackingConfig:
    enabled: bool = False
    x: float = 0.5
    y: float = 0.5


@dataclass
class PolishExportConfig:
    stabilize: bool = False
    stabilize_shakiness: float = 5.0
    lens_distortion: bool = False
    vignette_strength: float = 0.0
    codec: CodecType = CodecType.H264
    target_lufs: float = -14.0
    preset: str = "fast"
    crf: int = 23


@dataclass
class Keyframe:
    time: float
    value: float
    easing: EasingType = EasingType.LINEAR


@dataclass
class AnimationTrack:
    name: str
    keyframes: List[Keyframe] = field(default_factory=list)


# ════════════════════════════════════════════════════════════════════════════
# PRESETS
# ════════════════════════════════════════════════════════════════════════════


@dataclass
class CaptionPreset:
    name: str
    font_family: str
    font_size: int
    animation: CaptionAnimation
    position: CaptionPosition
    highlight_color: str


@dataclass
class MotionPreset:
    name: str
    effect: MotionEffectType
    intensity: float
    zoom_factor: float
    pan_distance: float


@dataclass
class SpeedRampPreset:
    name: str
    type: SpeedRampType
    slowmo_factor: float
    slowmo_duration: float


CAPTION_PRESETS = {
    "capcut_default": CaptionPreset(
        name="CapCut Default",
        font_family="Arial",
        font_size=48,
        animation=CaptionAnimation.POP,
        position=CaptionPosition.BOTTOM,
        highlight_color="yellow",
    ),
    "kinetic": CaptionPreset(
        name="Kinetic",
        font_family="Arial",
        font_size=52,
        animation=CaptionAnimation.KARAOKE,
        position=CaptionPosition.CENTER,
        highlight_color="cyan",
    ),
    "minimal": CaptionPreset(
        name="Minimal",
        font_family="Arial",
        font_size=36,
        animation=CaptionAnimation.FADE,
        position=CaptionPosition.BOTTOM,
        highlight_color="white",
    ),
}

MOTION_PRESETS = {
    "none": MotionPreset(
        name="None",
        effect=MotionEffectType.NONE,
        intensity=0.0,
        zoom_factor=1.0,
        pan_distance=0.0,
    ),
    "subtle_zoom": MotionPreset(
        name="Subtle Zoom",
        effect=MotionEffectType.ZOOM,
        intensity=0.3,
        zoom_factor=1.15,
        pan_distance=0.05,
    ),
    "ken_burns": MotionPreset(
        name="Ken Burns",
        effect=MotionEffectType.KEN_BURNS,
        intensity=0.5,
        zoom_factor=1.3,
        pan_distance=0.1,
    ),
}

SPEED_RAMP_PRESETS = {
    "none": SpeedRampPreset(
        name="None",
        type=SpeedRampType.NONE,
        slowmo_factor=0.5,
        slowmo_duration=2.0,
    ),
    "hook_slowmo": SpeedRampPreset(
        name="Hook Slow-mo",
        type=SpeedRampType.SLOWMO,
        slowmo_factor=0.3,
        slowmo_duration=3.0,
    ),
    "timelapse": SpeedRampPreset(
        name="Timelapse",
        type=SpeedRampType.TIMELAPSE,
        slowmo_factor=2.0,
        slowmo_duration=1.0,
    ),
}


def get_caption_preset(name: str) -> CaptionStyle:
    preset = CAPTION_PRESETS.get(name, CAPTION_PRESETS["capcut_default"])
    return CaptionStyle(
        font_family=preset.font_family,
        font_size=preset.font_size,
        animation=preset.animation,
        position=preset.position,
        highlight_color=preset.highlight_color,
    )


def get_motion_preset(name: str) -> MotionEffectConfig:
    preset = MOTION_PRESETS.get(name, MOTION_PRESETS["none"])
    return MotionEffectConfig(
        effect=preset.effect,
        intensity=preset.intensity,
        zoom_factor=preset.zoom_factor,
        pan_distance=preset.pan_distance,
    )


def get_speed_ramp_preset(name: str) -> SpeedRampConfig:
    preset = SPEED_RAMP_PRESETS.get(name, SPEED_RAMP_PRESETS["none"])
    return SpeedRampConfig(
        type=preset.type,
        slowmo_factor=preset.slowmo_factor,
        slowmo_duration=preset.slowmo_duration,
    )


# ════════════════════════════════════════════════════════════════════════════
# PLACEHOLDER FILTER BUILDERS (FFmpeg filter strings)
# ════════════════════════════════════════════════════════════════════════════


def create_caption_video_ffmpeg(segments, style, width=1080, height=1920):
    """Generates FFmpeg drawtext filters for dynamic captions."""
    filters = []
    for seg in segments:
        start = seg.get("start", 0)
        end = seg.get("end", 0)
        text = seg.get("text", "").replace("'", "\\'")
        # Dynamic styling based on 'style' (color, animation, etc)
        filter_str = f"drawtext=text='{text}':fontcolor={style.font_color}:fontsize={style.font_size}:" \
                     f"fontfile='Arial.ttf':x=(w-text_w)/2:y=(h-text_h*1.5):" \
                     f"enable='between(t,{start},{end})'"
        filters.append(filter_str)
    return ",".join(filters)


def enhance_audio_ffmpeg(config, input_path, output_path):
    pass


def build_motion_filter(config, width=1080, height=1920):
    """Generates FFmpeg zoom/pan filter based on MotionEffectType."""
    if config.effect == MotionEffectType.ZOOM:
        # Simple zoom-in effect
        return f"zoompan=z='min(zoom+0.001,1.5)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}"
    return ""


def build_speed_ramp_filter(config):
    return ""


def build_auto_reframe_config(config):
    return config


def build_sticker_filter(config):
    return ""


def _get_color_grade_filters(config):
    """Generates FFmpeg color grading filters (curves/colorbalance)."""
    if config.preset == "vibrant":
        return "eq=saturation=1.5:contrast=1.1,colorbalance=rs=0.1:gs=0.05"
    if config.preset == "cinematic":
        return "curves=vintage,eq=brightness=0.05:contrast=1.2:saturation=1.2"
    return ""


def _build_branding_filters(config):
    return []


def get_transition_preset(name):
    return TransitionConfig()


def concatenate_clips_with_transitions(clips, transitions):
    return clips


def apply_transition(clip1, clip2, transition):
    return clip1


def build_chapter_title_filter(config, width, height):
    return ""


def build_callout_filter(config, width, height):
    return ""


def build_end_screen_filter(config, width, height):
    return ""


def get_extended_color_grade_filters(config):
    return []


def build_extended_audio_filters(config):
    return ""


def build_hook_filter(config, width, height):
    return ""


def build_b_roll_filter(config, width, height):
    return ""


def build_j_l_cut_filter(config):
    return ""


def build_light_leak_filter(config, width, height):
    return ""


def build_pip_filter(config, width, height):
    return ""


def build_mask_tracking_filter(config, width, height):
    return ""


def build_stabilization_filter(config):
    return ""


def build_lens_distortion_filter(config):
    return ""


def build_export_filters(config, width, height):
    return "", ""


def apply_chapter_title(input_path, output_path, config, width, height):
    return output_path


def apply_callouts(input_path, output_path, config, width, height):
    return output_path


def apply_end_screen(input_path, output_path, config, width, height):
    return output_path


# ════════════════════════════════════════════════════════════════════════════
# EXPORTS
# ════════════════════════════════════════════════════════════════════════════

__all__ = [
    "CaptionStyle", "BrandingConfig", "MotionEffectConfig", "SpeedRampConfig",
    "AutoReframeConfig", "AudioEnhancementConfig", "ColorGradeConfig", "StickerConfig",
    "TransitionConfig", "ChapterCardConfig", "CalloutConfig", "EndScreenConfig",
    "ColorGradeConfigExtended", "AudioEQBand", "AudioConfigExtended",
    "HookConfig", "BRollConfig", "CutConfig", "LightLeakConfig", "PiPConfig",
    "MaskTrackingConfig", "PolishExportConfig", "Keyframe", "AnimationTrack",
    "CaptionAnimation", "CaptionPosition", "MotionEffectType", "SpeedRampType",
    "EasingType", "CalloutType", "EndScreenType", "CodecType",
    "CAPTION_PRESETS", "MOTION_PRESETS", "SPEED_RAMP_PRESETS",
    "get_caption_preset", "get_motion_preset", "get_speed_ramp_preset",
    "create_caption_video_ffmpeg", "enhance_audio_ffmpeg",
    "build_motion_filter", "build_speed_ramp_filter",
    "build_sticker_filter", "_get_color_grade_filters", "_build_branding_filters",
    "get_transition_preset", "concatenate_clips_with_transitions", "apply_transition",
    "build_chapter_title_filter", "build_callout_filter", "build_end_screen_filter",
    "get_extended_color_grade_filters", "build_extended_audio_filters",
    "build_hook_filter", "build_b_roll_filter", "build_j_l_cut_filter",
    "build_light_leak_filter", "build_pip_filter", "build_mask_tracking_filter",
    "build_stabilization_filter", "build_lens_distortion_filter",
    "build_export_filters", "apply_chapter_title", "apply_callouts",
    "apply_end_screen",
]
