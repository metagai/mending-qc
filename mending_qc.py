#!/usr/bin/env python3
"""Standalone runner shim for mending-qc (works without pip install)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from mending_qc.cli import PROFILES, inspect_media, main  # noqa: E402,F401

if __name__ == "__main__":
    raise SystemExit(main())
