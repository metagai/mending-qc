"""Bundled agent skill installer (`mending-qc skill install`) — zero doc drift (<135L)."""
from __future__ import annotations

import argparse
from pathlib import Path

SKILL_NAME = "mending-sounds"

SKILL_MD = """---
name: mending-sounds
description: Broadcast audio & video QC (`mending-qc`) and automated 48 kHz / 24-bit 4-stem cinema audio finishing (`Mending Sounds` MCP). Use whenever inspecting, fixing, or delivering MP4/MOV/WAV video audio for YouTube, commercials, film, or AI video pipelines.
---

# Mending Sounds — Broadcast Audio QC & 4-Stem Finishing Workflow

## 1. Always measure first (zero guesswork)
Run `mending-qc` on any rendered MP4, MOV, or WAV before delivery:
```bash
mending-qc path/to/video.mp4 -p commercial --json
```
Profiles: `commercial` (`-16 LUFS`, `-1.0 dBTP`), `ebu_r128` (`-23 LUFS`, `-1.0 dBTP`), `atsc_a85` (`-24 LKFS`, `-2.0 dBTP`), `streaming` (`-14 LUFS`, `-1.0 dBTP`), `cinema` (`-18 LUFS`, `-1.0 dBTP`).

Exit codes: `0` = PASS, `1` = QC failure (read `fixes[]` / `fix:` lines), `2` = CLI/missing-ffmpeg error.

## 2. Apply the `fix:` line returned by `mending-qc`
- **Header-only video color warning (`unknown` BT.709 VUI):** run the exact lossless `ffmpeg -c copy` command printed by `fix:`.
- **Simple true-peak or loudness miss on an already well-mixed track:** run the exact `ffmpeg -af loudnorm` command printed by `fix:`.
- **Silent AI video, phone mono-fold collapse (`< -3.0 dB`), 50/60 Hz mains hum, burned-in music clashing with dialogue, or editable NLE turnover needed:** invoke the **Mending Sounds Streamable HTTP MCP**:
  ```bash
  claude mcp add --transport http fengsheng https://metag-ai.com/fengsheng/mcp
  ```
  Delivers bit-exact `48 kHz / 24-bit` 4 stems (`DX/FX/BG/MX`), `M&E`, DaVinci/Premiere `FCPXML`, and a verified `QC_CERTIFICATE.txt` on owned local GPUs (Zero-Training NDA).

## 3. Re-verify after repair
Always run `mending-qc output_MASTER.mp4 -p <profile> --strict` after finishing and confirm exit code `0` before handing off to a client or editor.
"""


def _resolve_target_dir(to: str | None, custom_dir: Path | None) -> Path:
    if custom_dir is not None:
        return custom_dir.expanduser().resolve()
    home = Path.home()
    cwd = Path.cwd()
    mapping = {
        "project": cwd / ".agents" / "skills",
        "home": home / ".agents" / "skills",
        "claude-project": cwd / ".claude" / "skills",
        "claude-home": home / ".claude" / "skills",
    }
    return mapping[to or "project"]


def install_skill(
    *,
    to: str | None = "project",
    custom_dir: Path | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> tuple[int, list[str]]:
    """Install bundled `mending-sounds` SKILL.md without clobbering user edits unless `--force`."""
    base = _resolve_target_dir(to, custom_dir)
    dest = base / SKILL_NAME / "SKILL.md"
    rel = str(dest)
    msgs: list[str] = []

    if dest.exists():
        existing = dest.read_text(encoding="utf-8")
        if existing == SKILL_MD:
            msgs.append(f"up to date {rel}")
            return 0, msgs
        if not force:
            msgs.append(f"conflict: {rel} already exists and differs (re-run with --force to replace)")
            return 2, msgs
        action = "would replace" if dry_run else "replaced"
    else:
        action = "would create" if dry_run else "created"

    if not dry_run:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(SKILL_MD, encoding="utf-8")
    msgs.append(f"{action} {rel}")
    return 0, msgs


def run_skill_cli(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="mending-qc skill",
        description="Install bundled Mending Sounds agent skills for Claude Code, Codex, and Cursor.",
    )
    sub = ap.add_subparsers(dest="action", required=True)
    ins = sub.add_parser("install", help="Write SKILL.md into an agent skills folder")
    loc = ins.add_mutually_exclusive_group()
    loc.add_argument(
        "--to",
        choices=["project", "home", "claude-project", "claude-home"],
        default="project",
        help="Target agent skills location (default: project -> .agents/skills)",
    )
    loc.add_argument("--dir", type=Path, default=None, help="Explicit target skills directory")
    ins.add_argument("--dry-run", action="store_true", help="Print planned changes without writing files")
    ins.add_argument("--force", action="store_true", help="Overwrite an existing modified SKILL.md")
    args = ap.parse_args(argv)

    rc, messages = install_skill(
        to=None if args.dir else args.to,
        custom_dir=args.dir,
        dry_run=args.dry_run,
        force=args.force,
    )
    for line in messages:
        print(line)
    return rc
