#!/usr/bin/env python3
"""Build a Blender-installable Tweenkis.zip (folder Tweenkis/ at zip root)."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON_NAME = "Tweenkis"

# Only ship what Blender needs to load the add-on (+ lightweight docs).
INCLUDE_FILES = [
    "__init__.py",
    "ui.py",
    "ops_tween.py",
    "ops_smart_offset.py",
    "ops_curve_tools.py",
    "ops_smart_trail.py",
    "ops_ghost.py",
    "ops_playblast.py",
    "utils_math.py",
    "LICENSE",
    "README.md",
    "FEATURE_GUIDE.md",
]


def build_zip(out_path: Path) -> Path:
    missing = [name for name in INCLUDE_FILES if not (ROOT / name).is_file()]
    if missing:
        raise SystemExit(f"Missing files: {', '.join(missing)}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in INCLUDE_FILES:
            zf.write(ROOT / name, arcname=f"{ADDON_NAME}/{name}")

    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")
    with zipfile.ZipFile(out_path) as zf:
        names = zf.namelist()
    print(f"Entries: {len(names)}")
    for n in names:
        print(f"  {n}")
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "dist" / "Tweenkis.zip",
        help="Output zip path (default: dist/Tweenkis.zip)",
    )
    args = parser.parse_args()
    build_zip(args.output.resolve())


if __name__ == "__main__":
    main()
