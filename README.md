<div align="center">

# 🎬 CLIPO AI
### Autonomous Viral Shorts & Video Clipping Studio (100% Free Edition)

<p align="center">
  <a href="https://github.com/dhruv-lx/video-clipper">
    <img src="https://readme-typing-svg.demolab.com?font=Plus+Jakarta+Sans&weight=800&size=26&duration=2500&pause=800&color=8B5CF6&center=true&vCenter=true&multiline=false&width=720&height=50&lines=Turn+Long+Videos+Into+Viral+Shorts+In+Seconds;Powered+by+Google+Gemini+Free+AI+%2B+Whisper;Alex+Hormozi+Viral+Animated+Captions;Cinematic+Blurred+Backgrounds+%2B+Punch+Zooms;100%25+Free+%7C+Highest+1080p%2F4K+Quality" alt="Typing SVG" />
  </a>
</p>

[![CI Build](https://img.shields.io/badge/CI%20BUILD-PASSING-00A67E?style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/dhruv-lx/video-clipper)
[![Python Version](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Google Gemini](https://img.shields.io/badge/Google%20Gemini-100%25%20Free%20API-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://aistudio.google.com/)
[![Streamlit UI](https://img.shields.io/badge/Streamlit-1.40+-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Whisper STT](https://img.shields.io/badge/OpenAI%20Whisper-Speech--to--Text-00A67E?style=for-the-badge&logo=openai&logoColor=white)](https://github.com/openai/whisper)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-GPU%20Accelerated-007808?style=for-the-badge&logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](https://opensource.org/licenses/MIT)

<br/>

**Transform 2-hour YouTube podcasts, technical tutorials, and interviews into high-retention 9:16 vertical shorts, reels, and TikToks with AI-powered hook detection, Alex Hormozi animated subtitles, cinematic blurred backgrounds, and hook punch zooms.**

<p align="center">
  <a href="#-key-features"><b>Explore Features</b></a> •
  <a href="#-web-studio-walkthrough"><b>Web Studio UI</b></a> •
  <a href="#-quick-start"><b>Quick Start</b></a> •
  <a href="#-architecture"><b>Architecture</b></a> •
  <a href="#-cli-usage"><b>CLI Automation</b></a> •
  <a href="#-comparison"><b>Why Clipo?</b></a>
</p>

</div>

---

## ⚡ What is Clipo AI?

Editing long-form videos into short-form content manually takes hours of tedious work: scrubbing through timelines, finding hooks, manually cutting silence, cropping to vertical 9:16, generating styled subtitles, and rendering.

**Clipo AI automates the entire lifecycle in one unified pipeline with 100% free tools:**

```
[ 🎥 Paste YouTube Link / Upload Video ]
                   │
                   ▼
  1. 🎙️ Whisper Speech Recognition (Word-Level Timestamps, 100% Free Local)
                   │
                   ▼
  2. 🧠 Google Gemini 2.5 Flash AI (Identifies Viral Hooks & Directs Editing Effects)
                   │
                   ▼
  3. 🔥 Alex Hormozi Animated Captions (.ass Word Highlights in Yellow/Green)
                   │
                   ▼
  4. 🎬 Cinematic Blurred Background 9:16 Framing + Hook Punch Zoom (First 1.8s)
                   │
                   ▼
  5. 💎 Pristine 1080p/4K Master Rendering (CRF 18 + FFmpeg GPU/CPU)
                   │
                   ▼
[ 🚀 Ready-to-Post Viral Shorts + Batch ZIP Download ]
```

---

## ✨ Key Features

<table>
  <tr>
    <td width="50%">
      <h3>🌟 100% Free Google Gemini AI</h3>
      Powered by <b>Google Gemini 2.5 Flash / 2.0 Flash</b> via the official Google GenAI SDK. Free tier provides up to 15 RPM / 1M tokens/min with zero cost and no credit card needed! (Groq Cloud is also supported as an alternative).
    </td>
    <td width="50%">
      <h3>🔥 Alex Hormozi Animated Captions</h3>
      Renders <b>burned-in, animated word-by-word highlighted subtitles</b> in bold uppercase font with electric yellow & neon green accents and solid black outlines. Designed for maximum mobile scroll retention.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>🎬 Cinematic Blurred Background Framing</h3>
      No awkward tight crops cutting off speakers' shoulders or presentation slides! Uses professional <b>blurred & darkened background fill</b> for widescreen 16:9 videos into 9:16 vertical shorts.
    </td>
    <td width="50%">
      <h3>💥 Dynamic Hook Punch Zooms & Color Grading</h3>
      Smooth <b>1.15x hook punch zoom</b> in the first 1.8 seconds to stop viewers from scrolling away, paired with <i>Vibrant Mobile Contrast</i> and <i>Cinematic Golden Warm</i> color grading.
    </td>
  </tr>
  <tr>
    <td width="50%">
      <h3>💎 Pristine 1080p / 4K Video Quality</h3>
      Downloads genuine full-resolution video streams from YouTube (up to 4K/1080p60) and renders with <b>CRF 18 high-bitrate Lanczos scaling</b>, eliminating blurry pixelated exports.
    </td>
    <td width="50%">
      <h3>⚡ Local Speech-to-Text with Whisper</h3>
      High-precision speech recognition running 100% locally on your machine with <b>faster-whisper</b> and <b>openai-whisper</b>. Zero transcription costs or rate limits.
    </td>
  </tr>
</table>

---

## ⚡ Quick Start

### 1. Prerequisites
- **Python 3.10 to 3.13** installed
- **FFmpeg** installed on your system
- A free **[Google AI Studio API Key](https://aistudio.google.com/app/apikey)** (100% Free, no credit card required)

### 2. Configure Your Free API Key
Open `.env` in the `CLIPO` folder or configure directly in the Web Studio **⚙️ Settings tab**:
```ini
AI_PROVIDER=gemini
GEMINI_API_KEY=AIzaSy...your_free_key_here
GEMINI_MODEL=gemini-2.5-flash
```

### 3. Launch with 1-Click
Simply double-click **`run_app.bat`** in the project folder!
Or from terminal:
```bash
python -m streamlit run app.py
```
Opens in your browser automatically at `http://localhost:8501`.

---

## 💻 CLI Automation

```bash
# 🌟 Full Autonomous Viral Extraction with Gemini (Free):
python cli.py auto "https://www.youtube.com/watch?v=..." --provider gemini

# ✂️ Precision Manual Clipper with Hormozi Captions & Blurred Background:
python cli.py clip "https://www.youtube.com/watch?v=..." 01:15 01:55 --layout blur_bg --captions hormozi --effect punch_zoom

# 🎙️ Transcribe Audio to SRT:
python cli.py transcribe "podcast.mp4" -m base

# 🚀 Launch Web UI:
python cli.py ui
```

---

## 📄 License
MIT License. Crafted for creators, editors & builders. 🚀
