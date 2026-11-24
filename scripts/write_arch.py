"""Write matlab/engine/_arch.txt for an offline MATLAB Engine install.

MATLAB's own `matlab/__init__.py` reads this file with the platform default
encoding (`open(path, 'r')`), so it must be written the same way. Writing it as
plain ASCII silently mangles non-ASCII install paths (e.g. a Chinese user name),
which then shows up as "No module named 'matlabengineforpythonX_Y'".

Usage:
    python scripts/write_arch.py --pkg <site-packages>/matlab --matlabroot D:\\matlab\\R2024b
"""
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pkg", required=True, help="site-packages/matlab directory")
    ap.add_argument("--matlabroot", required=True, help="MATLAB installation root")
    ap.add_argument("--arch", default="win64")
    args = ap.parse_args()

    pkg = Path(args.pkg)
    root = Path(args.matlabroot)
    engine = pkg / "engine" / args.arch
    if not (pkg / "engine").is_dir():
        raise SystemExit(f"not a MATLAB engine package: {pkg}")
    if not (root / "bin" / args.arch).is_dir():
        raise SystemExit(f"MATLAB bin directory missing: {root / 'bin' / args.arch}")

    lines = [
        args.arch,
        str(root / "bin" / args.arch),
        str(engine),
        str(root / "extern" / "bin" / args.arch),
    ]
    target = pkg / "engine" / "_arch.txt"
    # no encoding= on purpose: match how MATLAB reads it back
    target.write_text("\n".join(lines) + "\n")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
