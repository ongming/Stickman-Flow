"""
voice_sync.py (v3.0)
Per-scene Edge TTS voiceover generation with exact WordBoundary timestamps
and CapCut/TikTok-style animated ASS subtitle builder.
Works natively on Python 3.14 without pydub/audioop or heavy Whisper downloads!
"""

import asyncio
import os
from pathlib import Path
from typing import Optional

import av
import edge_tts

VOICES = {
    "en-US-GuyNeural": "🇺🇸 Guy — Nam Mỹ (Trầm, cuốn hút - Khuyên dùng)",
    "en-US-AndrewNeural": "🇺🇸 Andrew — Nam Mỹ (Tự nhiên, kể chuyện)",
    "en-GB-RyanNeural": "🇬🇧 Ryan — Nam Anh (Bí ẩn, sang trọng)",
    "en-US-AriaNeural": "🇺🇸 Aria — Nữ Mỹ (Năng động, sắc nét)",
    "en-US-JennyNeural": "🇺🇸 Jenny — Nữ Mỹ (Nhẹ nhàng, rõ chữ)",
    "en-AU-WilliamNeural": "🇦🇺 William — Nam Úc (Độc lạ)",
    "vi-VN-NamMinhNeural": "🇻🇳 Nam Minh — Nam Việt Nam",
    "vi-VN-HoaiMyNeural": "🇻🇳 Hoài My — Nữ Việt Nam",
}

SUBTITLE_FONTS = ["Arial Black", "Impact", "Segoe UI Black"]

SCENE_TAIL_PAD_S = 0.18  # Subtle natural breath between scenes


def _rate_str(speed: float) -> str:
    pct = int(round((speed - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def get_media_duration(file_path: str) -> float:
    """Measure exact duration in seconds using PyAV (no audioop dependency)."""
    with av.open(file_path) as container:
        if container.duration is not None:
            return round(container.duration / 1_000_000.0, 3)
        max_pts = 0.0
        for stream in container.streams:
            if stream.duration and stream.time_base:
                max_pts = max(max_pts, float(stream.duration * stream.time_base))
        return round(max_pts, 3) if max_pts > 0 else 3.0


async def _synth_one_scene(
    text: str,
    voice: str,
    speed: float,
    output_mp3: str,
) -> dict:
    os.makedirs(os.path.dirname(os.path.abspath(output_mp3)), exist_ok=True)
    rate = _rate_str(speed)
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")

    words = []
    with open(output_mp3, "wb") as audio_f:
        async for chunk in communicate.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                audio_f.write(chunk["data"])
            elif ctype == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                w_text = str(chunk.get("text", "")).strip()
                if w_text:
                    words.append(
                        {
                            "text": w_text,
                            "start_s": round(start_s, 3),
                            "end_s": round(start_s + max(dur_s, 0.08), 3),
                        }
                    )

    audio_dur = get_media_duration(output_mp3)
    # Fallback proportional word split if TTS service ever omits WordBoundary
    if not words and text.strip():
        tokens = text.strip().split()
        step = max(audio_dur - 0.1, 0.3) / max(len(tokens), 1)
        for i, tok in enumerate(tokens):
            words.append(
                {
                    "text": tok,
                    "start_s": round(i * step, 3),
                    "end_s": round((i + 1) * step, 3),
                }
            )

    return {
        "audio_duration_s": audio_dur,
        "scene_duration_s": round(audio_dur + SCENE_TAIL_PAD_S, 3),
        "words": words,
    }


async def _synth_batch_async(tasks_spec: list[dict], voice: str, speed: float) -> list[dict]:
    sem = asyncio.Semaphore(4)

    async def _worker(spec: dict) -> dict:
        async with sem:
            res = await _synth_one_scene(spec["text"], voice, speed, spec["output_mp3"])
            res["scene_id"] = spec["scene_id"]
            res["output_mp3"] = spec["output_mp3"]
            return res

    return await asyncio.gather(*[_worker(s) for s in tasks_spec])


def generate_scene_voices(
    scenes: list[dict],
    project_dir: Path,
    voice: str = "en-US-GuyNeural",
    speed: float = 1.0,
    only_scene_id: Optional[str] = None,
) -> list[dict]:
    """
    Generate MP3 + exact word timestamps for all scenes (or a single scene).
    Updates scene dicts in-place and returns them.
    """
    scenes_dir = project_dir / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    specs = []
    for sc in scenes:
        if only_scene_id and sc["id"] != only_scene_id:
            continue
        narration = sc.get("narration", "").strip()
        if not narration:
            continue
        out_mp3 = scenes_dir / f"{sc['id']}.mp3"
        specs.append(
            {
                "scene_id": sc["id"],
                "text": narration,
                "output_mp3": str(out_mp3),
            }
        )

    if not specs:
        return scenes

    results = asyncio.run(_synth_batch_async(specs, voice, speed))
    res_map = {r["scene_id"]: r for r in results}

    for sc in scenes:
        if sc["id"] in res_map:
            r = res_map[sc["id"]]
            sc["audio_file"] = f"scenes/{sc['id']}.mp3"
            sc["audio_duration_s"] = r["audio_duration_s"]
            sc["duration_s"] = r["scene_duration_s"]
            sc["words"] = r["words"]

    return scenes


def _ass_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _to_ass_color(value: str, fallback: str) -> str:
    """Convert preset name or #RRGGBB hex string to ASS &H00BBGGRR format."""
    color_map = {
        "white": "&H00FFFFFF",
        "yellow": "&H0000EAFF",
        "cyan": "&H00FFFF00",
        "green": "&H0055FF55",
        "orange": "&H000088FF",
        "black": "&H00000000",
    }
    raw = str(value or "").strip().lower()
    if raw in color_map:
        return color_map[raw]
    if raw.startswith("#") and len(raw) == 7:
        try:
            rr, gg, bb = raw[1:3].upper(), raw[3:5].upper(), raw[5:7].upper()
            int(rr + gg + bb, 16)
            return f"&H00{bb}{gg}{rr}"
        except ValueError:
            pass
    if raw.startswith("&h") and len(raw) == 10:
        return raw.upper()
    return fallback


def build_capcut_ass(
    scenes: list[dict],
    output_ass_path: str,
    font: str = "Arial Black",
    color: str = "white",
    outline_color: str = "#000000",
    outline_width: int = 6,
    font_size: int = 74,
    margin_v: int = 430,
    words_per_chunk: int = 3,
    uppercase: bool = True,
) -> str:
    """
    Build a high-retention CapCut/TikTok-style .ass subtitle file across all scenes
    in their current order. Defaults to crisp white Arial Black (FLOATING AWAY style)
    with bold outline, configurable placement (MarginV), and pop-bounce animation.
    """
    primary_col = _to_ass_color(color, "&H00FFFFFF")
    outline_col = _to_ass_color(outline_color, "&H00000000")
    font_name = str(font or "Arial Black").strip() or "Arial Black"
    safe_size = max(24, min(140, int(font_size)))
    safe_outline = max(0, min(14, int(outline_width)))
    safe_margin_v = max(60, min(1800, int(margin_v)))

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ShortsPop,{font_name},{safe_size},{primary_col},&H00FFFFFF,{outline_col},&H80000000,-1,0,0,0,100,100,1,0,1,{safe_outline},3,2,70,70,{safe_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    events = []
    time_cursor = 0.0
    chunk_size = max(1, min(5, int(words_per_chunk)))

    for sc in scenes:
        sc_dur = float(sc.get("duration_s") or 3.5)
        words = sc.get("words") or []

        # Group words into snappy chunks, breaking early on sentence punctuation
        chunks = []
        current = []
        for w in words:
            w_txt = str(w.get("text") or "").strip()
            if not w_txt:
                continue
            if current and current[-1]["text"].strip().lower() == w_txt.lower():
                current[-1]["end_s"] = max(float(current[-1].get("end_s", 0)), float(w.get("end_s", 0)))
                continue
            current.append(w)
            ends_sentence = any(w["text"].endswith(p) for p in (".", "?", "!", ",", ";", ":"))
            if len(current) >= chunk_size or (ends_sentence and len(current) >= 2):
                chunks.append(current)
                current = []
        if current:
            chunks.append(current)

        for ci, ch in enumerate(chunks):
            start_s = time_cursor + float(ch[0]["start_s"])
            if ci + 1 < len(chunks):
                next_start = time_cursor + float(chunks[ci + 1][0]["start_s"])
                end_s = min(time_cursor + float(ch[-1]["end_s"]) + 0.08, next_start - 0.01)
            else:
                end_s = min(time_cursor + float(ch[-1]["end_s"]) + 0.14, time_cursor + sc_dur - 0.04)

            if end_s <= start_s + 0.05:
                end_s = start_s + 0.18

            raw_txt = " ".join(x["text"] for x in ch)
            if uppercase:
                raw_txt = raw_txt.upper()
            safe_txt = raw_txt.replace("{", "(").replace("}", ")")
            # CapCut pop-bounce tag: starts at 114% scale and snaps to 100% in 95ms
            anim_tag = r"{\fscx114\fscy114\t(0,95,\fscx100\fscy100)}"
            events.append(
                f"Dialogue: 0,{_ass_timestamp(start_s)},{_ass_timestamp(end_s)},ShortsPop,,0,0,0,,{anim_tag}{safe_txt}"
            )

        time_cursor += sc_dur

    os.makedirs(os.path.dirname(os.path.abspath(output_ass_path)), exist_ok=True)
    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("\n".join(events))
        f.write("\n")

    return output_ass_path
