"""
Clipo AI — Studio v2.5 (Yellow Studio Light Mode)
Professional AI Video & Shorts Studio.
"""

import os
import sys
import json
import time
import zipfile
from io import BytesIO
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Tuple

import streamlit as st

# Ensure root directory is in sys.path
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import clipo
from clipo.config import Config, default_config
from clipo.audio import sec_to_ts, ts_to_sec, sanitize_filename
from clipo.video import cut_clip, verify_video_stream
from clipo.pipeline import run_pipeline

# -----------------------------------------------------------------------------
# PAGE CONFIG & YELLOW STUDIO LIGHT-MODE CSS DESIGN SYSTEM
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Clipo AI — Studio v2.5",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded"
)

STUDIO_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

/* ════════════════════════════════════════════════════════════════════════
   CLIPO AI — MINIMALIST SAAS LIGHT THEME (Linear / Vercel / Descript)
   ════════════════════════════════════════════════════════════════════════ */

:root {
    --bg-canvas: #F8F9FA;
    --bg-card: #FFFFFF;
    --bg-subtle: #F3F4F6;
    --bg-sidebar: #FFFFFF;
    --border: #E5E7EB;
    --border-strong: #D1D5DB;
    --text-primary: #111827;
    --text-secondary: #6B7280;
    --text-muted: #9CA3AF;
    --accent: #111827;
    --accent-hover: #1F2937;
    --amber: #D97706;
    --amber-soft: #FEF3C7;
    --amber-border: #FDE68A;
    --green: #059669;
    --green-soft: #ECFDF5;
    --red: #DC2626;
    --red-soft: #FEF2F2;
    --radius-sm: 6px;
    --radius-md: 8px;
    --radius-lg: 12px;
    --shadow-xs: 0 1px 2px rgba(17, 24, 39, 0.04);
    --shadow-sm: 0 2px 6px rgba(17, 24, 39, 0.05);
    --shadow-md: 0 8px 24px rgba(17, 24, 39, 0.07);
}

/* ── Global Canvas & Centered Container ── */
.stApp {
    background-color: var(--bg-canvas) !important;
    color: var(--text-primary);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}

.main .block-container,
.block-container {
    max-width: 1100px !important;
    margin: 0 auto !important;
    padding: 2.75rem 2rem 3rem 2rem !important;
}

/* ── Preserve Streamlit Header & Sidebar Toggle Buttons (ALWAYS VISIBLE) ── */
#MainMenu, footer, .stAppDeployButton {
    display: none !important;
}

header[data-testid="stHeader"] {
    background: transparent !important;
    box-shadow: none !important;
    height: 3.25rem !important;
    pointer-events: none !important;
    z-index: 999 !important;
}

/* Keep sidebar expand/collapse button clearly visible and clickable */
[data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapseButton"],
header[data-testid="stHeader"] button {
    pointer-events: auto !important;
    visibility: visible !important;
    opacity: 1 !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    background: #FFFFFF !important;
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    color: var(--text-primary) !important;
    box-shadow: var(--shadow-xs) !important;
    transition: background 0.15s ease, border-color 0.15s ease !important;
}
[data-testid="collapsedControl"]:hover,
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="stSidebarCollapseButton"]:hover,
header[data-testid="stHeader"] button:hover {
    background: var(--bg-subtle) !important;
    border-color: var(--border-strong) !important;
}

/* Hide broken raw ligature text fallback in Streamlit Material icons, never override icon font */
[data-testid="stIconMaterial"] {
    font-family: 'Material Symbols Rounded' !important;
    font-weight: normal !important;
    font-style: normal !important;
    line-height: 1 !important;
    letter-spacing: normal !important;
    text-transform: none !important;
    white-space: nowrap !important;
    word-wrap: normal !important;
    -webkit-font-smoothing: antialiased !important;
}

/* ── Typography (DO NOT override span/icon font-family globally!) ── */
h1, h2, h3, h4, h5, h6 {
    color: var(--text-primary) !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    letter-spacing: -0.02em;
}
h3 { font-size: 1.2rem !important; font-weight: 600 !important; margin: 0 0 0.35rem 0 !important; }
h4 { font-size: 0.92rem !important; font-weight: 600 !important; margin: 1.25rem 0 0.6rem 0 !important; color: var(--text-primary) !important; }
h5 { font-size: 0.85rem !important; font-weight: 600 !important; margin: 0.9rem 0 0.4rem 0 !important; }
p, label, li {
    color: var(--text-primary);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}
code, pre, .mono-text {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.84em;
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 7px; height: 7px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #D1D5DB; border-radius: 9999px; }
::-webkit-scrollbar-thumb:hover { background: #9CA3AF; }

/* ── Sidebar (Eliminate excess top gap!) ── */
[data-testid="stSidebar"] {
    background-color: var(--bg-sidebar) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stSidebar"] > div:first-child,
[data-testid="stSidebarContent"] {
    position: relative !important;
    padding-top: 0 !important;
}
[data-testid="stSidebarUserContent"] {
    padding-top: 0.75rem !important;
}
[data-testid="stSidebarHeader"] {
    position: absolute !important;
    top: 0.65rem !important;
    right: 0.85rem !important;
    left: auto !important;
    width: auto !important;
    height: auto !important;
    min-height: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    z-index: 20 !important;
    background: transparent !important;
    pointer-events: none !important;
}
[data-testid="stSidebarHeader"] button {
    pointer-events: auto !important;
}
[data-testid="stSidebar"] h3 {
    font-size: 0.7rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.06em !important;
    color: var(--text-secondary) !important;
    margin: 0.6rem 0 0.45rem 0 !important;
}
[data-testid="stSidebar"] hr {
    margin: 0.75rem 0 !important;
    border-color: var(--border) !important;
}
.sidebar-brand {
    display: flex;
    align-items: center;
    gap: 9px;
    min-height: 2.15rem;
    padding: 0 2.75rem 0.75rem 0;
    margin: 0 0 0.5rem 0;
    border-bottom: 1px solid var(--border);
}
.sidebar-brand-name {
    font-size: 0.94rem;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--text-primary);
}
.sidebar-brand-sub {
    font-size: 0.66rem;
    font-weight: 500;
    color: var(--text-muted);
    font-family: 'JetBrains Mono', monospace;
    margin-left: auto;
}

/* ── Top Header Bar (Single-Row, Restrained) ── */
.top-bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 12px 20px;
    margin: 0.25rem 0 1.5rem 0;
    box-shadow: var(--shadow-xs);
    gap: 12px;
    flex-wrap: wrap;
}
.top-bar-brand {
    display: flex;
    align-items: center;
    gap: 10px;
}
.top-bar-brand h2 {
    margin: 0 !important;
    font-size: 1rem !important;
    font-weight: 700 !important;
    letter-spacing: -0.02em;
    color: var(--text-primary) !important;
}
.brand-mark {
    width: 24px;
    height: 24px;
    border-radius: 6px;
    background: #111827;
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 0.75rem;
    font-weight: 700;
}
.version-tag {
    font-size: 0.7rem;
    font-weight: 500;
    color: var(--text-secondary);
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    padding: 2px 7px;
    border-radius: 5px;
    font-family: 'JetBrains Mono', monospace;
}
.top-bar-meta {
    display: flex;
    align-items: center;
    gap: 16px;
    flex-wrap: wrap;
    font-size: 0.78rem;
    color: var(--text-secondary);
}
.meta-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
}
.status-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
    flex-shrink: 0;
}
.dot-green { background: #10B981; }
.dot-amber { background: #D97706; }
.dot-slate { background: #6B7280; }

/* ── Sleek Underline Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    gap: 24px;
    background: transparent !important;
    border: none !important;
    border-bottom: 1px solid var(--border) !important;
    border-radius: 0 !important;
    padding: 0 !important;
    box-shadow: none !important;
    margin-bottom: 1.5rem !important;
}
.stTabs [data-baseweb="tab"] {
    height: 40px !important;
    background: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    border-radius: 0 !important;
    color: var(--text-secondary) !important;
    font-weight: 500 !important;
    font-size: 0.875rem !important;
    padding: 0 2px !important;
    margin-bottom: -1px !important;
    box-shadow: none !important;
    transition: color 0.15s ease, border-color 0.15s ease !important;
}
.stTabs [data-baseweb="tab"]:hover {
    color: var(--text-primary) !important;
    background: transparent !important;
}
.stTabs [aria-selected="true"] {
    color: var(--text-primary) !important;
    font-weight: 600 !important;
    background: transparent !important;
    border-bottom: 2px solid #111827 !important;
    box-shadow: none !important;
}
.stTabs [data-baseweb="tab-highlight"] {
    background-color: #111827 !important;
}

/* ── Inputs, Textareas & Selectboxes (42px Aligned Baseline) ── */
.stTextInput input {
    height: 42px !important;
    min-height: 42px !important;
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    color: var(--text-primary) !important;
    font-size: 0.875rem !important;
    padding: 0 12px !important;
    box-shadow: var(--shadow-xs) !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
}
.stTextArea textarea {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    color: var(--text-primary) !important;
    font-size: 0.85rem !important;
    box-shadow: var(--shadow-xs) !important;
}
.stTextInput input:focus, .stTextArea textarea:focus {
    border-color: #111827 !important;
    box-shadow: 0 0 0 3px rgba(17, 24, 39, 0.08) !important;
    outline: none !important;
}
.stTextInput label, .stSelectbox label, .stSlider label, .stTextArea label, .stFileUploader label {
    font-size: 0.8rem !important;
    font-weight: 500 !important;
    color: var(--text-secondary) !important;
    margin-bottom: 8px !important;
}
.stSlider {
    padding-top: 0.45rem !important;
    padding-bottom: 0.7rem !important;
}
.stSlider [data-testid="stTickBarMin"],
.stSlider [data-testid="stTickBarMax"] {
    font-size: 0.72rem !important;
    color: var(--text-muted) !important;
    margin-top: 4px !important;
}
.stSelectbox [data-baseweb="select"] > div {
    min-height: 40px !important;
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    box-shadow: var(--shadow-xs) !important;
}
.stSelectbox [data-baseweb="select"] > div:hover {
    border-color: var(--border-strong) !important;
}

/* ── Buttons (Sleek Charcoal Primary + Subtle White Secondary) ── */
.stButton > button,
.stDownloadButton > button {
    height: 42px !important;
    min-height: 42px !important;
    border-radius: var(--radius-md) !important;
    font-size: 0.85rem !important;
    font-weight: 500 !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
    padding: 0 16px !important;
    background: #FFFFFF !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    box-shadow: var(--shadow-xs) !important;
    transition: background 0.15s ease, border-color 0.15s ease, transform 0.12s ease !important;
    width: 100% !important;
    justify-content: center !important;
    white-space: nowrap !important;
}
.stButton > button:hover,
.stDownloadButton > button:hover {
    background: var(--bg-subtle) !important;
    border-color: var(--border-strong) !important;
}
.stButton > button:active,
.stDownloadButton > button:active {
    transform: translateY(1px);
}
.stButton > button[kind="primary"] {
    height: 46px !important;
    min-height: 46px !important;
    background: #111827 !important;
    color: #FFFFFF !important;
    border: 1px solid #111827 !important;
    font-weight: 600 !important;
    font-size: 0.9rem !important;
    box-shadow: var(--shadow-sm) !important;
}
.stButton > button[kind="primary"] p,
.stButton > button[kind="primary"] span {
    color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover {
    background: #1F2937 !important;
    border-color: #1F2937 !important;
    box-shadow: var(--shadow-md) !important;
}
.stButton > button:disabled {
    background: #F3F4F6 !important;
    color: #9CA3AF !important;
    border-color: #E5E7EB !important;
    cursor: not-allowed !important;
}
.stButton > button:disabled p,
.stButton > button:disabled span {
    color: #9CA3AF !important;
}

/* ── Unified Accent on Sliders, Checkboxes, Radios, Progress (NO Streamlit Red!) ── */
.stSlider [data-baseweb="slider"] div[role="slider"] {
    background-color: #111827 !important;
    border: 2px solid #FFFFFF !important;
    box-shadow: 0 1px 4px rgba(17, 24, 39, 0.25) !important;
    width: 16px !important;
    height: 16px !important;
}
.stSlider [data-testid="stSliderThumbValue"] {
    color: var(--text-primary) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.78rem !important;
    font-weight: 500 !important;
}
.stSlider [data-baseweb="slider"] > div > div > div:first-child {
    background: #E5E7EB !important;
    height: 4px !important;
}
.stSlider [data-baseweb="slider"] > div > div > div:nth-child(2) {
    background: #111827 !important;
    height: 4px !important;
}

.stCheckbox input[type="checkbox"]:checked + div,
.stCheckbox label span[data-baseweb="checkbox"] {
    accent-color: #111827 !important;
}
[data-baseweb="checkbox"] > span:first-child {
    border-color: #D1D5DB !important;
    border-radius: 4px !important;
}
[data-baseweb="checkbox"][aria-checked="true"] > span:first-child,
input[type="checkbox"]:checked ~ span {
    background-color: #111827 !important;
    border-color: #111827 !important;
}

.stRadio [role="radiogroup"] label {
    background: #FFFFFF !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    padding: 8px 12px !important;
    margin-bottom: 6px !important;
    font-size: 0.82rem !important;
    transition: border-color 0.15s ease, background 0.15s ease !important;
}
.stRadio [role="radiogroup"] label:hover {
    border-color: var(--border-strong) !important;
    background: var(--bg-subtle) !important;
}
.stRadio [data-baseweb="radio"] input:checked + div {
    border-color: #111827 !important;
    background: #111827 !important;
}

.stProgress > div {
    background: #E5E7EB !important;
    border-radius: 9999px !important;
    height: 6px !important;
}
.stProgress > div > div {
    background: #111827 !important;
    border-radius: 9999px !important;
}

/* ── Expanders (Clean border, NEVER break chevron icon font) ── */
.stExpander {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-lg) !important;
    box-shadow: var(--shadow-xs) !important;
    overflow: hidden !important;
    margin: 0.75rem 0 !important;
}
.stExpander summary {
    padding: 12px 16px !important;
    font-size: 0.84rem !important;
    font-weight: 500 !important;
    color: var(--text-primary) !important;
    background: var(--bg-card) !important;
}
.stExpander summary:hover {
    background: var(--bg-canvas) !important;
}
.stExpander details[open] > div {
    padding: 14px 16px !important;
    border-top: 1px solid var(--border) !important;
}

/* ── Unified White Dashboard Cards ── */
.studio-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    padding: 20px 22px;
    box-shadow: var(--shadow-xs);
    margin-bottom: 16px;
}
.studio-card-danger {
    background: var(--red-soft);
    border: 1px solid #FECACA;
    border-radius: var(--radius-lg);
    padding: 20px 22px;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--bg-card) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-lg) !important;
    padding: 18px 20px !important;
    box-shadow: var(--shadow-xs) !important;
    margin-bottom: 16px !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover {
    border-color: var(--border-strong) !important;
    box-shadow: var(--shadow-sm) !important;
}

/* ── Badges (Restrained, Minimal) ── */
.badge-green {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.72rem;
    font-weight: 500;
    color: #065F46;
    background: var(--green-soft);
    border: 1px solid #A7F3D0;
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
}
.badge-yellow {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.72rem;
    font-weight: 500;
    color: #92400E;
    background: var(--amber-soft);
    border: 1px solid var(--amber-border);
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
}
.badge-neutral {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.72rem;
    font-weight: 500;
    color: var(--text-secondary);
    background: var(--bg-subtle);
    border: 1px solid var(--border);
    padding: 2px 8px;
    border-radius: 6px;
    white-space: nowrap;
    font-family: 'JetBrains Mono', monospace;
}

/* ── Clip Card Internal Layout ── */
.clip-hdr {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
}
.clip-title {
    font-size: 0.9rem;
    font-weight: 600;
    color: var(--text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    flex: 1;
    min-width: 0;
}
.clip-meta-row {
    display: flex;
    gap: 6px;
    align-items: center;
    flex-wrap: wrap;
    margin-bottom: 10px;
}
.clip-hook-line {
    font-size: 0.8rem;
    color: var(--text-secondary);
    line-height: 1.45;
    margin: 0 0 12px 0;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    min-height: 2.3em;
}

video {
    border-radius: 8px !important;
    border: 1px solid var(--border) !important;
    margin-bottom: 12px !important;
}

/* ── Minimalist Alerts & File Uploader ── */
.stAlert {
    border-radius: var(--radius-md) !important;
    border: 1px solid var(--border) !important;
    box-shadow: none !important;
}
.stFileUploader [data-testid="stFileUploaderDropzone"] {
    background: var(--bg-canvas) !important;
    border: 1px dashed var(--border-strong) !important;
    border-radius: var(--radius-lg) !important;
}

/* ── Live 4-Stage Pipeline Dashboard (Linear-style) ── */
@keyframes spinRing {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}
@keyframes progressFlow {
    0% { background-position: 0% 50%; }
    100% { background-position: 200% 50%; }
}
@keyframes pulseDot {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.35; }
}

.live-dash {
    background: #FFFFFF;
    border: 1px solid #D1D5DB;
    border-radius: 12px;
    padding: 22px 24px;
    margin: 12px 0 24px 0;
    box-shadow: var(--shadow-md);
}
.live-dash-head {
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 18px;
}
.radar-spinner {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 2.5px solid #E5E7EB;
    border-top-color: #111827;
    animation: spinRing 0.8s linear infinite;
    flex-shrink: 0;
}
.lock-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: var(--amber-soft);
    color: #92400E;
    border: 1px solid var(--amber-border);
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.03em;
    padding: 2px 8px;
    border-radius: 5px;
    text-transform: uppercase;
}
.big-pct {
    margin-left: auto;
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.4rem;
    font-weight: 600;
    color: #111827;
}
.stage-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    margin: 14px 0 16px 0;
}
@media (max-width: 768px) {
    .stage-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.stage-card {
    background: #F9FAFB;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 10px 12px;
    display: flex;
    flex-direction: column;
    gap: 2px;
}
.stage-card.done {
    background: #ECFDF5;
    border-color: #A7F3D0;
}
.stage-card.active {
    background: #FFFFFF;
    border-color: #111827;
    box-shadow: 0 0 0 1px #111827;
}
.stage-card.pending {
    opacity: 0.55;
}
.stage-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.78rem;
    font-weight: 600;
    color: #111827;
}
.stage-num {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.68rem;
    color: #6B7280;
    margin-right: 4px;
}
.stage-sub {
    font-size: 0.71rem;
    color: #6B7280;
}
.shimmer-track {
    width: 100%;
    height: 6px;
    background: #E5E7EB;
    border-radius: 9999px;
    overflow: hidden;
    margin: 4px 0 14px 0;
}
.shimmer-fill {
    height: 100%;
    border-radius: 9999px;
    background: linear-gradient(90deg, #111827, #374151, #D97706, #111827);
    background-size: 200% 100%;
    animation: progressFlow 1.8s linear infinite;
    transition: width 0.35s ease;
}
.live-term {
    background: #111827;
    border-radius: 8px;
    padding: 10px 14px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.74rem;
    line-height: 1.55;
}
.live-term div {
    color: #9CA3AF !important;
    font-family: 'JetBrains Mono', monospace !important;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.live-term div.last {
    color: #F9FAFB !important;
    font-weight: 500;
}
.ui-lock-note {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-top: 10px;
    font-size: 0.74rem;
    color: #6B7280;
    flex-wrap: wrap;
}
.dot-pulse {
    display: inline-block;
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #D97706;
    animation: pulseDot 1.2s ease-in-out infinite;
    margin-right: 6px;
}

/* ── Section Divider Spacing ── */
hr {
    border: none !important;
    border-top: 1px solid var(--border) !important;
    margin: 1.75rem 0 !important;
}

/* ── Reduced Motion ── */
@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
    }
}
</style>
"""
st.markdown(STUDIO_CSS, unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# STARTUP HEALTH CHECK
# -----------------------------------------------------------------------------
_health_errors = []
import shutil
if not shutil.which("ffmpeg"):
    _health_errors.append("FFmpeg not found — install it and add to PATH")

try:
    from google import genai
except ImportError:
    _health_errors.append("google-genai not installed — run: pip install google-genai")

try:
    from faster_whisper import WhisperModel
except ImportError:
    _health_errors.append("faster-whisper not installed — run: pip install faster-whisper")

if _health_errors:
    st.error("Setup issues detected:")
    for err in _health_errors:
        st.error(f"• {err}")

from clipo.editing import (
    CaptionStyle, BrandingConfig, MotionEffectConfig, SpeedRampConfig,
    AutoReframeConfig, AudioEnhancementConfig, ColorGradeConfig, StickerConfig
)
from clipo.ai import find_viral_clips
from clipo.config import fetch_available_models

CLIPO_LOGO_SVG = """<svg width="28" height="28" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">
  <rect width="28" height="28" rx="7" fill="#111827"/>
  <path d="M9.5 8.5L19.5 14L9.5 19.5V8.5Z" fill="#FFFFFF"/>
  <rect x="6.5" y="7" width="2" height="14" rx="1" fill="#F59E0B"/>
  <circle cx="21" cy="7.5" r="2.2" fill="#F59E0B"/>
</svg>"""

# -----------------------------------------------------------------------------
# PERSISTENT LEFT SIDEBAR (ALL TABS)
# -----------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"""
    <div class='sidebar-brand'>
        {CLIPO_LOGO_SVG}
        <span class='sidebar-brand-name'>Clipo AI</span>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("### Studio Presets")
    preset_choice = st.radio(
        "Quick Presets",
        ["Custom", "Crazy Edit Mode", "Clean Vlog", "Shorts / Reels"],
        label_visibility="collapsed"
    )
    
    st.markdown("---")
    st.markdown("### Engine Toggles")
    auto_trim_silence = st.checkbox("Auto-Trim Silence", value=True)
    voice_clean = st.checkbox("Voice Clean & Denoise", value=True)
    depth_masking = st.checkbox("Hook Headline Boost (Top Title)", value=False)
    hook_sfx = st.checkbox("Hook Impact SFX", value=True)
    auto_bgm = st.checkbox("Auto BGM + Ducking", value=True)
    smooth_zoom = st.checkbox("Smooth Dynamic Zoom", value=False)
    auto_emoji = st.checkbox("AI Keyword Color Pops", value=True)
    split_screen = st.checkbox("Auto Split-Screen (2 Speakers)", value=True)
    face_tracking = st.checkbox("Face-Tracking Reframe", value=True)
    bad_take_killer = st.checkbox("Bad-Take Killer", value=True)
    skin_tone_protect_toggle = st.checkbox("Skin Tone Protect", value=True)
    stabilize_toggle = st.checkbox("Video Stabilization (Slow CPU)", value=False)
    export_post_pack = st.checkbox("Export Upload Post Pack (.txt)", value=True)
    show_progress = st.checkbox("Progress Bar Overlay", value=True)

    st.markdown("---")
    st.markdown("### Output Format")
    aspect_ratio = st.selectbox("Output Format", ["9:16 (Vertical Shorts)", "1:1 (Square)", "16:9 (Landscape)", "4:5 (Portrait)"], index=0)

# -----------------------------------------------------------------------------
# TOP BAR
# -----------------------------------------------------------------------------
api_dot_cls = "dot-green" if default_config.has_valid_gemini_key else "dot-amber"
api_label = "API Connected" if default_config.has_valid_gemini_key else "API Key Missing"
current_model = default_config.gemini_model or "auto"

st.markdown(f"""
<div class='top-bar'>
    <div class='top-bar-brand'>
        {CLIPO_LOGO_SVG}
        <h2>Clipo AI</h2>
        <span class='version-tag'>Studio v2.5</span>
    </div>
    <div class='top-bar-meta'>
        <span class='meta-item'><span class='status-dot {api_dot_cls}'></span>{api_label}</span>
        <span class='meta-item'><span class='status-dot dot-slate'></span>Whisper: {default_config.whisper_model}</span>
        <span class='meta-item'><span class='status-dot dot-slate'></span>{current_model[:20]}</span>
    </div>
</div>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 5 MAIN TABS
# -----------------------------------------------------------------------------
tabs = st.tabs(["Auto-Pilot", "Manual Trimmer", "Library", "Transcripts", "Settings"])

from urllib.parse import urlparse, parse_qs

DEMO_FALLBACK_URL = "https://www.w3schools.com/html/mov_bbb.mp4"
SUPPORTED_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def validate_video_source(source: str) -> Tuple[bool, str, str]:
    """
    Validate that the video source is either a valid YouTube URL
    or an existing local video file (or the built-in demo URL).
    Returns (is_valid, cleaned_source, friendly_error_message).
    """
    raw = (source or "").strip().strip('"').strip("'")
    if not raw:
        return (
            False,
            "",
            "Please enter a YouTube link (e.g. `https://www.youtube.com/watch?v=...`) "
            "or choose a local video file before running.",
        )

    if raw == DEMO_FALLBACK_URL:
        return True, raw, ""

    lower = raw.lower()
    if lower.startswith(("http://", "https://")):
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        for prefix in ("www.", "m.", "music."):
            if host.startswith(prefix):
                host = host[len(prefix):]

        if host == "youtu.be":
            video_id = parsed.path.strip("/").split("/")[0]
            if video_id:
                return True, raw, ""
        elif host == "youtube.com":
            path = parsed.path.rstrip("/")
            qs = parse_qs(parsed.query)
            if path == "/watch" and qs.get("v") and qs["v"][0].strip():
                return True, raw, ""
            if any(path.startswith(p) and len(path) > len(p) for p in ("/shorts/", "/live/", "/embed/")):
                return True, raw, ""

        return (
            False,
            "",
            "Only YouTube links are supported for online videos. "
            "Please paste a valid YouTube URL (like `https://www.youtube.com/watch?v=...` or `https://youtu.be/...`) "
            "or provide a local video file path.",
        )

    # Local file check
    p = Path(raw)
    if p.exists() and p.is_file():
        if p.suffix.lower() in SUPPORTED_VIDEO_EXTS:
            return True, str(p), ""
        return (
            False,
            "",
            f"Unsupported file type `{p.suffix or 'unknown'}`. "
            "Please select a video file (`.mp4`, `.mov`, `.mkv`, `.webm`, `.avi`, or `.m4v`).",
        )

    if any(sep in raw for sep in ("/", "\\", ":")) or p.suffix.lower() in SUPPORTED_VIDEO_EXTS:
        return (
            False,
            "",
            "Video file not found at that path. Please double-check the file location and try again.",
        )

    return (
        False,
        "",
        "That doesn't look like a valid YouTube link or local video file. "
        "Please paste a YouTube URL (e.g. `https://www.youtube.com/watch?v=...`) "
        "or a local `.mp4` file path.",
    )


def format_friendly_error(raw_error: str) -> str:
    """Translate technical exceptions into clear, non-technical messages."""
    msg = (raw_error or "").strip()
    low = msg.lower()

    if any(k in low for k in ("api_key_invalid", "invalid api key", "api key not valid", "401", "403", "unauthorized", "permission_denied", "gemini_api_key")):
        return (
            "Your Gemini API Key is missing, invalid, or expired. "
            "Please go to the **Settings** tab, enter a valid Gemini API Key, and click **Save API Key**."
        )
    if any(k in low for k in ("429", "quota", "rate limit", "resource_exhausted", "too many requests")):
        return (
            "The AI service is temporarily busy or your API quota is full. "
            "Please wait a minute and try again, or check your Gemini API usage limits."
        )
    if any(k in low for k in ("private video", "video unavailable", "sign in to confirm", "age-restricted", "members-only", "copyright")):
        return (
            "This YouTube video cannot be accessed (it may be private, deleted, age-restricted, or require sign-in). "
            "Please try another public YouTube video or upload/use a local video file."
        )
    if any(k in low for k in ("unable to download", "unsupported url", "yt-dlp", "http error 404", "could not download", "download failed")):
        return (
            "Could not download the YouTube video. Please verify the YouTube link works in your browser "
            "and check your internet connection."
        )
    if any(k in low for k in ("timed out", "timeout", "name resolution", "connectionerror", "connection refused", "failed to establish a new connection")):
        return (
            "Network connection problem. Please check your internet connection and try again."
        )
    if any(k in low for k in ("no speech", "empty transcript", "transcript is empty")):
        return (
            "No spoken words were detected in this video, so clips could not be generated. "
            "Please try a video with clear speech."
        )
    if "no clips" in low or "0 clips" in low:
        return (
            "No viral clip moments were found for your duration settings. "
            "Try lowering Min Duration or using a longer video."
        )
    if any(k in low for k in ("ffmpeg", "moov atom", "invalid data found")):
        return (
            "Video processing failed because the video file could not be read. "
            "Please try another video or re-download the file."
        )
    return (
        "Something went wrong while processing your video. "
        "Please check your video link, settings, and internet connection, then try again."
    )


# =============================================================================
# TAB 1: AUTO-PILOT
# =============================================================================
with tabs[0]:
    st.markdown("### Auto-Pilot")
    st.markdown("Automatically ingest videos, transcribe with Whisper, analyze with Gemini AI, and generate high-retention viral shorts.")

    col1, col2 = st.columns([4.8, 1.4], vertical_alignment="bottom")
    with col1:
        video_source = st.text_input("Video Source (YouTube URL or local path)", placeholder="https://www.youtube.com/watch?v=... or C:/Videos/input.mp4")
    with col2:
        load_demo = st.button("Load Demo Video", use_container_width=True)

    if load_demo:
        demo_path = ROOT_DIR / "output" / "demo_sample.mp4"
        if demo_path.exists():
            st.session_state["demo_video"] = str(demo_path)
            st.success(f"Loaded demo video: {demo_path.name}")
        else:
            st.info("Demo video will be generated or use sample path.")
            st.session_state["demo_video"] = "https://www.w3schools.com/html/mov_bbb.mp4"

    if "demo_video" in st.session_state and not video_source:
        video_source = st.session_state["demo_video"]

    # Collapsible Editing & Quality Settings
    with st.expander("Editing & Quality Settings", expanded=False):
        st.markdown("""
        - **Caption Style**: Kinetic Bold Highlight
        - **Auto-Reframe**: 9:16 Face-Tracking Active
        - **Color Grade**: Cinematic Teal & Orange
        - **AI Audio**: -14 LUFS Loudness Norm + De-Noise
        - **Speed Ramp**: Smart Jump-Cuts
        - **Effects**: Text Behind Subject, Bad-Take Killer, Stabilize, HSL, Skin Tone Protect, Film Grain, Hook Boost, Vignette
        """)

        st.markdown("#### Clip Editing Options")
        aec1, aec2, aec3 = st.columns(3)
        with aec1:
            ap_burn_caps = st.checkbox("Burn Captions", value=True, key="ap_burn_caps")
            ap_speed = st.selectbox("Speed Ramp", ["None", "Slow-mo", "Timelapse"], index=0, key="ap_speed")
        with aec2:
            ap_motion = st.selectbox("Motion Effect", ["None", "Zoom", "Slow Zoom"], index=0, key="ap_motion")
            ap_color = st.selectbox("Color Grade", ["None", "Cinematic", "Warm", "Vibrant"], index=0, key="ap_color")
        with aec3:
            ap_end_screen = st.checkbox("Add End Screen", value=False, key="ap_end_screen")
            ap_callout = st.text_input("Callout Text", placeholder="e.g. Subscribe!", key="ap_callout")

    st.markdown("#### Detection Settings")
    cc1, cc2, cc3 = st.columns(3)
    with cc1:
        min_dur = st.slider("Min Duration (sec)", 10, 30, 15)
    with cc2:
        max_dur = st.slider("Max Duration (sec)", 30, 90, 60)
    with cc3:
        max_clips = st.slider("Max Clips to Generate", 1, 20, 5)

    st.markdown("<br>", unsafe_allow_html=True)
    _is_running = bool(st.session_state.get("autopilot_running", False))
    _btn_col1, _btn_col2 = st.columns([4.2, 1.0])
    with _btn_col1:
        launch_autopilot = st.button(
            "Pipeline Running..." if _is_running else "Launch Auto-Pilot Pipeline",
            type="primary",
            use_container_width=True,
            disabled=_is_running,
        )
    with _btn_col2:
        reset_autopilot = st.button(
            "Reset",
            type="secondary",
            use_container_width=True,
            help="Stop/revoke active pipeline lock, clear status/logs, and reset session state.",
        )

    if reset_autopilot:
        st.session_state["autopilot_running"] = False
        st.session_state.pop("demo_video", None)
        st.session_state.pop("verified_files", None)
        _out_dir = ROOT_DIR / "output"
        for _f in (_out_dir / ".pipeline_status.json", _out_dir / "pipeline.log"):
            if _f.exists():
                try:
                    _f.unlink()
                except OSError:
                    pass
        st.success("Process & session reset. You can start fresh now.")
        time.sleep(0.4)
        st.rerun()


    if launch_autopilot:
        is_valid_src, cleaned_src, src_err = validate_video_source(video_source)
        if not default_config.has_valid_gemini_key:
            st.error(
                "Gemini API Key is missing or revoked. Please open the **Settings** tab, "
                "paste your Gemini API Key, and click **Save API Key** before launching Auto-Pilot."
            )
        elif not is_valid_src:
            st.error(src_err)
        elif st.session_state.get("autopilot_running"):
            st.warning("Auto-Pilot is still running in the background. Please wait for it to finish.")
        else:
            video_source = cleaned_src
            import threading
            import traceback

            out_dir = ROOT_DIR / "output"
            out_dir.mkdir(exist_ok=True)
            log_path = out_dir / "pipeline.log"
            status_path = out_dir / ".pipeline_status.json"

            st.session_state["autopilot_running"] = True
            st.session_state["verified_files"] = {}

            # Map aspect ratio string to format
            ar_map = {
                "9:16 (Vertical Shorts)": "9:16",
                "1:1 (Square)": "1:1",
                "16:9 (Landscape)": "16:9",
                "4:5 (Portrait)": "4:5"
            }
            aspect = ar_map.get(aspect_ratio, "9:16")

            log_lines: list[str] = []
            state = {
                "status": "Starting Auto-Pilot Pipeline…",
                "pct": 0.0,
                "done": False,
                "error": None,
                "clips": 0,
                "rendered": 0,
                "started": time.time(),
                "last_update": time.time(),
            }

            def _persist_status() -> None:
                try:
                    tmp_st = status_path.with_suffix(".tmp")
                    tmp_st.write_text(json.dumps({
                        "running": not state["done"],
                        "status": state["status"],
                        "pct": float(state["pct"]),
                        "error": state["error"],
                        "clips": int(state["clips"]),
                        "rendered": int(state["rendered"]),
                        "started": float(state["started"]),
                        "last_update": float(state["last_update"]),
                    }), encoding="utf-8")
                    tmp_st.replace(status_path)
                except Exception:
                    pass

            def _log(msg: str) -> None:
                line = f"[{time.strftime('%H:%M:%S')}] {msg}"
                log_lines.append(line)
                try:
                    with open(log_path, "a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
                except Exception:
                    pass

            def _progress(msg, pct):
                state["status"] = msg
                state["pct"] = float(pct)
                state["last_update"] = time.time()
                _log(f"{int(pct * 100)}% | {msg}")
                _persist_status()

            _persist_status()

            def _worker():
                _log(f"START | source={str(video_source)[:120]} | preset={preset_choice} | ar={aspect} | max_clips={max_clips}")
                try:
                    res = run_pipeline(
                        source=video_source,
                        config=default_config,
                        render_videos=True,
                        progress_callback=_progress,
                        aspect_ratio=aspect,
                        remove_silence=auto_trim_silence,
                        add_progress_bar=show_progress,
                        depth_masking=depth_masking,
                        audio_enhance=voice_clean,
                        hook_sfx=hook_sfx,
                        auto_bgm=auto_bgm,
                        smooth_zoom=smooth_zoom,
                        auto_emoji=auto_emoji,
                        split_screen=split_screen,
                        export_post_pack=export_post_pack,
                        face_tracking=face_tracking,
                        bad_take_killer=bad_take_killer,
                        skin_tone_protect=skin_tone_protect_toggle,
                        stabilize=stabilize_toggle,
                        preset=preset_choice,
                        max_clips=max_clips,
                        min_duration=min_dur,
                        max_duration=max_dur,
                        burn_captions=ap_burn_caps,
                        motion_effect="slow_zoom" if ap_motion == "Slow Zoom" else ("zoom" if ap_motion == "Zoom" else "none"),
                        zoom_level=1.3 if ap_motion in ("Zoom", "Slow Zoom") else 1.0,
                        color_grade={"None": "none", "Cinematic": "cinematic", "Warm": "warm", "Vibrant": "vibrant"}[ap_color],
                        speed_ramp={"None": "none", "Slow-mo": "slowmo", "Timelapse": "timelapse"}[ap_speed],
                        callout_type=None if not ap_callout else "label",
                        callout_text=ap_callout,
                        end_screen=ap_end_screen,
                        end_screen_text="Subscribe!",
                        end_screen_duration=5.0,
                    )
                    state["clips"] = len(res.clips)
                    state["rendered"] = len(res.rendered_files)
                    _log(f"DONE | clips={len(res.clips)} rendered={len(res.rendered_files)}")
                except Exception as e:
                    state["error"] = f"{type(e).__name__}: {e}"
                    _log("FAILED:\n" + traceback.format_exc())
                finally:
                    state["done"] = True
                    state["last_update"] = time.time()
                    _persist_status()

            threading.Thread(target=_worker, name="autopilot-worker", daemon=True).start()
            _log("Worker thread started")

            import html as _html

            ph_status = st.empty()
            # Lock the rest of the page visually while Auto-Pilot runs (prevents double-click)
            lock_css = st.empty()
            lock_css.markdown(
                """
                <style>
                [data-testid="stSidebar"], .stTabs [data-baseweb="tab-list"], .stButton, .stSlider, .stTextInput {
                    pointer-events: none !important;
                    opacity: 0.55 !important;
                    filter: grayscale(0.2);
                    transition: opacity 0.25s ease;
                }
                </style>
                """,
                unsafe_allow_html=True,
            )

            stages = [
                ("Audio Extract", "Download / extract", 0, 15, "01"),
                ("Whisper AI", "Transcribe + word sync", 15, 40, "02"),
                ("Gemini Hooks", "Find viral moments", 40, 60, "03"),
                ("FFmpeg Render", "Edit, captions & verify", 60, 100, "04"),
            ]

            while not state["done"]:
                elapsed = time.time() - state["started"]
                idle = time.time() - state["last_update"]
                pct = int(max(0.0, min(1.0, state["pct"])) * 100)

                stage_cards_html = ""
                for s_name, s_sub, lo, hi, icon in stages:
                    if pct >= hi or (hi == 100 and state["done"]):
                        cls, badge = "done", "Done"
                    elif lo <= pct < hi:
                        cls, badge = "active", "Active"
                    else:
                        cls, badge = "pending", "Queued"
                    stage_cards_html += (
                        f'<div class="stage-card {cls}">'
                        f'<div class="stage-top"><span><span class="stage-num">{icon}</span>{s_name}</span><span style="font-size:0.68rem;color:#6B7280;">{badge}</span></div>'
                        f'<div class="stage-sub">{s_sub}</div>'
                        f'</div>'
                    )

                tail_lines = log_lines[-3:] if log_lines else ["Initializing pipeline workers…"]
                term_html = ""
                for li, ln in enumerate(tail_lines):
                    cls_l = "last" if li == len(tail_lines) - 1 else ""
                    term_html += f'<div class="{cls_l}">{_html.escape(ln[:140])}</div>'

                stale_warning = (
                    '<div style="margin-top:8px;padding:7px 12px;background:#FEF3C7;border-radius:8px;'
                    'font-size:0.76rem;color:#92400E;">'
                    'Heavy step in progress (download / transcription / AI analysis). Keep this tab open.</div>'
                    if idle > 75 else ""
                )

                safe_status = _html.escape(str(state["status"]))
                ph_status.markdown(
                    f"""
                    <div class="live-dash">
                      <div class="live-dash-head">
                        <div class="radar-spinner"></div>
                        <div style="flex:1;min-width:180px;">
                          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:3px;">
                            <span class="lock-pill">Locked</span>
                            <span style="font-size:0.78rem;color:#57534E;font-family:'JetBrains Mono',monospace;">
                              {int(elapsed // 60):02d}:{int(elapsed % 60):02d}
                            </span>
                          </div>
                          <div style="font-size:1.0rem;font-weight:700;color:#141413;">{safe_status}</div>
                        </div>
                        <div class="big-pct">{pct}%</div>
                      </div>
                      <div class="stage-grid">{stage_cards_html}</div>
                      <div class="shimmer-track">
                        <div class="shimmer-fill" style="width:{max(3, pct)}%;"></div>
                      </div>
                      <div class="live-term">{term_html}</div>
                      <div class="ui-lock-note">
                        <span><span class="dot-pulse"></span>Controls locked until render completes</span>
                        <span>Saving to <code>{out_dir.name}/</code></span>
                      </div>
                      {stale_warning}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                time.sleep(0.45)

            ph_status.empty()
            lock_css.empty()
            st.session_state["autopilot_running"] = False

            if state["error"]:
                st.error(format_friendly_error(state["error"]))
                with st.expander("Technical Details & Pipeline Log", expanded=False):
                    st.caption(f"Raw error: {state['error']}")
                    st.code("\n".join(log_lines[-80:]), language="text")
            else:
                st.success(
                    f"Pipeline complete. {state['clips']} clip(s) detected, "
                    f"{state['rendered']} rendered & verified."
                )
                with st.expander("Pipeline Log", expanded=False):
                    st.code("\n".join(log_lines[-60:]), language="text")
                time.sleep(0.4)
                st.rerun()

    # Persistent Live Status & Pipeline Log (ALWAYS survives browser refresh / Streamlit rerun!)
    _status_file = ROOT_DIR / "output" / ".pipeline_status.json"
    _log_file = ROOT_DIR / "output" / "pipeline.log"
    if _log_file.exists() and not launch_autopilot:
        import html as _html_p
        _pstate: dict = {}
        if _status_file.exists():
            try:
                _pstate = json.loads(_status_file.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                _pstate = {}
        _is_active = bool(_pstate.get("running", False))
        # Sync session lock with disk status
        if _is_active:
            st.session_state["autopilot_running"] = True
        elif st.session_state.get("autopilot_running"):
            st.session_state["autopilot_running"] = False

        _log_tail = _log_file.read_text(encoding="utf-8", errors="ignore").splitlines()[-10:]
        if _log_tail:
            _pct_p = int(max(0.0, min(1.0, float(_pstate.get("pct", 1.0 if not _is_active else 0.0)))) * 100)
            _stat_txt = _html_p.escape(str(_pstate.get("status") or ("Active run in background" if _is_active else "Last run complete")))
            _elapsed_p = max(0, int(time.time() - float(_pstate.get("started", time.time())))) if _is_active else 0
            _term_p = "".join(
                f'<div class="{"last" if i == len(_log_tail) - 1 else ""}">{_html_p.escape(ln[:160])}</div>'
                for i, ln in enumerate(_log_tail[-10:])
            )
            _pill_lbl = "Running" if _is_active else ("Failed" if _pstate.get("error") else "Completed")
            _pill_cls = "badge-yellow" if _is_active else ("badge-yellow" if _pstate.get("error") else "badge-green")
            _spinner_html = '<div class="radar-spinner"></div>' if _is_active else ''
            _time_html = f'<span style="font-size:0.78rem;color:#6B7280;font-family:\'JetBrains Mono\',monospace;">{_elapsed_p // 60:02d}:{_elapsed_p % 60:02d}</span>' if _is_active else ''
            _bar_html = f'<div class="shimmer-track"><div class="shimmer-fill" style="width:{max(3, _pct_p)}%;"></div></div>' if _is_active else ''
            _pct_html = f'<div class="big-pct">{_pct_p}%</div>' if _is_active else ''

            with st.expander(f"Console Log & Pipeline Status ({_pill_lbl})", expanded=True):
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:center;gap:12px;margin-bottom:12px;flex-wrap:wrap;">
                      {_spinner_html}
                      <span class="{_pill_cls}">{_pill_lbl}</span>
                      {_time_html}
                      <strong style="font-size:0.9rem;color:#111827;flex:1;min-width:180px;">{_stat_txt}</strong>
                      {_pct_html}
                    </div>
                    {_bar_html}
                    <div class="live-term">{_term_p}</div>
                    """,
                    unsafe_allow_html=True,
                )
                _rc1, _rc2 = st.columns(2)
                with _rc1:
                    if st.button("Refresh Status", key="refresh_pipeline_status", use_container_width=True):
                        st.rerun()
                with _rc2:
                    if _is_active and st.button("Reset Lock", key="reset_pipeline_lock", use_container_width=True):
                        st.session_state["autopilot_running"] = False
                        try:
                            _pstate["running"] = False
                            _status_file.write_text(json.dumps(_pstate), encoding="utf-8")
                        except Exception:
                            pass
                        st.rerun()
                with st.expander("View Full Log File", expanded=False):
                    st.code("\n".join(_log_file.read_text(encoding="utf-8", errors="ignore").splitlines()[-80:]), language="text")

    # Detected Viral Clips Grid
    st.markdown("---")
    st.markdown("### Render Queue")
    
    output_dir = ROOT_DIR / "output"
    output_dir.mkdir(exist_ok=True)
    clip_files = sorted(list(output_dir.glob("*.mp4")), key=lambda p: p.stat().st_mtime, reverse=True)

    # Verify each clip's streams once per session so badges reflect reality
    if "verified_files" not in st.session_state:
        st.session_state["verified_files"] = {}
    for _cp in clip_files:
        _k = str(_cp)
        if _k not in st.session_state["verified_files"]:
            _info = verify_video_stream(str(_cp))
            st.session_state["verified_files"][_k] = _info["ok"]

    # Load real clip metadata & group clips into per-video folders from clips_*.json
    clips_meta: dict[str, dict] = {}
    clip_folder_map: dict[str, str] = {}
    folder_order: list[str] = []
    for _jf in sorted(output_dir.glob("clips_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            _jdata = json.loads(_jf.read_text(encoding="utf-8", errors="ignore"))
            _src_raw = str(_jdata.get("source") or _jf.stem.replace("clips_", "")).strip()
            # Clean readable folder label (YouTube ID or filename stem)
            if "youtu.be/" in _src_raw:
                _folder_lbl = _src_raw.split("youtu.be/")[-1].split("?")[0]
            elif "v=" in _src_raw:
                _folder_lbl = _src_raw.split("v=")[-1].split("&")[0]
            else:
                _folder_lbl = Path(_src_raw).stem[:32] or _jf.stem.replace("clips_", "")[:32]
            if _folder_lbl not in folder_order:
                folder_order.append(_folder_lbl)
            for _c in _jdata.get("clips", []):
                rp = _c.get("rendered_path")
                if rp:
                    name_k = Path(rp).name
                    if name_k not in clips_meta:
                        clips_meta[name_k] = _c
                    if name_k not in clip_folder_map:
                        clip_folder_map[name_k] = _folder_lbl
        except Exception:
            continue

    if not clip_files:
        st.info("No viral clips generated yet. Run Auto-Pilot above to generate clips.")
    else:
        import html as _html_card
        # Group existing clip files into folder buckets (latest folder first)
        folders: dict[str, list[Path]] = {}
        for _fl in folder_order:
            folders[_fl] = []
        for _cp in clip_files:
            if _cp.name == "demo_sample.mp4":
                continue
            _fk = clip_folder_map.get(_cp.name, "Other / Manual Clips")
            folders.setdefault(_fk, []).append(_cp)
        # Drop empty folders
        active_folders = [(k, v) for k, v in folders.items() if v]
        if not active_folders:
            st.info("No viral clips generated yet. Run Auto-Pilot above to generate clips.")

        global_idx = 0
        for f_i, (folder_name, f_clips) in enumerate(active_folders):
            f_total_mb = sum(p.stat().st_size for p in f_clips) / (1024 * 1024)
            f_label = f"{folder_name}  ·  {len(f_clips)} clip{'s' if len(f_clips) != 1 else ''}  ·  {f_total_mb:.1f} MB"
            with st.expander(f_label, expanded=(f_i == 0)):
                # Per-folder ZIP download
                if len(f_clips) > 1:
                    _fzip = BytesIO()
                    with zipfile.ZipFile(_fzip, "w", zipfile.ZIP_DEFLATED) as _zf:
                        for _fc in f_clips:
                            _zf.write(_fc, _fc.name)
                    _fzip.seek(0)
                    st.download_button(
                        f"Download Folder ({len(f_clips)} clips as ZIP)",
                        data=_fzip,
                        file_name=f"clipo_{sanitize_filename(folder_name)}.zip",
                        mime="application/zip",
                        key=f"dl_folder_zip_{f_i}",
                        use_container_width=True,
                    )

                cols = st.columns(2, gap="medium")
                for local_idx, clip_path in enumerate(f_clips):
                    idx = global_idx
                    global_idx += 1
                    with cols[local_idx % 2]:
                        clip_key = str(clip_path)
                        verified = st.session_state.get("verified_files", {}).get(clip_key, False)
                        meta = clips_meta.get(clip_path.name, {})
                        hook_disp = str(meta.get("hook") or meta.get("title") or "AI-curated viral moment ready to post.").strip()
                        score_val = meta.get("virality_score")
                        size_mb = clip_path.stat().st_size / (1024 * 1024)
                        score_badge = f"<span class='badge-yellow'>{score_val}% Score</span>" if score_val else ""
                        safe_name = _html_card.escape(clip_path.name)
                        safe_hook = _html_card.escape(hook_disp)

                        with st.container(border=True):
                            st.markdown(f"""
                            <div class='clip-hdr'>
                                <span class='clip-title' title='{safe_name}'>{safe_name}</span>
                                <span class='badge-{"green" if verified else "yellow"}' style='flex-shrink:0;'>
                                    {'Verified' if verified else 'Needs Render'}
                                </span>
                            </div>
                            <div class='clip-meta-row'>
                                {score_badge}
                                <span class='badge-neutral'>{size_mb:.1f} MB</span>
                            </div>
                            <p class='clip-hook-line'><b>Hook:</b> “{safe_hook}”</p>
                            """, unsafe_allow_html=True)

                            if verified:
                                try:
                                    st.video(str(clip_path))
                                except Exception:
                                    pass
                            else:
                                st.warning("No valid video stream detected. Click Render to rebuild.")

                            b1, b2 = st.columns(2)
                            with b1:
                                with open(clip_path, "rb") as f:
                                    st.download_button(
                                        "Download MP4",
                                        data=f,
                                        file_name=clip_path.name,
                                        mime="video/mp4",
                                        key=f"dl_auto_{idx}",
                                        use_container_width=True,
                                    )
                            with b2:
                                if st.button(f"Render #{idx+1}", key=f"render_{idx}", use_container_width=True):
                                    try:
                                        from clipo.video import cut_clip, verify_video_stream
                                        import subprocess
                                        dur_probe = subprocess.run(
                                            ["ffprobe", "-v", "error", "-show_entries",
                                             "format=duration", "-of", "csv=p=0", str(clip_path)],
                                            capture_output=True, text=True, timeout=30,
                                        )
                                        try:
                                            dur = float(dur_probe.stdout.strip()) if dur_probe.returncode == 0 else 0.0
                                        except ValueError:
                                            dur = 0.0
                                        if dur <= 0:
                                            dur = 60.0

                                        tmp_out = clip_path.with_suffix(".rerender.mp4")
                                        cut_clip(
                                            source_file_or_url=str(clip_path),
                                            start=0.0,
                                            end=dur,
                                            output_path=str(tmp_out),
                                            aspect_ratio="9:16",
                                            add_progress_bar=show_progress,
                                            color_grade="cinematic",
                                        )
                                        stream_info = verify_video_stream(str(tmp_out))
                                        if stream_info["ok"]:
                                            tmp_out.replace(clip_path)
                                            st.session_state["verified_files"][clip_key] = True
                                            st.success(f"Re-rendered and verified: {clip_path.name}")
                                        else:
                                            if tmp_out.exists():
                                                tmp_out.unlink()
                                            st.session_state["verified_files"][clip_key] = False
                                            st.error(f"Re-render missing video: {stream_info['error']}")
                                    except Exception as e:
                                        st.error(f"Re-render failed: {e}")
                                    st.rerun()

                            pack_file = clip_path.with_name(f"{clip_path.stem}_POST_PACK.txt")
                            if pack_file.exists():
                                st.download_button(
                                    "Download Post Pack",
                                    data=pack_file.read_text(encoding="utf-8", errors="ignore"),
                                    file_name=pack_file.name,
                                    mime="text/plain",
                                    key=f"dl_pack_{idx}",
                                    use_container_width=True,
                                )

                            with st.expander(f"Edit Captions (#{idx+1})", expanded=False):
                                default_cap_txt = str(meta.get("text") or meta.get("hook") or "").strip()
                                edited_cap = st.text_area(
                                    "Fix any caption words below:",
                                    value=default_cap_txt,
                                    height=90,
                                    key=f"edit_cap_txt_{idx}",
                                )
                                if st.button(f"Re-Burn Captions #{idx+1}", key=f"reburn_cap_{idx}", use_container_width=True):
                                    if not edited_cap.strip():
                                        st.warning("Caption text khali hai!")
                                    else:
                                        with st.spinner("Re-burning clean captions (~2s)..."):
                                            try:
                                                from clipo.video import reburn_captions_only, verify_video_stream
                                                _tmp_cap_out = clip_path.with_suffix(".capfix.mp4")
                                                reburn_captions_only(
                                                    clip_path=clip_path,
                                                    new_text=edited_cap.strip(),
                                                    output_path=_tmp_cap_out,
                                                    caption_style="kinetic",
                                                    auto_emoji=True,
                                                )
                                                _chk = verify_video_stream(str(_tmp_cap_out))
                                                if _chk["ok"]:
                                                    _tmp_cap_out.replace(clip_path)
                                                    st.session_state["verified_files"][clip_key] = True
                                                    st.success(f"Captions updated: {clip_path.name}")
                                                    st.rerun()
                                                else:
                                                    _tmp_cap_out.unlink(missing_ok=True)
                                                    st.error(f"Re-burn failed: {_chk['error']}")
                                            except Exception as e:
                                                st.error(f"Caption edit failed: {e}")

# =============================================================================
# TAB 2: MANUAL TRIMMER
# =============================================================================
with tabs[1]:
    st.markdown("### Manual Trimmer")
    
    # Aspect ratio mapping
    ar_map = {
        "9:16 (Vertical Shorts)": "9:16",
        "1:1 (Square)": "1:1",
        "16:9 (Landscape)": "16:9",
        "4:5 (Portrait)": "4:5"
    }
    
    col_src, col_dur = st.columns([3, 1])
    with col_src:
        manual_source = st.text_input("Video Source Path for Trimming", placeholder="C:/Videos/source.mp4")
    with col_dur:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.markdown("<div class='badge-yellow'>Duration: 00:03:45</div>", unsafe_allow_html=True)

    tcol1, tcol2 = st.columns(2)
    with tcol1:
        start_tc = st.text_input("Start Timecode", value="00:01:00")
    with tcol2:
        end_tc = st.text_input("End Timecode", value="00:01:45")

    st.markdown("#### Aspect Ratio")
    ar_cols = st.columns(4)
    with ar_cols[0]:
        st.button("9:16 Vertical", use_container_width=True)
    with ar_cols[1]:
        st.button("1:1 Square", use_container_width=True)
    with ar_cols[2]:
        st.button("16:9 Landscape", use_container_width=True)
    with ar_cols[3]:
        st.button("4:5 Portrait", use_container_width=True)

    # 3 Sub-tabs for Manual Trimmer
    sub_tabs = st.tabs(["A. Caption & Motion", "B. Color & Audio", "C. Speed & Export"])
    
    with sub_tabs[0]:
        st.markdown("##### Captions & Motion")
        cap_style = st.selectbox("Caption Style", ["Kinetic Bold Yellow", "Clean Minimal White", "Glow Neon", "Typewriter"])
        burn_caps = st.checkbox("Burn Captions into Video", value=True)
        caption_text = st.text_input("Caption Text (what appears on screen)", placeholder="e.g. This is amazing!")
        motion_effect = st.selectbox("Motion Effect", ["Dynamic Punch-In", "Smooth Zoom", "Pan & Scan", "None"])
        zoom_level = st.slider("Zoom Level", 1.0, 2.0, 1.2, 0.1)

        st.markdown("##### Callouts & End Screen")
        callout_type = st.selectbox("Callout Type", ["None", "Arrow", "Circle", "Label"], index=0)
        callout_text = st.text_input("Callout Text", placeholder="e.g. Look here!")
        ccol1, ccol2 = st.columns(2)
        with ccol1:
            callout_x = st.slider("Callout X", 0.0, 1.0, 0.5, 0.1)
        with ccol2:
            callout_y = st.slider("Callout Y", 0.0, 1.0, 0.5, 0.1)
        end_screen = st.checkbox("Add End Screen", value=False)
        end_screen_text = st.text_input("End Screen Text", value="Subscribe!")
        end_screen_duration = st.slider("End Screen Duration (sec)", 2.0, 10.0, 5.0, 0.5)

    with sub_tabs[1]:
        st.markdown("##### Color & Audio")
        color_grade = st.selectbox("Color Grade Preset", ["Cinematic Teal & Orange", "Vibrant Social", "Moody Film", "Neutral Studio"])
        skin_protect = st.checkbox("Skin Tone Protection", value=True)
        film_grain = st.checkbox("Add Subtle Film Grain", value=False)
        audio_enhance = st.checkbox("Studio Voice Enhancement & De-Noise", value=True)
        loudness_norm = st.checkbox("Loudness Normalization (-14 LUFS)", value=True)

    with sub_tabs[2]:
        st.markdown("##### Speed & Export")
        speed_ramp = st.selectbox("Speed Ramping", ["Normal (1.0x)", "Smart Jump-Cut (Remove Pauses)", "Fast Action (1.5x)"])
        codec_choice = st.selectbox("Export Codec", ["H.264 (Broad Compatibility)", "H.265 / HEVC (High Quality)", "ProRes 422"])
        stabilize = st.checkbox("Gyro / AI Video Stabilization", value=True)

        st.markdown("##### Branding & Stickers")
        branding_file = st.file_uploader("Branding Logo (PNG/JPG)", type=["png", "jpg", "jpeg"])
        brow1, brow2 = st.columns(2)
        with brow1:
            branding_position = st.selectbox("Logo Position", ["bottom_right", "bottom_left", "top_right", "top_left", "center"], index=0)
            branding_opacity = st.slider("Logo Opacity", 0.1, 1.0, 0.8, 0.1)
        sticker_file = st.file_uploader("Sticker Overlay (PNG/JPG)", type=["png", "jpg", "jpeg"])
        scol1, scol2, scol3 = st.columns(3)
        with scol1:
            sticker_x = st.slider("Sticker X", 0.0, 1.0, 0.5, 0.1)
        with scol2:
            sticker_y = st.slider("Sticker Y", 0.0, 1.0, 0.5, 0.1)
        with scol3:
            sticker_scale = st.slider("Sticker Scale", 0.05, 0.5, 0.2, 0.05)
        sticker_opacity = st.slider("Sticker Opacity", 0.1, 1.0, 1.0, 0.1)

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Render Custom Clip", type="primary", use_container_width=True):
        is_valid_manual, cleaned_manual, manual_err = validate_video_source(manual_source)
        if not is_valid_manual:
            st.error(manual_err)
        else:
            manual_source = cleaned_manual
            with st.spinner("Rendering custom clip with applied settings..."):
                try:
                    out_dir = ROOT_DIR / "output"
                    out_dir.mkdir(exist_ok=True)
                    out_name = f"custom_clip_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
                    out_path = out_dir / out_name
                    
                    # Map UI values to internal values
                    cap_style_map = {
                        "Kinetic Bold Yellow": "kinetic",
                        "Clean Minimal White": "minimal",
                        "Glow Neon": "kinetic",
                        "Typewriter": "kinetic"
                    }
                    motion_map = {
                        "Dynamic Punch-In": "zoom",
                        "Smooth Zoom": "zoom",
                        "Pan & Scan": "pan",
                        "None": "none"
                    }
                    color_map = {
                        "Cinematic Teal & Orange": "cinematic",
                        "Vibrant Social": "vibrant",
                        "Moody Film": "film",
                        "Neutral Studio": "none"
                    }
                    speed_map = {
                        "Normal (1.0x)": "none",
                        "Smart Jump-Cut (Remove Pauses)": "jumpcut",
                        "Fast Action (1.5x)": "fast"
                    }
                    codec_map = {
                        "H.264 (Broad Compatibility)": "H.264",
                        "H.265 / HEVC (High Quality)": "H.265",
                        "ProRes 422": "ProRes"
                    }
                    
                    # Save uploaded branding/sticker files to temp paths
                    import tempfile as _tempfile
                    branding_path_str = None
                    sticker_path_str = None
                    if branding_file is not None:
                        _ext = Path(branding_file.name).suffix
                        _branding_tmp = Path(_tempfile.gettempdir()) / f"branding_{os.getpid()}{_ext}"
                        _branding_tmp.write_bytes(branding_file.getbuffer())
                        branding_path_str = str(_branding_tmp)
                    if sticker_file is not None:
                        _ext = Path(sticker_file.name).suffix
                        _sticker_tmp = Path(_tempfile.gettempdir()) / f"sticker_{os.getpid()}{_ext}"
                        _sticker_tmp.write_bytes(sticker_file.getbuffer())
                        sticker_path_str = str(_sticker_tmp)
                    
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    
                    def progress_cb(msg):
                        status_text.text(msg)
                        progress_bar.progress(min(progress_bar._value + 10, 90) if progress_bar._value else 10)
                    
                    cut_clip(
                        source_file_or_url=manual_source,
                        start=start_tc,
                        end=end_tc,
                        output_path=out_path,
                        aspect_ratio=ar_map.get(aspect_ratio, "9:16"),
                        remove_silence=auto_trim_silence,
                        add_progress_bar=show_progress,
                        caption_style=cap_style_map.get(cap_style, "kinetic"),
                        burn_captions=burn_caps,
                        motion_effect=motion_map.get(motion_effect, "none"),
                        zoom_level=zoom_level,
                        color_grade=color_map.get(color_grade, "none"),
                        skin_tone_protect=skin_protect,
                        film_grain=film_grain,
                        audio_enhance=audio_enhance,
                        loudness_norm=loudness_norm,
                        speed_ramp=speed_map.get(speed_ramp, "none"),
                        codec=codec_map.get(codec_choice, "H.264"),
                        stabilize=stabilize,
                        # Caption text (burned into video)
                        clip_hook=caption_text,
                        clip_text=caption_text,
                        # Callouts
                        callout_type=(callout_type if callout_type != "None" else None),
                        callout_x=callout_x,
                        callout_y=callout_y,
                        callout_text=callout_text,
                        # End screen
                        end_screen=end_screen,
                        end_screen_text=end_screen_text,
                        end_screen_duration=end_screen_duration,
                        # Branding
                        branding_path=branding_path_str,
                        branding_opacity=branding_opacity,
                        branding_position=branding_position,
                        # Stickers
                        sticker_path=sticker_path_str,
                        sticker_x=sticker_x,
                        sticker_y=sticker_y,
                        sticker_scale=sticker_scale,
                        sticker_opacity=sticker_opacity,
                        progress_callback=progress_cb,
                    )
                    progress_bar.progress(100)
                    status_text.text("Render complete!")
                    st.success(f"Custom clip rendered: {out_name}")
                    
                    with open(out_path, "rb") as f:
                        st.download_button("Download MP4", data=f, file_name=out_name, mime="video/mp4")
                except Exception as e:
                    st.error(format_friendly_error(str(e)))
                    with st.expander("Technical Details", expanded=False):
                        st.code(str(e), language="text")

# =============================================================================
# TAB 3: LIBRARY
# =============================================================================
with tabs[2]:
    st.markdown("### Library")
    
    output_dir = ROOT_DIR / "output"
    output_dir.mkdir(exist_ok=True)
    all_clips = sorted(list(output_dir.glob("*.mp4")), key=lambda p: p.stat().st_mtime, reverse=True)
    
    total_size_mb = sum(p.stat().st_size for p in all_clips) / (1024 * 1024)

    stat_col1, stat_col2, stat_col3 = st.columns(3)
    with stat_col1:
        st.markdown(f"<div class='studio-card'><b>Total Clips:</b> {len(all_clips)}</div>", unsafe_allow_html=True)
    with stat_col2:
        st.markdown(f"<div class='studio-card'><b>Total Size:</b> {total_size_mb:.2f} MB</div>", unsafe_allow_html=True)
    with stat_col3:
        if all_clips:
            # Create ZIP in memory
            zip_buffer = BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
                for c in all_clips:
                    zip_file.write(c, c.name)
            zip_buffer.seek(0)
            st.download_button(
                "Download All (ZIP)",
                data=zip_buffer,
                file_name=f"clipo_library_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
                mime="application/zip",
                use_container_width=True
            )

    st.markdown("---")
    if not all_clips:
        st.info("Your library is currently empty. Generate clips in Auto-Pilot or Manual Trimmer.")
    else:
        for idx, clip_path in enumerate(all_clips):
            file_size_mb = clip_path.stat().st_size / (1024 * 1024)
            mod_time = datetime.fromtimestamp(clip_path.stat().st_mtime).strftime('%Y-%m-%d %H:%M:%S')
            
            with st.container():
                cols = st.columns([3, 1, 1])
                with cols[0]:
                    st.markdown(f"**{clip_path.name}**  \n<span style='color: var(--text-secondary); font-size: 12px;'>Size: {file_size_mb:.2f} MB • Modified: {mod_time}</span>", unsafe_allow_html=True)
                with cols[1]:
                    with open(clip_path, "rb") as f:
                        st.download_button("Download", data=f, file_name=clip_path.name, mime="video/mp4", key=f"lib_dl_{idx}")
                with cols[2]:
                    if st.button("Delete", key=f"lib_del_{idx}"):
                        try:
                            clip_path.unlink()
                            st.success(f"Deleted {clip_path.name}")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Could not delete: {e}")

# =============================================================================
# TAB 4: TRANSCRIPTS
# =============================================================================
with tabs[3]:
    st.markdown("### Transcripts")
    
    srt_dir = ROOT_DIR / "output"
    srt_dir.mkdir(exist_ok=True)
    srt_files = sorted(list(srt_dir.glob("*.srt")), key=lambda p: p.stat().st_mtime, reverse=True)

    col_l, col_r = st.columns([1, 1])
    
    with col_l:
        st.markdown("#### Subtitle Files")
        search_srt = st.text_input("Search Transcripts", placeholder="Type keyword...")
        
        if not srt_files:
            st.info("No .srt subtitle files found in output directory.")
            selected_srt_content = "No transcript selected or available."
        else:
            selected_srt = st.selectbox("Select .srt file", srt_files, format_func=lambda p: p.name)
            if selected_srt and selected_srt.exists():
                selected_srt_content = selected_srt.read_text(encoding="utf-8", errors="ignore")
                
                st.download_button(
                    "Download SRT",
                    data=selected_srt_content,
                    file_name=selected_srt.name,
                    mime="text/plain"
                )
            else:
                selected_srt_content = ""

    with col_r:
        st.markdown("#### Preview")
        st.text_area("Transcript Content", value=selected_srt_content if 'selected_srt_content' in locals() else "", height=350)

# =============================================================================
# TAB 5: SETTINGS
# =============================================================================
with tabs[4]:
    st.markdown("### Settings")

    st.markdown("#### 1. Gemini API Key Setup")
    st.markdown("Enter your Gemini API key (supports `AIzaSy...`, `AQ...`, `ya29...`, `agy-byom...` without prefix rejection).")
    
    current_key_masked = ""
    if default_config.gemini_api_key:
        k = default_config.gemini_api_key
        current_key_masked = k[:6] + "..." + k[-4:] if len(k) > 10 else "***"

    new_api_key = st.text_input("Gemini API Key", value="", type="password", placeholder=f"Current: {current_key_masked}" if current_key_masked else "Paste API Key here...")
    
    col_save_key, col_revoke_key = st.columns(2)
    with col_save_key:
        if st.button("Save API Key", use_container_width=True):
            if new_api_key.strip():
                default_config.save_gemini_key(new_api_key.strip())
                st.success("Gemini API Key saved successfully to `.env`!")
                time.sleep(0.5)
                st.rerun()
            else:
                st.warning("Please enter a valid API key before saving.")
    with col_revoke_key:
        if st.button("Revoke API Key", type="secondary", disabled=not default_config.has_valid_gemini_key, use_container_width=True):
            if hasattr(default_config, "revoke_gemini_key"):
                default_config.revoke_gemini_key()
            else:
                import importlib
                import clipo.config as _cfg_mod
                importlib.reload(_cfg_mod)
                _cfg_mod.default_config.revoke_gemini_key()
                default_config.gemini_api_key = ""
                default_config.gemini_model = ""
            st.session_state.pop("fetched_models", None)
            st.success("Gemini API Key revoked and removed from `.env`!")
            time.sleep(0.5)
            st.rerun()

    st.markdown("---")
    st.markdown("#### 2. Model Selection & Diagnostics")
    
    col_test, col_ref = st.columns(2)
    with col_test:
        test_clicked = st.button("Test Connection & Fetch Models")
    with col_ref:
        refresh_clicked = st.button("Refresh Models")

    if test_clicked or refresh_clicked:
        with st.spinner("Testing API connection and fetching available models..."):
            try:
                api_key = default_config.gemini_api_key
                if not api_key:
                    st.error("No Gemini API key configured.")
                else:
                    models = fetch_available_models(api_key, force_refresh=True)
                    if models and isinstance(models, dict) and models.get("models"):
                        model_list = models["models"]
                        st.markdown(f"<div class='badge-green'>Connection Successful! Fetched {len(model_list)} models.</div>", unsafe_allow_html=True)
                        st.session_state["fetched_models"] = model_list
                    elif models and isinstance(models, list):
                        st.markdown(f"<div class='badge-green'>Connection Successful! Fetched {len(models)} models.</div>", unsafe_allow_html=True)
                        st.session_state["fetched_models"] = models
                    else:
                        st.markdown("<div class='badge-yellow'>Connected, but no models returned. Using default fallback list.</div>", unsafe_allow_html=True)
                        st.session_state["fetched_models"] = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash"]
            except Exception as e:
                st.error(f"Connection test failed: {e}")

    # Model dropdown
    available_models = st.session_state.get("fetched_models", ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-1.5-flash"])
    current_selected_model = default_config.gemini_model if default_config.gemini_model in available_models else available_models[0]
    
    selected_model = st.selectbox("Select Active Gemini Model", available_models, index=available_models.index(current_selected_model) if current_selected_model in available_models else 0)

    if st.button("Save Model"):
        default_config.save_gemini_model(selected_model)
        st.success(f"Active model saved: {selected_model}")
        time.sleep(0.5)
        st.rerun()

    st.markdown("---")
    st.markdown("#### 3. System Info & Paths")
    
    sys_info = f"""Root Directory: {ROOT_DIR}
Python Version: {sys.version.split()[0]}
Whisper Model: base (cached locally)
Gemini Model: {default_config.gemini_model or 'auto'}
AI Provider: {default_config.ai_provider}
Cache Directory: {ROOT_DIR / '.cache'}
Output Directory: {ROOT_DIR / 'output'}
"""
    st.code(sys_info, language="text")

    st.markdown("---")
    st.markdown("#### 4. Danger Zone")
    st.markdown("Permanently delete all rendered videos, temporary files, and output caches.")
    
    with st.container():
        st.markdown("<div class='studio-card-danger'>", unsafe_allow_html=True)
        st.markdown("<b>Clear Outputs & Cache</b>", unsafe_allow_html=True)
        if st.button("Clear All Outputs & Cache", type="secondary"):
            try:
                out_p = ROOT_DIR / "output"
                count = 0
                if out_p.exists():
                    for f in out_p.glob("*.*"):
                        f.unlink()
                        count += 1
                st.success(f"Cleared {count} output files successfully!")
                time.sleep(0.5)
                st.rerun()
            except Exception as e:
                st.error(f"Error clearing outputs: {e}")
        st.markdown("</div>", unsafe_allow_html=True)
