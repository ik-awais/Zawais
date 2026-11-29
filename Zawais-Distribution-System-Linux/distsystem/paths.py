"""Application paths that work for portable folders and installed applications."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", app_root()))
    return base.joinpath(*parts)


def data_dir() -> Path:
    """Prefer a writable portable data folder; otherwise use the per-user data path."""
    root = app_root()
    portable = os.environ.get("DISTSYSTEM_PORTABLE", "").strip().lower() in {"1", "true", "yes"}
    if portable:
        target = root / "data"
        target.mkdir(parents=True, exist_ok=True)
        return target

    # A ZIP extracted into a user-writable folder remains fully self-contained.
    candidate = root / "data"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return candidate
    except OSError:
        pass

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        target = base / "AwaisZain" / "DistributionSystem"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        target = base / "awais-zain" / "distribution-system"
    target.mkdir(parents=True, exist_ok=True)
    return target
