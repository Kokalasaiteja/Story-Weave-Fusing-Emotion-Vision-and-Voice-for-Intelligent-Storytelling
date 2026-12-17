import streamlit as st
import requests
from PIL import Image
from io import BytesIO
import json
import time
import os
import base64
import zipfile
import streamlit.components.v1 as components

from story_store import (
    MEDIA_DIR,
    STATIC_DIR,
    build_pollinations_url,
    build_story_prompt,
    call_gemini_text,
    clean_visual_scene_text,
    delete_saved_stories,
    delete_saved_story,
    extract_visual_prompt_simple,
    generate_dynamic_fallback_story,
    get_storage_status,
    load_saved_stories,
    resolve_gemini_key,
    set_runtime_secrets,
    synthesize_audio_file,
    upsert_story,
)

# --------------------------------------------------
# PATH CONFIG
# --------------------------------------------------
FAVICON_PATH = STATIC_DIR / "favicon.png"
LOGO_PATH = STATIC_DIR / "logo.png"

@st.cache_data(show_spinner=False)
def read_binary_cached(file_path_str: str, mtime: float = 0.0) -> bytes:
    with open(file_path_str, "rb") as f:
        return f.read()


def get_apk_size_label(apk_path) -> str:
    if apk_path.exists():
        return f"{apk_path.stat().st_size / 1_000_000:.1f} MB"
    return "0.0 MB"


def get_app_version_display() -> str:
    manifest = MEDIA_DIR / "app_version.json"
    if manifest.exists():
        try:
            with open(manifest, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("version_display"):
                return str(data["version_display"])
        except Exception:
            pass
    return "v1.0.0"


APP_VERSION_DISPLAY = get_app_version_display()

# --------------------------------------------------
# CUSTOM VECTOR DAY / NIGHT SWITCH ART (EXACT MATCH WITH MOBILE DAYNIGHTSWITCH)
# --------------------------------------------------
DAY_SWITCH_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="68" height="36" viewBox="0 0 68 36">
  <defs>
    <linearGradient id="dayBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#42B3F0"/>
      <stop offset="100%" stop-color="#76CEFB"/>
    </linearGradient>
    <linearGradient id="sunGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#FFD56B"/>
      <stop offset="100%" stop-color="#FFA200"/>
    </linearGradient>
  </defs>
  <rect width="68" height="36" rx="18" fill="url(#dayBg)" stroke="rgba(255,255,255,0.6)" stroke-width="1.5"/>
  <!-- Layered White Clouds on Left -->
  <circle cx="13" cy="27" r="8" fill="rgba(255,255,255,0.45)"/>
  <circle cx="23" cy="26" r="10" fill="rgba(255,255,255,0.45)"/>
  <circle cx="10" cy="29" r="7" fill="rgba(255,255,255,0.92)"/>
  <circle cx="19" cy="26" r="9" fill="rgba(255,255,255,0.92)"/>
  <circle cx="29" cy="30" r="6" fill="rgba(255,255,255,0.92)"/>
  <!-- Sun Concentric Halo Rings -->
  <circle cx="49" cy="18" r="19" fill="rgba(255,255,255,0.12)"/>
  <circle cx="49" cy="18" r="15" fill="rgba(255,255,255,0.18)"/>
  <!-- Sun Drop Shadow -->
  <circle cx="49" cy="19.5" r="12.5" fill="rgba(0,0,0,0.18)"/>
  <!-- Golden Sun Sphere -->
  <circle cx="49" cy="18" r="12.5" fill="url(#sunGrad)"/>
</svg>"""

NIGHT_SWITCH_SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="68" height="36" viewBox="0 0 68 36">
  <defs>
    <linearGradient id="nightBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1B2338"/>
      <stop offset="100%" stop-color="#0F1424"/>
    </linearGradient>
    <linearGradient id="moonGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#F1F5F9"/>
      <stop offset="100%" stop-color="#CBD5E1"/>
    </linearGradient>
  </defs>
  <rect width="68" height="36" rx="18" fill="url(#nightBg)" stroke="rgba(0,229,255,0.55)" stroke-width="1.5"/>
  <!-- Twinkling 4-Point Stars on Right -->
  <path d="M48 8 Q48 10.5 45.5 10.5 Q48 10.5 48 13 Q48 10.5 50.5 10.5 Q48 10.5 48 8 Z" fill="#FFFFFF"/>
  <path d="M57 20 Q57 22 55 22 Q57 22 57 24 Q57 22 59 22 Q57 22 57 20 Z" fill="#FFFFFF"/>
  <path d="M41 23 Q41 24.5 39.5 24.5 Q41 24.5 41 26 Q41 24.5 42.5 24.5 Q41 24.5 41 23 Z" fill="#FFE599"/>
  <!-- Tiny Sparkle Dots -->
  <circle cx="56" cy="9" r="1" fill="#FFFFFF"/>
  <circle cx="43" cy="13" r="1" fill="#FFFFFF"/>
  <circle cx="51" cy="28" r="0.9" fill="#FFFFFF"/>
  <!-- Moon Drop Shadow -->
  <circle cx="19" cy="19.5" r="12.5" fill="rgba(0,0,0,0.35)"/>
  <!-- Silvery Moon Sphere -->
  <circle cx="19" cy="18" r="12.5" fill="url(#moonGrad)"/>
  <!-- Lunar Craters -->
  <circle cx="15.5" cy="15" r="2.7" fill="rgba(148,163,184,0.55)"/>
  <circle cx="21.5" cy="20.5" r="3.3" fill="rgba(148,163,184,0.55)"/>
  <circle cx="17" cy="22" r="2" fill="rgba(148,163,184,0.55)"/>
</svg>"""

DAY_SWITCH_B64 = f"data:image/svg+xml;base64,{base64.b64encode(DAY_SWITCH_SVG.strip().encode('utf-8')).decode('utf-8')}"
NIGHT_SWITCH_B64 = f"data:image/svg+xml;base64,{base64.b64encode(NIGHT_SWITCH_SVG.strip().encode('utf-8')).decode('utf-8')}"

LOGO_B64 = ""
if LOGO_PATH.exists():
    with open(LOGO_PATH, "rb") as f_logo:
        LOGO_B64 = base64.b64encode(f_logo.read()).decode("utf-8")

# --------------------------------------------------
# PAGE CONFIG
# --------------------------------------------------
st.set_page_config(
    page_title="Story Weave • AI Storytelling",
    page_icon=str(FAVICON_PATH) if FAVICON_PATH.exists() else "📖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --------------------------------------------------
# SESSION STATE INITIALIZATION
# --------------------------------------------------
if "theme" not in st.session_state:
    st.session_state.theme = "dark"
if "current_nav" not in st.session_state:
    st.session_state.current_nav = "Weave"
if "story" not in st.session_state:
    st.session_state.story = ""
if "image" not in st.session_state:
    st.session_state.image = None
if "visual_prompt" not in st.session_state:
    st.session_state.visual_prompt = ""
if "image_url" not in st.session_state:
    st.session_state.image_url = ""
if "audio_path" not in st.session_state:
    st.session_state.audio_path = None
if "current_story_id" not in st.session_state:
    st.session_state.current_story_id = None
if "generated_title" not in st.session_state:
    st.session_state.generated_title = ""
if "generated_genre" not in st.session_state:
    st.session_state.generated_genre = "Science"
if "generated_used_fallback" not in st.session_state:
    st.session_state.generated_used_fallback = False
if "generated_fallback_reason" not in st.session_state:
    st.session_state.generated_fallback_reason = ""
if "input_title" not in st.session_state:
    st.session_state.input_title = ""
if "input_genre" not in st.session_state:
    st.session_state.input_genre = "Science"
if "input_desc" not in st.session_state:
    st.session_state.input_desc = ""
if "selected_story_ids" not in st.session_state:
    st.session_state.selected_story_ids = set()
if "active_share_story_id" not in st.session_state:
    st.session_state.active_share_story_id = None
if "creator_share_open" not in st.session_state:
    st.session_state.creator_share_open = False

# --------------------------------------------------
# SECRETS / GEMINI CONFIG
# --------------------------------------------------
set_runtime_secrets(getattr(st, "secrets", None))
gemini_key = resolve_gemini_key(streamlit_secrets=getattr(st, "secrets", None))

# --------------------------------------------------
# DYNAMIC THEME STYLING (DARK & LIGHT MODE)
# --------------------------------------------------
is_dark = st.session_state.theme == "dark"

bg_gradient = "radial-gradient(circle at 50% 0%, #161D31 0%, #080B12 60%, #04060A 100%)" if is_dark else "linear-gradient(180deg, #F8FAFC 0%, #EFF6FF 100%)"
text_color = "#E2E8F0" if is_dark else "#0F172A"
card_bg = "rgba(18, 24, 40, 0.75)" if is_dark else "rgba(255, 255, 255, 0.95)"
card_border = "rgba(0, 229, 255, 0.25)" if is_dark else "rgba(2, 132, 199, 0.25)"
card_shadow = "0 10px 30px rgba(0, 0, 0, 0.45)" if is_dark else "0 10px 25px rgba(15, 23, 42, 0.08)"
input_bg = "rgba(14, 20, 34, 0.9)" if is_dark else "#FFFFFF"
input_text = "#F8FAFC" if is_dark else "#0F172A"
input_border = "rgba(255, 255, 255, 0.16)" if is_dark else "#CBD5E1"
active_key_suffix = {"Weave": "weave", "Library": "lib", "About": "abt"}.get(st.session_state.get("current_nav", "Weave"), "weave")

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800&family=Space+Grotesk:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp {{
    font-family: 'Outfit', -apple-system, BlinkMacSystemFont, sans-serif !important;
}}

/* Full app container background & text with smooth 1s transition */
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], .main {{
    background: {bg_gradient} !important;
    color: {text_color} !important;
    transition: background 1.0s ease, color 1.0s ease !important;
}}

/* All text typography */
.stApp p, .stApp span, .stApp label, .stApp div, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {{
    color: {text_color};
}}

/* Fix Image 2: Perfectly Centered Hamburger Icon */
[data-testid="stExpandSidebarButton"] {{
    background: {'rgba(18, 24, 40, 0.95)' if is_dark else '#FFFFFF'} !important;
    border: 2px solid {'#00E5FF' if is_dark else '#0284C7'} !important;
    border-radius: 14px !important;
    width: 46px !important;
    height: 46px !important;
    min-width: 46px !important;
    min-height: 46px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    box-shadow: {'0 4px 16px rgba(0, 229, 255, 0.4)' if is_dark else '0 4px 14px rgba(2, 132, 199, 0.25)'} !important;
    transition: all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1) !important;
    cursor: pointer !important;
    position: relative !important;
    padding: 0 !important;
    margin: 0 !important;
    overflow: hidden !important;
}}

[data-testid="stExpandSidebarButton"]:hover {{
    transform: scale(1.1) rotate(3deg) !important;
    box-shadow: {'0 6px 24px rgba(0, 229, 255, 0.6), 0 0 12px rgba(213, 0, 249, 0.45)' if is_dark else '0 6px 20px rgba(2, 132, 199, 0.45)'} !important;
    border-color: {'#D500F9' if is_dark else '#9333EA'} !important;
}}

/* Hide all default child spans/icons in expand button */
[data-testid="stExpandSidebarButton"] * {{
    display: none !important;
}}

/* Centered 3 Rounded Multi-color Glowing Bars for Hamburger */
[data-testid="stExpandSidebarButton"]::before {{
    content: "" !important;
    display: block !important;
    width: 22px !important;
    height: 3.5px !important;
    border-radius: 4px !important;
    background: linear-gradient(90deg, #00E5FF, #D500F9) !important;
    box-shadow: 0 7px 0 {'#FFD600' if is_dark else '#F59E0B'}, 0 14px 0 {'#00E5FF' if is_dark else '#0284C7'} !important;
    transform: translateY(-7px) !important;
    margin: 0 auto !important;
}}

/* Fix Image 1: Clean Single Centered Close "X" without double rendering or border clipping */
div[data-testid="stSidebarCollapseButton"] {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    margin: 0 !important;
}}

div[data-testid="stSidebarCollapseButton"]::before {{
    display: none !important;
    content: "" !important;
}}

div[data-testid="stSidebarCollapseButton"] button {{
    background: {'rgba(18, 24, 40, 0.95)' if is_dark else '#FFFFFF'} !important;
    border: 2px solid {'#D500F9' if is_dark else '#9333EA'} !important;
    border-radius: 14px !important;
    width: 42px !important;
    height: 42px !important;
    min-width: 42px !important;
    min-height: 42px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    box-shadow: {'0 4px 16px rgba(213, 0, 249, 0.4)' if is_dark else '0 4px 14px rgba(147, 51, 234, 0.25)'} !important;
    transition: all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1) !important;
    cursor: pointer !important;
    padding: 0 !important;
    position: relative !important;
    overflow: hidden !important;
}}

div[data-testid="stSidebarCollapseButton"] button:hover {{
    transform: scale(1.1) rotate(-90deg) !important;
    border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    box-shadow: {'0 6px 24px rgba(213, 0, 249, 0.6)' if is_dark else '0 6px 20px rgba(147, 51, 234, 0.45)'} !important;
}}

div[data-testid="stSidebarCollapseButton"] button * {{
    display: none !important;
}}

div[data-testid="stSidebarCollapseButton"] button::before {{
    content: "✕" !important;
    font-family: 'Space Grotesk', -apple-system, sans-serif !important;
    font-size: 20px !important;
    font-weight: 900 !important;
    background: linear-gradient(135deg, {'#D500F9, #00E5FF' if is_dark else '#9333EA, #0284C7'}) !important;
    -webkit-background-clip: text !important;
    -webkit-text-fill-color: transparent !important;
    line-height: 1 !important;
    margin: 0 !important;
}}

/* (Theme toggle button styled below after secondary buttons) */

/* Brand Titles */
.brand-title {{
    font-family: 'Space Grotesk', sans-serif;
    font-size: 2.2rem;
    font-weight: 800;
    background: linear-gradient(135deg, {'#00E5FF 0%, #D500F9 100%' if is_dark else '#0284C7 0%, #9333EA 100%'});
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin: 0;
    line-height: 1.2;
}}

.brand-subtitle {{
    color: {'#94A3B8' if is_dark else '#64748B'};
    font-size: 0.95rem;
    font-weight: 400;
    margin-top: 4px;
}}

/* Light & Dark Mode Input & Select Styling - Robust White Background in Light Mode */
div[data-testid="stSelectbox"],
div[data-testid="stSelectbox"] > div:first-child,
div[data-baseweb="select"] {{
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
}}

/* Text Input and Text Area Container & Border Styling: Flawless Rounded Corners Touching Seamlessly */
div[data-testid="stTextInputRootElement"],
div[data-testid="stTextInputRootElement"] > div,
div[data-testid="stSelectbox"] > div,
div[data-testid="stSelectbox"] > div > div,
div[data-baseweb="input"],
div[data-baseweb="base-input"],
div[data-baseweb="select"],
div[data-baseweb="select"] > div {{
    background: {input_bg} !important;
    background-color: {input_bg} !important;
    border: 1px solid {input_border} !important;
    border-radius: 12px !important;
    overflow: hidden !important;
    box-shadow: none !important;
    transition: border-color 0.25s ease, box-shadow 0.25s ease !important;
}}

div[data-testid="stTextArea"],
div[data-testid="stTextAreaRootElement"],
div[data-testid="stTextAreaRootElement"] > div,
div[data-baseweb="textarea"] {{
    display: block !important;
    visibility: visible !important;
    opacity: 1 !important;
    width: 100% !important;
}}

div[data-testid="stTextAreaRootElement"],
div[data-testid="stTextAreaRootElement"] > div,
div[data-baseweb="textarea"] {{
    background: {input_bg} !important;
    background-color: {input_bg} !important;
    border: 1px solid {input_border} !important;
    border-radius: 12px !important;
    min-height: 150px !important;
    overflow: visible !important;
    box-shadow: none !important;
    transition: border-color 0.25s ease, box-shadow 0.25s ease !important;
}}

div[data-testid="stTextInputRootElement"]:focus-within,
div[data-testid="stTextInputRootElement"] > div:focus-within,
div[data-testid="stTextAreaRootElement"]:focus-within,
div[data-testid="stTextAreaRootElement"] > div:focus-within,
div[data-testid="stSelectbox"] > div > div:focus-within,
div[data-baseweb="input"]:focus-within,
div[data-baseweb="textarea"]:focus-within,
div[data-baseweb="select"] > div:focus-within,
div[data-baseweb="select"] > div[aria-expanded="true"] {{
    border: 1.5px solid {'#00E5FF' if is_dark else '#0284C7'} !important;
    box-shadow: 0 0 14px {'rgba(0, 229, 255, 0.45)' if is_dark else 'rgba(2, 132, 199, 0.35)'} !important;
}}

/* Ensure inner input/textarea has no rogue borders, no corner gap, matches rounded container */
div[data-testid="stTextInputRootElement"] input,
div[data-testid="stTextAreaRootElement"] textarea,
div[data-baseweb="textarea"] textarea,
.stTextInput input,
.stTextArea textarea {{
    border: none !important;
    outline: none !important;
    box-shadow: none !important;
    border-radius: 12px !important;
    background: transparent !important;
    background-color: transparent !important;
    color: {input_text} !important;
    -webkit-text-fill-color: {input_text} !important;
    padding: 10px 14px !important;
    resize: vertical !important;
    overflow-x: hidden !important;
    overflow-y: auto !important;
    scrollbar-width: thin !important;
}}

div[data-testid="stTextAreaRootElement"] textarea,
div[data-baseweb="textarea"] textarea,
.stTextArea textarea {{
    display: block !important;
    visibility: visible !important;
    opacity: 1 !important;
    width: 100% !important;
    min-height: 145px !important;
}}

.stTextArea textarea::-webkit-scrollbar,
div[data-testid="stTextAreaRootElement"] textarea::-webkit-scrollbar {{
    width: 6px !important;
}}

.stTextArea textarea::-webkit-scrollbar-track,
div[data-testid="stTextAreaRootElement"] textarea::-webkit-scrollbar-track {{
    background: transparent !important;
}}

.stTextArea textarea::-webkit-scrollbar-thumb,
div[data-testid="stTextAreaRootElement"] textarea::-webkit-scrollbar-thumb {{
    background: {'rgba(0, 229, 255, 0.45)' if is_dark else 'rgba(2, 132, 199, 0.35)'} !important;
    border-radius: 6px !important;
}}

.stTextArea textarea::-webkit-scrollbar-thumb:hover,
div[data-testid="stTextAreaRootElement"] textarea::-webkit-scrollbar-thumb:hover {{
    background: {'rgba(0, 229, 255, 0.75)' if is_dark else 'rgba(2, 132, 199, 0.65)'} !important;
}}

input,
textarea,
div[data-baseweb="input"] input,
div[data-baseweb="textarea"] textarea,
textarea[data-testid="stTextArea"] {{
    font-family: 'Outfit', sans-serif !important;
    font-size: 1rem !important;
}}

/* Form Labels: Bold and clearly spaced */
div[data-testid="stTextInput"] label,
div[data-testid="stTextInput"] label p,
div[data-testid="stSelectbox"] label,
div[data-testid="stSelectbox"] label p,
div[data-testid="stTextArea"] label,
div[data-testid="stTextArea"] label p {{
    font-weight: 700 !important;
    font-size: 1.02rem !important;
    letter-spacing: 0.25px !important;
    color: {text_color} !important;
    margin-bottom: 6px !important;
}}

/* Ensure Genre Selectbox value ('Science', etc.) is clearly visible in Light and Dark Mode */
div[data-baseweb="select"],
div[data-baseweb="select"] *,
div[data-baseweb="select"] span,
div[data-baseweb="select"] div,
div[data-testid="stSelectbox"] div,
div[data-testid="stSelectbox"] span,
div[data-baseweb="select"] [aria-selected="true"] {{
    font-family: 'Outfit', sans-serif !important;
    font-size: 1rem !important;
    color: {input_text} !important;
    -webkit-text-fill-color: {input_text} !important;
    font-weight: 500 !important;
}}

div[data-baseweb="select"] svg {{
    fill: {'#94A3B8' if is_dark else '#334155'} !important;
    color: {'#94A3B8' if is_dark else '#334155'} !important;
}}

/* Selectbox Dropdown Menu Options (BaseWeb Popover, Listbox, Option Items) */
div[data-baseweb="popover"],
div[data-baseweb="popover"] > div,
div[data-baseweb="popover"] ul,
div[data-baseweb="popover"] li,
div[data-baseweb="popover"] [role="listbox"],
div[data-baseweb="popover"] [role="option"],
div[data-baseweb="popover"] div,
div[data-baseweb="popover"] span,
div[data-baseweb="menu"],
li[data-baseweb="menu-item"],
ul[role="listbox"],
ul[role="listbox"] *,
li[role="option"],
li[role="option"] *,
div[data-testid="stSelectboxVirtualDropdown"],
div[data-testid="stSelectboxVirtualDropdown"] * {{
    background: {'#0E1422' if is_dark else '#FFFFFF'} !important;
    background-color: {'#0E1422' if is_dark else '#FFFFFF'} !important;
    color: {'#F8FAFC' if is_dark else '#0F172A'} !important;
    -webkit-text-fill-color: {'#F8FAFC' if is_dark else '#0F172A'} !important;
}}

/* Option Item Hover / Highlighted / Selected State */
li[role="option"]:hover,
li[role="option"]:hover *,
li[role="option"][aria-selected="true"],
li[role="option"][aria-selected="true"] *,
li[role="option"][data-highlighted="true"],
li[role="option"][data-highlighted="true"] *,
ul[role="listbox"] li:hover,
ul[role="listbox"] li:hover * {{
    background: {'rgba(0, 229, 255, 0.22)' if is_dark else '#E0F2FE'} !important;
    background-color: {'rgba(0, 229, 255, 0.22)' if is_dark else '#E0F2FE'} !important;
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    -webkit-text-fill-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    font-weight: 700 !important;
}}

input::placeholder,
textarea::placeholder {{
    color: {'#64748B' if is_dark else '#94A3B8'} !important;
    -webkit-text-fill-color: {'#64748B' if is_dark else '#94A3B8'} !important;
}}

/* Fix Image 4: Transparent Background for Inline Code Tags in Light Mode */
code,
.stMarkdown code,
[data-testid="stMarkdownContainer"] code,
div[data-testid="stMarkdownContainer"] pre code {{
    background: transparent !important;
    background-color: transparent !important;
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    font-weight: 600 !important;
    font-family: 'Space Grotesk', monospace !important;
    border: 1px solid {'rgba(0, 229, 255, 0.3)' if is_dark else 'rgba(2, 132, 199, 0.3)'} !important;
    border-radius: 6px !important;
    padding: 2px 6px !important;
}}

/* Top Navigation Bar Pill Buttons with High Contrast & Hover Bounce */
.st-key-btn_top_weave button,
.st-key-btn_top_lib button,
.st-key-btn_top_abt button {{
    padding: 8px 14px !important;
    font-size: 0.95rem !important;
    font-weight: 700 !important;
    border-radius: 14px !important;
    white-space: nowrap !important;
    transition: all 0.25s cubic-bezier(0.34, 1.56, 0.64, 1) !important;
    letter-spacing: 0.3px !important;
}}

/* Active Nav Pill */
.st-key-btn_top_{active_key_suffix} button {{
    background: {'linear-gradient(135deg, #00E5FF, #D500F9)' if is_dark else 'linear-gradient(135deg, #0284C7, #9333EA)'} !important;
    color: {'#050811' if is_dark else '#FFFFFF'} !important;
    border: none !important;
    font-weight: 800 !important;
    box-shadow: 0 4px 18px {'rgba(0, 229, 255, 0.5)' if is_dark else 'rgba(2, 132, 199, 0.4)'} !important;
    transform: translateY(-2px) scale(1.04) !important;
}}

/* Inactive Nav Pills */
.st-key-btn_top_weave:not(.st-key-btn_top_{active_key_suffix}) button,
.st-key-btn_top_lib:not(.st-key-btn_top_{active_key_suffix}) button,
.st-key-btn_top_abt:not(.st-key-btn_top_{active_key_suffix}) button {{
    background: {'rgba(16, 23, 42, 0.85)' if is_dark else '#FFFFFF'} !important;
    color: {'#E2E8F0' if is_dark else '#1E293B'} !important;
    border: 1.5px solid {'rgba(255, 255, 255, 0.16)' if is_dark else '#CBD5E1'} !important;
    font-weight: 700 !important;
}}

.st-key-btn_top_weave:not(.st-key-btn_top_{active_key_suffix}) button:hover,
.st-key-btn_top_lib:not(.st-key-btn_top_{active_key_suffix}) button:hover,
.st-key-btn_top_abt:not(.st-key-btn_top_{active_key_suffix}) button:hover {{
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    background: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
    transform: translateY(-2px) scale(1.03) !important;
}}

/* Mobile Drawer Nav Items (Image 2 Match) */
.st-key-btn_mob_{active_key_suffix} button,
.st-key-btn_mob_{active_key_suffix} button[data-testid="baseButton-secondary"],
.st-key-btn_mob_{active_key_suffix} button[kind="secondary"] {{
    background: {'rgba(0, 229, 255, 0.12)' if is_dark else '#E0F2FE'} !important;
    background-color: {'rgba(0, 229, 255, 0.12)' if is_dark else '#E0F2FE'} !important;
    color: {'#38BDF8' if is_dark else '#0284C7'} !important;
    border: 1.5px solid {'#38BDF8' if is_dark else '#38BDF8'} !important;
    border-radius: 14px !important;
    font-weight: 700 !important;
    font-size: 1.02rem !important;
    display: flex !important;
    justify-content: flex-start !important;
    align-items: center !important;
    padding: 12px 18px !important;
    margin-bottom: 8px !important;
    box-shadow: 0 2px 10px {'rgba(0, 229, 255, 0.2)' if is_dark else 'rgba(2, 132, 199, 0.15)'} !important;
    position: relative !important;
    text-align: left !important;
    width: 100% !important;
}}

.st-key-btn_mob_{active_key_suffix} button::after {{
    content: "" !important;
    display: block !important;
    width: 9px !important;
    height: 9px !important;
    border-radius: 50% !important;
    background: {'#38BDF8' if is_dark else '#0284C7'} !important;
    box-shadow: 0 0 8px {'#38BDF8' if is_dark else '#0284C7'} !important;
    margin-left: auto !important;
    flex-shrink: 0 !important;
}}

.st-key-btn_mob_weave:not(.st-key-btn_mob_{active_key_suffix}) button,
.st-key-btn_mob_lib:not(.st-key-btn_mob_{active_key_suffix}) button,
.st-key-btn_mob_abt:not(.st-key-btn_mob_{active_key_suffix}) button,
.st-key-btn_mob_weave:not(.st-key-btn_mob_{active_key_suffix}) button[data-testid="baseButton-secondary"],
.st-key-btn_mob_lib:not(.st-key-btn_mob_{active_key_suffix}) button[data-testid="baseButton-secondary"],
.st-key-btn_mob_abt:not(.st-key-btn_mob_{active_key_suffix}) button[data-testid="baseButton-secondary"],
.st-key-btn_mob_weave:not(.st-key-btn_mob_{active_key_suffix}) button[kind="secondary"],
.st-key-btn_mob_lib:not(.st-key-btn_mob_{active_key_suffix}) button[kind="secondary"],
.st-key-btn_mob_abt:not(.st-key-btn_mob_{active_key_suffix}) button[kind="secondary"] {{
    background: transparent !important;
    background-color: transparent !important;
    color: {'#CBD5E1' if is_dark else '#334155'} !important;
    border: none !important;
    border-radius: 14px !important;
    font-weight: 600 !important;
    font-size: 1.02rem !important;
    display: flex !important;
    justify-content: flex-start !important;
    align-items: center !important;
    padding: 12px 18px !important;
    margin-bottom: 8px !important;
    box-shadow: none !important;
    text-align: left !important;
    width: 100% !important;
}}

.st-key-btn_mob_weave:not(.st-key-btn_mob_{active_key_suffix}) button:hover,
.st-key-btn_mob_lib:not(.st-key-btn_mob_{active_key_suffix}) button:hover,
.st-key-btn_mob_abt:not(.st-key-btn_mob_{active_key_suffix}) button:hover {{
    background: {'rgba(255, 255, 255, 0.05)' if is_dark else 'rgba(0, 0, 0, 0.03)'} !important;
    color: {'#38BDF8' if is_dark else '#0284C7'} !important;
}}

/* Secondary Buttons */
button[data-testid="baseButton-secondary"],
button[kind="secondary"] {{
    background: {'rgba(20, 28, 51, 0.9)' if is_dark else '#FFFFFF'} !important;
    color: {'#FFFFFF' if is_dark else '#0F172A'} !important;
    border: 1.5px solid {'rgba(255, 255, 255, 0.18)' if is_dark else '#CBD5E1'} !important;
    font-weight: 700 !important;
    border-radius: 12px !important;
    transition: all 0.25s ease !important;
}}

button[data-testid="baseButton-secondary"]:hover,
button[kind="secondary"]:hover {{
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    background: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
    transform: translateY(-1px) !important;
}}

/* Select All Button Pill with Background Color */
.st-key-btn_toggle_select_all button {{
    background: {'linear-gradient(135deg, rgba(0, 229, 255, 0.22), rgba(213, 0, 249, 0.22))' if is_dark else 'linear-gradient(135deg, #E0F2FE, #EDE9FE)'} !important;
    border: 1.5px solid {'#00E5FF' if is_dark else '#0284C7'} !important;
    color: {'#00E5FF' if is_dark else '#0369A1'} !important;
    -webkit-text-fill-color: {'#00E5FF' if is_dark else '#0369A1'} !important;
    font-weight: 700 !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 10px {'rgba(0, 229, 255, 0.2)' if is_dark else 'rgba(2, 132, 199, 0.15)'} !important;
    transition: all 0.25s ease !important;
}}
.st-key-btn_toggle_select_all button:hover {{
    transform: translateY(-2px) !important;
    background: {'linear-gradient(135deg, rgba(0, 229, 255, 0.35), rgba(213, 0, 249, 0.35))' if is_dark else 'linear-gradient(135deg, #BAE6FD, #DDD6FE)'} !important;
    box-shadow: 0 4px 16px {'rgba(0, 229, 255, 0.35)' if is_dark else 'rgba(2, 132, 199, 0.25)'} !important;
}}
.st-key-btn_toggle_select_all button * {{
    color: {'#00E5FF' if is_dark else '#0369A1'} !important;
    -webkit-text-fill-color: {'#00E5FF' if is_dark else '#0369A1'} !important;
    font-weight: 700 !important;
}}

/* Delete Selected Button with Background Color */
.st-key-btn_batch_delete button {{
    background: linear-gradient(135deg, #EF4444, #DC2626) !important;
    border: 1.5px solid #EF4444 !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-weight: 700 !important;
    border-radius: 12px !important;
    box-shadow: 0 3px 12px rgba(239, 68, 68, 0.4) !important;
    transition: all 0.25s ease !important;
}}
.st-key-btn_batch_delete button:hover:not(:disabled) {{
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(239, 68, 68, 0.6) !important;
}}
.st-key-btn_batch_delete button:disabled {{
    background: {'rgba(239, 68, 68, 0.15)' if is_dark else 'rgba(239, 68, 68, 0.08)'} !important;
    border: 1.5px solid {'rgba(239, 68, 68, 0.35)' if is_dark else 'rgba(239, 68, 68, 0.2)'} !important;
    color: {'rgba(248, 113, 113, 0.7)' if is_dark else 'rgba(220, 38, 38, 0.6)'} !important;
    -webkit-text-fill-color: {'rgba(248, 113, 113, 0.7)' if is_dark else 'rgba(220, 38, 38, 0.6)'} !important;
    box-shadow: none !important;
    cursor: not-allowed !important;
    opacity: 0.75 !important;
}}
.st-key-btn_batch_delete button * {{
    font-weight: 700 !important;
}}

/* Checkbox Column Alignment with Story Expander Card */
div[data-testid="column"]:has([data-testid="stCheckbox"]),
div[data-testid="stColumn"]:has([data-testid="stCheckbox"]) {{
    display: flex !important;
    align-items: flex-start !important;
    justify-content: center !important;
    padding-top: 13px !important;
}}

div[data-testid="stCheckbox"] {{
    margin: 0 !important;
    padding: 0 !important;
    min-height: auto !important;
    line-height: 1 !important;
}}

div[data-testid="stCheckbox"] label {{
    margin: 0 !important;
    padding: 0 !important;
    align-items: center !important;
}}

/* Checkbox Styling: Single Clean High-Precision Indicator (No Native Black Box, No Duplicate Box) */
div[data-testid="stCheckbox"] input[type="checkbox"] {{
    opacity: 0 !important;
    position: absolute !important;
    top: 0 !important;
    left: 0 !important;
    width: 100% !important;
    height: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    cursor: pointer !important;
    z-index: 5 !important;
    appearance: none !important;
    -webkit-appearance: none !important;
}}

/* Completely hide label content container in collapsed checkboxes so ONLY ONE indicator exists */
div[data-testid="stCheckbox"] label > div,
div[data-baseweb="checkbox"] > div {{
    display: none !important;
    width: 0 !important;
    height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
    border: none !important;
    visibility: hidden !important;
    overflow: hidden !important;
}}

/* Exactly ONE Unselected Checkbox Indicator (The BaseWeb Span): Clean Pure White in Light Mode, Sleek Slate in Dark Mode */
div[data-testid="stCheckbox"] label > span,
div[data-baseweb="checkbox"] > span {{
    background: {'#1E293B' if is_dark else '#FFFFFF'} !important;
    background-color: {'#1E293B' if is_dark else '#FFFFFF'} !important;
    border: 1.8px solid {'rgba(0, 229, 255, 0.5)' if is_dark else '#94A3B8'} !important;
    border-radius: 6px !important;
    width: 22px !important;
    height: 22px !important;
    min-width: 22px !important;
    min-height: 22px !important;
    max-width: 22px !important;
    max-height: 22px !important;
    box-sizing: border-box !important;
    box-shadow: {'0 2px 6px rgba(0,0,0,0.3)' if is_dark else '0 1px 3px rgba(0,0,0,0.08)'} !important;
    transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    position: relative !important;
    margin: 0 !important;
}}

/* Checked state */
div[data-testid="stCheckbox"]:has(input:checked) label > span,
div[data-baseweb="checkbox"]:has(input:checked) > span {{
    background: {'linear-gradient(135deg, #00E5FF, #D500F9)' if is_dark else '#0284C7'} !important;
    background-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    box-shadow: 0 0 10px {'rgba(0, 229, 255, 0.5)' if is_dark else 'rgba(2, 132, 199, 0.35)'} !important;
}}

/* Checkbox Hover */
div[data-testid="stCheckbox"] label:hover > span,
div[data-baseweb="checkbox"]:hover > span {{
    border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    box-shadow: 0 0 8px {'rgba(0, 229, 255, 0.45)' if is_dark else 'rgba(2, 132, 199, 0.25)'} !important;
}}

/* SVG checkmark inside indicator span */
div[data-testid="stCheckbox"] label > span svg,
div[data-baseweb="checkbox"] > span svg {{
    display: block !important;
    fill: #FFFFFF !important;
    stroke: #FFFFFF !important;
    color: #FFFFFF !important;
    width: 14px !important;
    height: 14px !important;
}}

/* Straight Header and Nav Alignment */
div[data-testid="column"]:has(.brand-title),
div[data-testid="stColumn"]:has(.brand-title) {{
    display: flex !important;
    align-items: center !important;
}}
div[data-testid="column"]:has(.st-key-btn_top_weave),
div[data-testid="stColumn"]:has(.st-key-btn_top_weave) {{
    display: flex !important;
    align-items: center !important;
}}
div[data-testid="column"]:has(.brand-subtitle),
div[data-testid="stColumn"]:has(.brand-subtitle) {{
    display: flex !important;
    align-items: center !important;
}}
div[data-testid="column"]:has(.st-key-btn_top_theme),
div[data-testid="stColumn"]:has(.st-key-btn_top_theme) {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
}}
div[data-testid="column"]:has(.st-key-btn_top_theme) > div,
div[data-testid="stColumn"]:has(.st-key-btn_top_theme) > div {{
    display: flex !important;
    justify-content: flex-end !important;
    width: 100% !important;
}}
.st-key-btn_top_theme {{
    display: flex !important;
    justify-content: flex-end !important;
    width: 100% !important;
}}
.st-key-btn_top_theme div[data-testid="stButton"],
.st-key-btn_top_theme .stButton {{
    display: flex !important;
    justify-content: flex-end !important;
    width: 100% !important;
}}
.st-key-btn_top_theme button,
.st-key-btn_top_theme div[data-testid="stButton"] button {{
    margin-left: auto !important;
    margin-right: 0px !important;
}}

/* Custom-Coded Day / Night Switch: Vector Sun & Moon (Exact UI/UX Match with Mobile DayNightSwitch) */
.st-key-btn_side_theme button,
.st-key-btn_side_theme button[data-testid="baseButton-secondary"],
.st-key-btn_side_theme button[kind="secondary"],
.st-key-btn_top_theme button,
.st-key-btn_top_theme button[data-testid="baseButton-secondary"],
.st-key-btn_top_theme button[kind="secondary"],
.st-key-btn_mob_theme button,
.st-key-btn_mob_theme button[data-testid="baseButton-secondary"],
.st-key-btn_mob_theme button[kind="secondary"] {{
    background: url('{NIGHT_SWITCH_B64 if is_dark else DAY_SWITCH_B64}') center center / contain no-repeat !important;
    background-image: url('{NIGHT_SWITCH_B64 if is_dark else DAY_SWITCH_B64}') !important;
    background-size: 100% 100% !important;
    background-position: center !important;
    background-repeat: no-repeat !important;
    border-radius: 20px !important;
    width: 68px !important;
    height: 36px !important;
    min-height: 36px !important;
    border: none !important;
    box-shadow: 0 4px 14px {'rgba(0, 229, 255, 0.45)' if is_dark else 'rgba(66, 179, 240, 0.45)'} !important;
    color: transparent !important;
    font-size: 0 !important;
    padding: 0 !important;
    cursor: pointer !important;
    transition: transform 1.0s cubic-bezier(0.34, 1.56, 0.64, 1), box-shadow 1.0s ease, background 1.0s ease !important;
}}

.st-key-btn_side_theme button:hover,
.st-key-btn_top_theme button:hover,
.st-key-btn_mob_theme button:hover {{
    transform: scale(1.08) !important;
    box-shadow: 0 6px 20px {'rgba(0, 229, 255, 0.65)' if is_dark else 'rgba(66, 179, 240, 0.65)'} !important;
}}

.st-key-btn_side_theme button:active,
.st-key-btn_top_theme button:active,
.st-key-btn_mob_theme button:active {{
    transform: scale(0.95) !important;
}}

.st-key-btn_side_theme button *,
.st-key-btn_top_theme button *,
.st-key-btn_mob_theme button * {{
    display: none !important;
}}

/* Primary Action Buttons (Generate Story Weave - Bold Pure White Text Like Mobile) */
button[data-testid="baseButton-primary"],
button[kind="primary"],
.st-key-btn_generate_story button {{
    background: linear-gradient(135deg, #00E5FF 0%, #D500F9 100%) !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-family: 'Space Grotesk', sans-serif !important;
    font-weight: 800 !important;
    font-size: 1.05rem !important;
    border: none !important;
    border-radius: 14px !important;
    padding: 12px 24px !important;
    box-shadow: 0 4px 18px rgba(0, 229, 255, 0.45) !important;
    transition: all 0.25s ease !important;
    text-shadow: 0 1px 3px rgba(0, 0, 0, 0.45) !important;
}}

button[data-testid="baseButton-primary"] *,
button[kind="primary"] *,
.st-key-btn_generate_story button * {{
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
    font-weight: 800 !important;
}}

button[data-testid="baseButton-primary"]:hover,
button[kind="primary"]:hover,
.st-key-btn_generate_story button:hover {{
    transform: translateY(-2px) scale(1.02) !important;
    box-shadow: 0 8px 26px rgba(213, 0, 249, 0.65) !important;
    color: #FFFFFF !important;
    -webkit-text-fill-color: #FFFFFF !important;
}}

/* Fix Image 3: Mobile-like Developer Contact Buttons */
.btn-contact-linkedin {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    background-color: #0077B5 !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
    font-size: 0.95rem !important;
    padding: 11px 22px !important;
    border-radius: 12px !important;
    text-decoration: none !important;
    box-shadow: 0 4px 14px rgba(0, 119, 181, 0.4) !important;
    transition: all 0.25s ease !important;
}}
.btn-contact-linkedin:hover {{
    background-color: #005F92 !important;
    color: #FFFFFF !important;
    transform: translateY(-2px);
    box-shadow: 0 6px 18px rgba(0, 119, 181, 0.6) !important;
}}

.btn-contact-email {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 10px;
    background-color: #EA4335 !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
    font-size: 0.95rem !important;
    padding: 11px 22px !important;
    border-radius: 12px !important;
    text-decoration: none !important;
    box-shadow: 0 4px 14px rgba(234, 67, 53, 0.4) !important;
    transition: all 0.25s ease !important;
}}
.btn-contact-email:hover {{
    background-color: #C5221F !important;
    color: #FFFFFF !important;
    transform: translateY(-2px);
    box-shadow: 0 6px 18px rgba(234, 67, 53, 0.6) !important;
}}

/* Sidebar Base Styling */
section[data-testid="stSidebar"] {{
    background-color: {'#0A0E18' if is_dark else '#FFFFFF'} !important;
    border-right: 1px solid {card_border} !important;
    min-width: 300px !important;
}}

section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
    padding-left: 1.5rem !important;
    padding-right: 1.5rem !important;
    padding-top: 1.5rem !important;
    padding-bottom: 55px !important;
}}

section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] div,
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3,
section[data-testid="stSidebar"] h4 {{
    color: {text_color} !important;
}}

/* Responsive Sidebar Footer: Moves and Resizes with Sidebar Nav */
.sidebar-fixed-footer {{
    position: relative !important;
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    padding: 12px 14px 8px 14px !important;
    margin-top: 14px !important;
    margin-bottom: 0px !important;
    background: {'rgba(255, 255, 255, 0.03)' if is_dark else 'rgba(0, 0, 0, 0.02)'} !important;
    border-top: 1px solid {'rgba(255, 255, 255, 0.08)' if is_dark else 'rgba(0, 0, 0, 0.06)'} !important;
    border-radius: 8px !important;
    text-align: center !important;
    color: {'#94A3B8' if is_dark else '#64748B'} !important;
    box-shadow: none !important;
    overflow: hidden !important;
}}

/* When sidebar is collapsed, minimized, or closed, hide sidebar footer completely */
section[data-testid="stSidebar"][aria-expanded="false"] .sidebar-fixed-footer,
[data-testid="stSidebarCollapsedControl"] ~ section[data-testid="stSidebar"] .sidebar-fixed-footer {{
    display: none !important;
    visibility: hidden !important;
    opacity: 0 !important;
}}

/* Perfectly parallel alignment for Library story item checkbox & expander header */
div[data-testid="column"]:has(div[class*="st-key-chk_story_"]),
div[data-testid="stColumn"]:has(div[class*="st-key-chk_story_"]) {{
    display: flex !important;
    align-items: flex-start !important;
    justify-content: center !important;
}}

div[class*="st-key-chk_story_"] {{
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    min-height: 48px !important;
    height: 48px !important;
}}

div[class*="st-key-chk_story_"] div[data-testid="stCheckbox"] {{
    margin: 0 !important;
    padding: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}}

div[class*="st-key-chk_story_"] div[data-testid="stCheckbox"] label {{
    margin: 0 !important;
    padding: 0 !important;
    min-height: unset !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
}}

/* Expander Styling in Library: Clean Pure White in Light Mode, Sleek Obsidian in Dark Mode */
div[data-testid="stExpander"] {{
    background: {'rgba(18, 24, 40, 0.85)' if is_dark else '#FFFFFF'} !important;
    background-color: {'rgba(18, 24, 40, 0.85)' if is_dark else '#FFFFFF'} !important;
    border: 1px solid {card_border} !important;
    border-radius: 14px !important;
    box-shadow: {card_shadow} !important;
    overflow: hidden !important;
}}

div[data-testid="stExpander"] details,
div[data-testid="stExpander"] summary,
div[data-testid="stExpander"] details summary,
div[data-testid="stExpander"] details[open] summary,
div[data-testid="stExpander"] details summary:focus,
div[data-testid="stExpander"] details summary:active {{
    background: {'rgba(18, 24, 40, 0.85)' if is_dark else '#FFFFFF'} !important;
    background-color: {'rgba(18, 24, 40, 0.85)' if is_dark else '#FFFFFF'} !important;
    color: {text_color} !important;
    border-radius: 12px !important;
    border: none !important;
}}

div[data-testid="stExpander"] summary:hover,
div[data-testid="stExpander"] details summary:hover {{
    background-color: {'rgba(255, 255, 255, 0.05)' if is_dark else 'rgba(2, 132, 199, 0.06)'} !important;
}}

div[data-testid="stExpander"] summary *,
div[data-testid="stExpander"] details summary *,
div[data-testid="stExpander"] summary p,
div[data-testid="stExpander"] summary span {{
    color: {text_color} !important;
    -webkit-text-fill-color: {text_color} !important;
    font-weight: 600 !important;
}}

div[data-testid="stExpander"] summary svg,
div[data-testid="stExpander"] details summary svg {{
    fill: {'#00E5FF' if is_dark else '#0284C7'} !important;
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
}}

div[data-testid="stExpander"] div[data-testid="stExpanderDetails"] {{
    background: {'rgba(14, 20, 36, 0.95)' if is_dark else '#FFFFFF'} !important;
    background-color: {'rgba(14, 20, 36, 0.95)' if is_dark else '#FFFFFF'} !important;
    border-top: 1px solid {'rgba(255, 255, 255, 0.06)' if is_dark else 'rgba(0, 0, 0, 0.06)'} !important;
    border-radius: 0 0 14px 14px !important;
}}

/* Main Container & Footer Spacing: Pinned to bottom with zero dead space below footer */
html, body, .stApp, [data-testid="stAppViewContainer"], section[data-testid="stMain"] {{
    min-height: 100vh !important;
}}

[data-testid="stAppViewContainer"] > section.main {{
    display: flex !important;
    flex-direction: column !important;
    min-height: 100vh !important;
    padding-bottom: 0px !important;
    margin-bottom: 0px !important;
}}

.block-container,
[data-testid="stAppViewBlockContainer"],
.main .block-container {{
    padding-top: 2.2rem !important;
    padding-bottom: 16px !important;
    margin-bottom: 0px !important;
    min-height: calc(100vh - 3.5rem) !important;
    display: flex !important;
    flex-direction: column !important;
    flex-grow: 1 !important;
    box-sizing: border-box !important;
}}

/* Ensure parent vertical block expands cleanly so margin-top: auto pushes footer to bottom without cropping */
.block-container > div[data-testid="stVerticalBlock"]:first-child {{
    display: flex !important;
    flex-direction: column !important;
    flex-grow: 1 !important;
    min-height: calc(100vh - 6.5rem) !important;
}}

.block-container > div[data-testid="stVerticalBlock"]:first-child > div {{
    flex-shrink: 0 !important;
}}

/* Push footer block to bottom, placing all remaining vertical space ABOVE the APK download section */
div[data-testid="stVerticalBlock"] > div:has(.st-key-footer_block),
div[data-testid="stVerticalBlock"] > div:has(.footer-container),
.st-key-footer_block,
div[class*="st-key-footer_block"] {{
    margin-top: auto !important;
    margin-bottom: 0px !important;
    padding-bottom: 0px !important;
    width: 100% !important;
}}

div.element-container:has(.footer-container),
div.stMarkdown:has(.footer-container) {{
    margin-bottom: 0px !important;
    overflow: visible !important;
}}

[data-testid="stBottom"],
[data-testid="stBottom"] > div {{
    display: none !important;
    height: 0px !important;
    padding: 0px !important;
    margin: 0px !important;
}}

footer, [data-testid="stFooter"] {{
    display: none !important;
}}

.footer-container {{
    text-align: center;
    width: 100% !important;
    max-width: 100% !important;
    box-sizing: border-box !important;
    padding: 10px 16px 14px 16px !important;
    margin-top: 10px !important;
    margin-bottom: 0px !important;
    border-top: 1px solid {'rgba(255, 255, 255, 0.08)' if is_dark else 'rgba(0, 0, 0, 0.08)'};
    color: {'#94A3B8' if is_dark else '#334155'};
    font-size: 0.92rem;
    overflow: visible !important;
    transition: all 0.3s ease !important;
}}

.footer-container a {{
    color: {'#00E5FF' if is_dark else '#0284C7'} !important;
    text-decoration: underline !important;
    font-weight: 700 !important;
    transition: all 0.2s ease !important;
}}

.footer-container a:hover {{
    color: {'#D500F9' if is_dark else '#0369A1'} !important;
}}

/* Desktop / Laptop (> 768px): Hide Mobile Drawer, Show Desktop Sidebar */
@media (min-width: 769px) {{
    .st-key-mobile_drawer_box,
    .st-key-mobile_drawer_box * {{
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        max-height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }}
    .st-key-desktop_sidebar_box {{
        display: block !important;
    }}
    /* Add 1-line space below headings 🌓 Theme Mode, 💡 Quick Presets, 📱 Android Companion on Laptop */
    .st-key-desktop_sidebar_box h4 {{
        margin-top: 10px !important;
        margin-bottom: 0px !important;
        padding-bottom: 14px !important;
    }}
    .st-key-desktop_sidebar_box div.stMarkdown:has(h4),
    .st-key-desktop_sidebar_box [data-testid="stMarkdownContainer"]:has(h4) {{
        margin-bottom: 12px !important;
    }}
    .st-key-desktop_sidebar_box div[data-testid="stHorizontalBlock"],
    .st-key-desktop_sidebar_box div[data-testid="stDownloadButton"],
    .st-key-desktop_sidebar_box .st-key-btn_side_theme {{
        margin-top: 10px !important;
    }}
    .st-key-desktop_sidebar_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_desk_preset_rbc) {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 10px !important;
        margin-top: 10px !important;
        width: 100% !important;
        box-sizing: border-box !important;
    }}
    .st-key-desktop_sidebar_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_desk_preset_rbc) > div {{
        flex: 1 1 calc(50% - 5px) !important;
        min-width: 0 !important;
        width: calc(50% - 5px) !important;
        max-width: calc(50% - 5px) !important;
        box-sizing: border-box !important;
    }}
    .st-key-btn_desk_preset_rbc button,
    .st-key-btn_desk_preset_clock button {{
        background: {'rgba(255, 255, 255, 0.06)' if is_dark else '#FFFFFF'} !important;
        background-color: {'rgba(255, 255, 255, 0.06)' if is_dark else '#FFFFFF'} !important;
        color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        -webkit-text-fill-color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        border: 1px solid {'rgba(255, 255, 255, 0.18)' if is_dark else '#CBD5E1'} !important;
        border-radius: 12px !important;
        padding: 8px 6px !important;
        min-height: 40px !important;
        height: 40px !important;
        box-sizing: border-box !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        width: 100% !important;
        box-shadow: {'0 2px 8px rgba(0,0,0,0.2)' if is_dark else '0 1px 4px rgba(0,0,0,0.04)'} !important;
        transition: all 0.25s ease !important;
    }}
    .st-key-btn_desk_preset_rbc button *,
    .st-key-btn_desk_preset_clock button * {{
        font-family: 'Outfit', sans-serif !important;
        font-weight: 600 !important;
        font-size: 0.80rem !important;
        line-height: 1.2 !important;
        letter-spacing: -0.15px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    }}
    .st-key-btn_desk_preset_rbc button:hover,
    .st-key-btn_desk_preset_clock button:hover {{
        border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        -webkit-text-fill-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        background: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
        background-color: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
        transform: translateY(-2px) !important;
    }}
    .sidebar-heading-space {{
        height: 14px !important;
        width: 100% !important;
        display: block !important;
        margin: 0 !important;
        padding: 0 !important;
    }}
}}

/* Mobile & Touch Devices (<= 768px): Match Image 2 Drawer, Hide Desktop Sidebar, Reliable Touch Targets */
@media (max-width: 768px) {{
    /* Responsive Sidebar Width so 320px-412px phones never overflow or block clicks */
    section[data-testid="stSidebar"] {{
        min-width: 0 !important;
        width: min(86vw, 320px) !important;
        max-width: 86vw !important;
    }}

    /* Ensure all interactive buttons, links & touch controls meet 44px minimum touch target */
    .stApp button,
    .stApp [role="button"],
    .stApp a.btn-contact-linkedin,
    .stApp a.btn-contact-email,
    .stDownloadButton button,
    .stLinkButton a {{
        min-height: 44px !important;
        touch-action: manipulation !important;
        -webkit-tap-highlight-color: transparent !important;
        cursor: pointer !important;
    }}

    div[data-testid="stExpander"] summary,
    div[data-testid="stExpander"] details summary {{
        min-height: 48px !important;
        padding: 12px 14px !important;
        touch-action: manipulation !important;
        cursor: pointer !important;
    }}

    /* Hide Desktop Sidebar */
    .st-key-desktop_sidebar_box,
    .st-key-desktop_sidebar_box * {{
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        max-height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        opacity: 0 !important;
        pointer-events: none !important;
    }}

    /* Show Mobile Drawer */
    .st-key-mobile_drawer_box {{
        display: block !important;
    }}

    /* Mobile Sidebar Content Padding for Breathing Room */
    section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
        padding-left: 14px !important;
        padding-right: 14px !important;
        padding-top: 1.2rem !important;
    }}

    /* Mobile Drawer Header (Image 2) */
    .mobile-drawer-header {{
        display: flex !important;
        align-items: center !important;
        gap: 14px !important;
        padding: 16px 4px 14px 4px !important;
        margin-top: 10px !important;
    }}

    .mobile-drawer-avatar {{
        width: 52px !important;
        height: 52px !important;
        border-radius: 50% !important;
        object-fit: cover !important;
        box-shadow: 0 4px 14px rgba(99, 102, 241, 0.35) !important;
        border: 2px solid {'rgba(255, 255, 255, 0.15)' if is_dark else '#FFFFFF'} !important;
        flex-shrink: 0 !important;
    }}

    .mobile-drawer-title-box {{
        display: flex !important;
        flex-direction: column !important;
        justify-content: center !important;
    }}

    .mobile-drawer-title {{
        font-family: 'Outfit', sans-serif !important;
        font-size: 1.45rem !important;
        font-weight: 800 !important;
        background: {'linear-gradient(135deg, #00E5FF, #D500F9)' if is_dark else 'linear-gradient(135deg, #0284C7, #9333EA)'} !important;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        line-height: 1.2 !important;
    }}

    .mobile-drawer-subtitle {{
        font-size: 0.84rem !important;
        font-weight: 500 !important;
        color: {'#94A3B8' if is_dark else '#64748B'} !important;
        margin-top: 2px !important;
    }}

    .mobile-drawer-divider {{
        height: 1px !important;
        background: {'rgba(255, 255, 255, 0.1)' if is_dark else '#E2E8F0'} !important;
        margin: 12px 0 16px 0 !important;
        width: 100% !important;
    }}

    /* Mobile Drawer Theme Toggle Card (Image 2 - Strict Horizontal Layout) */
    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_theme) {{
        background: {'rgba(255, 255, 255, 0.05)' if is_dark else '#F1F5F9'} !important;
        border-radius: 16px !important;
        padding: 10px 16px !important;
        margin: 8px 0 16px 0 !important;
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        justify-content: space-between !important;
        border: 1px solid {'rgba(255, 255, 255, 0.08)' if is_dark else 'rgba(0, 0, 0, 0.05)'} !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_theme) > div {{
        min-width: unset !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_theme) > div:first-child {{
        flex: 1 1 auto !important;
        width: auto !important;
        max-width: calc(100% - 76px) !important;
        display: flex !important;
        align-items: center !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_theme) > div:last-child {{
        flex: 0 0 72px !important;
        width: 72px !important;
        min-width: 72px !important;
        max-width: 72px !important;
        display: flex !important;
        justify-content: flex-end !important;
        align-items: center !important;
    }}

    .mob-theme-label-box {{
        display: flex !important;
        align-items: center !important;
        gap: 12px !important;
        font-size: 1.02rem !important;
        font-weight: 700 !important;
        color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
    }}

    .mob-theme-icon {{
        font-size: 1.25rem !important;
        color: {'#38BDF8' if is_dark else '#0284C7'} !important;
    }}

    /* Mobile Drawer Footer (Image 2) */
    .mobile-drawer-footer {{
        text-align: center !important;
        padding: 24px 8px 12px 8px !important;
        margin-top: auto !important;
    }}

    .mob-foot-title {{
        font-family: 'Outfit', sans-serif !important;
        font-size: 0.95rem !important;
        font-weight: 800 !important;
        color: {'#FFFFFF' if is_dark else '#1E293B'} !important;
        letter-spacing: 0.2px !important;
    }}

    .mob-foot-sub {{
        font-size: 0.8rem !important;
        font-weight: 500 !important;
        color: {'#94A3B8' if is_dark else '#64748B'} !important;
        margin-top: 4px !important;
    }}

    /* Mobile Drawer Quick Presets & Android Companion (Matches User Reference Image) */
    .mobile-drawer-section-heading {{
        font-family: 'Outfit', sans-serif !important;
        font-size: 1.05rem !important;
        font-weight: 700 !important;
        color: {'#FFFFFF' if is_dark else '#1E293B'} !important;
        letter-spacing: 0.2px !important;
        margin-top: 10px !important;
        margin-bottom: 8px !important;
        display: block !important;
        width: 100% !important;
    }}

    /* Force Quick Presets columns into a strict 2-column row on mobile */
    .st-key-mobile_drawer_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_preset_rbc) {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 10px !important;
        margin-top: 10px !important;
        margin-bottom: 14px !important;
        width: 100% !important;
        box-sizing: border-box !important;
    }}

    .st-key-mobile_drawer_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_preset_rbc) > div,
    .st-key-mobile_drawer_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_preset_rbc) div[data-testid="column"],
    .st-key-mobile_drawer_box div[data-testid="stHorizontalBlock"]:has(.st-key-btn_mob_preset_rbc) div[data-testid="stColumn"] {{
        flex: 1 1 calc(50% - 5px) !important;
        min-width: 0 !important;
        width: calc(50% - 5px) !important;
        max-width: calc(50% - 5px) !important;
        box-sizing: border-box !important;
    }}

    .st-key-btn_mob_preset_rbc button,
    .st-key-btn_mob_preset_clock button {{
        background: {'rgba(255, 255, 255, 0.06)' if is_dark else '#FFFFFF'} !important;
        background-color: {'rgba(255, 255, 255, 0.06)' if is_dark else '#FFFFFF'} !important;
        color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        -webkit-text-fill-color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        border: 1px solid {'rgba(255, 255, 255, 0.18)' if is_dark else '#CBD5E1'} !important;
        border-radius: 12px !important;
        padding: 7px 6px !important;
        min-height: 40px !important;
        height: 40px !important;
        box-sizing: border-box !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        width: 100% !important;
        box-shadow: {'0 2px 8px rgba(0,0,0,0.2)' if is_dark else '0 1px 4px rgba(0,0,0,0.04)'} !important;
        transition: all 0.25s ease !important;
    }}

    .st-key-btn_mob_preset_rbc button *,
    .st-key-btn_mob_preset_clock button * {{
        font-family: 'Outfit', sans-serif !important;
        font-weight: 600 !important;
        font-size: 0.78rem !important;
        line-height: 1.2 !important;
        letter-spacing: -0.15px !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        margin: 0 !important;
        padding: 0 !important;
    }}

    .st-key-btn_mob_apk_dl,
    .st-key-mobile_drawer_box .stDownloadButton,
    .st-key-mobile_drawer_box .stLinkButton {{
        margin-top: 8px !important;
        margin-bottom: 12px !important;
        width: 100% !important;
    }}

    .st-key-btn_mob_apk_dl button,
    .st-key-mobile_drawer_box .stDownloadButton > button,
    .st-key-mobile_drawer_box .stLinkButton > a {{
        background: {'rgba(255, 255, 255, 0.05)' if is_dark else '#FFFFFF'} !important;
        background-color: {'rgba(255, 255, 255, 0.05)' if is_dark else '#FFFFFF'} !important;
        color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        -webkit-text-fill-color: {'#F8FAFC' if is_dark else '#1E293B'} !important;
        border: 1px solid {'rgba(255, 255, 255, 0.16)' if is_dark else '#CBD5E1'} !important;
        border-radius: 14px !important;
        font-family: 'Outfit', sans-serif !important;
        font-weight: 600 !important;
        font-size: 0.95rem !important;
        padding: 12px 14px !important;
        text-align: center !important;
        line-height: 1.35 !important;
        width: 100% !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        box-shadow: {'0 2px 8px rgba(0,0,0,0.2)' if is_dark else '0 1px 4px rgba(0,0,0,0.04)'} !important;
        transition: all 0.25s ease !important;
    }}

    .st-key-btn_mob_preset_rbc button:hover,
    .st-key-btn_mob_preset_clock button:hover,
    .st-key-btn_mob_apk_dl button:hover,
    .st-key-mobile_drawer_box .stDownloadButton > button:hover,
    .st-key-mobile_drawer_box .stLinkButton > a:hover {{
        border-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        -webkit-text-fill-color: {'#00E5FF' if is_dark else '#0284C7'} !important;
        background: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
        background-color: {'rgba(0, 229, 255, 0.12)' if is_dark else '#F0F9FF'} !important;
        transform: translateY(-2px) !important;
    }}

    /* Requirement 4: Top Navigation Buttons Disappear on Mobile (support both column & stColumn) */
    .st-key-btn_top_weave,
    .st-key-btn_top_lib,
    .st-key-btn_top_abt,
    div[data-testid="column"]:has(.st-key-btn_top_weave),
    div[data-testid="column"]:has(.st-key-btn_top_lib),
    div[data-testid="column"]:has(.st-key-btn_top_abt),
    div[data-testid="stColumn"]:has(.st-key-btn_top_weave),
    div[data-testid="stColumn"]:has(.st-key-btn_top_lib),
    div[data-testid="stColumn"]:has(.st-key-btn_top_abt),
    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_top_weave) > div:last-child {{
        display: none !important;
        visibility: hidden !important;
        height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        pointer-events: none !important;
    }}

    /* Top Header Mobile Brand & Switch Alignment (clean flex row, never absolute-overlapped) */
    .brand-title {{
        font-size: 1.65rem !important;
        line-height: 1.2 !important;
    }}

    .brand-subtitle {{
        font-size: 0.84rem !important;
        line-height: 1.35 !important;
        padding-right: 4px !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_top_theme) {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: center !important;
        justify-content: space-between !important;
        gap: 10px !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_top_theme) > div:first-child {{
        flex: 1 1 auto !important;
        min-width: 0 !important;
        width: auto !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(.st-key-btn_top_theme) > div:last-child,
    div[data-testid="column"]:has(.st-key-btn_top_theme),
    div[data-testid="stColumn"]:has(.st-key-btn_top_theme) {{
        flex: 0 0 74px !important;
        width: 74px !important;
        min-width: 74px !important;
        max-width: 74px !important;
        position: relative !important;
        top: auto !important;
        right: auto !important;
        z-index: 10 !important;
        display: flex !important;
        justify-content: flex-end !important;
        align-items: center !important;
    }}

    .block-container {{
        padding-top: 1.25rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
        padding-bottom: 5.5rem !important;
    }}

    /* Mobile Creator Input Responsiveness: guarantee Story Description / Concept is ALWAYS visible & scrollable */
    div[data-testid="stTextArea"],
    div[data-testid="stTextAreaRootElement"],
    div[data-baseweb="textarea"] {{
        display: block !important;
        visibility: visible !important;
        opacity: 1 !important;
        width: 100% !important;
        min-height: 150px !important;
        height: auto !important;
        overflow: visible !important;
    }}

    div[data-testid="stTextArea"] textarea {{
        display: block !important;
        visibility: visible !important;
        opacity: 1 !important;
        width: 100% !important;
        min-height: 145px !important;
        overflow-y: auto !important;
        touch-action: pan-y !important;
        -webkit-user-select: text !important;
        user-select: text !important;
    }}

    /* Requirement 3: Smooth Checkbox Clicking on Mobile with 44x44 Touch Target */
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        align-items: flex-start !important;
        gap: 8px !important;
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div:first-child,
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div[data-testid="column"]:first-child,
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div[data-testid="stColumn"]:first-child {{
        flex: 0 0 44px !important;
        min-width: 44px !important;
        width: 44px !important;
        max-width: 44px !important;
        display: flex !important;
        align-items: flex-start !important;
        justify-content: center !important;
        padding-top: 4px !important;
        box-sizing: border-box !important;
    }}

    div[class*="st-key-chk_story_"] {{
        width: 44px !important;
        height: 44px !important;
        min-height: 44px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }}

    div[class*="st-key-chk_story_"] div[data-testid="stCheckbox"] {{
        width: 44px !important;
        height: 44px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }}

    div[class*="st-key-chk_story_"] div[data-testid="stCheckbox"] label {{
        width: 44px !important;
        height: 44px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        cursor: pointer !important;
        touch-action: manipulation !important;
        user-select: none !important;
        -webkit-tap-highlight-color: transparent !important;
        position: relative !important;
        margin: 0 !important;
        padding: 0 !important;
    }}

    div[class*="st-key-chk_story_"] div[data-testid="stCheckbox"] input[type="checkbox"] {{
        width: 44px !important;
        height: 44px !important;
        opacity: 0 !important;
        position: absolute !important;
        top: 0 !important;
        left: 0 !important;
        margin: 0 !important;
        cursor: pointer !important;
        touch-action: manipulation !important;
        z-index: 5 !important;
        appearance: none !important;
        -webkit-appearance: none !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div:last-child,
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div[data-testid="column"]:last-child,
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div[data-testid="stColumn"]:last-child {{
        flex: 1 1 calc(100% - 52px) !important;
        width: calc(100% - 52px) !important;
        max-width: calc(100% - 52px) !important;
        min-width: 0 !important;
        box-sizing: border-box !important;
    }}

    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div:last-child div[data-testid="stExpander"],
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-chk_story_"]) > div[data-testid="column"]:last-child div[data-testid="stExpander"] {{
        width: 100% !important;
        box-sizing: border-box !important;
    }}

    /* Expander Content Responsiveness on Mobile: Stack text and image vertically */
    div[data-testid="stExpander"] div[data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
    }}

    div[data-testid="stExpander"] div[data-testid="column"],
    div[data-testid="stExpander"] div[data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 100% !important;
    }}

    .footer-container {{
        font-size: 0.82rem !important;
        padding: 16px 8px 4px 8px !important;
    }}
}}

/* Tablet Responsiveness (769px to 1024px) */
@media (min-width: 769px) and (max-width: 1024px) {{
    .brand-title {{
        font-size: 1.85rem !important;
    }}
    .st-key-btn_top_weave button,
    .st-key-btn_top_lib button,
    .st-key-btn_top_abt button {{
        font-size: 0.88rem !important;
        padding: 8px 12px !important;
    }}
    .block-container {{
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
    }}
}}
</style>
""", unsafe_allow_html=True)

# --------------------------------------------------
# JAVASCRIPT: AUTO-CLOSE SIDEBAR ON TOP NAV CLICKS
# --------------------------------------------------
# JAVASCRIPT: AUTO-CLOSE SIDEBAR ON ANY NAV CLICK
# --------------------------------------------------
should_close_sidebar = st.session_state.pop("close_sidebar_now", False)
if should_close_sidebar:
    st.session_state["nav_seq"] = st.session_state.get("nav_seq", 0) + 1
close_js_flag = "true" if should_close_sidebar else "false"
nav_sync_token = f"{close_js_flag}_{st.session_state.get('nav_seq', 0)}"

components.html(f"""
<!-- nav_sync_token: {nav_sync_token} -->
<script>
(function() {{
    const doc = window.parent.document;

    function isSidebarOpen() {{
        const sb = doc.querySelector('[data-testid="stSidebar"]');
        if (!sb) return false;
        const expanded = sb.getAttribute('aria-expanded');
        if (expanded === 'true') return true;
        if (expanded === 'false') return false;
        try {{
            const win = doc.defaultView || window.parent;
            const style = win.getComputedStyle(sb);
            if (style.transform && style.transform.includes('-')) return false;
            if (style.visibility === 'hidden' || style.display === 'none') return false;
        }} catch(e) {{}}
        return true;
    }}

    function collapseIfOpen() {{
        if (!isSidebarOpen()) return;
        const collapseBtn = doc.querySelector('div[data-testid="stSidebarCollapseButton"] button')
            || doc.querySelector('[data-testid="stSidebar"] [data-testid="stBaseButton-headerNoPadding"]')
            || doc.querySelector('button[aria-label="Collapse sidebar"]')
            || doc.querySelector('button[aria-label="Close sidebar"]')
            || doc.querySelector('[data-testid="stSidebar"] button:has(svg)');
        if (collapseBtn) {{
            collapseBtn.click();
        }}
    }}

    // Multi-retry collapse when requested by session state
    if ({close_js_flag}) {{
        collapseIfOpen();
        setTimeout(collapseIfOpen, 60);
        setTimeout(collapseIfOpen, 180);
        setTimeout(collapseIfOpen, 350);
    }}

    // Only collapse sidebar when tapping top-nav buttons; let Streamlit handle sidebar buttons natively before rerun
    if (!doc._storyWeaveNavAutoCloseAttached) {{
        doc._storyWeaveNavAutoCloseAttached = true;

        function handleAutoClose(e) {{
            if (!isSidebarOpen()) return;
            const clickedTopNav = e.target.closest('.st-key-btn_top_weave, .st-key-btn_top_lib, .st-key-btn_top_abt');
            if (clickedTopNav) {{
                setTimeout(collapseIfOpen, 70);
                setTimeout(collapseIfOpen, 220);
            }}
        }}

        doc.addEventListener('click', handleAutoClose, true);
    }}

    function attachNavListeners() {{
        const selectors = [
            '.st-key-btn_top_weave button', '.st-key-btn_top_lib button', '.st-key-btn_top_abt button'
        ];
        selectors.forEach(function(sel) {{
            const btn = doc.querySelector(sel);
            if (btn && !btn.dataset.sidebarAttached) {{
                btn.dataset.sidebarAttached = "true";
                btn.addEventListener('click', function() {{
                    if (isSidebarOpen()) {{
                        setTimeout(collapseIfOpen, 70);
                    }}
                }});
            }}
        }});
    }}
    attachNavListeners();
    setTimeout(attachNavListeners, 300);
    setTimeout(attachNavListeners, 800);

    function pinFooterToBottom() {{
        const el = doc.querySelector('.st-key-footer_block');
        if (!el) return;
        let directChild = el;
        while (directChild && directChild.parentElement && directChild.parentElement.getAttribute('data-testid') !== 'stVerticalBlock') {{
            directChild = directChild.parentElement;
        }}
        if (directChild && directChild.style) {{
            directChild.style.setProperty('margin-top', 'auto', 'important');
        }}
    }}
    pinFooterToBottom();
    setTimeout(pinFooterToBottom, 100);
    setTimeout(pinFooterToBottom, 400);
    setTimeout(pinFooterToBottom, 1000);
    window.addEventListener('resize', pinFooterToBottom);

    function alignToggleRight() {{
        const btn = doc.querySelector('.st-key-btn_top_theme button');
        const stBtn = doc.querySelector('.st-key-btn_top_theme div[data-testid="stButton"]') || doc.querySelector('.st-key-btn_top_theme .stButton');
        if (stBtn) {{
            stBtn.style.setProperty('display', 'flex', 'important');
            stBtn.style.setProperty('justify-content', 'flex-end', 'important');
            stBtn.style.setProperty('width', '100%', 'important');
        }}
        if (btn) {{
            btn.style.setProperty('margin-left', 'auto', 'important');
            btn.style.setProperty('margin-right', '0px', 'important');
        }}
    }}
    alignToggleRight();
    setTimeout(alignToggleRight, 100);
    setTimeout(alignToggleRight, 400);
    setTimeout(alignToggleRight, 1000);
    window.addEventListener('resize', alignToggleRight);

    function manageTextareaScroll() {{
        const textareas = doc.querySelectorAll('.stTextArea textarea, div[data-testid="stTextAreaRootElement"] textarea');
        textareas.forEach(function(ta) {{
            function checkScroll() {{
                if (ta.scrollHeight > ta.clientHeight + 4) {{
                    ta.style.setProperty('overflow-y', 'auto', 'important');
                }} else {{
                    ta.style.setProperty('overflow-y', 'hidden', 'important');
                }}
            }}
            checkScroll();
            if (!ta.dataset.scrollManaged) {{
                ta.dataset.scrollManaged = "true";
                ta.addEventListener('input', checkScroll);
                ta.addEventListener('keyup', checkScroll);
                ta.addEventListener('change', checkScroll);
                ta.addEventListener('paste', function() {{
                    setTimeout(checkScroll, 50);
                }});
            }}
        }});
    }}
    manageTextareaScroll();
    setTimeout(manageTextareaScroll, 100);
    setTimeout(manageTextareaScroll, 400);
    setTimeout(manageTextareaScroll, 1000);
    window.addEventListener('resize', manageTextareaScroll);
}})();
</script>
""", height=0, width=0)

# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------
with st.sidebar:
    # --------------------------------------------------
    # MOBILE / TABLET NAVIGATION DRAWER (MATCHES IMAGE 2)
    # --------------------------------------------------
    with st.container(key="mobile_drawer_box"):
        st.markdown(f"""
        <div class="mobile-drawer-header">
            <img src="data:image/png;base64,{LOGO_B64}" class="mobile-drawer-avatar" alt="Story Weave" />
            <div class="mobile-drawer-title-box">
                <div class="mobile-drawer-title">Story Weave</div>
                <div class="mobile-drawer-subtitle">Multimodal AI Companion</div>
            </div>
        </div>
        <div class="mobile-drawer-divider"></div>
        """, unsafe_allow_html=True)

        if st.button("✨ Story Creator", key="btn_mob_weave", use_container_width=True):
            st.session_state.current_nav = "Weave"
            st.session_state.close_sidebar_now = True
            st.rerun()
        if st.button("📚 Story Library", key="btn_mob_lib", use_container_width=True):
            st.session_state.current_nav = "Library"
            st.session_state.close_sidebar_now = True
            st.rerun()
        if st.button("🌟 Motive & Vision", key="btn_mob_abt", use_container_width=True):
            st.session_state.current_nav = "About"
            st.session_state.close_sidebar_now = True
            st.rerun()

        st.markdown("""
        <div class="mobile-drawer-divider"></div>
        """, unsafe_allow_html=True)

        c_mob_th_lbl, c_mob_th_btn = st.columns([0.62, 0.38], vertical_alignment="center")
        with c_mob_th_lbl:
            st.markdown(f"""
            <div class="mob-theme-label-box">
                <span class="mob-theme-icon">{'☀️' if not is_dark else '🌙'}</span>
                <span class="mob-theme-text">{'Light Mode' if not is_dark else 'Dark Mode'}</span>
            </div>
            """, unsafe_allow_html=True)
        with c_mob_th_btn:
            if st.button(" ", key="btn_mob_theme"):
                st.session_state.theme = "light" if is_dark else "dark"
                st.rerun()

        # Mobile Quick Presets (Matches User Reference Image)
        st.markdown("""
        <div class="mobile-drawer-divider"></div>
        <div class="mobile-drawer-section-heading">💡 Quick Presets</div>
        """, unsafe_allow_html=True)

        c_mob_p1, c_mob_p2 = st.columns(2)
        with c_mob_p1:
            if st.button("🩸 RBC & WBC", key="btn_mob_preset_rbc", use_container_width=True):
                st.session_state.input_title = "RBC and WBC: Defenders of the Pulse"
                st.session_state.input_genre = "Science"
                st.session_state.input_desc = "Explain how red and white blood cells protect the human body in an engaging story."
                st.session_state.current_nav = "Weave"
                st.session_state.close_sidebar_now = True
                st.rerun()
        with c_mob_p2:
            if st.button("🌲 Clockwork", key="btn_mob_preset_clock", use_container_width=True):
                st.session_state.input_title = "The Clockwork Forest"
                st.session_state.input_genre = "Fantasy"
                st.session_state.input_desc = "A young tinkerer discovers trees made of brass and amber that chime in the morning breeze."
                st.session_state.current_nav = "Weave"
                st.session_state.close_sidebar_now = True
                st.rerun()

        # Mobile Android Companion (Matches User Reference Image)
        st.markdown("""
        <div class="mobile-drawer-divider"></div>
        <div class="mobile-drawer-section-heading">📱 Android Companion</div>
        """, unsafe_allow_html=True)

        apk_v8_file = MEDIA_DIR / "app-arm64-v8a-release.apk"
        v8_size = get_apk_size_label(apk_v8_file)
        if apk_v8_file.exists():
            st.download_button(
                label=f"📱 Download Latest APK (v8a • {v8_size})",
                data=read_binary_cached(str(apk_v8_file), apk_v8_file.stat().st_mtime),
                file_name="StoryWeave-arm64-v8a-release.apk",
                mime="application/vnd.android.package-archive",
                use_container_width=True,
                key="btn_mob_apk_dl",
                help=f"Download the latest v8a Android release APK ({APP_VERSION_DISPLAY} • {v8_size})"
            )
        else:
            st.link_button(
                f"📱 Download Latest APK ({APP_VERSION_DISPLAY})",
                "https://github.com/Kokalasaiteja/Story-Weave-Fusing-Emotion-Vision-and-Voice-for-Intelligent-Storytelling/releases",
                use_container_width=True
            )

        st.markdown(f"""
        <div class="mobile-drawer-footer">
            <div class="mob-foot-title">Story Weave {APP_VERSION_DISPLAY}</div>
            <div class="mob-foot-sub">Developed by Kokala Sai Teja</div>
        </div>
        """, unsafe_allow_html=True)

    # --------------------------------------------------
    # DESKTOP / LAPTOP SIDEBAR VIEW (UNTOUCHED CURRENT UI/UX WITH 1-LINE SPACING)
    # --------------------------------------------------
    with st.container(key="desktop_sidebar_box"):
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=120)
        st.markdown("### 📖 Story Weave")
        st.caption("Fusing Emotion, Vision & Voice")

        st.markdown("---")

        # Custom Vector Day / Night Switch in Sidebar with 1-line space
        st.markdown("#### 🌓 Theme Mode")
        st.markdown('<div class="sidebar-heading-space"></div>', unsafe_allow_html=True)
        if st.button(" ", key="btn_side_theme"):
            st.session_state.theme = "light" if is_dark else "dark"
            st.rerun()

        st.markdown("---")

        # Quick Presets (Always visible in Sidebar Navigation) with 1-line space
        st.markdown("#### 💡 Quick Presets")
        st.markdown('<div class="sidebar-heading-space"></div>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        if c1.button("🩸 RBC & WBC", key="btn_desk_preset_rbc", use_container_width=True):
            st.session_state.input_title = "RBC and WBC: Defenders of the Pulse"
            st.session_state.input_genre = "Science"
            st.session_state.input_desc = "Explain how red and white blood cells protect the human body in an engaging story."
            st.session_state.current_nav = "Weave"
            st.rerun()
        if c2.button("🌲 Clockwork", key="btn_desk_preset_clock", use_container_width=True):
            st.session_state.input_title = "The Clockwork Forest"
            st.session_state.input_genre = "Fantasy"
            st.session_state.input_desc = "A young tinkerer discovers trees made of brass and amber that chime in the morning breeze."
            st.session_state.current_nav = "Weave"
            st.rerun()
        st.markdown("---")

        # Download Latest APK (v8a) right above Footer with 1-line space
        st.markdown("#### 📱 Android Companion")
        st.markdown('<div class="sidebar-heading-space"></div>', unsafe_allow_html=True)
        apk_v8_file = MEDIA_DIR / "app-arm64-v8a-release.apk"
        v8_size = get_apk_size_label(apk_v8_file)
        if apk_v8_file.exists():
            st.download_button(
                label=f"📱 Download Latest APK (v8a • {v8_size})",
                data=read_binary_cached(str(apk_v8_file), apk_v8_file.stat().st_mtime),
                file_name="StoryWeave-arm64-v8a-release.apk",
                mime="application/vnd.android.package-archive",
                use_container_width=True,
                key="btn_desk_apk_dl",
                help=f"Download the latest v8a Android release APK ({APP_VERSION_DISPLAY} • {v8_size})"
            )

        st.markdown("---")
        # Sidebar Footer (Responsive, moves and collapses with navigation)
        st.markdown(f"""
        <div class="sidebar-fixed-footer">
            <div style="font-weight: 700; font-size: 0.85rem; letter-spacing: 0.3px;">Story Weave {APP_VERSION_DISPLAY}</div>
            <div style="font-weight: 500; font-size: 0.78rem; opacity: 0.85; margin-top: 2px;">Developed by Kokala Sai Teja</div>
        </div>
        """, unsafe_allow_html=True)

# --------------------------------------------------
# TOP NAV / HEADER (AUTO CLOSES SIDEBAR ON CLICK)
# --------------------------------------------------
c_head, c_nav = st.columns([4.2, 5.8], vertical_alignment="center")
with c_head:
    st.markdown("""
    <div style="padding: 0;">
        <h1 class="brand-title" style="margin: 0; line-height: 1.15;">Story Weave</h1>
    </div>
    """, unsafe_allow_html=True)

with c_nav:
    t1, t2, t3 = st.columns(3, vertical_alignment="center")
    with t1:
        if st.button("✨ Story Creator", key="btn_top_weave", use_container_width=True):
            st.session_state.current_nav = "Weave"
            st.session_state.close_sidebar_now = True
            st.rerun()
    with t2:
        if st.button("📚 Story Library", key="btn_top_lib", use_container_width=True):
            st.session_state.current_nav = "Library"
            st.session_state.close_sidebar_now = True
            st.rerun()
    with t3:
        if st.button("🌟 Motive & Vision", key="btn_top_abt", use_container_width=True):
            st.session_state.current_nav = "About"
            st.session_state.close_sidebar_now = True
            st.rerun()

# Subtitle Row (Left: Subtitle, Right-most: Day / Night Theme Toggle Switch Pill)
c_sub, c_toggle = st.columns([8.2, 1.8], vertical_alignment="center")
with c_sub:
    st.markdown("""
    <div style="padding: 0;">
        <p class="brand-subtitle" style="margin: 0; line-height: 1.2;">Fusing Emotion, Vision & Voice for Intelligent Storytelling</p>
    </div>
    """, unsafe_allow_html=True)

with c_toggle:
    if st.button(" ", key="btn_top_theme"):
        st.session_state.theme = "light" if is_dark else "dark"
        st.rerun()

# Spacious gap below subtitle row before main interactive cards
st.markdown('<div class="brand-subtitle-spacer" style="margin-bottom: 26px;"></div>', unsafe_allow_html=True)

# --------------------------------------------------
# STORY GENERATION ENGINE
# --------------------------------------------------
def safe_generate_story(title, genre, description, key):
    prompt = build_story_prompt(title, genre, description)
    story_text, err = call_gemini_text(prompt, api_key=key, streamlit_secrets=getattr(st, "secrets", None))
    if story_text:
        return story_text, False, None
    return generate_dynamic_fallback_story(title, genre, description), True, err


def generate_visual_prompt(story_text, title, genre, key, used_fallback=False):
    if not used_fallback:
        prompt = f"""
Extract ONE clear cinematic visual illustration prompt that directly depicts this story:

Title: {title}
Genre: {genre}

Rules:
- Describe ONLY visible subjects, characters, setting, and action from the story
- Mention the main character(s) and exact setting so the artwork matches the narrative
- No headings, no markdown, no quotes, no emotions
- Single concise sentence under 35 words

Story:
{story_text}
"""
        visual_scene, _ = call_gemini_text(prompt, api_key=key, streamlit_secrets=getattr(st, "secrets", None))
        if visual_scene:
            return clean_visual_scene_text(visual_scene, title=title, max_chars=230)

    return clean_visual_scene_text(
        extract_visual_prompt_simple(story_text, title, genre),
        title=title,
        max_chars=230,
    )


def generate_image(story_text, title, genre, key, used_fallback=False):
    visual_scene = generate_visual_prompt(story_text, title, genre, key, used_fallback=used_fallback)
    st.session_state.visual_prompt = visual_scene
    image_url = build_pollinations_url(visual_scene, title)
    st.session_state.image_url = image_url

    try:
        response = requests.get(image_url, timeout=45)
        ctype = (response.headers.get("content-type") or "").lower()
        if response.status_code == 200 and ctype.startswith("image/"):
            return Image.open(BytesIO(response.content)), None
        return None, f"Image service returned HTTP {response.status_code}."
    except Exception as e:
        return None, str(e)


def generate_audio(text):
    filename, err = synthesize_audio_file(text)
    if not filename:
        raise RuntimeError(err or "Voice synthesis failed.")
    return str(MEDIA_DIR / filename), f"/media/{filename}"


@st.cache_data(show_spinner=False, ttl=3600)
def _fetch_remote_image_bytes(image_url: str) -> bytes:
    if not image_url:
        return b""
    try:
        res = requests.get(image_url, timeout=20)
        ctype = (res.headers.get("content-type") or "").lower()
        if res.status_code == 200 and ctype.startswith("image/") and res.content:
            return res.content
    except Exception:
        pass
    return b""


def render_web_share_panel(
    *,
    title: str,
    genre: str,
    story_text: str,
    image_url: str,
    audio_file_path: str | None,
    key_prefix: str,
) -> None:
    """Renders native Web Share API (text + image + audio) and a 1-click ZIP bundle fallback."""
    safe_name = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in (title or "story")).strip().replace(" ", "_") or "story"
    formatted_text = (
        f"📖 {title}\n"
        f"Genre: {genre}\n\n"
        f"{story_text}\n\n"
        f"✨ Fusing Emotion, Vision & Voice — Woven with Story Weave AI\n"
        f"Developed by Kokala Sai Teja"
    )
    img_bytes = _fetch_remote_image_bytes(image_url) if image_url else b""
    audio_bytes = b""
    if audio_file_path and os.path.exists(audio_file_path):
        audio_bytes = read_binary_cached(audio_file_path)

    zip_buf = BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{safe_name}_story.txt", formatted_text.encode("utf-8"))
        if img_bytes:
            zf.writestr(f"{safe_name}_illustration.png", img_bytes)
        if audio_bytes:
            zf.writestr(f"{safe_name}_narration.mp3", audio_bytes)
    zip_bytes = zip_buf.getvalue()

    c_zip, c_native = st.columns([1.0, 1.4])
    with c_zip:
        st.download_button(
            label="📦 Download Bundle (.zip)",
            data=zip_bytes,
            file_name=f"{safe_name}_story_bundle.zip",
            mime="application/zip",
            key=f"{key_prefix}_dl_zip",
            use_container_width=True,
            help="Downloads Story Text (.txt), Illustration (.png), and Audio (.mp3) together.",
        )

    payload_json = json.dumps(
        {
            "title": f"Story Weave: {title}",
            "text": formatted_text,
            "imageUrl": image_url or "",
            "safeName": safe_name,
            "imgB64": base64.b64encode(img_bytes).decode("ascii") if img_bytes else "",
            "audioB64": base64.b64encode(audio_bytes).decode("ascii") if audio_bytes else "",
        }
    )

    btn_bg = "#00E5FF" if is_dark else "#0284C7"
    btn_fg = "#080B12" if is_dark else "#FFFFFF"
    status_fg = "#94A3B8" if is_dark else "#475569"

    with c_native:
        components.html(
            f"""
            <div style="font-family: 'Outfit', sans-serif; display:flex; flex-direction:column; gap:6px;">
              <button id="swShareBtn" style="
                width:100%; padding:10px 14px; border:none; border-radius:10px;
                background:{btn_bg}; color:{btn_fg}; font-weight:700; font-size:14px;
                cursor:pointer; box-shadow:0 4px 14px rgba(0,0,0,0.18);
              ">📲 Share Text, Image &amp; Audio</button>
              <div id="swShareStatus" style="font-size:12px; color:{status_fg}; min-height:16px;"></div>
            </div>
            <script>
            (function() {{
              const data = {payload_json};
              const btn = document.getElementById('swShareBtn');
              const statusEl = document.getElementById('swShareStatus');
              function b64ToFile(b64, filename, mime) {{
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                return new File([bytes], filename, {{ type: mime }});
              }}
              btn.addEventListener('click', async () => {{
                statusEl.textContent = 'Preparing text, image & audio...';
                try {{
                  const files = [];
                  if (data.imgB64) files.push(b64ToFile(data.imgB64, data.safeName + '_illustration.png', 'image/png'));
                  if (data.audioB64) files.push(b64ToFile(data.audioB64, data.safeName + '_narration.mp3', 'audio/mpeg'));
                  if (navigator.share) {{
                    if (files.length && navigator.canShare && navigator.canShare({{ files }})) {{
                      await navigator.share({{ title: data.title, text: data.text, files }});
                      statusEl.textContent = 'Shared text, image & audio!';
                      return;
                    }}
                    await navigator.share({{ title: data.title, text: data.text, url: data.imageUrl || window.location.href }});
                    statusEl.textContent = 'Shared story & illustration link! Use Download Bundle for audio file.';
                    return;
                  }}
                }} catch (err) {{
                  if (err && err.name === 'AbortError') {{
                    statusEl.textContent = 'Share cancelled.';
                    return;
                  }}
                }}
                try {{
                  await navigator.clipboard.writeText(data.text + (data.imageUrl ? '\\n\\nIllustration: ' + data.imageUrl : ''));
                  statusEl.textContent = 'Story text & image link copied! Use Download Bundle (.zip) for image + MP3 files.';
                }} catch (_) {{
                  statusEl.textContent = 'Use Download Bundle (.zip) on the left to share text, image & MP3.';
                }}
              }});
            }})();
            </script>
            """,
            height=74,
        )

# ==================================================
# SCREEN 1: WEAVE / STORY CREATOR
# ==================================================
if st.session_state.current_nav == "Weave":
    # Clean space above Story Title & Genre
    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
    genre_options = ["Science", "Fantasy", "Education", "Mythology", "Sci-Fi", "Drama"]
    if st.session_state.input_genre not in genre_options:
        st.session_state.input_genre = "Science"

    c_in1, c_in2 = st.columns([3, 1])
    with c_in1:
        story_title = st.text_input(
            "Story Title",
            key="input_title",
            placeholder="RBC and WBC: Defenders of the Pulse"
        )
    with c_in2:
        genre = st.selectbox(
            "Genre",
            genre_options,
            key="input_genre"
        )

    description = st.text_area(
        "Story Description / Concept",
        key="input_desc",
        placeholder="Explain your story idea, characters, or lesson here...",
        height=170
    )

    col_btn, col_spacer = st.columns([1, 1])
    with col_btn:
        generate_clicked = st.button("✨ Generate Story Weave", key="btn_generate_story", type="primary", use_container_width=True)

    if generate_clicked:
        clean_title = story_title.strip()
        clean_desc = description.strip()
        if not clean_title or not clean_desc:
            st.warning("⚠️ Please provide both a Story Title and a Story Concept.")
        else:
            st.session_state.audio_path = None
            st.session_state.creator_share_open = False
            st.session_state.image = None
            st.session_state.image_url = ""
            st.session_state.visual_prompt = ""
            st.session_state.generated_title = clean_title
            st.session_state.generated_genre = genre

            with st.spinner("🧠 Weaving your narrative with AI..."):
                story, used_fallback, fallback_reason = safe_generate_story(clean_title, genre, clean_desc, gemini_key)
                st.session_state.story = story
                st.session_state.generated_used_fallback = used_fallback
                st.session_state.generated_fallback_reason = fallback_reason or ""

            if story:
                with st.spinner("🎨 Creating cinematic visual illustration..."):
                    img, img_err = generate_image(story, clean_title, genre, gemini_key, used_fallback=used_fallback)
                    st.session_state.image = img

                audio_rel_url = None
                try:
                    local_audio_path, audio_rel_url = generate_audio(story)
                    st.session_state.audio_path = local_audio_path
                except Exception:
                    st.session_state.audio_path = None

                now_iso = time.strftime("%Y-%m-%dT%H:%M:%S")
                story_id = f"story_{int(time.time() * 1000)}"
                st.session_state.current_story_id = story_id
                upsert_story({
                    "id": story_id,
                    "title": clean_title,
                    "genre": genre,
                    "concept": clean_desc,
                    "story": story,
                    "visual_prompt": st.session_state.visual_prompt,
                    "image_url": st.session_state.image_url,
                    "audio_url": audio_rel_url,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                    "source": "web",
                })
                total_public = len(load_saved_stories())
                st.success(f"🎉 Story woven and auto-saved to the Shared Library ({total_public} stories visible to everyone)!")
                if used_fallback:
                    st.info(f"ℹ️ Creative offline mode used ({fallback_reason or 'Gemini API unavailable'}).")
                if img is None and img_err:
                    st.warning(f"⚠️ Illustration preview could not load right now ({img_err}). The image link was saved to your Library.")

    # Display Results
    if st.session_state.story:
        display_title = st.session_state.generated_title or story_title or "Story"
        display_genre = st.session_state.generated_genre or genre
        st.markdown("---")
        c_res_text, c_res_media = st.columns([3, 2])

        with c_res_text:
            st.subheader("📜 Generated Narrative")
            st.markdown(f"**Title:** {display_title} &nbsp;|&nbsp; **Genre:** `{display_genre}`")
            st.text_area("Story Output", value=st.session_state.story, height=470, label_visibility="collapsed")

            st.markdown("#### 🔊 Audio Narration")
            if st.button("🎙️ Generate & Play Narration", key="btn_creator_tts"):
                with st.spinner("Synthesizing narration audio..."):
                    try:
                        audio_file, audio_rel_url = generate_audio(st.session_state.story)
                        st.session_state.audio_path = audio_file
                        if st.session_state.current_story_id:
                            for existing in load_saved_stories():
                                if existing.get("id") == st.session_state.current_story_id:
                                    existing["audio_url"] = audio_rel_url
                                    existing["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                                    upsert_story(existing)
                                    break
                    except Exception as e:
                        st.error(f"Voice synthesis error: {e}")

            if st.session_state.audio_path and os.path.exists(st.session_state.audio_path):
                st.audio(st.session_state.audio_path)
                safe_fname = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in display_title).strip().replace(" ", "_") or "story"
                c_cdl, c_cshare = st.columns([1.2, 1.0])
                with c_cdl:
                    st.download_button(
                        label="⬇️ Download Narration (.mp3)",
                        data=read_binary_cached(st.session_state.audio_path),
                        file_name=f"{safe_fname}_narration.mp3",
                        mime="audio/mp3",
                        key="btn_creator_dl_audio",
                        use_container_width=True,
                    )
                with c_cshare:
                    if st.button("📤 Share Story, Image & Audio", key="btn_creator_share_toggle", use_container_width=True):
                        st.session_state.creator_share_open = not st.session_state.creator_share_open
                        st.rerun()
                if st.session_state.creator_share_open:
                    render_web_share_panel(
                        title=display_title,
                        genre=display_genre,
                        story_text=st.session_state.story,
                        image_url=st.session_state.image_url or "",
                        audio_file_path=st.session_state.audio_path,
                        key_prefix="creator",
                    )

        with c_res_media:
            st.subheader("🖼 Visual Scene")
            if st.session_state.image is not None:
                st.image(st.session_state.image, caption=f"AI Illustration for: {display_title}", use_container_width=True)
                if st.session_state.visual_prompt:
                    st.caption(f"**Visual Prompt:** {st.session_state.visual_prompt}")
            elif st.session_state.image_url:
                st.image(st.session_state.image_url, caption=f"AI Illustration for: {display_title}", use_container_width=True)
                if st.session_state.visual_prompt:
                    st.caption(f"**Visual Prompt:** {st.session_state.visual_prompt}")
            else:
                st.info("Visual render will appear here once generated.")

# ==================================================
# SCREEN 2: SAVED STORIES LIBRARY (BATCH DELETE & SYNCED STORAGE)
# ==================================================
elif st.session_state.current_nav == "Library":
    st.subheader("📚 Saved Stories Library")
    st.caption("All generated stories are persisted in shared JSON storage (`data/saved_stories.json`) and synced with the Mobile App.")

    saved_stories = load_saved_stories()
    storage_info = get_storage_status()
    st.caption(
        f"🌐 Shared Public Library • {len(saved_stories)} stories visible across devices"
        if storage_info.get("cloud_persistent")
        else f"📚 Shared Public Library • {len(saved_stories)} saved stories visible to everyone"
    )

    c_search, c_filter, c_sync = st.columns([2.6, 1.0, 0.8])
    with c_search:
        search_query = st.text_input("Search Stories", placeholder="Filter by title or concept...", label_visibility="collapsed")
    with c_filter:
        selected_genre = st.selectbox("Genre Filter", ["All", "Science", "Fantasy", "Education", "Mythology", "Sci-Fi", "Drama"], label_visibility="collapsed")
    with c_sync:
        if st.button("🔄 Refresh", key="btn_refresh_library", use_container_width=True):
            st.rerun()

    filtered = [
        s for s in saved_stories
        if (search_query.lower() in s.get("title", "").lower() or search_query.lower() in s.get("concept", "").lower())
        and (selected_genre == "All" or s.get("genre") == selected_genre)
    ]

    if not filtered:
        st.info("No saved stories match your search criteria. Generate one in the Creator!")
    else:
        # Batch Selection Toolbar
        all_ids = [s.get("id") for s in filtered if s.get("id")]
        is_all_selected = len(all_ids) > 0 and all(i in st.session_state.selected_story_ids for i in all_ids)
        num_selected = len(st.session_state.selected_story_ids.intersection(set(all_ids)))

        c_bulk1, c_bulk2, c_bulk3 = st.columns([1.6, 2.2, 4.2], vertical_alignment="center")
        with c_bulk1:
            if st.button("◻️ Deselect All" if is_all_selected else " ✅ Select All", key="btn_toggle_select_all", use_container_width=True):
                if is_all_selected:
                    st.session_state.selected_story_ids.clear()
                else:
                    st.session_state.selected_story_ids.update(all_ids)
                for s_id_item in all_ids:
                    st.session_state.pop(f"chk_story_{s_id_item}", None)
                st.rerun()

        with c_bulk2:
            if st.button(f"🗑️ Delete Selected ({num_selected})", key="btn_batch_delete", disabled=(num_selected == 0), type="secondary" if num_selected == 0 else "primary", use_container_width=True):
                delete_saved_stories(list(st.session_state.selected_story_ids))
                for s_id_del in list(st.session_state.selected_story_ids):
                    st.session_state.pop(f"chk_story_{s_id_del}", None)
                st.session_state.selected_story_ids.clear()
                st.success(f"Successfully deleted {num_selected} selected stories!")
                st.rerun()

        with c_bulk3:
            st.markdown(f"""
            <div style="display: flex; justify-content: flex-end; align-items: center; width: 100%; text-align: right; font-size: 0.92rem; font-weight: 500; opacity: 0.85;">
                Showing {len(filtered)} saved stories ({num_selected} selected)
            </div>
            """, unsafe_allow_html=True)

        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

        for item in filtered:
            s_id = item.get("id")
            is_checked = s_id in st.session_state.selected_story_ids

            c_chk, c_card = st.columns([0.08, 0.92])
            with c_chk:
                new_chk = st.checkbox("Select", value=is_checked, key=f"chk_story_{s_id}", label_visibility="collapsed")
                if new_chk != is_checked:
                    if new_chk:
                        st.session_state.selected_story_ids.add(s_id)
                    else:
                        st.session_state.selected_story_ids.discard(s_id)
                    st.rerun()

            with c_card:
                src_badge = f" • {item.get('source', 'web').capitalize()}" if item.get("source") else ""
                with st.expander(f"📖 {item.get('title')} ({item.get('genre')}) • {item.get('created_at', '')}{src_badge}"):
                    c_card_text, c_card_img = st.columns([3, 2])
                    with c_card_text:
                        st.markdown(f"""
                        <div style="margin-bottom: 10px; line-height: 1.5;">
                            <strong style="color: {'#00E5FF' if is_dark else '#0284C7'};">Concept:</strong> 
                            <span style="color: {text_color}; margin-left: 6px;">{item.get('concept', '')}</span>
                        </div>
                        """, unsafe_allow_html=True)

                        st.text_area("Story", value=item.get("story", ""), height=470, key=f"txt_{s_id}", label_visibility="collapsed")
                        
                        # Audio Playback, Share & Single Delete Option
                        st.markdown("##### 🎙️ Voice Narration Audio")
                        try:
                            saved_audio_file, _ = generate_audio(item.get("story", ""))
                            if saved_audio_file and os.path.exists(saved_audio_file):
                                st.audio(saved_audio_file)
                                c_dl, c_shr, c_del = st.columns([1.4, 1.1, 1.0])
                                with c_dl:
                                    safe_item_title = "".join(c if c.isalnum() or c in (" ", "_", "-") else "_" for c in item.get("title", "story")).strip().replace(" ", "_") or "story"
                                    st.download_button(
                                        label="⬇️ Audio (.mp3)",
                                        data=read_binary_cached(saved_audio_file),
                                        file_name=f"{safe_item_title}_audio.mp3",
                                        mime="audio/mp3",
                                        key=f"dl_saved_{s_id}",
                                        use_container_width=True,
                                    )
                                with c_shr:
                                    is_share_open = st.session_state.active_share_story_id == s_id
                                    if st.button(
                                        "✖️ Close Share" if is_share_open else "📤 Share All",
                                        key=f"btn_share_{s_id}",
                                        use_container_width=True,
                                    ):
                                        st.session_state.active_share_story_id = None if is_share_open else s_id
                                        st.rerun()
                                with c_del:
                                    if st.button("🗑️ Delete", key=f"btn_single_del_{s_id}", use_container_width=True):
                                        delete_saved_story(s_id)
                                        st.session_state.selected_story_ids.discard(s_id)
                                        st.session_state.pop(f"chk_story_{s_id}", None)
                                        if st.session_state.active_share_story_id == s_id:
                                            st.session_state.active_share_story_id = None
                                        st.success(f"Deleted '{item.get('title')}'")
                                        st.rerun()
                                if st.session_state.active_share_story_id == s_id:
                                    render_web_share_panel(
                                        title=item.get("title", "Story"),
                                        genre=item.get("genre", "Science"),
                                        story_text=item.get("story", ""),
                                        image_url=item.get("image_url") or "",
                                        audio_file_path=saved_audio_file,
                                        key_prefix=f"lib_{s_id}",
                                    )
                        except Exception as ea:
                            st.caption(f"Audio playback note: {ea}")

                    with c_card_img:
                        if item.get("image_url"):
                            st.image(item.get("image_url"), caption=item.get("title"), use_container_width=True)

# ==================================================
# SCREEN 3: MOTIVE & VISION (PROJECT INSPIRATION)
# ==================================================
elif st.session_state.current_nav == "About":
    st.markdown("## 🌟 Project Motive & Vision")
    
    st.markdown("""
    ### 🌈 Why Story Weave Was Made
    Every child, student, and lifelong learner deserves to experience stories not just as flat text on a screen, but as **living, breathing worlds**. 
    
    **Story Weave** was born from a passion to unite the warmth of childhood bedtime storytelling with the magic of modern artificial intelligence. Too often, educational and creative storytelling tools are fragmented—text in one app, pictures in another, and audio nowhere to be found. 
    
    Our motive is to provide an **all-in-one multimodal sanctuary**:
    - **Empowering Young Imaginations**: Transforming simple ideas into rich, structured narratives across science, fantasy, mythology, and education.
    - **Visualizing Dreams**: Generating high-fidelity cinematic illustrations so characters and settings come to life.
    - **Voicing Every Word**: Reading stories aloud with clear, natural speech synthesis to enhance reading comprehension and accessibility.
    """)

    st.markdown("---")

    c_f1, c_f2 = st.columns(2)
    with c_f1:
        st.markdown("""
        ### 🚀 Current Features (v1.0.0)
        - 🧠 **Structured Narrative Engine**: Built with Google Gemini 2.5 Flash to write gentle, age-appropriate stories across 6 genres under 500 words.
        - 🎨 **8K Cinematic Visual Scenes**: Automatic visual moment extraction rendered via Pollinations AI.
        - 🎙️ **Voice Narration (gTTS)**: In-app real-time text-to-speech audio synthesis and MP3 export.
        - 📚 **Zero-Database Persistence**: Stories safely saved to disk in `data/saved_stories.json` (Web) and Android `SharedPreferences` (Mobile).
        - 🌓 **Day & Night Themes**: Dynamic Obsidian-Neon and Pearl-Day aesthetics with smooth animated toggling.
        """)
    with c_f2:
        st.markdown("""
        ### ✨ Newly Updated & Roadmap Features
        - 🎧 **Direct Library Audio Playback**: Listen to voice narration for every saved story in your library.
        - 📱 **Companion Mobile Monorepo**: Complete native Flutter Android app mirroring web features with zero server dependency.
        - 📤 **Multimodal One-Tap Share**: Share story text, cover artwork, and narration audio simultaneously.
        - 📦 **Direct Standalone APK Distribution**: Pre-compiled release builds for all Android ABIs (ARM64-v8a, ARMv7a, x86_64, Universal).
        - 🌐 **Offline Resilient Mode**: Seamless client-side generation when offline or during cloud cold-starts.
        """)

    st.markdown("---")
    st.markdown("### 🧑‍💻 Developer & Contact")
    st.markdown("**Kokala Sai Teja** — Full-Stack & Mobile AI Developer")

    # Fix Image 3: Vibrant Mobile-matching LinkedIn (#0077B5) and Email (#EA4335) buttons
    st.markdown("""
    <div style="display: flex; gap: 16px; margin-top: 14px; flex-wrap: wrap;">
        <a href="https://www.linkedin.com/in/sai-teja-kokala-245a12299?utm_source=share_via&utm_content=profile&utm_medium=member_android" target="_blank" class="btn-contact-linkedin">
            <svg style="width: 18px; height: 18px; fill: currentColor;" viewBox="0 0 24 24"><path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 10.9v8.37H9.2V10.9H6.46M7.83 6.3a1.64 1.64 0 1 0 0 3.28 1.64 1.64 0 0 0 0-3.28Z"/></svg>
            LinkedIn Profile
        </a>
        <a href="mailto:kokalasaiteja@gmail.com?subject=Story%20Weave%20Inquiry" class="btn-contact-email">
            <svg style="width: 18px; height: 18px; fill: currentColor;" viewBox="0 0 24 24"><path d="M20 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V6c0-1.1-.9-2-2-2zm0 4-8 5-8-5V6l8 5 8-5v2z"/></svg>
            Email Developer
        </a>
    </div>
    """, unsafe_allow_html=True)

# --------------------------------------------------
# FOOTER (ALL APKS & DEVELOPER CONTACT WITH ZERO DEAD SPACE)
# --------------------------------------------------
footer_block = st.container(key="footer_block")
with footer_block:
    st.markdown("---")
    st.markdown("#### 📦 Download Story Weave Android Mobile App")
    st.caption("Standalone offline release APKs for all Android hardware architectures (Freshly compiled Flutter release builds):")
    col_apk1, col_apk2, col_apk3, col_apk4 = st.columns(4)

    with col_apk1:
        p1 = MEDIA_DIR / "app-arm64-v8a-release.apk"
        if p1.exists():
            st.download_button(f"📱 ARM64-v8a ({get_apk_size_label(p1)})", read_binary_cached(str(p1), p1.stat().st_mtime), "StoryWeave-arm64-v8a.apk", "application/vnd.android.package-archive", use_container_width=True, key="ft_apk_v8")

    with col_apk2:
        p2 = MEDIA_DIR / "app-armeabi-v7a-release.apk"
        if p2.exists():
            st.download_button(f"📱 ARMv7a ({get_apk_size_label(p2)})", read_binary_cached(str(p2), p2.stat().st_mtime), "StoryWeave-armeabi-v7a.apk", "application/vnd.android.package-archive", use_container_width=True, key="ft_apk_v7")

    with col_apk3:
        p3 = MEDIA_DIR / "app-x86_64-release.apk"
        if p3.exists():
            st.download_button(f"💻 x86_64 ({get_apk_size_label(p3)})", read_binary_cached(str(p3), p3.stat().st_mtime), "StoryWeave-x86_64.apk", "application/vnd.android.package-archive", use_container_width=True, key="ft_apk_x86")

    with col_apk4:
        p4 = MEDIA_DIR / "app-release.apk"
        if p4.exists():
            st.download_button(f"📦 Universal Fat APK ({get_apk_size_label(p4)})", read_binary_cached(str(p4), p4.stat().st_mtime), "StoryWeave-Universal.apk", "application/vnd.android.package-archive", use_container_width=True, key="ft_apk_fat")

    st.markdown("""
    <div class="footer-container">
        <p style="margin-bottom: 4px;"><b>Story Weave</b> • Fusing Emotion, Vision & Voice for Intelligent Storytelling</p>
        <p style="margin-bottom: 0px;">Developed by <b>Kokala Sai Teja</b> &nbsp;|&nbsp; 
           <a href="https://www.linkedin.com/in/sai-teja-kokala-245a12299?utm_source=share_via&utm_content=profile&utm_medium=member_android" target="_blank">LinkedIn Profile</a> &nbsp;•&nbsp; 
           <a href="mailto:kokalasaiteja@gmail.com?subject=Story%20Weave%20Inquiry">Email: kokalasaiteja@gmail.com</a>
        </p>
    </div>
    """, unsafe_allow_html=True)
