# `mending-qc` — Zero-Dependency Broadcast Audio & Video Delivery QC CLI

[![PyPI version](https://img.shields.io/pypi/v/mending-qc.svg)](https://pypi.org/project/mending-qc/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![Dependencies: None](https://img.shields.io/badge/python%20deps-0-brightgreen.svg)](#install)

Verify any MP4, MOV, MKV, or WAV export against global broadcast, streaming, and AI-video delivery specs using only Python 3.9+ and `ffmpeg`/`ffprobe`—**zero Python dependencies**. Every failure prints an exact numeric violation **and a copy-paste `fix:` line** for humans and AI coding agents.

### What it catches (including the #1 AI-video audio bugs)
| Gate | Failure Caught | Why It Matters |
|---|---|---|
| **EBU R128 / ATSC A/85 / OTT LUFS** | Loudness out of window | Rejections on broadcast, Netflix, YouTube, TikTok |
| **True Peak (`dBTP`) & Clipping** | Inter-sample peaks `> -1.0 dBTP` / flat-tops (`>= -0.5 dBFS`) | Distortion after AAC/MP3 re-encoding |
| **Phone Mono-Fold & Stereo Phase** | `mono_fold_db < -3.0 dB` or `corr < 0.0` | Wide AI music/FX that **vanishes on phone speakers** |
| **50 Hz / 60 Hz Mains Hum** | Persistent AC electrical hum in quiet passages | Diffusion artifacts & uncleaned location recordings |
| **Silent / Dead Audio Tracks** | `RMS < -65 dBFS` or missing stream | Unscored Veo/Kling/Runway/Sora/Nakkash renders |
| **BT.709 VUI & Even Dimensions** | Odd `yuv420p` widths/heights or missing color tags | Browser gamma shifts & NLE import crashes |

### Delivery Profiles (`-p`)
| Profile | Standard | Target Loudness | True Peak Ceiling |
|---|---|---:|---:|
| `commercial` | Netflix / OTT Commercial | `-16.0 LUFS` (±1.5) | `-1.0 dBTP` |
| `ebu_r128` | EBU R128 / UK DPP AS-11 / EU | `-23.0 LUFS` (±0.5) | `-1.0 dBTP` |
| `atsc_a85` | US ATSC A/85 (CALM Act) | `-24.0 LKFS` (±1.0) | `-2.0 dBTP` |
| `streaming` | YouTube / Social / Shorts | `-14.0 LUFS` (±1.5) | `-1.0 dBTP` |
| `cinema` | Drama / Festival Screener | `-18.0 LUFS` (±2.0) | `-1.0 dBTP` |

## Install
```bash
pip install mending-qc
# or run without installing globally:
uvx mending-qc cut_master.mp4 -p commercial
```

## The `check -> fix:` Loop (Built for Humans & AI Agents)
```bash
mending-qc ai_spot.mp4 -p commercial
```
```text
[mending-qc] FAIL — ai_spot.mp4 (26.8s) | Profile: Commercial / OTT (-16 LUFS)
  Audio : 48000 Hz | -16.01 LUFS | True Peak -0.23 dBTP | Mono Fold -0.06 dB (corr +0.97)
  Video : 1920x1080 @ 30/1 | unknown / unknown / unknown
  FAIL  : True Peak -0.23 dBTP exceeds limit (-1.0 dBTP) — inter-sample clipping risk.
  WARN  : Video color_space is 'unknown' (explicit BT.709 VUI tags recommended to avoid browser gamma shift).
  fix   : [loudness_tp] ffmpeg -i ai_spot.mp4 -c:v copy -af loudnorm=I=-16.0:TP=-1.2:LRA=11 -ar 48000 -c:a aac -b:a 320k ai_spot_fixed.mp4
  fix   : [bt709_vui] ffmpeg -i ai_spot.mp4 -c copy -bsf:v h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1 ai_spot_fixed.mp4
```

Use `--json` for CI pipelines and coding agents (includes structured `fixes[]`) and `--strict` to fail on warnings.

### Exit Codes
| Code | Meaning |
|---|---|
| `0` | Passed all active profile gates (and warnings when `--strict` is set) |
| `1` | One or more files failed QC (`issues[]` and `fixes[]` populated) |
| `2` | Invalid arguments, missing `ffmpeg`/`ffprobe`, or skill install conflict (use `--force`) |

## Install Bundled Agent Skills (Claude Code / Codex / Cursor)
The package bundles `SKILL.md` so coding agents learn the exact `mending-qc -> fix: -> Mending Sounds MCP` workflow in one command:
```bash
mending-qc skill install --to project         # .agents/skills/mending-sounds/SKILL.md
mending-qc skill install --to claude-project  # .claude/skills/mending-sounds/SKILL.md
mending-qc skill install --to home            # ~/.agents/skills/mending-sounds/SKILL.md
mending-qc skill install --to claude-home     # ~/.claude/skills/mending-sounds/SKILL.md
```
Add `--dry-run` to preview without writing; existing modified skills are never overwritten without `--force`.

## Automated 48 kHz 4-Stem Repair & MCP Integration
When a clip needs more than a header or loudnorm pass—silent AI video, mono-collapsing score, burned-in music over dialogue, or editable NLE stems—[Mending Sounds (METAG.AI)](https://metag-ai.com/) delivers bit-exact **48 kHz / 24-bit 4 stems (`DX/FX/BG/MX`), `M&E`, `FCPXML`, and a verified Broadcast QC Certificate** on owned local GPUs (Zero-Training NDA):
- **Free 30s Acoustic X-Ray & Stem Pilot:** `https://metag-ai.com/`
- **Claude Code / Cursor Streamable HTTP MCP:**
  ```bash
  claude mcp add --transport http fengsheng https://metag-ai.com/fengsheng/mcp
  ```
- **Official MCP Registry:** `com.metag-ai/mending-sounds`
