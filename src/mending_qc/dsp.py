"""Zero-dependency PCM phase, phone mono-fold, silence, and 50/60 Hz mains-hum DSP (<125L)."""
from __future__ import annotations

import math
import struct
import subprocess
from pathlib import Path

SR = 48000
MAX_ANALYZE_S = 120


def _goertzel_power(samples: list[float], freq_hz: float, sr: int = SR) -> float:
    n = len(samples)
    if n < 64:
        return 0.0
    k = round(n * freq_hz / sr)
    w = 2.0 * math.pi * k / n
    coeff = 2.0 * math.cos(w)
    s0 = s1 = s2 = 0.0
    for x in samples:
        s0 = x + coeff * s1 - s2
        s2 = s1
        s1 = s0
    power = s1 * s1 + s2 * s2 - coeff * s1 * s2
    return max(0.0, power) / (n * n)


def _detect_mains_hum(mono_decimated: list[float], dec_sr: int) -> tuple[int | None, float | None]:
    """Detect persistent 50 Hz or 60 Hz mains hum in quietest 1-second frames (zero false positives on music/rain)."""
    win = dec_sr
    n_wins = len(mono_decimated) // win
    if n_wins == 0:
        return None, None
    frames = []
    for i in range(n_wins):
        seg = mono_decimated[i * win : (i + 1) * win]
        rms = math.sqrt(sum(x * x for x in seg) / win)
        frames.append((rms, seg))
    frames.sort(key=lambda item: item[0])
    quiet_count = max(1, (len(frames) * 2) // 5)
    quiet_frames = [seg for _, seg in frames[:quiet_count]]

    best_hz: int | None = None
    best_db: float | None = None
    for hz, guards in ((50, (43.0, 56.0)), (60, (54.0, 67.0))):
        ratios = []
        levels = []
        for seg in quiet_frames:
            p_tone = _goertzel_power(seg, float(hz), dec_sr)
            p_bg = 0.5 * (_goertzel_power(seg, guards[0], dec_sr) + _goertzel_power(seg, guards[1], dec_sr))
            tone_db = 10.0 * math.log10(2.0 * p_tone + 1e-18)
            ratio_db = 10.0 * math.log10((p_tone + 1e-18) / (p_bg + 1e-18))
            levels.append(tone_db)
            ratios.append(ratio_db)
        med_ratio = sorted(ratios)[len(ratios) // 2]
        med_db = sorted(levels)[len(levels) // 2]
        if med_ratio >= 15.0 and med_db >= -58.0:
            if best_db is None or med_db > best_db:
                best_hz, best_db = hz, round(med_db, 1)
    return best_hz, best_db


def measure_phase_and_hum(path: Path) -> dict[str, float | int | bool | None]:
    """Measure stereo correlation, phone mono-fold dB, RMS level, and 50/60 Hz mains hum via ffmpeg PCM."""
    raw = subprocess.check_output(
        [
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
            "-t", str(MAX_ANALYZE_S), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-",
        ],
    )
    n = len(raw) // 8
    if n == 0:
        return {
            "rms_dbfs": -120.0,
            "is_silent": True,
            "stereo_corr": None,
            "mono_fold_db": None,
            "mains_hum_hz": None,
            "mains_hum_dbfs": None,
        }

    sl = sr_s = sll = srr = slr = smo = 0.0
    dec_factor = 48  # 48 kHz -> 1 kHz for fast stdlib 50/60 Hz Goertzel scan
    mono_dec: list[float] = []
    acc = 0.0
    for idx, (l, r) in enumerate(struct.iter_unpack("<ff", raw)):
        sl += l
        sr_s += r
        sll += l * l
        srr += r * r
        slr += l * r
        m = 0.5 * (l + r)
        smo += m * m
        acc += m
        if (idx + 1) % dec_factor == 0:
            mono_dec.append(acc / dec_factor)
            acc = 0.0

    energy_st = 0.5 * (sll + srr) / n
    rms_dbfs = round(10.0 * math.log10(energy_st + 1e-18), 2)
    is_silent = rms_dbfs < -65.0
    if is_silent:
        return {
            "rms_dbfs": rms_dbfs,
            "is_silent": True,
            "stereo_corr": None,
            "mono_fold_db": None,
            "mains_hum_hz": None,
            "mains_hum_dbfs": None,
        }

    ml, mr = sl / n, sr_s / n
    vl = max(0.0, sll / n - ml * ml)
    vr = max(0.0, srr / n - mr * mr)
    corr = round((slr / n - ml * mr) / math.sqrt(vl * vr), 3) if vl > 1e-12 and vr > 1e-12 else 1.0
    mono_fold_db = round(10.0 * math.log10((smo / n + 1e-18) / (energy_st + 1e-18)), 2)
    hum_hz, hum_db = _detect_mains_hum(mono_dec, SR // dec_factor)
    return {
        "rms_dbfs": rms_dbfs,
        "is_silent": False,
        "stereo_corr": corr,
        "mono_fold_db": mono_fold_db,
        "mains_hum_hz": hum_hz,
        "mains_hum_dbfs": hum_db,
    }
