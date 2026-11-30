"""
voice_gen.py
Edge TTS → MP3 voiceover generator.
"""

import asyncio
import os
from pathlib import Path
from typing import Optional

import edge_tts

# ── Available voices ──────────────────────────────────────────────────────────
VOICES = {
    "🇺🇸 Guy (Male, US)": "en-US-GuyNeural",
    "🇺🇸 Jenny (Female, US)": "en-US-JennyNeural",
    "🇺🇸 Andrew (Male, US)": "en-US-AndrewNeural",
    "🇺🇸 Aria (Female, US)": "en-US-AriaNeural",
    "🇬🇧 Ryan (Male, UK)": "en-GB-RyanNeural",
    "🇬🇧 Sonia (Female, UK)": "en-GB-SoniaNeural",
    "🇦🇺 William (Male, AU)": "en-AU-WilliamNeural",
    "🇻🇳 Nam Minh (Male, VN)": "vi-VN-NamMinhNeural",
    "🇻🇳 Hoài My (Female, VN)": "vi-VN-HoaiMyNeural",
}


def get_voice_options() -> dict:
    """Return label→voice_id mapping."""
    return VOICES


def _build_rate_string(speed: float) -> str:
    """Convert speed multiplier to Edge TTS rate string."""
    pct = int(round((speed - 1.0) * 100))
    if pct >= 0:
        return f"+{pct}%"
    return f"{pct}%"


async def _generate_async(text: str, voice: str, speed: float, output_path: str) -> None:
    rate = _build_rate_string(speed)
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(output_path)


def generate_voice(
    text: str,
    voice: str,
    speed: float,
    output_path: str,
) -> str:
    """
    Synchronous wrapper around the async Edge TTS call.

    Args:
        text:        Narration text to convert to speech.
        voice:       Edge TTS voice ID (e.g. 'en-US-GuyNeural').
        speed:       Playback speed multiplier (0.8 – 1.2).
        output_path: Destination file path for the MP3.

    Returns:
        Absolute path of the saved MP3 file.
    """
    output_path = str(Path(output_path).resolve())
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Run the async function in a fresh event loop (safe inside Streamlit threads)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("closed")
        loop.run_until_complete(_generate_async(text, voice, speed, output_path))
    except RuntimeError:
        asyncio.run(_generate_async(text, voice, speed, output_path))

    return output_path


async def list_voices_async() -> list[dict]:
    """Fetch full voice list from Edge TTS service."""
    return await edge_tts.list_voices()


def list_all_voices() -> list[dict]:
    """Return full Edge TTS voice catalog (network call)."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError
        return loop.run_until_complete(list_voices_async())
    except RuntimeError:
        return asyncio.run(list_voices_async())
