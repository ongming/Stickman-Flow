"""
sfx_gen.py (v4.0 — SciPy DSP 4-Track Shorts Sound Design Engine)
Generates 32 crisp 44.1kHz stereo WAV SFX + 14 seamless World Ambience loops locally
using NumPy + SciPy DSP (butter, sosfilt, Karplus-Strong, multi-tap reverb, Doppler pass-by),
and premixes Ambience + SFX (with -0.12s Audio Anticipation & Freeze-Punch Silence Drops) + BGM.
"""

import os
from pathlib import Path
from typing import Optional
import wave

import av
import numpy as np
from scipy.signal import butter, lfilter, sosfilt

SAMPLE_RATE = 44100

WORLD_AMBIENCE_CATALOG = {
    "auto": "Tự động theo bối cảnh Shot",
    "amb_city_traffic": "Đô thị & Xe cộ (City Traffic)",
    "amb_rain_thunder": "Mưa rào & Sấm xa (Rain & Thunder)",
    "amb_night_crickets": "Đêm khuya & Tiếng dế (Night Crickets)",
    "amb_wind_mountain": "Gió lộng & Đỉnh núi (Mountain Wind)",
    "amb_office_room": "Văn phòng & Điều hòa (Office Hum)",
    "amb_scifi_lab": "Phòng Lab & Máy tính (Sci-Fi Lab)",
    "amb_hospital_icu": "Phòng bệnh ICU (Hospital Monitor)",
    "amb_kitchen_sizzle": "Nhà bếp & Tủ lạnh (Kitchen Sizzle)",
    "amb_underwater": "Đáy đại dương sâu (Underwater)",
    "amb_water_lap": "Nước bồn tắm / Hồ bơi (Water Lapping)",
    "amb_fire_lava": "Lửa cháy & Dung nham (Fire & Lava)",
    "amb_space_drone": "Không gian vũ trụ (Space Drone)",
    "amb_crowd_hall": "Đám đông / Siêu thị / Ga tàu (Crowd)",
    "amb_bunker_hum": "Hầm trú ẩn kim loại (Bunker Hum)",
    "amb_forest_birds": "Rừng cây & Chim hót (Forest Birds)",
    "amb_horror_drone": "Ám ảnh & Rùng rợn (Horror Drone)",
    "amb_casino_arcade": "Trò chơi & Giao dịch nhộn nhịp (Arcade)",
    "amb_server_hum": "Phòng máy chủ & Dữ liệu (Data Center)",
    "none": "Tắt tiếng môi trường",
}

SFX_CATALOG = {
    # Transition & Cinematic (7)
    "whoosh": "Whoosh (Lia chuyển cảnh mượt)",
    "whoosh_heavy": "Heavy Whoosh (Vút chuyển cảnh trầm)",
    "riser_tension": "Cinematic Riser (Dâng trào hồi hộp)",
    "braam_drop": "Cinematic Braam (Trầm điện ảnh)",
    "record_scratch": "Record Scratch (Xước đĩa đứng hình)",
    "flash_snap": "Flash Impact (Chớp sáng / Máy ảnh)",
    "glitch": "Glitch (Nhiễu sóng Sci-Fi)",
    # Cartoon & Physics (7)
    "pop": "Pop (Bật nảy vui nhộn)",
    "boing_spring": "Boing Spring (Lò xo Karplus-Strong)",
    "cartoon_slip": "Trượt chân (Slide Whistle hài)",
    "thud_body": "Thud (Ngã phịch / Va chạm nặng)",
    "boom": "Impact Boom (Cú nổ / Twist mạnh)",
    "glass_break": "Vỡ kính (Glass Shatter)",
    "electric_zap": "Giật điện (Electric Zap)",
    # Human & Expression (7)
    "footsteps_fast": "Bước chân chạy nhanh (Footsteps)",
    "heartbeat": "Nhịp tim (Heartbeat căng thẳng)",
    "stomach_growl": "Bụng sôi (Đói cồn cào)",
    "gasp_shock": "Hít hà giật mình (Gasp Shock)",
    "shiver_chatter": "Rét run lập cập (Teeth Chatter)",
    "gulp_swallow": "Nuốt nước bọt (Cartoon Gulp)",
    "snore_comic": "Ngáy ngủ hài hước (Comic Snore)",
    # Daily, Tech & Finance (7)
    "keyboard_type": "Gõ phím cơ nhanh (Typing)",
    "phone_ping": "Thông báo điện thoại (Phone Ping)",
    "cash_ching": "Máy tính tiền (Ka-Ching!)",
    "coin_drop": "Đồng xu vàng rơi (Coins)",
    "siren_wail": "Còi báo động / Cứu thương (Siren)",
    "clock_tick": "Đồng hồ tích tắc (Clock Tick)",
    "ding": "Ding (Ý tưởng / Chiến thắng)",
    # Nature & Elements (4)
    "thunder_hit": "Sét đánh đùng (Thunder Hit)",
    "fire_burst": "Lửa bùng cháy (Fire Burst)",
    "ice_freeze": "Đóng băng sắc lạnh (Ice Freeze)",
    "water_splash": "Tõm nước (Water Splash)",
    # Mystery, Horror & Suspense (4)
    "creepy_whisper": "Rùng rợn ma mị (Creepy Whisper)",
    "door_creak": "Cửa kẽo kẹt (Door Creak)",
    "suspense_sting": "Giật gân kinh dị (Suspense Sting)",
    "sonar_ping": "Tín hiệu Sonar bí ẩn (Sonar Ping)",
    # Office, Law, Finance & Tech (5)
    "gavel_bang": "Búa thẩm phán gõ bàn (Court Gavel)",
    "camera_shutter": "Bấm máy ảnh (Camera Shutter)",
    "error_buzzer": "Còi báo lỗi sai (Error Buzzer)",
    "success_chime": "Chime hoàn thành / Mở khóa (Success)",
    "printer_paper": "Xé giấy / Hợp đồng (Paper Rip)",
    # Action, Combat & City (5)
    "sword_slash": "Vung kiếm chém gió (Sword Slash)",
    "laser_pew": "Bắn tia Laser (Sci-Fi Laser)",
    "shield_clang": "Kim loại va chạm (Metal Clang)",
    "car_horn": "Còi xe ô tô (Car Horn)",
    "crowd_gasp": "Đám đông ồ ngạc nhiên (Crowd Gasp)",
    # Comedy, School & Social (4)
    "sad_trombone": "Kèn buồn thất bại (Wah-Wah Comedy)",
    "applause_cheer": "Vỗ tay hoan hô (Applause)",
    "school_bell": "Chuông trường / Hết giờ (Bell Ring)",
    "cough_throat": "Hắng giọng ngượng ngùng (Ahem)",
    # Prehistoric, Monster & Time Warp (4)
    "dino_roar": "Tiếng gầm T-Rex / Quái vật (Dino Roar)",
    "stomp_quake": "Bước chân khổng lồ giẫm đất (Stomp Quake)",
    "portal_warp": "Xoáy không-thời gian (Time Portal)",
    "wings_flap": "Tiếng vỗ cánh khổng lồ (Wings Flap)",
    "none": "Không chèn SFX",
}


def _save_wav(path: Path, samples: np.ndarray, peak_scale: float = 0.85) -> str:
    os.makedirs(path.parent, exist_ok=True)
    arr = np.asarray(samples, dtype=np.float32)
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if peak > 0:
        arr = arr / peak * peak_scale
    pcm = (np.clip(arr, -1.0, 1.0) * 32767.0).astype(np.int16)
    if pcm.ndim == 1:
        stereo = np.column_stack((pcm, pcm)).ravel()
    else:
        stereo = pcm.reshape(-1, 2).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(stereo.tobytes())
    return str(path)


def _bp(data: np.ndarray, low: float, high: float, order: int = 3) -> np.ndarray:
    nyq = 0.5 * SAMPLE_RATE
    lo = max(20.0, low) / nyq
    hi = min(nyq - 50.0, high) / nyq
    if hi <= lo:
        return data
    sos = butter(order, [lo, hi], btype="band", output="sos")
    return sosfilt(sos, data)


def _lp(data: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    nyq = 0.5 * SAMPLE_RATE
    c = min(nyq - 50.0, max(25.0, cutoff)) / nyq
    sos = butter(order, c, btype="low", output="sos")
    return sosfilt(sos, data)


def _hp(data: np.ndarray, cutoff: float, order: int = 3) -> np.ndarray:
    nyq = 0.5 * SAMPLE_RATE
    c = min(nyq - 50.0, max(25.0, cutoff)) / nyq
    sos = butter(order, c, btype="high", output="sos")
    return sosfilt(sos, data)


def _reverb(sig: np.ndarray, delay_s: float = 0.055, decay: float = 0.38, taps: int = 3) -> np.ndarray:
    d = max(64, int(delay_s * SAMPLE_RATE))
    out = np.zeros(len(sig) + d * taps, dtype=np.float32)
    out[: len(sig)] = sig
    for i in range(1, taps + 1):
        off = d * i
        out[off : off + len(sig)] += sig * (decay ** i)
    return out


def _loop_fade(sig: np.ndarray, fade_s: float = 0.15) -> np.ndarray:
    n = int(fade_s * SAMPLE_RATE)
    if len(sig) <= n * 2:
        return sig
    fade_in = np.linspace(0.0, 1.0, n, dtype=np.float32)
    fade_out = np.linspace(1.0, 0.0, n, dtype=np.float32)
    out = sig.copy()
    out[:n] = out[:n] * fade_in + sig[-n:] * (1.0 - fade_in)
    out[-n:] = out[-n:] * fade_out + sig[:n] * (1.0 - fade_out)
    return out


def ensure_sfx_library(assets_dir: Path) -> dict[str, str]:
    """Ensure all 32 Studio SFX + 14 World Ambience WAVs exist on disk and return id->path."""
    sfx_dir = Path(assets_dir) / "sfx"
    amb_dir = Path(assets_dir) / "ambience"
    sfx_dir.mkdir(parents=True, exist_ok=True)
    amb_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)
    paths: dict[str, str] = {}

    def _gen(aid: str, dur: float, fn, folder: Path = sfx_dir, scale: float = 0.85):
        p = folder / f"{aid}.wav"
        if not p.exists():
            t = np.linspace(0, dur, int(SAMPLE_RATE * dur), endpoint=False, dtype=np.float32)
            _save_wav(p, fn(t), peak_scale=scale)
        paths[aid] = str(p)

    # ── 1-10: Core Studio SFX (upgraded with SciPy DSP) ──
    _gen("whoosh", 0.36, lambda t: (_bp(rng.normal(0, 1, len(t)), 280, 3200) * 0.8 + np.sin(2 * np.pi * (140 + 520 * (t / 0.36) ** 1.6) * t) * 0.3) * (np.sin(np.pi * (t / 0.36)) ** 1.8))
    _gen("pop", 0.14, lambda t: np.sin(2 * np.pi * np.cumsum(220 + 580 * np.exp(-t * 28)) / SAMPLE_RATE) * np.exp(-t * 22) * (1 - np.exp(-t * 250)))
    _gen("boom", 0.85, lambda t: np.tanh((np.sin(2 * np.pi * np.cumsum(36 + 95 * np.exp(-t * 9.5)) / SAMPLE_RATE) * np.exp(-t * 4.2) + _lp(rng.normal(0, 1, len(t)), 420) * np.exp(-t * 24) * 0.6) * 1.6))
    _gen("ding", 0.55, lambda t: _reverb((np.sin(2 * np.pi * 1318.5 * t) * np.exp(-t * 6.5) + 0.45 * np.sin(2 * np.pi * 2637.0 * t) * np.exp(-t * 11.0)), 0.04, 0.3, 2))
    _gen("glitch", 0.24, lambda t: np.sign(np.sin(2 * np.pi * np.choose((t * 38).astype(int) % 4, [440, 1180, 290, 1760]) * t)) * 0.5 * ((np.sin(2 * np.pi * 28 * t) > -0.2).astype(float)) * np.exp(-t * 5))
    _gen("stomach_growl", 0.55, lambda t: (np.sin(2 * np.pi * np.cumsum(64.0 + 18.0 * np.sin(2 * np.pi * 3.2 * t) + 26.0 * np.sin(2 * np.pi * 11.5 * t)) / SAMPLE_RATE) * (0.55 + 0.45 * np.sin(2 * np.pi * 14.0 * t)) + _bp(rng.normal(0, 1, len(t)), 90, 340) * 0.5) * (np.sin(np.pi * (t / 0.55)) ** 0.75))
    _gen("cartoon_slip", 0.34, lambda t: np.sin(2 * np.pi * np.cumsum(np.where(t / 0.34 < 0.38, 380.0 + 1050.0 * (t / 0.34 / 0.38) ** 1.3, 1430.0 - 1190.0 * ((t / 0.34 - 0.38) / 0.62) ** 1.15)) / SAMPLE_RATE) * (np.sin(np.pi * (t / 0.34)) ** 0.55))

    def _clock_tick(t):
        sig = np.zeros(len(t), dtype=np.float32)
        for st, bf, amp in ((0.02, 1950.0, 1.0), (0.25, 1480.0, 0.85)):
            i0 = int(st * SAMPLE_RATE)
            cl = int(0.045 * SAMPLE_RATE)
            ct = np.linspace(0, 0.045, cl, endpoint=False)
            hit = (rng.normal(0, 1, cl) * np.exp(-ct * 220) * 0.5 + np.sin(2 * np.pi * bf * ct) * np.exp(-ct * 115)) * amp
            sig[i0 : i0 + cl] += hit[: max(0, len(sig) - i0)]
        return sig

    _gen("clock_tick", 0.48, _clock_tick)
    _gen("ice_freeze", 0.42, lambda t: (_hp(rng.normal(0, 1, len(t)), 2800) * 0.4 + np.sin(2 * np.pi * 2420.0 * t) * 0.5 + np.sin(2 * np.pi * 3680.0 * t) * 0.4) * np.exp(-t * 9.5))

    def _heartbeat(t):
        sig = np.zeros(len(t), dtype=np.float32)
        for st, f0, amp in ((0.02, 62.0, 1.0), (0.19, 52.0, 0.78)):
            i0 = int(st * SAMPLE_RATE)
            bl = int(0.16 * SAMPLE_RATE)
            bt = np.linspace(0, 0.16, bl, endpoint=False)
            thump = np.sin(2 * np.pi * np.cumsum(f0 * 0.72 + f0 * 0.65 * np.exp(-bt * 28)) / SAMPLE_RATE) * np.exp(-bt * 24)
            sig[i0 : i0 + bl] += np.tanh(thump * 1.4) * amp
        return sig

    _gen("heartbeat", 0.48, _heartbeat)

    # ── 11-32: New SciPy DSP Studio SFX ──
    _gen("whoosh_heavy", 0.50, lambda t: (_bp(rng.normal(0, 1, len(t)), 120, 1400) + np.sin(2 * np.pi * (80 + 260 * (t / 0.50)) * t) * 0.4) * (np.sin(np.pi * (t / 0.50)) ** 1.5))
    _gen("riser_tension", 1.20, lambda t: (np.sin(2 * np.pi * np.cumsum(70 * (1100 / 70) ** (t / 1.20)) / SAMPLE_RATE) * 0.6 + _bp(rng.normal(0, 1, len(t)), 400, 3500) * 0.4) * (t / 1.20) * (t < 1.16))
    _gen("braam_drop", 1.10, lambda t: np.tanh((np.sin(2 * np.pi * 55 * t) * 0.7 + np.sin(2 * np.pi * 110 * t) * 0.4 + _lp(rng.normal(0, 1, len(t)), 260) * 0.3) * np.exp(-t * 2.2) * 1.8))
    _gen("record_scratch", 0.32, lambda t: np.sin(2 * np.pi * np.cumsum(900 * np.exp(-t * 8.0) + 180 * np.sin(2 * np.pi * 24 * t)) / SAMPLE_RATE) * (1 - t / 0.32))
    _gen("flash_snap", 0.18, lambda t: (_hp(rng.normal(0, 1, len(t)), 1800) * np.exp(-t * 32) + np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 45) * 0.5))

    def _boing(t):
        n_buf = int(SAMPLE_RATE / 145)
        buf = rng.uniform(-1, 1, n_buf).astype(np.float32)
        out = np.zeros(len(t), dtype=np.float32)
        for i in range(len(t)):
            nxt = 0.496 * (buf[0] + buf[1])
            out[i] = buf[0]
            buf[:-1] = buf[1:]
            buf[-1] = nxt
        return _reverb(_lp(out, 2400) * np.exp(-t * 3.0), 0.04, 0.35, 2)

    _gen("boing_spring", 0.65, _boing)
    _gen("thud_body", 0.28, lambda t: np.tanh((np.sin(2 * np.pi * np.cumsum(110 * np.exp(-t * 24) + 38) / SAMPLE_RATE) + _lp(rng.normal(0, 1, len(t)), 300) * 0.7) * np.exp(-t * 14) * 1.5))
    _gen("glass_break", 0.50, lambda t: _reverb(_hp(rng.normal(0, 1, len(t)), 3200) * np.exp(-t * 8.5) * (0.6 + 0.4 * np.sin(2 * np.pi * 42 * t)), 0.03, 0.4, 3))
    _gen("electric_zap", 0.30, lambda t: np.sign(np.sin(2 * np.pi * (320 + 240 * np.sin(2 * np.pi * 55 * t)) * t)) * np.exp(-t * 10) * 0.6 + _hp(rng.normal(0, 1, len(t)), 2500) * np.exp(-t * 12) * 0.5)

    def _footsteps(t):
        sig = np.zeros(len(t), dtype=np.float32)
        for off in (0.02, 0.19, 0.36, 0.53):
            i0 = int(off * SAMPLE_RATE)
            dl = int(0.08 * SAMPLE_RATE)
            dt = np.linspace(0, 0.08, dl, endpoint=False)
            step = np.sin(2 * np.pi * np.cumsum(np.linspace(340, 110, dl)) / SAMPLE_RATE) * np.exp(-dt * 28) + _bp(rng.normal(0, 1, dl), 500, 2000) * np.exp(-dt * 45) * 0.5
            sig[i0 : i0 + dl] += step[: max(0, len(sig) - i0)]
        return sig

    _gen("footsteps_fast", 0.72, _footsteps)
    _gen("gasp_shock", 0.32, lambda t: _bp(rng.normal(0, 1, len(t)), 900, 3200) * np.sin(np.pi * (t / 0.32)) ** 0.7 + np.sin(2 * np.pi * (520 + 280 * (t / 0.32)) * t) * 0.25 * np.exp(-t * 6))
    _gen("shiver_chatter", 0.55, lambda t: (_bp(rng.normal(0, 1, len(t)), 1600, 4200) + np.sin(2 * np.pi * 1100 * t) * 0.4) * np.maximum(0.0, np.sin(2 * np.pi * 16 * t)) ** 4 * np.sin(np.pi * (t / 0.55)))
    _gen("gulp_swallow", 0.24, lambda t: np.sin(2 * np.pi * np.cumsum(180 + 460 * np.sin(np.pi * (t / 0.24)) ** 2) / SAMPLE_RATE) * np.sin(np.pi * (t / 0.24)))
    _gen("snore_comic", 0.65, lambda t: _lp(np.sign(np.sin(2 * np.pi * (88 + 18 * np.sin(2 * np.pi * 6 * t)) * t)) * 0.5 + rng.normal(0, 0.3, len(t)), 650) * np.sin(np.pi * (t / 0.65)))

    def _typing(t):
        sig = np.zeros(len(t), dtype=np.float32)
        for off in (0.02, 0.11, 0.21, 0.29, 0.39, 0.48, 0.58):
            i0 = int(off * SAMPLE_RATE)
            dl = int(0.035 * SAMPLE_RATE)
            dt = np.linspace(0, 0.035, dl, endpoint=False)
            click = (rng.normal(0, 1, dl) * np.exp(-dt * 95) + np.sin(2 * np.pi * rng.integers(1400, 2800) * dt) * np.exp(-dt * 80))
            sig[i0 : i0 + dl] += click[: max(0, len(sig) - i0)]
        return _hp(sig, 1200)

    _gen("keyboard_type", 0.68, _typing)
    _gen("phone_ping", 0.38, lambda t: _reverb((np.sin(2 * np.pi * 1568 * t) * (t < 0.12) + np.sin(2 * np.pi * 2093 * t) * (t >= 0.10)) * np.exp(-np.maximum(0, t - 0.10) * 10), 0.05, 0.3, 2))
    _gen("cash_ching", 0.55, lambda t: _reverb(np.sin(2 * np.pi * 2637 * t) * np.exp(-t * 7) + 0.7 * np.sin(2 * np.pi * 3520 * t) * np.exp(-t * 9) + _hp(rng.normal(0, 1, len(t)), 4000) * np.exp(-t * 35) * 0.4, 0.04, 0.35, 2))
    _gen("coin_drop", 0.42, lambda t: (np.sin(2 * np.pi * 3136 * t) * np.exp(-t * 14) + np.sin(2 * np.pi * 3951 * np.maximum(0, t - 0.14)) * (t >= 0.14) * np.exp(-np.maximum(0, t - 0.14) * 12)))
    _gen("siren_wail", 0.90, lambda t: _bp(np.sign(np.sin(2 * np.pi * np.cumsum(720 + 260 * np.sin(2 * np.pi * 2.2 * t)) / SAMPLE_RATE)), 450, 2600) * np.sin(np.pi * (t / 0.90)) ** 0.4)
    _gen("thunder_hit", 1.10, lambda t: _reverb(_lp(rng.normal(0, 1, len(t)), 360) * np.exp(-t * 2.1) * (1 + 0.5 * np.sin(2 * np.pi * 2.5 * t)), 0.09, 0.45, 3))
    _gen("fire_burst", 0.50, lambda t: _bp(rng.normal(0, 1, len(t)), 250, 2400) * np.exp(-t * 6.5) * (1 - np.exp(-t * 60)))
    _gen("water_splash", 0.45, lambda t: (_bp(rng.normal(0, 1, len(t)), 600, 4200) * np.exp(-t * 8.0) + np.sin(2 * np.pi * np.cumsum(260 + 480 * (t / 0.45)) / SAMPLE_RATE) * np.exp(-t * 14) * 0.5))

    # ── 33-50: Multi-Genre Industry & Comedy/Horror/Action SFX ──
    _gen("creepy_whisper", 0.90, lambda t: _reverb(_bp(rng.normal(0, 1, len(t)), 900, 3200) * (0.5 + 0.5 * np.sin(2 * np.pi * 6.5 * t)) * np.sin(np.pi * (t / 0.90)) ** 1.2, 0.07, 0.45, 3))
    _gen("door_creak", 0.72, lambda t: _bp(np.sign(np.sin(2 * np.pi * np.cumsum(145 + 90 * np.sin(2 * np.pi * 5 * t) + 120 * (t / 0.72)) / SAMPLE_RATE)), 250, 1800) * np.sin(np.pi * (t / 0.72)) ** 0.8)
    _gen("suspense_sting", 0.85, lambda t: _reverb((np.sin(2 * np.pi * 311.1 * t) + np.sin(2 * np.pi * 329.6 * t) + 0.6 * np.sin(2 * np.pi * 622.2 * t)) * np.exp(-t * 2.8) * (1 - np.exp(-t * 70)), 0.06, 0.4, 3))
    _gen("sonar_ping", 0.95, lambda t: _reverb(np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 3.4) * (1 - np.exp(-t * 90)), 0.08, 0.42, 3))
    _gen("gavel_bang", 0.36, lambda t: _reverb((np.sin(2 * np.pi * np.cumsum(190 * np.exp(-t * 22) + 75) / SAMPLE_RATE) + _bp(rng.normal(0, 1, len(t)), 400, 2200) * np.exp(-t * 35) * 0.7) * np.exp(-t * 11), 0.04, 0.35, 2))
    _gen("camera_shutter", 0.22, lambda t: _hp(rng.normal(0, 1, len(t)), 2200) * (np.exp(-t * 65) + np.exp(-np.maximum(0, t - 0.07) * 55) * (t >= 0.07)))
    _gen("error_buzzer", 0.48, lambda t: _lp(np.sign(np.sin(2 * np.pi * 130 * t)) * 0.6 + np.sign(np.sin(2 * np.pi * 138 * t)) * 0.5, 1100) * (1 - t / 0.48) ** 0.3)
    _gen("success_chime", 0.65, lambda t: _reverb(np.sin(2 * np.pi * 1046.5 * t) * (t < 0.14) * np.exp(-t * 8) + np.sin(2 * np.pi * 1318.5 * np.maximum(0, t - 0.11)) * (t >= 0.11) * (t < 0.28) * np.exp(-np.maximum(0, t - 0.11) * 7) + np.sin(2 * np.pi * 1568.0 * np.maximum(0, t - 0.22)) * (t >= 0.22) * np.exp(-np.maximum(0, t - 0.22) * 5), 0.05, 0.32, 2))
    _gen("printer_paper", 0.36, lambda t: _bp(rng.normal(0, 1, len(t)), 1400, 6200) * (0.4 + 0.6 * np.sin(2 * np.pi * 24 * t) ** 2) * np.sin(np.pi * (t / 0.36)))
    _gen("sword_slash", 0.34, lambda t: _bp(rng.normal(0, 1, len(t)), 1200, 5800) * np.exp(-t * 11) + np.sin(2 * np.pi * np.cumsum(1800 * np.exp(-t * 14) + 520) / SAMPLE_RATE) * np.exp(-t * 13) * 0.45)
    _gen("laser_pew", 0.28, lambda t: np.sin(2 * np.pi * np.cumsum(1900 * np.exp(-t * 12) + 220) / SAMPLE_RATE) * np.exp(-t * 9))
    _gen("shield_clang", 0.62, lambda t: _reverb((np.sin(2 * np.pi * 880 * t) + 0.7 * np.sin(2 * np.pi * 1390 * t) + 0.5 * np.sin(2 * np.pi * 2140 * t)) * np.exp(-t * 7.5) + _hp(rng.normal(0, 1, len(t)), 3000) * np.exp(-t * 45) * 0.6, 0.04, 0.38, 3))
    _gen("car_horn", 0.44, lambda t: _bp(np.sign(np.sin(2 * np.pi * 340 * t)) * 0.55 + np.sign(np.sin(2 * np.pi * 425 * t)) * 0.55, 280, 2600) * ((t < 0.16) | (t > 0.22)).astype(np.float32) * (1 - np.exp(-t * 60)))
    _gen("crowd_gasp", 0.60, lambda t: _bp(rng.normal(0, 1, len(t)), 450, 2400) * np.sin(np.pi * (t / 0.60)) ** 0.9 + np.sin(2 * np.pi * (380 + 180 * (t / 0.60)) * t) * 0.12 * np.sin(np.pi * (t / 0.60)))

    def _sad_trombone(t):
        notes = [(0.0, 0.26, 293.7), (0.27, 0.53, 277.2), (0.54, 0.80, 261.6), (0.81, 1.30, 246.9)]
        sig = np.zeros(len(t), dtype=np.float32)
        for s0, s1, f0 in notes:
            m = (t >= s0) & (t < s1)
            lt = t[m] - s0
            vib = 1.0 - 0.04 * (lt / max(0.05, s1 - s0)) if s0 > 0.7 else 1.0 + 0.015 * np.sin(2 * np.pi * 6 * lt)
            sig[m] = _lp(np.sign(np.sin(2 * np.pi * f0 * vib * lt)) * 0.5 + np.sin(2 * np.pi * f0 * vib * lt) * 0.5, 1400) * np.sin(np.pi * lt / (s1 - s0)) ** 0.35
        return sig

    _gen("sad_trombone", 1.32, _sad_trombone)
    _gen("applause_cheer", 1.15, lambda t: _bp(rng.normal(0, 1, len(t)), 700, 4600) * (0.65 + 0.35 * np.sin(2 * np.pi * 13 * t) ** 2) * np.sin(np.pi * (t / 1.15)) ** 0.5)
    _gen("school_bell", 0.85, lambda t: _reverb((np.sin(2 * np.pi * 1980 * t) + 0.6 * np.sin(2 * np.pi * 2970 * t)) * (0.55 + 0.45 * np.sin(2 * np.pi * 28 * t)) * np.exp(-t * 2.6), 0.04, 0.35, 2))
    _gen("cough_throat", 0.36, lambda t: _bp(rng.normal(0, 1, len(t)), 280, 1600) * ((np.exp(-t * 22) * (t < 0.16)) + (np.exp(-np.maximum(0, t - 0.17) * 18) * (t >= 0.17))))
    _gen("dino_roar", 1.25, lambda t: _reverb(np.tanh((_lp(rng.normal(0, 1, len(t)), 420) * 1.4 + np.sin(2 * np.pi * np.cumsum(92 - 34 * (t / 1.25) + 14 * np.sin(2 * np.pi * 19 * t)) / SAMPLE_RATE) * 0.9) * np.sin(np.pi * (t / 1.25)) ** 0.55 * 1.8), 0.08, 0.45, 3))
    _gen("stomp_quake", 0.72, lambda t: _reverb(np.tanh((np.sin(2 * np.pi * np.cumsum(85 * np.exp(-t * 10) + 32) / SAMPLE_RATE) * 1.3 + _lp(rng.normal(0, 1, len(t)), 200) * 0.9) * np.exp(-t * 4.5) * 2.0), 0.06, 0.38, 2))
    _gen("portal_warp", 0.95, lambda t: _reverb((np.sin(2 * np.pi * np.cumsum(180 + 780 * np.sin(np.pi * (t / 0.95)) ** 2) / SAMPLE_RATE) * 0.55 + _bp(rng.normal(0, 1, len(t)), 400, 3200) * 0.4) * np.sin(np.pi * (t / 0.95)) ** 0.7, 0.06, 0.42, 3))
    _gen("wings_flap", 0.65, lambda t: _bp(rng.normal(0, 1, len(t)), 140, 1100) * (np.exp(-t * 9) * (t < 0.30) + np.exp(-np.maximum(0, t - 0.30) * 9) * (t >= 0.30)))

    # ── 18 Seamless World Ambience Loops (4.0s each) ──
    amb_dur = 4.0
    _gen("amb_city_traffic", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 220) * 0.7 + _bp(rng.normal(0, 1, len(t)), 350, 1200) * (0.25 + 0.25 * np.sin(2 * np.pi * 0.5 * t))), folder=amb_dir, scale=0.65)
    _gen("amb_rain_thunder", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 900, 8500) * 0.5 + _lp(rng.normal(0, 1, len(t)), 160) * (0.3 + 0.3 * np.sin(2 * np.pi * 0.25 * t))), folder=amb_dir, scale=0.65)
    _gen("amb_night_crickets", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 280) * 0.25 + np.sin(2 * np.pi * 4100 * t) * np.maximum(0, np.sin(2 * np.pi * 18 * t)) * np.maximum(0, np.sin(2 * np.pi * 0.75 * t)) * 0.35), folder=amb_dir, scale=0.55)
    _gen("amb_wind_mountain", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 180, 950) * (0.45 + 0.45 * np.sin(2 * np.pi * 0.25 * t))), folder=amb_dir, scale=0.60)
    _gen("amb_office_room", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 180) * 0.55 + np.sin(2 * np.pi * 120 * t) * 0.08), folder=amb_dir, scale=0.45)
    _gen("amb_scifi_lab", amb_dur, lambda t: _loop_fade(np.sin(2 * np.pi * 95 * t) * 0.25 + np.sin(2 * np.pi * 142 * t) * 0.15 + _bp(rng.normal(0, 1, len(t)), 400, 1600) * 0.15 * (0.5 + 0.5 * np.sin(2 * np.pi * 1.5 * t))), folder=amb_dir, scale=0.55)
    _gen("amb_hospital_icu", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 160) * 0.35 + np.sin(2 * np.pi * 1046 * t) * ((t % 1.0) < 0.07).astype(np.float32) * 0.45), folder=amb_dir, scale=0.55)
    _gen("amb_kitchen_sizzle", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 140) * 0.4 + _hp(rng.normal(0, 1, len(t)), 3600) * 0.28), folder=amb_dir, scale=0.50)
    _gen("amb_underwater", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 240) * (0.5 + 0.3 * np.sin(2 * np.pi * 0.5 * t))), folder=amb_dir, scale=0.60)
    _gen("amb_water_lap", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 250, 1400) * (0.4 + 0.4 * np.sin(2 * np.pi * 0.8 * t)) + _bp(rng.normal(0, 1, len(t)), 900, 2600) * (rng.random(len(t)) > 0.994).astype(np.float32) * 1.2), folder=amb_dir, scale=0.58)
    _gen("amb_fire_lava", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 260) * 0.65 + _hp(rng.normal(0, 1, len(t)), 2800) * (rng.random(len(t)) > 0.996).astype(np.float32) * 1.4), folder=amb_dir, scale=0.65)
    _gen("amb_space_drone", amb_dur, lambda t: _loop_fade(np.sin(2 * np.pi * 65 * t) * 0.4 + np.sin(2 * np.pi * 97.5 * t) * 0.25 + np.sin(2 * np.pi * 130 * t) * 0.15 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t))), folder=amb_dir, scale=0.55)
    _gen("amb_crowd_hall", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 300, 1800) * (0.4 + 0.2 * np.sin(2 * np.pi * 0.75 * t))), folder=amb_dir, scale=0.50)
    _gen("amb_bunker_hum", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 150) * 0.6 + np.sin(2 * np.pi * 58 * t) * 0.25), folder=amb_dir, scale=0.55)
    _gen("amb_forest_birds", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 350, 1600) * 0.18 + np.sin(2 * np.pi * (2400 + 600 * np.sin(2 * np.pi * 7 * t)) * t) * np.maximum(0, np.sin(2 * np.pi * 1.25 * t)) ** 6 * 0.35), folder=amb_dir, scale=0.52)
    _gen("amb_horror_drone", amb_dur, lambda t: _loop_fade(np.sin(2 * np.pi * 55 * t) * 0.45 + np.sin(2 * np.pi * 58.5 * t) * 0.35 + _lp(rng.normal(0, 1, len(t)), 190) * 0.3), folder=amb_dir, scale=0.55)
    _gen("amb_casino_arcade", amb_dur, lambda t: _loop_fade(_bp(rng.normal(0, 1, len(t)), 400, 2200) * 0.22 + np.sin(2 * np.pi * 1320 * t) * ((t % 0.5) < 0.05).astype(np.float32) * 0.3), folder=amb_dir, scale=0.50)
    _gen("amb_server_hum", amb_dur, lambda t: _loop_fade(_lp(rng.normal(0, 1, len(t)), 240) * 0.55 + np.sin(2 * np.pi * 180 * t) * 0.12 + _hp(rng.normal(0, 1, len(t)), 3200) * ((t % 0.25) < 0.02).astype(np.float32) * 0.25), folder=amb_dir, scale=0.50)

    return paths


def _wav_duration_s(path: Path) -> float:
    if not path.exists():
        return 0.0
    try:
        with wave.open(str(path), "rb") as wf:
            rate = wf.getframerate() or SAMPLE_RATE
            return round(wf.getnframes() / float(rate), 3)
    except Exception:
        return 0.0


def get_sfx_meta(assets_dir: Path) -> dict[str, dict]:
    paths = ensure_sfx_library(assets_dir)
    meta: dict[str, dict] = {}
    for sfx_id, label in SFX_CATALOG.items():
        if sfx_id == "none":
            meta[sfx_id] = {"id": sfx_id, "label": label, "url": None, "duration_s": 0.0}
        else:
            p = Path(paths[sfx_id])
            meta[sfx_id] = {"id": sfx_id, "label": label, "url": f"/assets/sfx/{sfx_id}.wav", "duration_s": _wav_duration_s(p)}
    return meta


def get_ambience_meta(assets_dir: Path) -> dict[str, dict]:
    ensure_sfx_library(assets_dir)
    meta: dict[str, dict] = {}
    for amb_id, label in WORLD_AMBIENCE_CATALOG.items():
        if amb_id in ("auto", "none"):
            meta[amb_id] = {"id": amb_id, "label": label, "url": None}
        else:
            meta[amb_id] = {"id": amb_id, "label": label, "url": f"/assets/ambience/{amb_id}.wav"}
    return meta


def resolve_scene_ambience(scene: dict) -> str:
    explicit = str(scene.get("ambience") or "auto").strip().lower()
    if explicit in WORLD_AMBIENCE_CATALOG and explicit != "auto":
        return explicit
    theme = str(scene.get("world_theme") or "city_street").lower()
    text = f"{scene.get('bg_description', '')} {scene.get('narration', '')}".lower()
    from modules.foreground_rig import has_kw

    if scene.get("water_level") not in (None, "none", "auto") or theme in ("bathroom_bathtub", "swimming_pool", "flooded_room"):
        return "amb_water_lap"
    if has_kw(text, ("raining", "rainfall", "thunderstorm", "thunder", "mưa rào", "giông bão", "sấm sét")):
        return "amb_rain_thunder"
    theme_map = {
        "city_street": "amb_city_traffic",
        "cyberpunk_alley": "amb_city_traffic",
        "rooftop_skyline": "amb_wind_mountain",
        "sky_clouds": "amb_wind_mountain",
        "arctic_snow": "amb_wind_mountain",
        "desert_heat": "amb_wind_mountain",
        "nature_park": "amb_night_crickets" if scene.get("lighting_mood") == "starry_night" else "amb_wind_mountain",
        "bedroom_night": "amb_night_crickets",
        "work_office": "amb_office_room",
        "science_lab": "amb_scifi_lab",
        "hospital_room": "amb_hospital_icu",
        "kitchen_fridge": "amb_kitchen_sizzle",
        "dining_room": "amb_kitchen_sizzle",
        "underwater_ocean": "amb_underwater",
        "volcano_lava": "amb_fire_lava",
        "outer_space": "amb_space_drone",
        "dramatic_void": "amb_space_drone",
        "supermarket_pizza": "amb_crowd_hall",
        "school_classroom": "amb_crowd_hall",
        "subway_train": "amb_crowd_hall",
        "gym_fitness": "amb_crowd_hall",
        "underground_bunker": "amb_bunker_hum",
    }
    return theme_map.get(theme, "amb_office_room")


def _read_wav_stereo_f32(path: str | Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        fr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sw == 1:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        return _decode_audio_stereo_f32(path)
    stereo = np.column_stack((arr, arr)) if ch == 1 else arr.reshape(-1, ch)[:, :2]
    if fr != SAMPLE_RATE and len(stereo) > 1:
        old_idx = np.linspace(0, len(stereo) - 1, len(stereo))
        new_len = max(1, int(round(len(stereo) * SAMPLE_RATE / float(fr))))
        new_idx = np.linspace(0, len(stereo) - 1, new_len)
        stereo = np.column_stack((np.interp(new_idx, old_idx, stereo[:, 0]), np.interp(new_idx, old_idx, stereo[:, 1]))).astype(np.float32)
    return stereo.astype(np.float32)


def _decode_audio_stereo_f32(path: str | Path, target_rate: int = SAMPLE_RATE) -> np.ndarray:
    chunks: list[np.ndarray] = []
    resampler = av.AudioResampler(format="s16", layout="stereo", rate=target_rate)
    with av.open(str(path)) as container:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            return np.zeros((0, 2), dtype=np.float32)
        for frame in container.decode(audio_streams[0]):
            for out_frame in resampler.resample(frame):
                samples = out_frame.to_ndarray().reshape(-1, 2).astype(np.float32) / 32768.0
                if len(samples):
                    chunks.append(samples)
        for out_frame in resampler.resample(None):
            samples = out_frame.to_ndarray().reshape(-1, 2).astype(np.float32) / 32768.0
            if len(samples):
                chunks.append(samples)
    return np.vstack(chunks) if chunks else np.zeros((0, 2), dtype=np.float32)


def premix_audio_bed_wav(
    total_duration_s: float,
    sfx_cues: list[dict],
    sfx_lib: dict[str, str],
    output_wav: str,
    sfx_master_vol: float = 0.40,
    bgm_path: Optional[str] = None,
    bgm_volume: float = 0.14,
    ambience_segments: Optional[list[dict]] = None,
    ambience_master_vol: float = 0.18,
    silence_windows: Optional[list[tuple[float, float]]] = None,
) -> str:
    """
    Premix 4-Track Audio Bed: World Ambience (with 80ms crossfades) + Freeze Silence Drops +
    SFX cues (with -0.12s Audio Anticipation) + looped BGM.
    """
    dur_s = max(0.1, float(total_duration_s))
    total_samples = max(1, int(round(dur_s * SAMPLE_RATE)))
    bed = np.zeros((total_samples, 2), dtype=np.float32)

    # Track 3: World Ambience
    amb_vol = max(0.0, float(ambience_master_vol))
    if amb_vol > 0 and ambience_segments:
        amb_cache: dict[str, np.ndarray] = {}
        xfade = int(0.08 * SAMPLE_RATE)
        for seg in ambience_segments:
            aid = str(seg.get("ambience") or "none")
            if aid in ("none", "auto", "") or aid not in sfx_lib:
                continue
            i0 = max(0, int(round(float(seg.get("start_s", 0.0)) * SAMPLE_RATE)))
            i1 = min(total_samples, int(round(float(seg.get("end_s", 0.0)) * SAMPLE_RATE)))
            if i1 <= i0:
                continue
            if aid not in amb_cache:
                try:
                    amb_cache[aid] = _read_wav_stereo_f32(sfx_lib[aid])
                except Exception:
                    amb_cache[aid] = np.zeros((0, 2), dtype=np.float32)
            loop_arr = amb_cache[aid]
            if len(loop_arr) == 0:
                continue
            seg_len = i1 - i0
            reps = (seg_len // len(loop_arr)) + 1
            chunk = np.tile(loop_arr, (reps, 1))[:seg_len].copy()
            if seg_len > xfade * 2:
                chunk[:xfade] *= np.linspace(0.0, 1.0, xfade, dtype=np.float32)[:, None]
                chunk[-xfade:] *= np.linspace(1.0, 0.0, xfade, dtype=np.float32)[:, None]
            bed[i0:i1] += chunk * amb_vol

    # Track 4: BGM
    if bgm_path and os.path.exists(str(bgm_path)) and float(bgm_volume) > 0:
        try:
            bgm = _decode_audio_stereo_f32(bgm_path, SAMPLE_RATE)
            if len(bgm) > 0:
                reps = (total_samples // len(bgm)) + 1
                bgm = np.tile(bgm, (reps, 1))[:total_samples].copy()
                fade_samples = int(round(min(1.4, dur_s * 0.3) * SAMPLE_RATE))
                if fade_samples > 1:
                    bgm[-fade_samples:] *= np.linspace(1.0, 0.0, fade_samples, dtype=np.float32)[:, None]
                bed += bgm * max(0.0, float(bgm_volume))
        except Exception:
            pass

    # Silence Drop windows (e.g. freeze_punch) mute Ambience + BGM for comedic/dramatic tension!
    if silence_windows:
        for s_start, s_end in silence_windows:
            i0 = max(0, int(round(s_start * SAMPLE_RATE)))
            i1 = min(total_samples, int(round(s_end * SAMPLE_RATE)))
            if i1 > i0:
                bed[i0:i1] *= 0.04

    mix = bed

    # Track 2: Foley & Transition SFX
    sfx_cache: dict[str, np.ndarray] = {}
    master_vol = max(0.0, float(sfx_master_vol))
    if master_vol > 0 and sfx_cues:
        for cue in sfx_cues:
            sfx_type = str(cue.get("type") or "none").strip().lower()
            if not sfx_type or sfx_type == "none" or sfx_type not in sfx_lib:
                continue
            raw_time = cue.get("time_s")
            if raw_time is None:
                raw_time = cue.get("offset_s", 0.0)
            t_sec = max(0.0, float(raw_time or 0.0))
            if t_sec >= dur_s:
                continue
            if sfx_type not in sfx_cache:
                try:
                    sfx_cache[sfx_type] = _read_wav_stereo_f32(sfx_lib[sfx_type])
                except Exception:
                    sfx_cache[sfx_type] = np.zeros((0, 2), dtype=np.float32)
            samples = sfx_cache[sfx_type]
            if len(samples) == 0:
                continue
            gain = master_vol * max(0.0, float(cue.get("volume", 1.0)))
            start_idx = int(round(t_sec * SAMPLE_RATE))
            avail = total_samples - start_idx
            if avail <= 0:
                continue
            n_copy = min(len(samples), avail)
            mix[start_idx : start_idx + n_copy] += samples[:n_copy] * gain

    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.92:
        mix = np.tanh(mix / 0.95) * 0.95

    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16)
    os.makedirs(os.path.dirname(os.path.abspath(output_wav)), exist_ok=True)
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.ravel().tobytes())
    return str(output_wav)


def _match_rule_sfx(scene: dict, is_first: bool, is_last: bool) -> list[tuple[str, str, float]]:
    theme = str(scene.get("world_theme") or "").lower()
    physics = str(scene.get("world_physics") or "").lower()
    anim = str(scene.get("stickman_anim") or "").lower()
    narr = str(scene.get("narration") or "").lower()
    tr_in = str(scene.get("transition_in") or "cut_clean").lower()
    cam_mot = str(scene.get("camera_motion") or "").lower()

    picks: list[tuple[str, str, float]] = []

    def _add(sfx_id: str, anchor: str, vol: float):
        if sfx_id not in SFX_CATALOG or sfx_id == "none":
            return
        if any(p[0] == sfx_id for p in picks):
            return
        picks.append((sfx_id, anchor, vol))

    # Transition anticipation SFX
    tr_sfx = {
        "zoom_through": "whoosh_heavy",
        "whip_pan_left": "whoosh",
        "whip_pan_right": "whoosh",
        "flash_cut": "flash_snap",
        "glitch_cut": "glitch",
    }
    if tr_in in tr_sfx:
        _add(tr_sfx[tr_in], "start", 0.44)
    if cam_mot == "freeze_punch":
        _add("record_scratch", "mid", 0.48)

    # Narration keyword triggers (strict whole-word matching via has_kw)
    from modules.foreground_rig import has_kw
    if has_kw(narr, ("stomach", "hungry", "starve", "starving", "eat", "eating", "food", "pizza", "meal", "đói", "bụng", "ăn")):
        _add("stomach_growl", "start", 0.50)
    if has_kw(narr, ("ice", "freeze", "freezing", "frozen", "cold", "frost", "snow", "chilly", "hypothermia", "đóng băng", "lạnh", "rét", "hạ thân nhiệt")):
        _add("ice_freeze", "start", 0.45)
    if has_kw(narr, ("heart", "heartbeat", "pulse", "panic", "scared", "nervous", "tim", "nhịp tim", "hồi hộp", "sợ")):
        _add("heartbeat", "start", 0.50)
    if has_kw(narr, ("clock", "hour", "hours", "minute", "minutes", "second", "seconds", "day", "days", "week", "timer", "countdown", "đồng hồ", "giờ", "ngày", "phút")):
        _add("clock_tick", "start", 0.42)
    if has_kw(narr, ("slip", "trip", "fall", "falling", "drop", "slide", "clumsy", "trượt", "ngã", "té")):
        _add("cartoon_slip", "mid", 0.46)
    if has_kw(narr, ("boom", "explode", "explosion", "crash", "impact", "smash", "hit", "nổ", "va chạm", "sập")):
        _add("boom", "start", 0.48)
    if has_kw(narr, ("money", "cash", "dollar", "dollars", "rich", "billion", "million", "tiền", "tỷ")):
        _add("cash_ching", "mid", 0.46)
    if has_kw(narr, ("thunder", "lightning", "thunderstorm", "sấm", "sét")):
        _add("thunder_hit", "start", 0.48)
    if has_kw(narr, ("fire", "burn", "burning", "flame", "flames", "lava", "lửa", "cháy", "dung nham")):
        _add("fire_burst", "start", 0.45)
    if has_kw(narr, ("shatter", "broken glass", "vỡ kính")):
        _add("glass_break", "mid", 0.45)
    if has_kw(narr, ("ghost", "haunted", "creepy", "whisper", "3am", "nightmare", "ma", "ám ảnh", "rùng rợn", "nửa đêm")):
        _add("creepy_whisper", "start", 0.45)
    if has_kw(narr, ("court", "judge", "guilty", "lawsuit", "trial", "tòa án", "thẩm phán", "xét xử")):
        _add("gavel_bang", "mid", 0.48)
    if has_kw(narr, ("photo", "camera", "paparazzi", "snapshot", "chụp ảnh", "bằng chứng")):
        _add("camera_shutter", "mid", 0.44)
    if has_kw(narr, ("wrong", "mistake", "fail", "error", "trap", "sai lầm", "thất bại", "bẫy", "lỗi")):
        _add("error_buzzer", "mid", 0.44)
    if has_kw(narr, ("sword", "knight", "warrior", "battle", "blade", "kiếm", "chiến binh", "chém")):
        _add("sword_slash", "mid", 0.46)
    if has_kw(narr, ("laser", "robot", "cyber", "hack", "ai", "chip", "tia laser", "trí tuệ nhân tạo")):
        _add("laser_pew", "start", 0.42)
    if has_kw(narr, ("school", "exam", "class", "homework", "trường học", "lớp học", "chuông")):
        _add("school_bell", "start", 0.44)
    if has_kw(narr, ("awkward", "embarrassing", "ngượng", "quê độ", "thảm họa")):
        _add("sad_trombone", "end", 0.44)
    if has_kw(narr, ("roar", "t-rex", "t rex", "dinosaur", "predator", "gầm", "khủng long", "bạo chúa")):
        _add("dino_roar", "start", 0.52)
    if has_kw(narr, ("stomp", "stomps", "foot", "quake", "shaking", "giẫm", "rung chuyển")):
        _add("stomp_quake", "start", 0.50)
    if has_kw(narr, ("vortex", "portal", "sucked", "teleport", "xoáy", "dịch chuyển")):
        _add("portal_warp", "start", 0.48)
    if has_kw(narr, ("pterodactyl", "wings", "flock", "swoop", "chao lượn", "thằn lằn bay")):
        _add("wings_flap", "start", 0.45)
    if has_kw(narr, ("idea", "twist", "secret", "actually", "truth", "win", "finally", "ý tưởng", "bất ngờ", "sự thật")):
        _add("ding", "mid" if is_last else "start", 0.45)

    anim_map = {
        "hungry_clutch": ("stomach_growl", "start", 0.48),
        "shiver_freeze": ("shiver_chatter", "start", 0.45),
        "trip_fall": ("cartoon_slip", "mid", 0.46),
        "shock_jump": ("gasp_shock" if is_first else "boing_spring", "start", 0.45),
        "mind_blown": ("glitch", "start", 0.44),
        "idea_point": ("ding", "start", 0.45),
        "celebrate_jump": ("ding", "start", 0.46),
        "exhausted_collapse": ("heartbeat", "start", 0.46),
        "typing_furious": ("keyboard_type", "start", 0.45),
        "scroll_phone": ("phone_ping", "start", 0.42),
        "sleep_snore": ("snore_comic", "start", 0.44),
        "run_fast": ("footsteps_fast", "start", 0.45),
        "faint_flat": ("thud_body", "mid", 0.48),
        "make_it_rain": ("cash_ching", "start", 0.46),
        "swim_tread": ("water_splash", "start", 0.44),
        "rage_stomp": ("boom", "start", 0.46),
    }
    if anim in anim_map and len(picks) < 2:
        _add(*anim_map[anim])

    if not picks:
        _add("pop" if is_first else "whoosh", "start", 0.38)
    if is_last and len(picks) < 2 and not any(p[0] == "ding" for p in picks):
        _add("ding", "end", 0.44)
    return picks[:2]


def suggest_sfx_for_scenes(scenes: list[dict]) -> list[dict]:
    total = len(scenes)
    for idx, sc in enumerate(scenes):
        dur = float(sc.get("duration_s") or 3.5)
        sc["ambience"] = sc.get("ambience") or "auto"
        matched = _match_rule_sfx(sc, is_first=(idx == 0), is_last=(idx == total - 1))
        cues = []
        for j, (sfx_id, anchor, vol) in enumerate(matched, start=1):
            if anchor == "mid":
                offset_s = round(max(0.1, dur * 0.42), 2)
            elif anchor == "end":
                offset_s = round(max(0.0, dur - 0.55), 2)
            else:
                offset_s = 0.0
            cues.append({
                "id": f"cue_{idx + 1}_{j}",
                "type": sfx_id,
                "offset_s": offset_s,
                "anchor": anchor,
                "volume": round(float(vol), 2),
            })
        sc["sfx_cues"] = cues
        sc["sfx"] = cues[0]["type"] if cues else "none"
    return scenes
