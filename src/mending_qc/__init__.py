"""mending-qc — Zero-dependency Broadcast Audio & Video Delivery QC CLI (MIT)."""
from __future__ import annotations

from .cli import PROFILES, inspect_media, main

__version__ = "1.1.0"
__all__ = ["PROFILES", "__version__", "inspect_media", "main"]
