"""CLI entrypoint for mending-qc — Broadcast Loudness, Mono-Fold, Mains Hum, BT.709 QC & Agent Skills."""
from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from .dsp import measure_phase_and_hum
from .skills import run_skill_cli

PROFILES: dict[str, dict[str, float | str]] = {
    "commercial": {"label": "Commercial / OTT (-16 LUFS)", "target_i": -16.0, "tol": 1.5, "max_tp": -1.0},
    "ebu_r128":   {"label": "EBU R128 / DPP AS-11 (-23 LUFS)", "target_i": -23.0, "tol": 0.5, "max_tp": -1.0},
    "atsc_a85":   {"label": "ATSC A/85 CALM Act (-24 LKFS)", "target_i": -24.0, "tol": 1.0, "max_tp": -2.0},
    "streaming":  {"label": "YouTube / Social (-14 LUFS)", "target_i": -14.0, "tol": 1.5, "max_tp": -1.0},
    "cinema":     {"label": "Cinema / Drama (-18 LUFS)", "target_i": -18.0, "tol": 2.0, "max_tp": -1.0},
}

MEDIA_EXTS = {".mp4", ".mov", ".mkv", ".wav", ".m4a", ".flac", ".aif", ".aiff", ".mp3", ".webm"}
MONO_FOLD_FAIL_DB = -3.0
STEREO_CORR_FAIL = 0.0
MCP_ADD_CMD = "claude mcp add --transport http fengsheng https://metag-ai.com/fengsheng/mcp"


def _probe_streams(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        text=True,
    )
    return json.loads(raw)


def _safe_float(val: Any) -> float | None:
    try:
        x = float(val)
        return None if (x != x or abs(x) == float("inf")) else x
    except (TypeError, ValueError):
        return None


def _measure_audio(path: Path) -> dict[str, Any]:
    ln_proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "info", "-i", str(path),
         "-af", "loudnorm=I=-16:TP=-1.0:LRA=11:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    j0 = ln_proc.stderr.rfind("{")
    j1 = ln_proc.stderr.rfind("}") + 1
    ln = json.loads(ln_proc.stderr[j0:j1])

    st_proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "info", "-i", str(path),
         "-af", "astats=metadata=0:reset=0", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    flat = re.findall(r"Flat factor:\s*([0-9.]+)", st_proc.stderr)
    peak_db = re.findall(r"Peak level dB:\s*([-0-9.]+)", st_proc.stderr)
    dsp_metrics = measure_phase_and_hum(path)
    return {
        "integrated_lufs": _safe_float(ln.get("input_i")),
        "true_peak_dbtp": _safe_float(ln.get("input_tp")),
        "loudness_range_lu": _safe_float(ln.get("input_lra")),
        "peak_level_db": _safe_float(peak_db[-1]) if peak_db else None,
        "clipped_flat_factor": max((float(x) for x in flat), default=0.0),
        **dsp_metrics,
    }


def _add_fix(fixes: list[dict[str, str]], rule: str, kind: str, command: str) -> None:
    if not any(f["rule"] == rule for f in fixes):
        fixes.append({"rule": rule, "kind": kind, "command": command})


def inspect_media(path: Path, profile_name: str = "commercial", *, strict: bool = False) -> dict[str, Any]:
    spec = PROFILES[profile_name]
    info = _probe_streams(path)
    streams = info.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration_s = float((info.get("format") or {}).get("duration") or 0.0)

    issues: list[str] = []
    warnings: list[str] = []
    fixes: list[dict[str, str]] = []
    q_in = shlex.quote(str(path))
    q_out = shlex.quote(str(path.with_name(f"{path.stem}_fixed{path.suffix or '.mp4'}")))
    target = float(spec["target_i"])
    max_tp = float(spec["max_tp"])
    audio_metrics = None

    if a is None:
        issues.append("No audio stream found (silent file).")
        _add_fix(fixes, "silent_audio", "mcp", f"{MCP_ADD_CMD}  # generate 48 kHz 4-stem Foley + score for {path.name}")
    else:
        sr = int(a.get("sample_rate") or 0)
        channels = int(a.get("channels") or 0)
        audio_metrics = {"sample_rate": sr, "channels": channels, **_measure_audio(path)}
        if sr < 48000:
            warnings.append(f"Audio sample rate is {sr} Hz (broadcast standard is 48,000 Hz).")
            _add_fix(fixes, "sample_rate", "ffmpeg", f"ffmpeg -i {q_in} -c:v copy -ar 48000 -c:a pcm_s24le {q_out}")
        if audio_metrics.get("is_silent"):
            issues.append(f"Audio track is effectively silent (RMS {audio_metrics['rms_dbfs']:.1f} dBFS).")
            _add_fix(fixes, "silent_audio", "mcp", f"{MCP_ADD_CMD}  # add 48 kHz 4-stem Foley + ambience + score")
        else:
            lufs = audio_metrics["integrated_lufs"]
            tp = audio_metrics["true_peak_dbtp"]
            tol = float(spec["tol"])
            needs_loudnorm = False
            if lufs is not None and abs(lufs - target) > tol:
                issues.append(f"Integrated loudness {lufs:.2f} LUFS outside {spec['label']} window ({target:.1f} ± {tol:.1f}).")
                needs_loudnorm = True
            if tp is not None and tp > max_tp + 0.05:
                issues.append(f"True Peak {tp:.2f} dBTP exceeds limit ({max_tp:.1f} dBTP) — inter-sample clipping risk.")
                needs_loudnorm = True
            if needs_loudnorm:
                v_opt = "-c:v copy " if v is not None else ""
                a_codec = "-c:a aac -b:a 320k" if path.suffix.lower() in (".mp4", ".m4a") else "-c:a pcm_s24le"
                _add_fix(
                    fixes,
                    "loudness_tp",
                    "ffmpeg",
                    f"ffmpeg -i {q_in} {v_opt}-af loudnorm=I={target:.1f}:TP={max_tp - 0.2:.1f}:LRA=11 -ar 48000 {a_codec} {q_out}",
                )
            if audio_metrics["clipped_flat_factor"] > 2.0 and (audio_metrics["peak_level_db"] or -99.0) >= -0.5:
                warnings.append(f"Digital flat-top clipping detected (flat factor {audio_metrics['clipped_flat_factor']:.1f}).")
            fold = audio_metrics.get("mono_fold_db")
            corr = audio_metrics.get("stereo_corr")
            if fold is not None and fold < MONO_FOLD_FAIL_DB:
                issues.append(f"Phone mono-fold collapse detected ({fold:+.2f} dB < {MONO_FOLD_FAIL_DB:.1f} dB; corr {corr:+.2f}).")
                _add_fix(fixes, "mono_fold", "mcp", f"{MCP_ADD_CMD}  # phase-safe bass-mono & 4-stem stereo repair")
            elif corr is not None and corr < STEREO_CORR_FAIL:
                issues.append(f"Anti-phase stereo correlation ({corr:+.3f} < 0.0) cancels out on mono speakers.")
                _add_fix(fixes, "mono_fold", "mcp", f"{MCP_ADD_CMD}  # phase-safe stereo repair & 4-stem rebuild")
            if audio_metrics.get("mains_hum_hz"):
                hz = audio_metrics["mains_hum_hz"]
                warnings.append(
                    f"Persistent {hz} Hz electrical mains hum detected ({audio_metrics['mains_hum_dbfs']} dBFS in quiet passages)."
                )
                _add_fix(
                    fixes,
                    "mains_hum",
                    "ffmpeg",
                    f"ffmpeg -i {q_in} -c:v copy -af equaliser=f={hz}:t=q:w=12:g=-18,equaliser=f={hz * 2}:t=q:w=12:g=-12 {q_out}",
                )

    video_metrics = None
    if v is not None:
        cs = (v.get("color_space") or "unknown").lower()
        video_metrics = {
            "width": int(v.get("width") or 0),
            "height": int(v.get("height") or 0),
            "fps": v.get("r_frame_rate"),
            "color_space": cs,
            "color_primaries": v.get("color_primaries") or "unknown",
            "color_transfer": v.get("color_transfer") or "unknown",
        }
        if video_metrics["width"] % 2 != 0 or video_metrics["height"] % 2 != 0:
            issues.append(f"Odd video dimensions ({video_metrics['width']}x{video_metrics['height']}) break yuv420p NLE/Web playback.")
            _add_fix(fixes, "odd_dims", "ffmpeg", f"ffmpeg -i {q_in} -vf 'pad=ceil(iw/2)*2:ceil(ih/2)*2' -c:v libx264 -crf 16 -pix_fmt yuv420p -c:a copy {q_out}")
        if cs not in ("bt709", "bt2020nc"):
            warnings.append(f"Video color_space is '{cs}' (explicit BT.709 VUI tags recommended to avoid browser gamma shift).")
            _add_fix(
                fixes,
                "bt709_vui",
                "ffmpeg",
                f"ffmpeg -i {q_in} -c copy -bsf:v h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1 {q_out}",
            )

    passed = len(issues) == 0 and (not strict or len(warnings) == 0)
    return {
        "file": str(path),
        "duration_s": round(duration_s, 3),
        "profile": profile_name,
        "profile_label": spec["label"],
        "passed": passed,
        "issues": issues,
        "warnings": warnings,
        "fixes": fixes,
        "audio": audio_metrics,
        "video": video_metrics,
    }


def _collect_targets(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_dir():
            out.extend(sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in MEDIA_EXTS))
        elif p.is_file():
            out.append(p)
    return out


def _print_report(report: dict[str, Any]) -> None:
    status = "PASS" if report["passed"] else "FAIL"
    print(f"\n[mending-qc] {status} — {Path(report['file']).name} ({report['duration_s']}s) | Profile: {report['profile_label']}")
    if report["audio"]:
        a = report["audio"]
        lufs_s = f"{a['integrated_lufs']:.2f} LUFS" if a.get("integrated_lufs") is not None else "silent"
        tp_s = f"{a['true_peak_dbtp']:.2f} dBTP" if a.get("true_peak_dbtp") is not None else "n/a"
        fold_s = f" | Mono Fold {a['mono_fold_db']:+.2f} dB (corr {a['stereo_corr']:+.2f})" if a.get("mono_fold_db") is not None else ""
        print(f"  Audio : {a.get('sample_rate', 0)} Hz | {lufs_s} | True Peak {tp_s}{fold_s}")
    if report["video"]:
        v = report["video"]
        print(f"  Video : {v['width']}x{v['height']} @ {v['fps']} | {v['color_space']} / {v['color_primaries']} / {v['color_transfer']}")
    for err in report["issues"]:
        print(f"  FAIL  : {err}")
    for w in report["warnings"]:
        print(f"  WARN  : {w}")
    for fx in report.get("fixes") or []:
        print(f"  fix   : [{fx['rule']}] {fx['command']}")


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "skill":
        return run_skill_cli(raw[1:])

    ap = argparse.ArgumentParser(
        prog="mending-qc",
        description="Broadcast Loudness (EBU R128 / ATSC A/85 / OTT), Phone Mono-Fold, Mains Hum & BT.709 Video QC CLI. Run 'mending-qc skill install' to install bundled agent skills.",
    )
    ap.add_argument("media", type=Path, nargs="+", help="One or more MP4/MOV/MKV/WAV files or directories")
    ap.add_argument("-p", "--profile", choices=sorted(PROFILES), default="commercial", help="Broadcast delivery standard")
    ap.add_argument("--json", action="store_true", help="Output machine-readable JSON (includes actionable fixes[])")
    ap.add_argument("--strict", action="store_true", help="Treat warnings (e.g. <48 kHz, missing BT.709, mains hum) as failures")
    args = ap.parse_args(raw)

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Error: ffmpeg and ffprobe must be installed on PATH.", file=sys.stderr)
        return 2

    targets = _collect_targets(args.media)
    if not targets:
        print(f"Error: no readable media files found in {[str(p) for p in args.media]}", file=sys.stderr)
        return 2

    reports = [inspect_media(p, args.profile, strict=args.strict) for p in targets]
    all_passed = all(r["passed"] for r in reports)
    if args.json:
        print(json.dumps(reports[0] if len(reports) == 1 else reports, indent=2))
    else:
        for r in reports:
            _print_report(r)
        if not all_passed:
            print("\n  Automated 48 kHz 4-stem repair (DX/FX/BG/MX + FCPXML + QC Certificate):")
            print(f"  Free 30s X-ray: https://metag-ai.com  |  MCP: {MCP_ADD_CMD}")
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
