"""
audio_analyzer.py
Analyze MP3: duration, silence gaps, scene timing suggestions.
Uses pydub for audio processing.
"""

from pathlib import Path
from typing import Optional

from pydub import AudioSegment
from pydub.silence import detect_silence


def analyze_audio(
    mp3_path: str,
    num_scenes: int,
    silence_thresh_db: int = -40,
    min_silence_ms: int = 300,
) -> dict:
    """
    Analyze an MP3 file and return timing information.

    Args:
        mp3_path:          Path to the MP3 file.
        num_scenes:        Number of animation scenes to split across.
        silence_thresh_db: dBFS threshold below which audio counts as silence.
        min_silence_ms:    Minimum duration (ms) of a silence segment to report.

    Returns:
        {
            "total_ms": int,
            "total_seconds": float,
            "scene_timings": [
                {"scene": int, "start_ms": int, "end_ms": int,
                 "start_s": float, "end_s": float, "duration_s": float}
            ],
            "silence_segments": [
                {"start_ms": int, "end_ms": int, "duration_ms": int}
            ],
            "sample_rate": int,
            "channels": int,
        }
    """
    audio = AudioSegment.from_file(mp3_path)
    total_ms = len(audio)
    total_seconds = total_ms / 1000.0

    # ── Scene timing (equal splits) ───────────────────────────────────────────
    scene_duration_ms = total_ms / max(num_scenes, 1)
    scene_timings = []
    for i in range(num_scenes):
        start_ms = int(i * scene_duration_ms)
        end_ms = int((i + 1) * scene_duration_ms)
        end_ms = min(end_ms, total_ms)  # clamp last scene
        scene_timings.append(
            {
                "scene": i + 1,
                "start_ms": start_ms,
                "end_ms": end_ms,
                "start_s": round(start_ms / 1000, 2),
                "end_s": round(end_ms / 1000, 2),
                "duration_s": round((end_ms - start_ms) / 1000, 2),
            }
        )

    # ── Silence detection ─────────────────────────────────────────────────────
    silence_ranges = detect_silence(
        audio,
        min_silence_len=min_silence_ms,
        silence_thresh=silence_thresh_db,
    )
    silence_segments = [
        {
            "start_ms": s,
            "end_ms": e,
            "duration_ms": e - s,
        }
        for s, e in silence_ranges
    ]

    return {
        "total_ms": total_ms,
        "total_seconds": round(total_seconds, 2),
        "scene_timings": scene_timings,
        "silence_segments": silence_segments,
        "sample_rate": audio.frame_rate,
        "channels": audio.channels,
    }


def format_duration(seconds: float) -> str:
    """Format seconds as mm:ss.d string."""
    mins = int(seconds // 60)
    secs = seconds % 60
    return f"{mins}:{secs:04.1f}"
