"""End-to-end fixture tests for mending-qc (loudness, true peak, mono-fold, mains hum, fix:, skill install)."""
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
    assert r["fixes"] == []


def test_antiphase_stereo_fails_phone_mono_fold_with_mcp_fix(tmp_path: Path):
    wav = tmp_path / "antiphase.wav"
    _ff([
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=3",
        "-filter_complex", "[0:a]volume=-16dB,asplit[l][r];[r]aeval=-val(0)[rinv];[l][rinv]amerge=inputs=2[out]",
        "-map", "[out]", str(wav),
    ])
    r = inspect_media(wav, "commercial")
    assert r["passed"] is False
    assert any("mono-fold collapse" in e or "Anti-phase" in e for e in r["issues"])
    assert any(fx["rule"] == "mono_fold" and fx["kind"] == "mcp" for fx in r["fixes"])


def test_60hz_mains_hum_detected_and_emits_ffmpeg_fix(tmp_path: Path):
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
    assert any(fx["rule"] == "mains_hum" and "equaliser=f=60" in fx["command"] for fx in r["fixes"])
    assert r["passed"] is False


def test_silent_and_unknown_color_cli_json_fixes(tmp_path: Path, capsys):
    mp4 = tmp_path / "silent.mp4"
    _ff([
        "-f", "lavfi", "-i", "color=c=black:s=640x360:d=2:r=24",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(mp4),
    ])
    rc = main([str(mp4), "-p", "commercial", "--json"])
    assert rc == 1
    data = json.loads(capsys.readouterr().out)
    assert data["passed"] is False
    assert any(fx["rule"] == "silent_audio" and fx["kind"] == "mcp" for fx in data["fixes"])
    assert any(fx["rule"] == "bt709_vui" and "h264_metadata" in fx["command"] for fx in data["fixes"])


def test_skill_install_dry_run_conflict_and_force(tmp_path: Path, capsys):
    dest_root = tmp_path / "skills"
    assert main(["skill", "install", "--dir", str(dest_root), "--dry-run"]) == 0
    assert "would create" in capsys.readouterr().out
    assert not (dest_root / "mending-sounds" / "SKILL.md").exists()

    assert main(["skill", "install", "--dir", str(dest_root)]) == 0
    skill_file = dest_root / "mending-sounds" / "SKILL.md"
    assert skill_file.is_file() and "mending-qc" in skill_file.read_text()

    # Idempotent re-run succeeds
    assert main(["skill", "install", "--dir", str(dest_root)]) == 0
    assert "up to date" in capsys.readouterr().out

    # Modified skill is protected unless --force is passed
    skill_file.write_text("# custom edit\n")
    assert main(["skill", "install", "--dir", str(dest_root)]) == 2
    assert "conflict" in capsys.readouterr().out
    assert main(["skill", "install", "--dir", str(dest_root), "--force"]) == 0
    assert "mending-qc" in skill_file.read_text()
