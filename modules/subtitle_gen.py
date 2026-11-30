"""
subtitle_gen.py
faster-whisper → SRT subtitle file generator.
"""

import os
from pathlib import Path
from typing import Optional


def _format_srt_time(seconds: float) -> str:
    """Convert seconds to SRT timestamp format: HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def generate_subtitles(
    audio_path: str,
    output_srt_path: str,
    language: str = "en",
    model_size: str = "base",
    device: str = "cpu",
    compute_type: str = "int8",
) -> str:
    """
    Transcribe audio with faster-whisper and write an SRT file.

    Args:
        audio_path:      Path to the MP3/WAV audio file.
        output_srt_path: Destination path for the .srt file.
        language:        Language code (e.g. 'en', 'vi').
        model_size:      Whisper model size: tiny, base, small, medium, large-v2.
        device:          'cpu' or 'cuda'.
        compute_type:    Quantisation type: 'int8', 'float16', 'float32'.

    Returns:
        Absolute path of the saved SRT file.
    """
    from faster_whisper import WhisperModel  # deferred import (heavy)

    os.makedirs(os.path.dirname(os.path.abspath(output_srt_path)), exist_ok=True)

    model = WhisperModel(model_size, device=device, compute_type=compute_type)

    segments, info = model.transcribe(
        audio_path,
        language=language if language != "auto" else None,
        beam_size=5,
        word_timestamps=False,
    )

    srt_lines = []
    idx = 1
    for segment in segments:
        start = _format_srt_time(segment.start)
        end = _format_srt_time(segment.end)
        text = segment.text.strip()
        if text:
            srt_lines.append(f"{idx}\n{start} --> {end}\n{text}\n")
            idx += 1

    srt_content = "\n".join(srt_lines)
    output_srt_path = str(Path(output_srt_path).resolve())
    with open(output_srt_path, "w", encoding="utf-8") as f:
        f.write(srt_content)

    return output_srt_path


def srt_to_ass(srt_path: str, font: str = "Arial", font_size: int = 24, color: str = "white") -> str:
    """
    Convert SRT to ASS format with custom styling for FFmpeg subtitle burning.
    Returns the path of the new .ass file.
    """
    # Colour map for ASS format (BGR hex with &H00RRGGBB alpha prefix)
    color_map = {
        "white": "&H00FFFFFF",
        "yellow": "&H0000FFFF",
        "cyan": "&H00FFFF00",
        "orange": "&H000080FF",
    }
    ass_color = color_map.get(color.lower(), "&H00FFFFFF")

    ass_path = srt_path.replace(".srt", ".ass")
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{font_size},{ass_color},&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,2,1,2,30,30,80,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def srt_time_to_ass(ts: str) -> str:
        # SRT: 00:00:01,000 → ASS: 0:00:01.00
        ts = ts.replace(",", ".")
        h, m, rest = ts.split(":")
        s, ms = rest.split(".")
        return f"{int(h)}:{m}:{s}.{ms[:2]}"

    srt_content = Path(srt_path).read_text(encoding="utf-8")
    blocks = [b.strip() for b in srt_content.split("\n\n") if b.strip()]

    events = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 3:
            continue
        # lines[0] = index, lines[1] = time range, lines[2+] = text
        time_line = lines[1]
        text = " ".join(lines[2:])
        try:
            start_raw, end_raw = time_line.split(" --> ")
            start = srt_time_to_ass(start_raw.strip())
            end = srt_time_to_ass(end_raw.strip())
            events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
        except Exception:
            continue

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("\n".join(events))

    return ass_path
