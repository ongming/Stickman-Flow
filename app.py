"""
app.py – Stickman "What If" Animation Tool
Main Streamlit application (multi-tab layout).
"""

import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from PIL import Image

# ── Bootstrap paths ───────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(ROOT))
OUTPUT_DIR = ROOT / "output"
CHARACTERS_DIR = ROOT / "characters"
OUTPUT_DIR.mkdir(exist_ok=True)
CHARACTERS_DIR.mkdir(exist_ok=True)

load_dotenv(ROOT / ".env")

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="🎬 Stickman What-If Tool",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
    .scene-card {
        background: #1e1e2e;
        border: 1px solid #313244;
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 12px;
    }
    .scene-number {
        font-size: 0.75rem;
        font-weight: 700;
        color: #cba6f7;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 0.72rem;
        font-weight: 600;
    }
    .badge-pending   { background:#45475a; color:#cdd6f4; }
    .badge-uploaded  { background:#1e66f5; color:#ffffff; }
    .badge-done      { background:#40a02b; color:#ffffff; }
    .stTabs [data-baseweb="tab-list"] { gap: 8px; }
    .stTabs [data-baseweb="tab"] { padding: 8px 20px; border-radius: 8px 8px 0 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ── Session state initialisation ──────────────────────────────────────────────
def _init_state():
    defaults = {
        "narration": "",
        "scenes": [],
        "script_raw": "",
        "voice_mp3_path": None,
        "audio_analysis": None,
        "characters": {},        # name → {description, image_path}
        "selected_character": None,
        "scene_clips": {},       # scene_number → clip_path
        "scene_status": {},      # scene_number → "Pending"|"Clip Uploaded"|"Done"
        "project_name": "my_project",
        "ffmpeg_path": "ffmpeg",
        "api_key": os.getenv("GEMINI_API_KEY", ""),
        "subtitle_gen_path": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init_state()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Settings")
    st.session_state.api_key = st.text_input(
        "Gemini API Key",
        value=st.session_state.api_key,
        type="password",
        help="Get your free key at https://aistudio.google.com/apikey",
    )
    st.session_state.ffmpeg_path = st.text_input(
        "FFmpeg Path",
        value=st.session_state.ffmpeg_path,
        help="Full path to ffmpeg.exe on Windows, e.g. C:/ffmpeg/bin/ffmpeg.exe",
    )
    st.divider()
    st.caption("**v1.0.0** · Stickman What-If Tool")
    st.markdown(
        """
        **Quick Tips**
        - 🎯 Generate script → voice → upload clips → assemble
        - 📋 Use "Copy Prompt" to send scenes to Google Flow
        - 🎭 Save a character profile for consistency
        - 🔊 Edge TTS is completely free — no key needed
        """,
        unsafe_allow_html=False,
    )

# ═══════════════════════════════════════════════════════════════════════════════
# TABS
# ═══════════════════════════════════════════════════════════════════════════════
tab1, tab2, tab3, tab4 = st.tabs(
    ["📝 Script Generator", "🔊 Voice Generator", "🎬 Scene Manager", "✂️ Assembler"]
)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 – Script Generator
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    st.header("📝 Script Generator")
    st.caption("Generate a viral 'What If' script using Gemini / Free AI (auto-fallback)")

    col_a, col_b = st.columns([2, 1])
    with col_a:
        topic = st.text_input(
            "What If topic",
            placeholder="e.g. What if humans never needed to sleep?",
            help="Enter your 'What If' question. The more specific, the better!",
        )
    with col_b:
        language = st.selectbox("Language", ["English", "Vietnamese"])

    col_c, col_d = st.columns(2)
    with col_c:
        duration = st.selectbox(
            "Target Duration (seconds)",
            [30, 45, 60],
            help="Shorter videos perform better on YouTube Shorts.",
        )
    with col_d:
        num_scenes = st.number_input(
            "Number of Scenes",
            min_value=4,
            max_value=8,
            value=5,
            step=1,
            help="4–8 scenes recommended for Shorts.",
        )

    generate_btn = st.button("🚀 Generate Script", type="primary", use_container_width=True)

    if generate_btn:
        if not topic.strip():
            st.error("⚠️ Please enter a 'What If' topic first.")
        else:
            with st.spinner("✍️ AI is writing your script (auto-selecting fastest free model)…"):
                try:
                    from modules.script_gen import generate_script
                    result = generate_script(
                        topic=topic.strip(),
                        duration=duration,
                        num_scenes=num_scenes,
                        language=language,
                        api_key=st.session_state.api_key,
                    )
                    st.session_state.narration = result["narration"]
                    st.session_state.scenes = result["scenes"]
                    st.session_state.script_raw = result["raw"]
                    # Initialise scene statuses
                    for scene in result["scenes"]:
                        n = scene["scene_number"]
                        if n not in st.session_state.scene_status:
                            st.session_state.scene_status[n] = "Pending"
                    model_info = result.get("model_used", "AI")
                    elapsed_info = result.get("elapsed_s", "?")
                    st.success(f"✅ Script generated in {elapsed_info}s using `{model_info}`!")
                except Exception as e:
                    st.error(f"❌ Script generation failed: {e}")

    # ── Display results ────────────────────────────────────────────────────────
    if st.session_state.narration:
        with st.expander("🗣️ NARRATION TEXT", expanded=True):
            st.text_area(
                "Narration (copy to Voice Generator)",
                value=st.session_state.narration,
                height=180,
                key="narration_display",
            )
            if st.button("📋 Copy Narration to Clipboard"):
                st.code(st.session_state.narration)
                st.caption("👆 Select all and copy from the box above.")

    if st.session_state.scenes:
        with st.expander(f"🎬 SCENE LIST ({len(st.session_state.scenes)} scenes)", expanded=True):
            for scene in st.session_state.scenes:
                n = scene["scene_number"]
                st.markdown(
                    f"""
                    <div class="scene-card">
                      <span class="scene-number">Scene {n}</span>
                      <p style="font-size:1rem; font-weight:600; margin:4px 0 8px 0;">{scene['description']}</p>
                      <table style="width:100%; font-size:0.85rem; border-collapse:collapse;">
                        <tr><td style="color:#a6adc8; width:100px;">🏃 Action</td><td>{scene['action']}</td></tr>
                        <tr><td style="color:#a6adc8;">🏞️ Background</td><td>{scene['background']}</td></tr>
                        <tr><td style="color:#a6adc8;">🎥 Camera</td><td>{scene['camera']}</td></tr>
                        <tr><td style="color:#a6adc8;">✨ Effects</td><td>{scene['effects']}</td></tr>
                      </table>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                # Prompt box with "copy" affordance
                prompt_key = f"prompt_{n}"
                # Append character description if one is selected
                full_prompt = scene["full_prompt"]
                if st.session_state.selected_character:
                    char = st.session_state.characters.get(st.session_state.selected_character, {})
                    if char.get("description"):
                        full_prompt += (
                            f"\n\nCharacter description: {char['description']}. "
                            "Use reference image for consistency. "
                            "Maintain exact same character appearance across all scenes. "
                            "No lip sync required."
                        )
                st.text_area(
                    f"📋 Full Prompt — Scene {n}",
                    value=full_prompt,
                    height=120,
                    key=prompt_key,
                )


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 – Voice Generator
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    st.header("🔊 Voice Generator")
    st.caption("Convert narration to speech using Microsoft Edge TTS (free, no API key needed)")

    narration_input = st.text_area(
        "Narration Text",
        value=st.session_state.narration,
        height=200,
        placeholder="Paste your narration here, or generate one in Tab 1.",
        key="voice_narration_input",
    )

    from modules.voice_gen import get_voice_options
    voice_options = get_voice_options()
    voice_labels = list(voice_options.keys())

    col_v1, col_v2 = st.columns([2, 1])
    with col_v1:
        selected_voice_label = st.selectbox("Voice", voice_labels, index=0)
        selected_voice_id = voice_options[selected_voice_label]
    with col_v2:
        speed = st.slider(
            "Speed",
            min_value=0.8,
            max_value=1.2,
            value=1.0,
            step=0.05,
            format="%.2fx",
        )

    voice_btn = st.button("🎤 Generate Voiceover", type="primary", use_container_width=True)

    if voice_btn:
        if not narration_input.strip():
            st.error("⚠️ Narration text is empty. Write or paste text above.")
        else:
            # Save to output dir
            project_safe = st.session_state.project_name or "project"
            proj_dir = OUTPUT_DIR / project_safe
            proj_dir.mkdir(parents=True, exist_ok=True)
            mp3_out = str(proj_dir / "narration.mp3")

            with st.spinner("🎙️ Generating voiceover…"):
                try:
                    from modules.voice_gen import generate_voice
                    generate_voice(
                        text=narration_input.strip(),
                        voice=selected_voice_id,
                        speed=speed,
                        output_path=mp3_out,
                    )
                    st.session_state.voice_mp3_path = mp3_out
                    st.session_state.narration = narration_input.strip()
                    st.success(f"✅ Voiceover saved to `{mp3_out}`")
                except Exception as e:
                    st.error(f"❌ Voice generation failed: {e}")

            # Auto-analyse
            if st.session_state.voice_mp3_path and Path(st.session_state.voice_mp3_path).exists():
                n_scenes = len(st.session_state.scenes) if st.session_state.scenes else 5
                with st.spinner("🔍 Analysing audio…"):
                    try:
                        from modules.audio_analyzer import analyze_audio
                        analysis = analyze_audio(
                            st.session_state.voice_mp3_path,
                            num_scenes=n_scenes,
                        )
                        st.session_state.audio_analysis = analysis
                    except Exception as e:
                        st.warning(f"⚠️ Audio analysis failed: {e}")

    # ── Preview & download ────────────────────────────────────────────────────
    if st.session_state.voice_mp3_path and Path(st.session_state.voice_mp3_path).exists():
        st.subheader("🎧 Preview")
        st.audio(st.session_state.voice_mp3_path, format="audio/mp3")
        with open(st.session_state.voice_mp3_path, "rb") as f:
            st.download_button(
                "⬇️ Download MP3",
                data=f,
                file_name="narration.mp3",
                mime="audio/mpeg",
            )

    # ── Audio analysis ────────────────────────────────────────────────────────
    if st.session_state.audio_analysis:
        analysis = st.session_state.audio_analysis
        st.subheader("📊 Audio Analysis")
        col_m1, col_m2, col_m3 = st.columns(3)
        col_m1.metric("Total Duration", f"{analysis['total_seconds']}s")
        col_m2.metric("Sample Rate", f"{analysis['sample_rate']} Hz")
        col_m3.metric("Silence Gaps", len(analysis["silence_segments"]))

        st.markdown("**Suggested Scene Timing**")
        timing_data = [
            {
                "Scene": t["scene"],
                "Start": f"{t['start_s']}s",
                "End": f"{t['end_s']}s",
                "Duration": f"{t['duration_s']}s",
            }
            for t in analysis["scene_timings"]
        ]
        st.table(timing_data)

        if analysis["silence_segments"]:
            with st.expander(f"🔇 Detected Silence Gaps ({len(analysis['silence_segments'])})"):
                for seg in analysis["silence_segments"]:
                    st.text(
                        f"  {seg['start_ms']}ms → {seg['end_ms']}ms  "
                        f"({seg['duration_ms']}ms)"
                    )

    # ── Subtitle generation ───────────────────────────────────────────────────
    if st.session_state.voice_mp3_path and Path(st.session_state.voice_mp3_path).exists():
        st.divider()
        st.subheader("📝 Subtitle Generation (optional)")
        sub_col1, sub_col2 = st.columns(2)
        with sub_col1:
            whisper_model = st.selectbox(
                "Whisper Model Size",
                ["tiny", "base", "small", "medium"],
                index=1,
                help="Larger = more accurate but slower. 'base' is a good default.",
            )
        with sub_col2:
            sub_lang = st.selectbox("Audio Language", ["en", "vi", "auto"], index=0)

        if st.button("🗒️ Generate Subtitles (SRT)"):
            proj_dir = OUTPUT_DIR / (st.session_state.project_name or "project")
            proj_dir.mkdir(parents=True, exist_ok=True)
            srt_out = str(proj_dir / "subtitles.srt")
            with st.spinner("🔄 Transcribing with Whisper (may take a moment)…"):
                try:
                    from modules.subtitle_gen import generate_subtitles
                    srt_path = generate_subtitles(
                        audio_path=st.session_state.voice_mp3_path,
                        output_srt_path=srt_out,
                        language=sub_lang,
                        model_size=whisper_model,
                    )
                    st.session_state.subtitle_gen_path = srt_path
                    st.success(f"✅ SRT saved: `{srt_path}`")
                    with open(srt_path, "r", encoding="utf-8") as f:
                        st.code(f.read(), language="text")
                except Exception as e:
                    st.error(f"❌ Subtitle generation failed: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 – Scene Manager
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    st.header("🎬 Scene Manager")
    st.caption("Manage character profiles and upload video clips for each scene")

    # ── Character profile section ─────────────────────────────────────────────
    with st.expander("🎭 Character Profiles", expanded=False):
        c_col1, c_col2 = st.columns([1, 1])
        with c_col1:
            char_name = st.text_input("Character Name", placeholder="e.g. StickBot Hero")
            char_desc = st.text_area(
                "Character Description",
                placeholder=(
                    "e.g. A minimalist 3D white stickman with a red scarf, "
                    "big round eyes, and thin limbs. Simple and clean design."
                ),
                height=100,
            )
            char_image = st.file_uploader(
                "Reference Image (optional)", type=["png", "jpg", "jpeg", "webp"]
            )
            if st.button("💾 Save Character"):
                if char_name.strip():
                    img_path = None
                    if char_image:
                        img_path = str(CHARACTERS_DIR / f"{char_name.replace(' ', '_')}.png")
                        with open(img_path, "wb") as f:
                            f.write(char_image.getvalue())
                    st.session_state.characters[char_name.strip()] = {
                        "description": char_desc.strip(),
                        "image_path": img_path,
                    }
                    st.success(f"✅ Character '{char_name}' saved!")
                else:
                    st.error("Please enter a character name.")

        with c_col2:
            st.markdown("**Saved Characters**")
            if st.session_state.characters:
                char_choices = ["(none)"] + list(st.session_state.characters.keys())
                selected = st.selectbox("Active Character (applied to all prompts)", char_choices)
                st.session_state.selected_character = selected if selected != "(none)" else None

                if st.session_state.selected_character:
                    char_data = st.session_state.characters[st.session_state.selected_character]
                    st.markdown(f"**{st.session_state.selected_character}**")
                    st.caption(char_data.get("description", "No description"))
                    if char_data.get("image_path") and Path(char_data["image_path"]).exists():
                        st.image(char_data["image_path"], width=160)
            else:
                st.info("No characters saved yet.")

    st.divider()

    # ── Scene cards ───────────────────────────────────────────────────────────
    scenes = st.session_state.scenes
    if not scenes:
        st.info("💡 Generate a script in Tab 1 first, or add scenes manually below.")

        # Manual scene input
        with st.expander("➕ Add Scene Manually"):
            manual_num = st.number_input("Scene Number", min_value=1, value=1)
            manual_desc = st.text_input("Description")
            manual_action = st.text_input("Action")
            manual_prompt = st.text_area("Full Prompt", height=80)
            if st.button("Add Scene"):
                new_scene = {
                    "scene_number": manual_num,
                    "description": manual_desc,
                    "action": manual_action,
                    "background": "",
                    "camera": "",
                    "effects": "",
                    "full_prompt": manual_prompt,
                }
                st.session_state.scenes.append(new_scene)
                st.session_state.scene_status[manual_num] = "Pending"
                st.rerun()
    else:
        # Progress bar
        total = len(scenes)
        uploaded = sum(
            1 for n in st.session_state.scene_clips
            if st.session_state.scene_clips[n] is not None
        )
        st.progress(uploaded / total if total else 0,
                    text=f"{uploaded}/{total} clips uploaded")

        for scene in scenes:
            n = scene["scene_number"]
            status = st.session_state.scene_status.get(n, "Pending")
            badge_cls = {
                "Pending": "badge-pending",
                "Clip Uploaded": "badge-uploaded",
                "Done": "badge-done",
            }.get(status, "badge-pending")

            with st.container():
                st.markdown(
                    f"""
                    <div class="scene-card">
                      <div style="display:flex; justify-content:space-between; align-items:center;">
                        <span class="scene-number">Scene {n}</span>
                        <span class="badge {badge_cls}">{status}</span>
                      </div>
                      <p style="font-weight:600; margin:6px 0 4px 0;">{scene['description']}</p>
                      <p style="color:#a6adc8; font-size:0.85rem; margin:0;">🏃 {scene['action']}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                sc_col1, sc_col2 = st.columns([2, 1])
                with sc_col1:
                    # Full prompt with character append
                    full_prompt = scene["full_prompt"]
                    if st.session_state.selected_character:
                        char = st.session_state.characters.get(
                            st.session_state.selected_character, {}
                        )
                        if char.get("description"):
                            full_prompt += (
                                f"\n\nCharacter description: {char['description']}. "
                                "Use reference image for consistency. "
                                "Maintain exact same character appearance across all scenes. "
                                "No lip sync required."
                            )
                    st.text_area(
                        "📋 Google Flow Prompt",
                        value=full_prompt,
                        height=90,
                        key=f"sm_prompt_{n}",
                    )

                with sc_col2:
                    clip_file = st.file_uploader(
                        f"Upload Clip (MP4)",
                        type=["mp4", "mov", "webm"],
                        key=f"clip_upload_{n}",
                    )
                    if clip_file:
                        proj_dir = OUTPUT_DIR / (st.session_state.project_name or "project")
                        proj_dir.mkdir(parents=True, exist_ok=True)
                        clip_dest = str(proj_dir / f"scene_{n:03d}.mp4")
                        with open(clip_dest, "wb") as f:
                            f.write(clip_file.getvalue())
                        st.session_state.scene_clips[n] = clip_dest
                        st.session_state.scene_status[n] = "Clip Uploaded"
                        st.success(f"✅ Clip {n} saved")

                st.divider()


# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 – Assembler
# ─────────────────────────────────────────────────────────────────────────────
with tab4:
    st.header("✂️ Assembler")
    st.caption("Assemble all clips, narration, and subtitles into the final MP4")

    project_name_input = st.text_input(
        "Project Name",
        value=st.session_state.project_name,
        help="Used to name the output folder and final video file.",
    )
    if project_name_input:
        st.session_state.project_name = project_name_input.strip().replace(" ", "_")

    # ── Summary ───────────────────────────────────────────────────────────────
    st.subheader("📋 Project Summary")
    s_col1, s_col2, s_col3 = st.columns(3)

    narration_ok = (
        st.session_state.voice_mp3_path
        and Path(st.session_state.voice_mp3_path).exists()
    )
    clips_ready = {
        n: p
        for n, p in st.session_state.scene_clips.items()
        if p and Path(p).exists()
    }
    total_scenes = len(st.session_state.scenes)

    s_col1.metric(
        "Narration MP3",
        "✅ Ready" if narration_ok else "❌ Missing",
    )
    s_col2.metric("Clips Uploaded", f"{len(clips_ready)} / {total_scenes}")
    duration_str = (
        f"{st.session_state.audio_analysis['total_seconds']}s"
        if st.session_state.audio_analysis
        else "Unknown"
    )
    s_col3.metric("Audio Duration", duration_str)

    st.divider()

    # ── Options ───────────────────────────────────────────────────────────────
    st.subheader("🎛️ Assembler Options")
    opt_col1, opt_col2 = st.columns(2)

    with opt_col1:
        bgm_file = st.file_uploader(
            "Background Music (optional MP3/WAV)",
            type=["mp3", "wav", "m4a"],
            help="Will be mixed at ~15% volume under the narration.",
        )
        sub_font = st.selectbox("Subtitle Font", ["Arial", "Impact", "Roboto", "Noto Sans"])
        sub_color = st.selectbox(
            "Subtitle Color", ["white", "yellow", "cyan", "orange"]
        )

    with opt_col2:
        sub_size = st.slider("Subtitle Font Size", min_value=14, max_value=48, value=28)
        use_subtitles = st.checkbox(
            "Burn Subtitles",
            value=bool(st.session_state.subtitle_gen_path),
            help="Requires subtitle file generated in Tab 2.",
        )
        if use_subtitles and not st.session_state.subtitle_gen_path:
            st.warning("⚠️ No SRT file found. Generate subtitles in Tab 2 first.")

    st.divider()

    # ── Assemble button ───────────────────────────────────────────────────────
    assemble_btn = st.button(
        "🎬 Assemble Video",
        type="primary",
        use_container_width=True,
        disabled=not (narration_ok and clips_ready),
    )

    if not narration_ok:
        st.info("👆 Generate voiceover in Tab 2 before assembling.")
    elif not clips_ready:
        st.info("👆 Upload at least one scene clip in Tab 3 before assembling.")

    if assemble_btn and narration_ok and clips_ready:
        proj_dir = OUTPUT_DIR / st.session_state.project_name
        proj_dir.mkdir(parents=True, exist_ok=True)

        # Build BGM temp path if file uploaded
        bgm_path = None
        if bgm_file:
            bgm_path = str(proj_dir / "bgm.mp3")
            with open(bgm_path, "wb") as f:
                f.write(bgm_file.getvalue())

        # Build clip list in scene order
        analysis = st.session_state.audio_analysis
        scene_timings = {
            t["scene"]: t for t in (analysis["scene_timings"] if analysis else [])
        }
        clips_list = []
        for scene in sorted(st.session_state.scenes, key=lambda s: s["scene_number"]):
            n = scene["scene_number"]
            if n in clips_ready:
                timing = scene_timings.get(n)
                target_dur = timing["duration_s"] if timing else 5.0
                clips_list.append({"path": clips_ready[n], "target_duration": target_dur})

        final_mp4 = str(proj_dir / f"{st.session_state.project_name}_final.mp4")
        srt_to_use = st.session_state.subtitle_gen_path if use_subtitles else None

        progress_bar = st.progress(0, text="Starting assembly…")
        status_text = st.empty()

        def _update_progress(pct: int, msg: str):
            progress_bar.progress(pct / 100, text=msg)
            status_text.caption(msg)

        try:
            from modules.assembler import assemble_video
            assemble_video(
                clips=clips_list,
                narration_path=st.session_state.voice_mp3_path,
                output_path=final_mp4,
                srt_path=srt_to_use,
                bgm_path=bgm_path,
                subtitle_font=sub_font,
                subtitle_size=sub_size,
                subtitle_color=sub_color,
                ffmpeg_path=st.session_state.ffmpeg_path,
                progress_callback=_update_progress,
            )
            progress_bar.progress(1.0, text="✅ Assembly complete!")
            st.success(f"🎉 Video assembled: `{final_mp4}`")

            # Preview
            if Path(final_mp4).exists():
                st.video(final_mp4)
                with open(final_mp4, "rb") as f:
                    st.download_button(
                        "⬇️ Download Final MP4",
                        data=f,
                        file_name=f"{st.session_state.project_name}_final.mp4",
                        mime="video/mp4",
                    )
                # Mark all uploaded scenes as Done
                for n in clips_ready:
                    st.session_state.scene_status[n] = "Done"
        except FileNotFoundError as e:
            st.error(f"❌ FFmpeg Error: {e}")
        except Exception as e:
            st.error(f"❌ Assembly failed: {e}")
            st.exception(e)
