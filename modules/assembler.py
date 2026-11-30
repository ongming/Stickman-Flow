"""
assembler.py
FFmpeg-based video assembler:
  clip trimming/padding → concatenation → narration audio → subtitles → BGM → MP4 output
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

import ffmpeg


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_ffmpeg_bin(ffmpeg_path: str = "ffmpeg") -> str:
    """Return the ffmpeg binary path, raising if not found."""
    resolved = shutil.which(ffmpeg_path) or ffmpeg_path
    if not Path(resolved).exists() and not shutil.which(resolved):
        raise FileNotFoundError(
            f"FFmpeg not found at '{ffmpeg_path}'. "
            "Please install FFmpeg and set its path in Sidebar → Settings."
        )
    return resolved


def get_video_duration(clip_path: str, ffmpeg_path: str = "ffmpeg") -> float:
    """Return the duration of a video file in seconds using ffprobe."""
    ffprobe = ffmpeg_path.replace("ffmpeg", "ffprobe")
    if not shutil.which(ffprobe):
        ffprobe = "ffprobe"
    result = subprocess.run(
        [
            ffprobe, "-v", "quiet",
            "-print_format", "json",
            "-show_streams", clip_path,
        ],
        capture_output=True, text=True
    )
    info = json.loads(result.stdout)
    for stream in info.get("streams", []):
        if stream.get("codec_type") == "video":
            return float(stream.get("duration", 0))
    return 0.0


def _trim_or_loop_clip(
    input_path: str,
    target_duration: float,
    output_path: str,
    ffmpeg_bin: str,
) -> None:
    """
    Trim clip to target_duration if it's longer, or loop it if shorter.
    Output is a silent video (audio stripped) ready for concatenation.
    """
    src_duration = get_video_duration(input_path, ffmpeg_bin)

    if src_duration <= 0:
        raise ValueError(f"Could not read duration of clip: {input_path}")

    if src_duration >= target_duration:
        # Trim
        (
            ffmpeg
            .input(input_path, ss=0, t=target_duration)
            .output(output_path, vcodec="libx264", an=None, r=30,
                    vf="scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:-1:-1",
                    preset="fast", crf=23)
            .overwrite_output()
            .run(cmd=ffmpeg_bin, quiet=True)
        )
    else:
        # Loop the clip until it covers target_duration, then trim
        loops = int(target_duration / src_duration) + 2
        (
            ffmpeg
            .input(input_path, stream_loop=loops)
            .output(output_path, t=target_duration, vcodec="libx264", an=None, r=30,
                    vf="scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:-1:-1",
                    preset="fast", crf=23)
            .overwrite_output()
            .run(cmd=ffmpeg_bin, quiet=True)
        )


def assemble_video(
    clips: list[dict],           # [{"path": str, "target_duration": float}, ...]
    narration_path: str,
    output_path: str,
    srt_path: Optional[str] = None,
    bgm_path: Optional[str] = None,
    subtitle_font: str = "Arial",
    subtitle_size: int = 24,
    subtitle_color: str = "white",
    ffmpeg_path: str = "ffmpeg",
    progress_callback: Optional[Callable[[int, str], None]] = None,
) -> str:
    """
    Full assembly pipeline:
      1. Trim/loop each clip to match its target_duration.
      2. Concatenate all clips.
      3. Replace audio with narration MP3.
      4. Burn subtitles (if SRT provided).
      5. Mix in BGM at -20 dB (if provided).
      6. Output 1080×1920 MP4, H.264/AAC.

    Args:
        clips:            List of dicts with 'path' and 'target_duration' keys.
        narration_path:   Path to narration MP3.
        output_path:      Destination MP4 path.
        srt_path:         Optional SRT subtitle file.
        bgm_path:         Optional background music file.
        subtitle_font:    Font name for burned subtitles.
        subtitle_size:    Font size for burned subtitles.
        subtitle_color:   Color name: white, yellow, cyan, orange.
        ffmpeg_path:      Path to ffmpeg binary.
        progress_callback: Optional fn(step_pct: int, message: str) for progress updates.

    Returns:
        Absolute path of the assembled MP4 file.
    """
    ffmpeg_bin = _get_ffmpeg_bin(ffmpeg_path)
    output_path = str(Path(output_path).resolve())
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    def _progress(pct: int, msg: str):
        if progress_callback:
            progress_callback(pct, msg)

    with tempfile.TemporaryDirectory(prefix="stickman_asm_") as tmpdir:
        # ── Step 1: Trim / loop each clip ──────────────────────────────────────
        _progress(5, "Preparing clips…")
        trimmed_paths = []
        for i, clip in enumerate(clips):
            trimmed = os.path.join(tmpdir, f"clip_{i:03d}.mp4")
            _trim_or_loop_clip(
                clip["path"],
                clip["target_duration"],
                trimmed,
                ffmpeg_bin,
            )
            trimmed_paths.append(trimmed)
            _progress(5 + int(30 * (i + 1) / len(clips)), f"Processed clip {i+1}/{len(clips)}")

        # ── Step 2: Concatenate all clips ──────────────────────────────────────
        _progress(38, "Concatenating clips…")
        concat_list = os.path.join(tmpdir, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            for p in trimmed_paths:
                f.write(f"file '{p}'\n")

        concat_output = os.path.join(tmpdir, "concat.mp4")
        subprocess.run(
            [
                ffmpeg_bin, "-y", "-f", "concat", "-safe", "0",
                "-i", concat_list,
                "-c", "copy",
                concat_output,
            ],
            check=True, capture_output=True,
        )

        # ── Step 3: Attach narration audio ──────────────────────────────────────
        _progress(50, "Adding narration audio…")
        with_audio = os.path.join(tmpdir, "with_audio.mp4")

        video_in = ffmpeg.input(concat_output)
        audio_in = ffmpeg.input(narration_path)

        if bgm_path:
            # Mix narration + BGM
            bgm_in = ffmpeg.input(bgm_path, stream_loop=-1)
            mixed_audio = ffmpeg.filter(
                [audio_in.audio, bgm_in.audio],
                "amix",
                inputs=2,
                duration="first",
                weights="1 0.15",  # narration at 100%, BGM at 15% ≈ -20dB
            )
            (
                ffmpeg
                .output(video_in.video, mixed_audio, with_audio,
                        vcodec="copy", acodec="aac", audio_bitrate="192k",
                        shortest=None)
                .overwrite_output()
                .run(cmd=ffmpeg_bin, quiet=True)
            )
        else:
            (
                ffmpeg
                .output(video_in.video, audio_in.audio, with_audio,
                        vcodec="copy", acodec="aac", audio_bitrate="192k",
                        shortest=None)
                .overwrite_output()
                .run(cmd=ffmpeg_bin, quiet=True)
            )

        # ── Step 4: Burn subtitles ─────────────────────────────────────────────
        _progress(70, "Burning subtitles…")

        if srt_path and Path(srt_path).exists():
            # Convert SRT → ASS for richer styling, then burn
            from modules.subtitle_gen import srt_to_ass
            ass_path = srt_to_ass(srt_path, font=subtitle_font,
                                  font_size=subtitle_size, color=subtitle_color)
            # Escape Windows path backslashes for ffmpeg filter
            ass_escaped = ass_path.replace("\\", "/").replace(":", "\\:")
            final_input = ffmpeg.input(with_audio)
            (
                ffmpeg
                .output(
                    final_input,
                    output_path,
                    vf=f"ass='{ass_escaped}'",
                    vcodec="libx264", acodec="copy",
                    preset="fast", crf=23,
                )
                .overwrite_output()
                .run(cmd=ffmpeg_bin, quiet=True)
            )
        else:
            # No subtitles – just copy to final destination
            shutil.copy2(with_audio, output_path)

        _progress(100, "Done!")

    return output_path
