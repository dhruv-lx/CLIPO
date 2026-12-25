"""
Clipo AI — Autonomous Viral Shorts & Video Clipping Studio
Powered by Google Gemini (Free Tier), OpenAI Whisper, FFmpeg, and Groq.
Includes Alex Hormozi animated subtitles, cinematic blurred backgrounds, and hook punch zooms.
"""

import os
import sys
import json
import time
import zipfile
from io import BytesIO
from pathlib import Path
from datetime import datetime

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import clipo
from clipo.config import Config, default_config
from clipo.audio import sec_to_ts, ts_to_sec, sanitize_filename
from clipo.video import cut_clip
from clipo.pipeline import run_pipeline

# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG & MODERN DARK THEME
# ─────────────────────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Clipo AI — Viral Shorts Studio",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    .block-container {
        padding-top: 1.8rem;
        padding-bottom: 3rem;
        max-width: 1300px;
    }

    .hero-container {
        background: linear-gradient(135deg, rgba(30, 27, 75, 0.85) 0%, rgba(15, 23, 42, 0.95) 100%);
        border: 1px solid rgba(139, 92, 246, 0.35);
        border-radius: 20px;
        padding: 24px 32px;
        margin-bottom: 22px;
        backdrop-filter: blur(12px);
        box-shadow: 0 10px 30px -10px rgba(99, 102, 241, 0.25);
    }
    .hero-title {
        font-size: 2.1rem;
        font-weight: 800;
        background: linear-gradient(90deg, #FFFFFF 0%, #C4B5FD 50%, #818CF8 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 6px;
        display: flex;
        align-items: center;
        gap: 12px;
    }
    .hero-subtitle {
        color: #94A3B8;
        font-size: 1.02rem;
        line-height: 1.5;
        margin-bottom: 0px;
    }

    /* Badges */
    .badge-pill {
        display: inline-flex;
        align-items: center;
        gap: 5px;
        padding: 4px 12px;
        border-radius: 9999px;
        font-size: 0.82rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    .badge-viral {
        background: rgba(239, 68, 68, 0.18);
        color: #F87171;
        border: 1px solid rgba(239, 68, 68, 0.35);
    }
    .badge-category {
        background: rgba(139, 92, 246, 0.18);
        color: #C4B5FD;
        border: 1px solid rgba(139, 92, 246, 0.35);
    }
    .badge-time {
        background: rgba(59, 130, 246, 0.18);
        color: #93C5FD;
        border: 1px solid rgba(59, 130, 246, 0.35);
    }
    .badge-effect {
        background: rgba(16, 185, 129, 0.18);
        color: #34D399;
        border: 1px solid rgba(16, 185, 129, 0.35);
    }

    .glass-card {
        background: rgba(30, 41, 59, 0.55);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 16px;
        padding: 22px;
        margin-bottom: 18px;
        backdrop-filter: blur(10px);
    }

    .status-dot {
        height: 10px;
        width: 10px;
        border-radius: 50%;
        display: inline-block;
        margin-right: 6px;
    }
    .status-online {
        background-color: #10B981;
        box-shadow: 0 0 8px #10B981;
    }
    .status-warning {
        background-color: #F59E0B;
        box-shadow: 0 0 8px #F59E0B;
    }
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SIDEBAR — CONTROLS & SPEED PRESETS
# ─────────────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### 🎬 **Clipo AI Studio**")
    st.caption("Autonomous Viral Shorts Engine • 100% Free Edition")
    st.divider()

    # System Status & Provider
    st.markdown("#### ⚡ AI Engine Provider")
    provider_choice = st.radio(
        "Select AI Engine",
        ["Google Gemini (Free - Recommended)", "Groq Cloud (Free Tier)"],
        index=0 if default_config.ai_provider == "gemini" else 1,
        help="Google Gemini offers generous free quota for viral clip detection and creative effect direction."
    )
    default_config.ai_provider = "gemini" if "Gemini" in provider_choice else "groq"

    if default_config.ai_provider == "gemini":
        if default_config.has_valid_gemini_key:
            st.markdown('<span class="status-dot status-online"></span> **Gemini AI**: Connected', unsafe_allow_html=True)
            st.caption(f"Model: `{default_config.gemini_model}`")
        else:
            st.markdown('<span class="status-dot status-warning"></span> **Gemini AI**: Key Needed', unsafe_allow_html=True)
            st.caption("Add key in Settings (Free at Google AI Studio)")
    else:
        if default_config.has_valid_groq_key:
            st.markdown('<span class="status-dot status-online"></span> **Groq AI**: Connected', unsafe_allow_html=True)
            st.caption(f"Model: `{default_config.groq_model}`")
        else:
            st.markdown('<span class="status-dot status-warning"></span> **Groq AI**: Key Needed', unsafe_allow_html=True)
            st.caption("Add key in Settings")

    st.markdown('<span class="status-dot status-online"></span> **Whisper STT**: Ready (CPU Int8)', unsafe_allow_html=True)
    st.markdown('<span class="status-dot status-online"></span> **FFmpeg Acceleration**: 15x Fast Blur', unsafe_allow_html=True)

    st.divider()

    # Speed Optimization Presets
    st.markdown("#### ⚡ Speed & Processing")
    whisper_options = {
        "⚡ Tiny (Ultra-Fast ~30s - Recommended)": "tiny",
        "⚖️ Base (Standard Balance)": "base",
        "🎯 Small (High Accuracy)": "small"
    }
    sel_w = st.selectbox(
        "Transcription Speed",
        list(whisper_options.keys()),
        index=0,
        help="'Tiny' transcribes a 10-min video in ~30s on CPU without heating your machine."
    )
    default_config.whisper_model = whisper_options[sel_w]

    st.divider()

    # Video Styling & Effects Defaults
    st.markdown("#### 🎨 Viral Editing & Captions")

    caption_opts = {
        "🔥 Alex Hormozi (Bold Yellow/Green Highlight)": "hormozi",
        "⚡ Cyberpunk Neon Glow": "neon",
        "⚪ Clean Minimalist": "clean",
        "❌ None (No Captions)": "none",
    }
    sel_caption = st.selectbox(
        "Captions Style",
        list(caption_opts.keys()),
        index=0,
    )
    default_config.caption_style = caption_opts[sel_caption]

    # Caption Font Size & Position Sliders
    c_fsize = st.slider("Caption Font Size", 38, 64, 52, help="52pt is large, punchy, and mobile-optimized.")
    default_config.caption_font_size = c_fsize

    c_mpos = st.slider("Caption Vertical Height (from bottom)", 280, 600, 450, step=20, help="450px places captions right in the sweet spot (lower-third), not cut off at the bottom.")
    default_config.caption_margin_v = c_mpos

    layout_opts = {
        "🎬 Cinematic Blur Background (Top Pick)": "blur_bg",
        "📱 9:16 Full Screen Center Crop": "crop",
        "🖥️ Original Fit (Letterbox)": "original",
    }
    sel_layout = st.selectbox(
        "9:16 Vertical Layout",
        list(layout_opts.keys()),
        index=0,
    )
    default_config.video_layout = layout_opts[sel_layout]

    effect_opts = {
        "🧠 AI Auto-Select (Gemini Decides)": "smart_auto",
        "💥 Hook Punch Zoom (First 1.8s)": "punch_zoom",
        "🎨 Vibrant Mobile Contrast": "vibrant_contrast",
        "🌅 Cinematic Golden Warm": "cinematic_warm",
        "⚪ Clean Source Colors": "none",
    }
    sel_effect = st.selectbox(
        "Visual Effect & Grade",
        list(effect_opts.keys()),
        index=0,
    )
    default_config.visual_effect = effect_opts[sel_effect]

    show_bar_toggle = st.checkbox("Include Animated Progress Bar", value=True)
    default_config.show_progress_bar = show_bar_toggle


# ─────────────────────────────────────────────────────────────────────────────
# HERO BANNER
# ─────────────────────────────────────────────────────────────────────────────

st.markdown("""
<div class="hero-container">
    <div class="hero-title">
        <span>🎬</span> Clipo AI — Free Viral Shorts Studio
    </div>
    <div class="hero-subtitle">
        Turn long videos and podcasts into high-retention <b>9:16 vertical shorts, reels, and TikToks</b>.
        Powered by <b>Google Gemini AI</b>, <b>Large Alex Hormozi Animated Captions</b>, <b>Cinematic Blurred Backgrounds</b>, and <b>Hook Punch Zooms</b>.
    </div>
</div>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# TABS INTERFACE
# ─────────────────────────────────────────────────────────────────────────────

tab_auto, tab_manual, tab_library, tab_transcripts, tab_settings = st.tabs([
    "🚀 Auto-Pilot Viral Clipper",
    "✂️ Precision Manual Trimmer",
    "📁 Rendered Video Library",
    "📝 Subtitles & Transcripts",
    "⚙️ Studio Settings & Free API Keys",
])


# ═════════════════════════════════════════════════════════════════════════════
# TAB 1: AUTO-PILOT VIRAL CLIPPER
# ═════════════════════════════════════════════════════════════════════════════

with tab_auto:
    st.markdown("### 🤖 Autonomous Multi-Genre Clip Extraction")
    st.markdown(
        "Extracts **ALL viral moments** across genres: **Gaming & Funny Laughs (GTA/Podcasts)**, **Curiosity Hooks**, "
        "**Tutorials & Hacks**, and **WTF Moments** in one scan without asking you to compromise."
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        video_input = st.text_input(
            "Video Source (YouTube URL or Local MP4 Path)",
            placeholder="https://www.youtube.com/watch?v=... or C:/Videos/gameplay.mp4",
        )
    with col2:
        st.write("")
        st.write("")
        sample_btn = st.button("💡 Load Demo URL")
        if sample_btn:
            video_input = "https://youtu.be/buNO0FkOcCc"
            st.session_state["demo_url"] = video_input

    if "demo_url" in st.session_state and not video_input:
        video_input = st.session_state["demo_url"]

    col_dur1, col_dur2 = st.columns(2)
    with col_dur1:
        clip_min_sec = st.slider("Min Clip Duration (seconds)", 15, 45, default_config.min_clip_duration)
        default_config.min_clip_duration = clip_min_sec
    with col_dur2:
        clip_max_sec = st.slider("Max Clip Duration (seconds)", 30, 90, default_config.max_clip_duration)
        default_config.max_clip_duration = clip_max_sec

    # Start Autonomous Pipeline Button
    start_auto = st.button("✨ Launch Autonomous Viral AI Clipper", type="primary", use_container_width=True)

    if start_auto:
        active_prov = default_config.effective_provider
        has_key = default_config.has_valid_gemini_key if active_prov == "gemini" else default_config.has_valid_groq_key

        if not video_input.strip():
            st.error("⚠️ Please provide a valid YouTube URL or local video path.")
        elif not has_key:
            st.error(
                f"⚠️ {active_prov.upper()} API Key is not configured! "
                f"Please add your free API key in the '⚙️ Studio Settings & Free API Keys' tab."
            )
        else:
            progress_bar = st.progress(0.0)
            status_text = st.empty()

            try:
                def update_progress(msg: str, pct: float):
                    status_text.markdown(f"**⏳ Status:** {msg}")
                    progress_bar.progress(min(max(pct, 0.0), 1.0))

                start_time = time.time()
                result = run_pipeline(
                    source=video_input.strip(),
                    config=default_config,
                    render_videos=True,
                    progress_callback=update_progress,
                )
                elapsed = time.time() - start_time

                progress_bar.progress(1.0)
                status_text.markdown(f"✅ **Extraction Completed in {elapsed:.1f}s!** Found {len(result.clips)} viral clips.")
                st.session_state["last_result"] = result
                st.balloons()

            except Exception as ex:
                st.error(f"❌ An error occurred during pipeline execution: {ex}")
                st.exception(ex)

    # Display Extracted Clips
    current_result = st.session_state.get("last_result", None)

    if not current_result:
        sample_candidates = [Path("examples/clip_data.json"), Path("clip_data.json")]
        for sc in sample_candidates:
            if sc.exists():
                try:
                    with open(sc, encoding="utf-8") as f:
                        saved_data = json.load(f)
                        if saved_data.get("clips"):
                            st.info("💡 Displaying pre-analyzed demo clips from `examples/clip_data.json`:")
                            current_result = type("Obj", (), {
                                "source": saved_data.get("url", "Demo Video"),
                                "clips": saved_data.get("clips", []),
                                "rendered_files": list(Path("output").glob("clip_*.mp4")),
                            })()
                            break
                except Exception:
                    pass

    if current_result and getattr(current_result, "clips", None):
        st.divider()
        clips_list = current_result.clips

        # Category Filter Pills
        categories_found = sorted(list(set([c.get("category", "General") for c in clips_list])))
        filter_options = ["🔥 All Clips"] + [f"📌 {cat}" for cat in categories_found]

        c_top1, c_top2 = st.columns([3, 1])
        with c_top1:
            selected_filter = st.radio(
                "Filter by Genre",
                filter_options,
                horizontal=True,
                label_visibility="collapsed",
            )
        with c_top2:
            st.metric("Total Clips Found", f"{len(clips_list)} Clips")

        filtered_clips = clips_list
        if selected_filter != "🔥 All Clips":
            target_cat = selected_filter.replace("📌 ", "")
            filtered_clips = [c for c in clips_list if c.get("category") == target_cat]

        st.write("")

        for idx, clip in enumerate(filtered_clips, 1):
            with st.container():
                effect_badge = clip.get('recommended_effect', 'punch_zoom').replace('_', ' ').title()
                cat_name = clip.get('category', 'Insight')
                mood_badge = clip.get('visual_mood', 'Viral')
                st.markdown(f"""
                <div class="glass-card">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <h4 style="margin: 0; font-size: 1.25rem; font-weight: 700; color: #FFFFFF;">
                            #{idx} {clip.get('title', 'Viral Clip')}
                        </h4>
                        <div>
                            <span class="badge-pill badge-viral">🔥 {clip.get('virality_score', 90)}% Viral</span>
                            <span class="badge-pill badge-category">📌 {cat_name}</span>
                            <span class="badge-pill badge-effect">🎬 {effect_badge}</span>
                            <span class="badge-pill badge-time">⏱️ {clip.get('start')} → {clip.get('end')}</span>
                        </div>
                    </div>
                    <div style="font-size: 0.95rem; color: #E2E8F0; margin-bottom: 6px;">
                        <b>Attention Hook:</b> <i>"{clip.get('hook', '')}"</i>
                    </div>
                    <div style="font-size: 0.85rem; color: #94A3B8; margin-bottom: 8px;">
                        <b>Why It Works:</b> {clip.get('summary', '')}
                    </div>
                    <div style="font-size: 0.82rem; color: #34D399;">
                        <b>Mood:</b> {mood_badge} • <b>Keywords:</b> {", ".join(clip.get("caption_highlight_keywords", [])) or "Auto-selected"}
                    </div>
                </div>
                """, unsafe_allow_html=True)

                col_video, col_text = st.columns([1, 2])
                with col_video:
                    rendered_path = clip.get("rendered_path")
                    if not rendered_path:
                        expected_file = Path("output") / f"clip_{idx:02d}.mp4"
                        if expected_file.exists():
                            rendered_path = str(expected_file)

                    if rendered_path and Path(rendered_path).exists():
                        st.video(rendered_path)
                        with open(rendered_path, "rb") as vf:
                            st.download_button(
                                label=f"⬇️ Download Clip #{idx} (MP4)",
                                data=vf,
                                file_name=Path(rendered_path).name,
                                mime="video/mp4",
                                key=f"dl_clip_{idx}_{int(time.time())}",
                                use_container_width=True,
                            )
                    else:
                        st.caption("🎬 Render this clip individually:")
                        render_this = st.button(f"⚡ Fast Render Clip #{idx}", key=f"render_{idx}")
                        if render_this:
                            with st.spinner(f"Rendering Clip #{idx} with Hormozi captions & 15x fast blur..."):
                                out_p = Path("output") / f"clip_{idx:02d}_{int(time.time())}.mp4"
                                cut_clip(
                                    source_file_or_url=current_result.source,
                                    start=clip["start"],
                                    end=clip["end"],
                                    output_path=out_p,
                                    aspect_ratio="9:16",
                                    layout=default_config.video_layout,
                                    visual_effect=clip.get("recommended_effect", default_config.visual_effect),
                                    caption_style=default_config.caption_style,
                                    font_size=default_config.caption_font_size,
                                    margin_v=default_config.caption_margin_v,
                                    highlight_keywords=clip.get("caption_highlight_keywords", []),
                                    add_progress_bar=default_config.show_progress_bar,
                                    quality=default_config.video_quality,
                                )
                                clip["rendered_path"] = str(out_p)
                                st.rerun()

                with col_text:
                    st.markdown("**Transcript Excerpt:**")
                    st.text_area(
                        label=f"Spoken Text #{idx}",
                        value=clip.get("text", "Spoken transcript excerpt."),
                        height=160,
                        key=f"txt_{idx}",
                        disabled=True,
                    )
                st.write("")


# ═════════════════════════════════════════════════════════════════════════════
# TAB 2: PRECISION MANUAL TRIMMER
# ═════════════════════════════════════════════════════════════════════════════

with tab_manual:
    st.markdown("### ✂️ Precision Manual Video Clipper")
    st.markdown("Clip any exact video segment with your selected layout, animated Hormozi captions, and hook punch zoom.")

    source_manual = st.text_input(
        "Video Source (URL or Path)",
        placeholder="https://www.youtube.com/watch?v=... or C:/Videos/input.mp4",
        key="manual_src"
    )

    c_s, c_e, c_ar = st.columns(3)
    with c_s:
        m_start = st.text_input("Start Timestamp", value="00:01:00")
    with c_e:
        m_end = st.text_input("End Timestamp", value="00:01:45")
    with c_ar:
        m_ratio = st.selectbox("Aspect Ratio", ["9:16", "1:1", "16:9"], index=0, key="manual_ratio")

    try:
        dur = ts_to_sec(m_end) - ts_to_sec(m_start)
        st.info(f"⏱️ Target Duration: **{dur:.1f} seconds** ({m_start} → {m_end})")
    except Exception:
        dur = 0

    c_opts1, c_opts2 = st.columns(2)
    with c_opts1:
        m_layout = st.selectbox("Framing Layout", ["Cinematic Blur Background", "Direct Center Crop"], key="m_layout")
    with c_opts2:
        m_bar = st.checkbox("Include Animated Progress Bar", value=True, key="m_bar")

    if st.button("🚀 Render Custom Clip", type="primary", use_container_width=True):
        if not source_manual:
            st.error("Please enter a valid video source.")
        elif dur <= 0:
            st.error("End timestamp must be strictly greater than start timestamp.")
        else:
            with st.spinner("Processing high-definition precision clip..."):
                try:
                    out_dir = Path("output")
                    out_dir.mkdir(exist_ok=True)
                    out_name = f"manual_{int(time.time())}.mp4"
                    out_file = out_dir / out_name

                    rendered = cut_clip(
                        source_file_or_url=source_manual.strip(),
                        start=m_start,
                        end=m_end,
                        output_path=out_file,
                        aspect_ratio=m_ratio,
                        layout="blur_bg" if "Blur" in m_layout else "crop",
                        visual_effect=default_config.visual_effect,
                        caption_style=default_config.caption_style,
                        font_size=default_config.caption_font_size,
                        margin_v=default_config.caption_margin_v,
                        add_progress_bar=m_bar,
                        quality=default_config.video_quality,
                    )
                    st.success("🎉 Clip rendered successfully!")
                    st.video(str(rendered))

                    with open(rendered, "rb") as f:
                        st.download_button(
                            "⬇️ Download Rendered MP4",
                            data=f,
                            file_name=out_name,
                            mime="video/mp4",
                            use_container_width=True,
                        )
                except Exception as e:
                    st.error(f"Render failed: {e}")
                    st.exception(e)


# ═════════════════════════════════════════════════════════════════════════════
# TAB 3: RENDERED VIDEO LIBRARY
# ═════════════════════════════════════════════════════════════════════════════

with tab_library:
    st.markdown("### 📁 Rendered Video Library")
    st.markdown("Browse, preview, and download all generated vertical clips.")

    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)
    video_files = sorted(list(output_dir.glob("*.mp4")), key=lambda p: p.stat().st_mtime, reverse=True)

    if not video_files:
        st.info("No rendered clips in `./output/` yet. Run Auto-Pilot or Manual Trimmer to generate clips!")
    else:
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for vf in video_files:
                zip_file.write(vf, arcname=vf.name)
        zip_buffer.seek(0)

        c_top1, c_top2 = st.columns([3, 1])
        with c_top1:
            st.caption(f"Showing {len(video_files)} exported video file(s).")
        with c_top2:
            st.download_button(
                "📦 Download All as ZIP",
                data=zip_buffer,
                file_name=f"clipo_all_shorts_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
                mime="application/zip",
                use_container_width=True,
            )

        st.write("")
        cols = st.columns(2)
        for i, vf in enumerate(video_files):
            col = cols[i % 2]
            with col:
                st.markdown(f"**🎬 {vf.name}**")
                size_mb = vf.stat().st_size / (1024 * 1024)
                mtime = datetime.fromtimestamp(vf.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
                st.caption(f"Size: {size_mb:.2f} MB • Rendered: {mtime}")
                st.video(str(vf))
                with open(vf, "rb") as f:
                    st.download_button(
                        f"⬇️ Download {vf.name}",
                        data=f,
                        file_name=vf.name,
                        mime="video/mp4",
                        key=f"lib_dl_{i}",
                        use_container_width=True,
                    )
                st.divider()


# ═════════════════════════════════════════════════════════════════════════════
# TAB 4: SUBTITLES & TRANSCRIPTS
# ═════════════════════════════════════════════════════════════════════════════

with tab_transcripts:
    st.markdown("### 📝 Subtitles & Full Transcripts")
    st.markdown("Inspect Whisper-generated timestamps, search dialogues, and download standard `.srt` subtitle files.")

    srt_candidates = list(Path("output").glob("*.srt")) + list(Path(".").glob("*.srt"))
    if not srt_candidates:
        st.info("No transcript `.srt` files found yet. They are automatically produced when running the pipeline.")
    else:
        selected_srt = st.selectbox(
            "Select Transcript to View",
            srt_candidates,
            format_func=lambda p: p.name,
        )

        if selected_srt and selected_srt.exists():
            with open(selected_srt, encoding="utf-8") as f:
                content = f.read()

            st.download_button(
                "⬇️ Download SRT Subtitle File",
                data=content,
                file_name=selected_srt.name,
                mime="text/plain",
            )

            search_query = st.text_input("🔍 Search keyword in transcript", placeholder="e.g. tokens, AI, cloud")
            if search_query.strip():
                matches = [line for line in content.split("\n") if search_query.lower() in line.lower()]
                st.caption(f"Found {len(matches)} matching lines:")
                for m in matches[:15]:
                    st.markdown(f"- `{m}`")
                st.divider()

            st.text_area("Full Subtitle Preview", content, height=450)


# ═════════════════════════════════════════════════════════════════════════════
# TAB 5: STUDIO SETTINGS & FREE API KEYS
# ═════════════════════════════════════════════════════════════════════════════

with tab_settings:
    st.markdown("### ⚙️ Studio Configuration & Free AI API Keys")
    st.markdown("Clipo AI is designed to run 100% free using Google Gemini API or Groq Cloud.")

    # 1. Google Gemini (Free)
    st.markdown("#### 🌟 1. Google Gemini API (Recommended & 100% Free)")
    st.markdown(
        "Get your instant free API key at **[Google AI Studio](https://aistudio.google.com/app/apikey)**."
    )
    current_gemini_key = default_config.gemini_api_key
    new_gemini_key = st.text_input(
        "Google Gemini API Key",
        value=current_gemini_key,
        type="password",
        help="Paste your AI Studio key starting with AIzaSy... or AQ...",
    )
    col_gem_save, col_gem_test = st.columns(2)
    with col_gem_save:
        if st.button("💾 Save Gemini Key to .env"):
            if new_gemini_key.strip():
                env_path = ROOT_DIR / ".env"
                lines = []
                if env_path.exists():
                    lines = [l for l in env_path.read_text(encoding="utf-8").splitlines() if not l.startswith("GEMINI_API_KEY=")]
                lines.insert(0, f"GEMINI_API_KEY={new_gemini_key.strip()}")
                env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                default_config.gemini_api_key = new_gemini_key.strip()
                st.success("Gemini API key saved to `.env`!")
                st.rerun()

    with col_gem_test:
        if st.button("🧪 Test Gemini Connection"):
            key_to_test = new_gemini_key.strip() or current_gemini_key
            if not key_to_test:
                st.error("Please enter a Gemini API Key first.")
            else:
                try:
                    from google import genai
                    c = genai.Client(api_key=key_to_test, http_options={"api_version": "v1beta"})
                    r = c.models.generate_content(
                        model=default_config.gemini_model,
                        contents="Respond with 'Gemini Connected Successfully!'",
                    )
                    st.success(f"Connection verified: {r.text}")
                except Exception as e:
                    st.error(f"Gemini test failed: {e}")

    st.divider()

    # 2. Groq Cloud (Free Tier)
    st.markdown("#### ⚡ 2. Groq Cloud API (Free Tier Alternative)")
    st.markdown("Get a free key from **[Groq Console](https://console.groq.com/keys)**.")
    current_groq_key = default_config.groq_api_key
    new_groq_key = st.text_input(
        "Groq API Key",
        value=current_groq_key,
        type="password",
    )
    col_groq_save, col_groq_test = st.columns(2)
    with col_groq_save:
        if st.button("💾 Save Groq Key to .env"):
            if new_groq_key.strip():
                env_path = ROOT_DIR / ".env"
                lines = []
                if env_path.exists():
                    lines = [l for l in env_path.read_text(encoding="utf-8").splitlines() if not l.startswith("GROQ_API_KEY=")]
                lines.insert(0, f"GROQ_API_KEY={new_groq_key.strip()}")
                env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                default_config.groq_api_key = new_groq_key.strip()
                st.success("Groq API key saved to `.env`!")
                st.rerun()

    with col_groq_test:
        if st.button("🧪 Test Groq Connection"):
            key_to_test = new_groq_key.strip() or current_groq_key
            if not key_to_test:
                st.error("Please enter a Groq API Key first.")
            else:
                try:
                    from groq import Groq
                    c = Groq(api_key=key_to_test)
                    r = c.chat.completions.create(
                        model="llama-3.3-70b-versatile",
                        messages=[{"role": "user", "content": "Respond with 'Connected'"}],
                        max_tokens=10,
                    )
                    st.success(f"Connection verified: {r.choices[0].message.content}")
                except Exception as e:
                    st.error(f"Groq test failed: {e}")
