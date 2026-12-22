# `mending-qc` — Zero-Dependency Broadcast Audio & Video Delivery QC CLI

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![Dependencies: None](https://img.shields.io/badge/python%20deps-0-brightgreen.svg)](#install)

Verify any MP4, MOV, MKV, or WAV export against global broadcast, streaming, and AI-video delivery specs using only Python 3.9+ and `ffmpeg`/`ffprobe`—**zero Python dependencies**.

### What it catches (including the #1 AI-video audio bugs)
| Gate | Failure Caught | Why It Matters |
|---|---|---|
| **EBU R128 / ATSC A/85 / OTT LUFS** | Loudness out of window | Rejections on broadcast, Netflix, YouTube, TikTok |
| **True Peak (`dBTP`) & Clipping** | Inter-sample peaks `> -1.0 dBTP` / flat-tops | Distortion after AAC/MP3 re-encoding |
| **Phone Mono-Fold & Stereo Phase** | `mono_fold_db < -3.0 dB` or `corr < 0.0` | Wide AI music/FX that **vanishes on phone speakers** |
| **50 Hz / 60 Hz Mains Hum** | Persistent AC electrical hum in quiet passages | Diffusion artifacts & uncleaned location recordings |
| **Silent / Dead Audio Tracks** | `RMS < -65 dBFS` or missing stream | Unscored Veo/Kling/Runway/Sora renders |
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
uvx mending-qc cut_master.mp4 -p ebu_r128
```

## Usage
```bash
# Single file (exit code 0 = PASS, 1 = FAIL, 2 = error)
mending-qc cut_master.mp4 -p commercial

# Scan an entire export folder in CI with JSON output and strict warning checks
mending-qc ./deliverables/ -p ebu_r128 --json --strict
```

## Automated 48 kHz 4-Stem Repair & MCP Integration
When `mending-qc` catches a failing AI render or commercial cut, [Mending Sounds (METAG.AI)](https://metag-ai.com/) delivers bit-exact **48 kHz / 24-bit 4 stems (`DX/FX/BG/MX`), `M&E`, `FCPXML`, and a verified Broadcast QC Certificate** on owned local GPUs (Zero-Training NDA):
- **Free 30s Acoustic X-Ray & Stem Pilot:** `https://metag-ai.com/`
- **Claude Code / Cursor Streamable HTTP MCP:**
  ```bash
  claude mcp add --transport http fengsheng https://metag-ai.com/fengsheng/mcp
  ```
- **Official MCP Registry:** `com.metag-ai/mending-sounds`
