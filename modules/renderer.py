"""
renderer.py (v4.0 — Unified 3-Stage Compositor + Parallel Segment Render + NumPy Audio Bed)
Multi-Track 9:16 Shorts Renderer (Bundled FFmpeg + 30fps Stickman Skeletal Compositor).
Supports:
  - Track V1+V2 (Unified 3-Stage Compositor):
      1) render_bg_layer (vector_2d / ai_flat_2d / uploaded_image + world_physics)
      2) draw_stickman_on_image (character customization: hoodie_color, eye_style, accessory, scale)
      3) _apply_shot_camera (closeup / medium / wide / tracking / dutch_zoom)
      OR uploaded_video (.mp4/.mov/.webm/.mkv) pass-through clip
  - Track T1: CapCut Pop-Bounce ASS Subtitles (configurable font, color, outline, margin_v, chunking)
  - Track A1: Synced Per-Scene Voiceovers
  - Track A2: Premixed 44.1kHz Stereo WAV Audio Bed (relative scene sfx_cues + looped/faded BGM)
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional

import imageio_ffmpeg
from PIL import Image, ImageOps

from modules.cartoon_engine import render_unified_2d_frame
from modules.shot_contract import flag_scene_with_contract
from modules.sfx_gen import ensure_sfx_library, premix_audio_bed_wav, resolve_scene_ambience
from modules.stickman_rig import draw_stickman_on_image
from modules.voice_sync import build_capcut_ass, get_media_duration

FPS = 30
OUT_W = 1080
OUT_H = 1920
STAGE_SIZE = (1188, 2112)
PIPE_SIZE = (900, 1600)


def get_ffmpeg_bin(custom_path: Optional[str] = None) -> str:
    if custom_path and custom_path != "ffmpeg":
        if Path(custom_path).exists() or shutil.which(custom_path):
            return custom_path
    found = shutil.which("ffmpeg")
    if found:
        return found
    return imageio_ffmpeg.get_ffmpeg_exe()


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Stopped by user")


def _kill_proc(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=0.5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def _run_ffmpeg(
    cmd: list[str],
    cancel_event: Optional[threading.Event] = None,
    on_proc: Optional[Callable[[subprocess.Popen, bool], None]] = None,
) -> None:
    _check_cancel(cancel_event)
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if on_proc:
        on_proc(proc, True)
    stderr_chunks: list[bytes] = []

    def _drain_stderr() -> None:
        try:
            if proc.stderr:
                stderr_chunks.append(proc.stderr.read())
        except Exception:
            pass

    drain_t = threading.Thread(target=_drain_stderr, daemon=True)
    drain_t.start()
    try:
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                _kill_proc(proc)
                raise InterruptedError("Stopped by user")
            time.sleep(0.1)
        drain_t.join(timeout=1.0)
        _check_cancel(cancel_event)
        if proc.returncode != 0:
            tail = b"".join(stderr_chunks).decode("utf-8", errors="ignore")[-900:]
            raise RuntimeError(f"FFmpeg render error:\n{tail}")
    except InterruptedError:
        _kill_proc(proc)
        raise
    finally:
        if proc.poll() is None:
            _kill_proc(proc)
        if on_proc:
            on_proc(proc, False)
        if proc.stderr and not proc.stderr.closed:
            try:
                proc.stderr.close()
            except Exception:
                pass


def _resolve_scene_bg(scene: dict, project_dir: Path) -> tuple[str, Optional[Path]]:
    """Resolve v2 bg_mode/bg_file with backward-compatible fallback to v1 visual_type/visual_file."""
    bg_mode = str(scene.get("bg_mode") or "").strip().lower()
    if not bg_mode:
        vtype = str(scene.get("visual_type") or "cartoon2d").strip().lower()
        if vtype == "video":
            bg_mode = "uploaded_video"
        elif vtype == "image":
            bg_mode = "uploaded_image"
        else:
            bg_mode = "vector_2d"

    bg_rel = scene.get("bg_file") or scene.get("visual_file")
    bg_path = (project_dir / bg_rel) if bg_rel else None
    if bg_path is not None and not bg_path.exists():
        bg_path = None

    return bg_mode, bg_path


def _load_fitted_bg(bg_path: Path) -> Image.Image:
    """Open static background image once and fit to supersampled STAGE_SIZE (1188x2112) RGBA."""
    with Image.open(bg_path) as im:
        return ImageOps.fit(im.convert("RGBA"), STAGE_SIZE, Image.Resampling.LANCZOS)


def _render_scene_segment(
    ffmpeg_bin: str,
    scene: dict,
    project_dir: Path,
    tmpdir: Path,
    idx: int,
    character_cfg: Optional[dict] = None,
    cancel_event: Optional[threading.Event] = None,
    on_proc: Optional[Callable[[subprocess.Popen, bool], None]] = None,
    use_character: bool = True,
    use_voice: bool = True,
    use_background: bool = True,
    next_transition: str = "cut_clean",
    next_scene: Optional[dict] = None,
) -> tuple[str, float]:
    _check_cancel(cancel_event)
    # Stream C (fix-6): contract-flagging runs in the render path
    # itself, on the scene dict the caller owns. render_unified_2d_frame
    # flags only the per-frame copy it renders from, so without this
    # the flags never reached the episode (F3 S07 stayed needs_review
    # null through a whole offline render). flag_scene_with_contract
    # is idempotent and dedupes reasons, so the per-frame flagging
    # below adds nothing new; each segment owns a distinct scene
    # dict, so this is safe under the ThreadPoolExecutor in
    # render_project_video.
    flag_scene_with_contract(scene)
    audio_rel = scene.get("audio_file")
    audio_path = (project_dir / audio_rel) if audio_rel else None
    has_audio = bool(audio_path and audio_path.exists())

    if use_voice and not has_audio:
        if not audio_rel:
            raise ValueError(f"Cảnh {idx + 1} chưa có giọng đọc. Hãy tạo giọng đọc trước!")
        raise FileNotFoundError(f"Không tìm thấy file giọng đọc: {audio_path}")

    fallback_dur = (get_media_duration(str(audio_path)) + 0.18) if has_audio else 3.5
    target_dur = float(scene.get("duration_s") or fallback_dur)
    frames = max(int(round(target_dur * FPS)), 15)

    bg_mode, bg_path = _resolve_scene_bg(scene, project_dir) if use_background else ("none", None)
    seg_out = str(tmpdir / f"seg_{idx:03d}.mp4")

    if use_voice and has_audio:
        audio_input_args = ["-i", str(audio_path)]
        af = f"apad=pad_dur=3.0,atrim=0:{target_dur:.3f},aresample=44100"
    else:
        audio_input_args = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        af = f"atrim=0:{target_dur:.3f},aresample=44100"

    if use_background and bg_mode == "uploaded_video" and bg_path is not None:
        src_vid_dur = get_media_duration(str(bg_path))
        vf = (
            f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},fps={FPS},format=yuv420p"
        )
        cmd = [ffmpeg_bin, "-y"]
        if 0 < src_vid_dur < target_dur:
            cmd += ["-stream_loop", "-1"]
        cmd += [
            "-i", str(bg_path),
            *audio_input_args,
            "-t", f"{target_dur:.3f}",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-vf", vf,
            "-af", af,
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            seg_out,
        ]
        _run_ffmpeg(cmd, cancel_event=cancel_event, on_proc=on_proc)
        return seg_out, target_dur

    # Unified 3-Stage Compositor for vector_2d, ai_flat_2d, uploaded_image, or solid slate when unwired
    bg_img: Optional[Image.Image] = None
    frame_scene = dict(scene)
    tr_out = str(scene.get("transition_out") or next_transition or "cut_clean")
    frame_scene["transition_out"] = tr_out
    if not use_background:
        bg_img = Image.new("RGBA", STAGE_SIZE, (14, 16, 21, 255))
        frame_scene["bg_mode"] = "uploaded_image"
    elif bg_mode in ("ai_flat_2d", "uploaded_image") and bg_path is not None:
        bg_img = _load_fitted_bg(bg_path)

    if not use_character:
        frame_scene["stickman_anim"] = "none"
    frame_char_cfg = character_cfg if use_character else None

    pipe_w, pipe_h = PIPE_SIZE
    vf_pipe = f"scale={OUT_W}:{OUT_H}:flags=lanczos,format=yuv420p"

    # Optional true frame-overlap blend target for anatomical dive / portal transitions
    blend_frames = 7
    next_incoming_frame: Optional[Image.Image] = None
    if next_scene is not None and tr_out in (
        "dive_head", "dive_chest", "dive_stomach", "dive_skin_micro", "pull_out_body", "zoom_out_reveal", "zoom_through"
    ):
        try:
            nx_bg_mode, nx_bg_path = _resolve_scene_bg(next_scene, project_dir) if use_background else ("none", None)
            nx_bg = None
            nx_sc = dict(next_scene)
            if not use_background:
                nx_bg = Image.new("RGBA", STAGE_SIZE, (14, 16, 21, 255))
                nx_sc["bg_mode"] = "uploaded_image"
            elif nx_bg_mode in ("ai_flat_2d", "uploaded_image") and nx_bg_path is not None:
                nx_bg = _load_fitted_bg(nx_bg_path)
            elif nx_bg_mode == "uploaded_video":
                nx_sc["bg_mode"] = "vector_2d"
            if not use_character:
                nx_sc["stickman_anim"] = "none"
            nx_dur = float(nx_sc.get("duration_s") or 3.5)
            next_incoming_frame = render_unified_2d_frame(
                nx_sc, 0.0, nx_dur, draw_stickman_on_image,
                canvas_size=STAGE_SIZE, out_size=PIPE_SIZE,
                bg_image=nx_bg, character_cfg=frame_char_cfg, project_dir=project_dir,
            )
        except Exception:
            next_incoming_frame = None

    cmd = [
        ffmpeg_bin, "-y",
        "-f", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{pipe_w}x{pipe_h}",
        "-r", str(FPS),
        "-i", "-",
        *audio_input_args,
        "-t", f"{target_dur:.3f}",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-vf", vf_pipe,
        "-af", af,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        seg_out,
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if on_proc:
        on_proc(proc, True)
    try:
        for f_idx in range(frames):
            _check_cancel(cancel_event)
            t_sec = f_idx / float(FPS)
            frame_img = render_unified_2d_frame(
                frame_scene,
                t_sec,
                target_dur,
                draw_stickman_on_image,
                canvas_size=STAGE_SIZE,
                out_size=PIPE_SIZE,
                bg_image=bg_img,
                character_cfg=frame_char_cfg,
                project_dir=project_dir,
            )
            if next_incoming_frame is not None and f_idx >= frames - blend_frames:
                alpha_b = ((f_idx - (frames - blend_frames) + 1) / float(blend_frames)) * 0.85
                frame_img = Image.blend(frame_img.convert("RGB"), next_incoming_frame.convert("RGB"), min(0.88, max(0.0, alpha_b)))
            _check_cancel(cancel_event)
            proc.stdin.write(frame_img.tobytes())
        proc.stdin.close()
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore")
        proc.wait()
        _check_cancel(cancel_event)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg pipe error:\n{stderr_out[-800:]}")
    except InterruptedError:
        _kill_proc(proc)
        raise
    except (BrokenPipeError, OSError):
        _check_cancel(cancel_event)
        stderr_out = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        proc.wait()
        raise RuntimeError(f"FFmpeg pipe broken:\n{stderr_out[-800:]}")
    finally:
        if proc.poll() is None:
            _kill_proc(proc)
        if on_proc:
            on_proc(proc, False)
        if proc.stdin and not proc.stdin.closed:
            try:
                proc.stdin.close()
            except Exception:
                pass
        if proc.stderr and not proc.stderr.closed:
            try:
                proc.stderr.close()
            except Exception:
                pass

    return seg_out, target_dur


def _collect_global_sfx_cues(scenes: list[dict], project: dict) -> tuple[list[dict], float]:
    """
    Convert per-scene relative sfx_cues (offset_s / anchor) into global timeline cues
    using each scene's current duration_s. Falls back to legacy sfx_events or scene.sfx.
    """
    global_cues: list[dict] = []
    t_cursor = 0.0
    has_scene_cues = False

    for s_idx, sc in enumerate(scenes):
        dur = float(sc.get("duration_s") or 3.5)
        cues = sc.get("sfx_cues")
        if isinstance(cues, list) and len(cues) > 0:
            has_scene_cues = True
            for cue in cues:
                sfx_type = str(cue.get("type") or "none").strip().lower()
                if not sfx_type or sfx_type == "none":
                    continue
                anchor = str(cue.get("anchor") or "").strip().lower()
                if anchor == "mid":
                    rel_offset = max(0.05, dur * 0.45)
                elif anchor == "end":
                    rel_offset = max(0.0, dur - 0.55)
                elif anchor == "start":
                    raw_off = cue.get("offset_s")
                    rel_offset = max(0.0, min(max(0.0, dur - 0.05), float(raw_off or 0.0)))
                else:
                    raw_off = cue.get("offset_s")
                    rel_offset = max(0.0, min(max(0.0, dur - 0.05), float(raw_off or 0.0)))

                # Audio Anticipation (-0.12s) for transition SFX at start of non-first scenes
                if s_idx > 0 and anchor == "start" and rel_offset == 0.0 and sfx_type in ("whoosh", "whoosh_heavy", "flash_snap", "glitch"):
                    abs_t = max(0.0, t_cursor - 0.12)
                else:
                    abs_t = t_cursor + rel_offset
                global_cues.append(
                    {
                        "type": sfx_type,
                        "time_s": round(abs_t, 3),
                        "volume": float(cue.get("volume", 1.0)),
                    }
                )
        elif cues is None:
            legacy_sfx = str(sc.get("sfx") or "none").strip().lower()
            if legacy_sfx and legacy_sfx != "none":
                global_cues.append(
                    {
                        "type": legacy_sfx,
                        "time_s": round(t_cursor, 3),
                        "volume": 0.45,
                    }
                )
        t_cursor += dur

    if not has_scene_cues and not global_cues:
        legacy_events = project.get("sfx_events")
        if isinstance(legacy_events, list) and legacy_events:
            for ev in legacy_events:
                sfx_type = str(ev.get("type") or "none").strip().lower()
                if sfx_type and sfx_type != "none":
                    global_cues.append(
                        {
                            "type": sfx_type,
                            "time_s": float(ev.get("time_s", 0.0)),
                            "volume": float(ev.get("volume", 0.45)),
                        }
                    )

    return global_cues, max(t_cursor, 1.0)


def render_project_video(
    project: dict,
    project_dir: Path,
    assets_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    on_proc: Optional[Callable[[subprocess.Popen, bool], None]] = None,
    use_subtitles: bool = True,
    use_sfx: bool = True,
    use_character: bool = True,
    use_voice: bool = True,
    use_background: bool = True,
) -> str:
    def _report(pct: int, msg: str):
        if progress_cb:
            progress_cb(pct, msg)

    _check_cancel(cancel_event)
    scenes = project.get("scenes", [])
    if not scenes:
        raise ValueError("Dự án chưa có cảnh nào để xuất video!")

    ffmpeg_bin = get_ffmpeg_bin()
    sfx_lib = ensure_sfx_library(assets_dir) if use_sfx else {}

    character_cfg = project.get("character")
    sub_cfg = project.get("subtitle_style") or {}
    sub_enabled = bool(use_subtitles) and bool(sub_cfg.get("enabled", True))
    sfx_enabled = bool(use_sfx) and bool(project.get("sfx_enabled", True))
    sfx_master_vol = float(project.get("sfx_master_volume", 0.40)) if sfx_enabled else 0.0
    bgm_rel = project.get("bgm_file")
    bgm_path = str(project_dir / bgm_rel) if (use_sfx and bgm_rel and (project_dir / bgm_rel).exists()) else None
    bgm_vol = float(project.get("bgm_volume", 0.14))

    out_filename = f"{project['id']}_shorts.mp4"
    final_mp4 = project_dir / out_filename

    with tempfile.TemporaryDirectory(prefix="stickman_v4_") as tmp:
        tmpdir = Path(tmp)
        total = len(scenes)
        max_workers = max(1, min(4, total))
        seg_results: list[Optional[tuple[str, float]]] = [None] * total
        completed = 0

        _report(5, f"Đang dựng song song {total} cảnh ({max_workers} luồng)…")
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(
                    _render_scene_segment,
                    ffmpeg_bin,
                    sc,
                    project_dir,
                    tmpdir,
                    i,
                    character_cfg,
                    cancel_event,
                    on_proc,
                    use_character,
                    use_voice,
                    use_background,
                    (scenes[i + 1].get("transition_in") or "cut_clean") if i + 1 < total else "cut_clean",
                    scenes[i + 1] if i + 1 < total else None,
                ): i
                for i, sc in enumerate(scenes)
            }
            try:
                for fut in as_completed(future_map):
                    _check_cancel(cancel_event)
                    idx = future_map[fut]
                    seg_path, dur = fut.result()
                    seg_results[idx] = (seg_path, dur)
                    completed += 1
                    _report(
                        5 + int(58 * completed / total),
                        f"Đã dựng xong {completed}/{total} cảnh: {scenes[idx].get('title', '')}…",
                    )
            except Exception:
                for pending_fut in future_map:
                    pending_fut.cancel()
                raise

        _check_cancel(cancel_event)
        seg_paths: list[str] = []
        for i, sc in enumerate(scenes):
            res = seg_results[i]
            if res is None:
                raise RuntimeError(f"Thiếu phân đoạn render cho cảnh {i + 1}")
            seg_path, dur = res
            seg_paths.append(seg_path)
            sc["duration_s"] = dur

        _report(66, "Đang ghép các phân đoạn Timeline…")
        concat_txt = tmpdir / "concat.txt"
        with open(concat_txt, "w", encoding="utf-8") as f:
            for sp in seg_paths:
                f.write(f"file '{sp.replace(chr(92), '/')}'\n")

        concat_mp4 = tmpdir / "concat.mp4"
        _run_ffmpeg(
            [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(concat_mp4)],
            cancel_event=cancel_event,
            on_proc=on_proc,
        )

        _check_cancel(cancel_event)
        _report(78, "Đang trộn WAV Bed (SFX + BGM) & đóng Phụ đề CapCut…")

        ass_file = None
        if sub_enabled:
            ass_file = tmpdir / "subs.ass"
            build_capcut_ass(
                scenes=scenes,
                output_ass_path=str(ass_file),
                font=str(sub_cfg.get("font", "Arial Black")),
                color=str(sub_cfg.get("color", "white")),
                outline_color=str(sub_cfg.get("outline_color", "#000000")),
                outline_width=int(sub_cfg.get("outline_width", 6)),
                font_size=int(sub_cfg.get("size", 74)),
                margin_v=int(sub_cfg.get("margin_v", 430)),
                words_per_chunk=int(sub_cfg.get("words_per_chunk", 3)),
                uppercase=bool(sub_cfg.get("uppercase", True)),
            )

        _check_cancel(cancel_event)
        if use_sfx:
            global_cues, total_duration = _collect_global_sfx_cues(scenes, project)
            ambience_segments = []
            silence_windows = []
            t_cur = 0.0
            for sc in scenes:
                sdur = float(sc.get("duration_s") or 3.5)
                ambience_segments.append({
                    "ambience": resolve_scene_ambience(sc),
                    "start_s": t_cur,
                    "end_s": t_cur + sdur,
                })
                if sc.get("camera_motion") == "freeze_punch":
                    silence_windows.append((t_cur + sdur * 0.35, t_cur + sdur * 0.55))
                t_cur += sdur
            amb_vol = float(project.get("ambience_volume", 0.18)) if sfx_enabled else 0.0
            mixed_bed_wav = tmpdir / "mixed_bed.wav"
            premix_audio_bed_wav(
                total_duration_s=total_duration,
                sfx_cues=global_cues if sfx_enabled else [],
                sfx_lib=sfx_lib,
                output_wav=str(mixed_bed_wav),
                sfx_master_vol=sfx_master_vol,
                bgm_path=bgm_path,
                bgm_volume=bgm_vol,
                ambience_segments=ambience_segments,
                ambience_master_vol=amb_vol,
                silence_windows=silence_windows,
            )
            cmd = [
                ffmpeg_bin, "-y",
                "-i", str(concat_mp4),
                "-i", str(mixed_bed_wav),
                "-filter_complex",
                "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]",
                "-map", "0:v:0",
                "-map", "[aout]",
            ]
        else:
            total_duration = max(sum(float(sc.get("duration_s") or 3.5) for sc in scenes), 1.0)
            cmd = [
                ffmpeg_bin, "-y",
                "-i", str(concat_mp4),
                "-map", "0:v:0",
                "-map", "0:a:0",
            ]

        if ass_file and ass_file.exists():
            ass_escaped = str(ass_file).replace("\\", "/").replace(":", "\\:")
            cmd += ["-vf", f"ass='{ass_escaped}'", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
        else:
            cmd += ["-c:v", "copy"]

        cmd += [
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart",
            "-t", f"{total_duration:.3f}",
            str(final_mp4),
        ]
        _run_ffmpeg(cmd, cancel_event=cancel_event, on_proc=on_proc)
        _report(100, "Hoàn tất xuất video Shorts 1080×1920!")

    return out_filename
