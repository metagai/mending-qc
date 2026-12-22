"""End-to-end fixture tests for mending-qc (loudness, true peak, mono-fold, mains hum, video VUI)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from mending_qc.cli import inspect_media, main


def _ff(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", *args], check=True)


def test_clean_commercial_wav_passes(tmp_path: Path):
    wav = tmp_path / "clean.wav"
    _ff(["-f", "lavfi", "-i", "aevalsrc=0.155*sin(2*PI*440*t)|0.155*sin(2*PI*440*t):s=48000:d=3",
         "-c:a", "pcm_s24le", str(wav)])
    r = inspect_media(wav, "commercial", strict=True)
    assert r["passed"] is True, r
    assert r["audio"]["mono_fold_db"] >= -0.2
    assert r["audio"]["stereo_corr"] >= 0.99
    assert r["audio"]["mains_hum_hz"] is None


def test_antiphase_stereo_fails_phone_mono_fold(tmp_path: Path):
    wav = tmp_path / "antiphase.wav"
    _ff([
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=3",
        "-filter_complex", "[0:a]volume=-16dB,asplit[l][r];[r]aeval=-val(0)[rinv];[l][rinv]amerge=inputs=2[out]",
        "-map", "[out]", str(wav),
    ])
    r = inspect_media(wav, "commercial")
    assert r["passed"] is False
    assert any("mono-fold collapse" in e or "Anti-phase" in e for e in r["issues"])


def test_60hz_mains_hum_detected_and_fails_strict(tmp_path: Path):
    wav = tmp_path / "hum60.wav"
    _ff([
        "-f", "lavfi", "-i", "sine=frequency=60:sample_rate=48000:duration=4",
        "-f", "lavfi", "-i", "anoisesrc=color=white:sample_rate=48000:amplitude=0.002:duration=4",
        "-filter_complex", "[0:a]volume=-20dB[h];[h][1:a]amix=inputs=2,aformat=channel_layouts=stereo[out]",
        "-map", "[out]", str(wav),
    ])
    r = inspect_media(wav, "commercial", strict=True)
    assert r["audio"]["mains_hum_hz"] == 60
    assert any("60 Hz electrical mains hum" in w for w in r["warnings"])
    assert r["passed"] is False


def test_silent_and_odd_video_cli_json_output(tmp_path: Path, capsys):
    mp4 = tmp_path / "odd_silent.mp4"
    _ff([
        "-f", "lavfi", "-i", "color=c=black:s=640x360:d=2:r=24",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4),
    ])
    rc = main([str(mp4), "-p", "commercial", "--json"])
    assert rc == 1
    data = json.loads(capsys.readouterr().out)
    assert data["passed"] is False
    assert any("silent" in e.lower() for e in data["issues"])
